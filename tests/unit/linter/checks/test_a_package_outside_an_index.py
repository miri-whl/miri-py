"""What a package distributed outside a Python index may declare.

Two consumer teams, independently, reported that `lifecycle.json` had no
truthful shape for a wheel shipped as release assets rather than through
an index. Most of that report was right and the rest of it was our
fault, and this file pins the half we fixed.

MIRI-PY-019 clause 4 reads "the purl type is not `pkg:pypi` **for a
wheel distributed through a Python index**". The condition was never
implemented: every type but `pypi` was refused, with a message claiming
the purl failed a `pkg:pypi` pattern in `lifecycle-v1.json`. The schema
constrains `identity.purl` with `^pkg:[a-z][a-z0-9.+-]*/.+@.+`, which
admits every purl type, so the message named a rule its own citation
does not contain.

MIRI-PY-023 had the opposite defect. It implemented clause 1 of three,
so `{"type": "pep700-index", "url": ".../releases"}` passed on the type
being in the enum and the URL parsing. A releases page answers no
version query, and passing it is the false clean bill one field over
from the one MIRI-PY-022 exists to prevent.

The two pull in opposite directions on purpose. The tests that matter
most here are the ones proving the loosening did not cost anything:
a generic purl declared against a real index still fails 019, which is
the dependency-confusion signal, and a private package on a private
PEP 503 index still passes all of it.
"""

import json
import re
from importlib import resources
from pathlib import Path

import pytest

from miri_py.core.pyproject import ProjectTable
from miri_py.features.build.cli.reporting import _declares_private
from miri_py.features.build.service import BuildPlan
from miri_py.features.generate.engine.builders.lifecycle_builder import (
    LifecycleBuilder,
    LifecycleBuildError,
)
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus
from tests.unit.linter.checks.test_identity_security import (
    CHECK_PURL,
    CHECK_UPDATE,
    lifecycle_wheel,
)
from tests.unit.linter.checks.test_implementations import build_wheel, outcome_map


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module.

    Returns:
        The check registry under test.
    """
    return CheckRegistry.load()


#: A private PEP 503 index: a Python index that is not public.
PRIVATE_INDEX = "https://pypi.internal.example.net/simple/"

#: Release assets: a page a person reads, not an index pip queries.
RELEASE_PAGE = "https://github.com/acme/example-pkg/releases"

#: The repository the package is built from, and its releases as JSON.
REPOSITORY = "https://github.com/acme/example-pkg"
RELEASES_API = "https://api.github.com/repos/acme/example-pkg/releases"


def outside_an_index(document: dict) -> None:
    """Declare the package as shipped through release assets, as 0.9.0 allowed.

    Every value here is one the reporting team could write truthfully
    before standard 0.10.0. The purl names no channel, the registry is a
    release page, and the update check is an index type pointed at that
    page, because the standard had no truthful value for any of them.

    Args:
        document: The lifecycle document to mutate in place.
    """
    document["identity"].update(
        purl="pkg:generic/example-pkg@1.2.0",
        distribution="private",
        registry=RELEASE_PAGE,
    )
    document["advisory_sources"] = [
        {
            "type": "osv-internal",
            "url": "https://osv.internal.example.net/v1/query",
            "authoritative": True,
        }
    ]
    document["update_check"] = {"type": "pep700-index", "url": RELEASE_PAGE}


def from_its_repository(document: dict) -> None:
    """Declare the package the way standard 0.10.0 allows.

    `pkg:generic` with a `repository_url`, that repository as the
    registry, and a `vcs-tags` update check reading the repository's
    releases as JSON (MIRI-PY-019, 020 and 023 at 0.10.0).

    Args:
        document: The lifecycle document to mutate in place.
    """
    outside_an_index(document)
    document["identity"].update(
        purl=f"pkg:generic/example-pkg@1.2.0?repository_url={REPOSITORY}",
        registry=REPOSITORY,
    )
    document["update_check"] = {"type": "vcs-tags", "url": RELEASES_API}


def on_a_private_index(document: dict) -> None:
    """Declare the package as shipped through a private PEP 503 index.

    Args:
        document: The lifecycle document to mutate in place.
    """
    document["identity"].update(
        purl="pkg:pypi/example-pkg@1.2.0",
        distribution="private",
        registry=PRIVATE_INDEX,
    )
    document["advisory_sources"] = [
        {
            "type": "osv-internal",
            "url": "https://osv.internal.example.net/v1/query",
            "authoritative": True,
        }
    ]
    document["update_check"] = {
        "type": "pep700-index",
        "url": PRIVATE_INDEX + "example-pkg/",
    }


def _in(parent: Path, name: str) -> Path:
    """A fresh subdirectory, because each wheel needs its own.

    Args:
        parent: The test's tmp_path.
        name: The subdirectory name.

    Returns:
        The created directory.
    """
    path = parent / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def _failing_without_the_document(tmp_path: Path, registry: CheckRegistry) -> set[str]:
    """Which checks a wheel with no lifecycle.json fails.

    Args:
        tmp_path: A directory of its own for the bare wheel.
        registry: The check registry.

    Returns:
        The failing check ids, which is the block the consumer report
        was about.
    """
    wheel = build_wheel(tmp_path, {})
    return {
        check
        for check, outcome in outcome_map(wheel, registry).items()
        if outcome.status is OutcomeStatus.FAILED and _reads_lifecycle(outcome)
    }


def _reads_lifecycle(outcome) -> bool:
    """Whether a failure is the absent lifecycle document.

    Args:
        outcome: The check outcome.

    Returns:
        True when the violation names the missing file, which is how
        the lifecycle block reports itself.
    """
    return any(
        "lifecycle.json missing" in violation.message
        for violation in outcome.violations
    )


def _registry_check(outcomes: dict) -> str:
    """The id of the check that judges `identity.registry`.

    Found by its own message rather than spelled, for the reason given
    at the top of the file.

    Args:
        outcomes: The outcome map for a wheel.

    Returns:
        The check id, or an empty string when none reported it.
    """
    for check, outcome in outcomes.items():
        if any("identity.registry" in v.message for v in outcome.violations):
            return check
    return ""


@pytest.mark.unit
class TestThePurlTypeIsJudgedAgainstTheChannel:
    """MIRI-PY-019 clause 4, with its condition."""

    def test_a_generic_purl_is_accepted_off_an_index(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A package not on an index names its repository as its channel.

        The qualifier is not part of the version: the purl's `1.2.0` is
        compared with METADATA's, not `1.2.0?repository_url=...`.
        """
        wheel = lifecycle_wheel(tmp_path, from_its_repository)
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.PASSED

    def test_a_generic_purl_without_a_repository_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """0.10.0's fifth clause: no `repository_url` names no channel."""
        wheel = lifecycle_wheel(tmp_path, outside_an_index)
        outcome = outcome_map(wheel, registry)[CHECK_PURL]
        assert outcome.status is OutcomeStatus.FAILED
        assert "repository_url" in outcome.violations[0].message

    def test_a_type_no_wheel_channel_carries_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """0.11.0's clause 4: only `pypi` and `generic` can name a wheel's channel.

        This is the test that pays for the one above. The registry here is
        a release page, not an index, so miri's 0.10.0 reading of the
        clause ("not pkg:pypi for a wheel distributed through a Python
        index") passed it. The clause no longer asks where the wheel came
        from: a `.whl` cannot travel by npm, whatever the registry says.
        """

        def mutate(document: dict) -> None:
            outside_an_index(document)
            document["identity"].update(purl="pkg:npm/example-pkg@1.2.0")

        wheel = lifecycle_wheel(tmp_path, mutate)
        outcome = outcome_map(wheel, registry)[CHECK_PURL]
        assert outcome.status is OutcomeStatus.FAILED
        assert "'npm'" in outcome.violations[0].message

    def test_a_generic_purl_is_not_judged_against_the_registry(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A `generic` purl with a repository passes 019 on any registry.

        miri failed this pairing under 0.10.0, reading an index-shaped
        registry as the wheel's real channel. 0.11.0 made the clause a
        function of the purl alone, so the registry is left to MIRI-PY-020.
        """

        def mutate(document: dict) -> None:
            on_a_private_index(document)
            document["identity"].update(
                purl=f"pkg:generic/example-pkg@1.2.0?repository_url={REPOSITORY}"
            )

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.PASSED

    def test_name_and_version_still_cohere_for_any_type(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clauses 1 and 2 hold whatever the purl type is."""

        def mutate(document: dict) -> None:
            outside_an_index(document)
            document["identity"].update(purl="pkg:generic/other-pkg@1.2.0")

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.FAILED

    def test_a_namespaced_purl_reads_its_last_component(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """`pkg:generic/acme/example-pkg` names `example-pkg`."""

        def mutate(document: dict) -> None:
            from_its_repository(document)
            document["identity"].update(
                purl=(
                    "pkg:generic/acme/example-pkg@1.2.0" f"?repository_url={REPOSITORY}"
                )
            )

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.PASSED

    def test_a_purl_without_a_version_still_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An unversioned purl joins against nothing."""

        def mutate(document: dict) -> None:
            outside_an_index(document)
            document["identity"].update(purl="pkg:generic/example-pkg")

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.FAILED


@pytest.mark.unit
class TestTheUpdateEndpointMustAnswerTheQuestion:
    """MIRI-PY-023 clauses 2 and 3, which were never written."""

    def test_a_release_page_is_not_an_index_endpoint(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The declaration that used to pass on its type alone."""
        wheel = lifecycle_wheel(tmp_path, outside_an_index)
        outcome = outcome_map(wheel, registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "/releases" in outcome.violations[0].message

    def test_an_index_root_is_not_a_project_url(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """`/simple/` serves the project list, not one project."""

        def mutate(document: dict) -> None:
            on_a_private_index(document)
            document["update_check"]["url"] = PRIVATE_INDEX

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.FAILED

    def test_an_endpoint_for_another_project_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Currency read off somebody else's release history."""

        def mutate(document: dict) -> None:
            on_a_private_index(document)
            document["update_check"]["url"] = PRIVATE_INDEX + "other-thing/"

        wheel = lifecycle_wheel(tmp_path, mutate)
        outcome = outcome_map(wheel, registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "other-thing" in outcome.violations[0].message

    def test_a_pypi_json_url_must_be_that_shape(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """`pypi-json` names the JSON API, not the index root."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d["update_check"].update(url="https://pypi.org/simple/"),
        )
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.FAILED

    def test_the_conforming_declaration_still_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The open-source default this project ships is untouched."""
        wheel = lifecycle_wheel(tmp_path)
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestTheRepositoryAsTheUpdateChannel:
    """MIRI-PY-023 at 0.10.0: `vcs-tags`, and one channel for both fields."""

    def test_a_releases_api_passes(self, tmp_path: Path, registry: CheckRegistry):
        """The forge's JSON listing answers the version query."""
        wheel = lifecycle_wheel(tmp_path, from_its_repository)
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.PASSED

    @pytest.mark.parametrize(
        "url",
        [
            RELEASE_PAGE,
            "https://api.github.com/repos/acme/example-pkg",
            "https://gitlab.example.net/acme/example-pkg/-/tags",
        ],
        ids=["release-page", "repo-not-a-listing", "tags-page"],
    )
    def test_a_page_or_a_repository_is_not_a_listing(
        self, tmp_path: Path, registry: CheckRegistry, url: str
    ):
        """A page a person reads, or the repository itself, lists no versions."""

        def mutate(document: dict) -> None:
            from_its_repository(document)
            document["update_check"]["url"] = url

        outcome = outcome_map(lifecycle_wheel(tmp_path, mutate), registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "listing" in outcome.violations[0].message

    def test_a_gitlab_api_listing_passes(self, tmp_path: Path, registry: CheckRegistry):
        """An `/api/` path is a forge's JSON as much as an `api.` host is."""

        def mutate(document: dict) -> None:
            from_its_repository(document)
            document["update_check"]["url"] = (
                "https://gitlab.example.net/api/v4/projects/acme%2Fexample-pkg"
                "/repository/tags"
            )

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.PASSED

    def test_another_repository_fails(self, tmp_path: Path, registry: CheckRegistry):
        """Currency read off somebody else's releases."""

        def mutate(document: dict) -> None:
            from_its_repository(document)
            document["update_check"]["url"] = (
                "https://api.github.com/repos/acme/other-thing/releases"
            )

        outcome = outcome_map(lifecycle_wheel(tmp_path, mutate), registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "other-thing" in outcome.violations[0].message

    def test_vcs_tags_on_an_index_purl_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The repository's releases are the wrong channel for an indexed wheel."""

        def mutate(document: dict) -> None:
            on_a_private_index(document)
            document["update_check"] = {"type": "vcs-tags", "url": RELEASES_API}

        outcome = outcome_map(lifecycle_wheel(tmp_path, mutate), registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "index channel" in outcome.violations[0].message

    def test_an_index_type_on_a_generic_purl_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An index the wheel does not come from is the wrong channel too."""

        def mutate(document: dict) -> None:
            from_its_repository(document)
            document["update_check"] = {
                "type": "pep700-index",
                "url": PRIVATE_INDEX + "example-pkg/",
            }

        outcome = outcome_map(lifecycle_wheel(tmp_path, mutate), registry)[CHECK_UPDATE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "pkg:generic" in outcome.violations[-1].message


@pytest.mark.unit
class TestAPrivatePackageOnAPrivateIndex:
    """The case that must not regress, checked as a block."""

    def test_every_check_the_missing_document_took_down_comes_back(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A private PEP 503 index satisfies the whole block.

        The block is measured, not listed. Shipping no `lifecycle.json`
        fails a set of checks; this asserts that declaring a channel the
        standard can describe brings back every one of them. A listed
        set would have to be maintained against the committee's
        numbering and would quietly stop covering a check they add.
        """
        without = _failing_without_the_document(_in(tmp_path, "bare"), registry)
        assert without, "the fixture no longer isolates the document"
        outcomes = outcome_map(
            lifecycle_wheel(_in(tmp_path, "declared"), on_a_private_index), registry
        )
        still = sorted(
            check
            for check in without
            if outcomes[check].status is not OutcomeStatus.PASSED
        )
        assert not still, f"declared a describable channel and still failing: {still}"

    def test_a_package_from_its_repository_owes_nothing(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The standard moved, and the excuse list went with it.

        Until 0.10.0 a package shipped from its repository had no
        truthful `identity.registry` or `update_check`, and this test
        pinned those two as owed. 0.10.0 gave it `pkg:generic` with a
        `repository_url`, the repository as its registry, and a
        `vcs-tags` update check, so the whole block now comes back.
        """
        without = _failing_without_the_document(_in(tmp_path, "bare"), registry)
        outcomes = outcome_map(
            lifecycle_wheel(_in(tmp_path, "declared"), from_its_repository), registry
        )
        still = sorted(
            check
            for check in without
            if outcomes[check].status is not OutcomeStatus.PASSED
        )
        assert not still, f"declared its repository and still failing: {still}"


@pytest.mark.unit
class TestTheDocumentWeGenerate:
    """`[tool.miri.lifecycle]` can now state the purl it writes."""

    def test_a_declared_purl_is_written(self):
        """The builder stopped asserting PyPI on a producer's behalf."""
        document = LifecycleBuilder().build(
            package_name="example-pkg",
            version="1.2.0",
            distribution="private",
            purl="pkg:generic/example-pkg@1.2.0",
            registry=PRIVATE_INDEX,
            advisory_sources=[
                {
                    "type": "osv-internal",
                    "url": "https://osv.internal.example.net/v1/query",
                }
            ],
            update_check={
                "type": "pep700-index",
                "url": PRIVATE_INDEX + "example-pkg/",
            },
        )
        assert document["identity"]["purl"] == "pkg:generic/example-pkg@1.2.0"

    def test_the_pypi_default_is_unchanged(self):
        """Declaring nothing still writes the open-source default."""
        document = LifecycleBuilder().build(package_name="Example.Pkg", version="1.2.0")
        assert document["identity"]["purl"] == "pkg:pypi/example-pkg@1.2.0"

    @pytest.mark.parametrize(
        "purl",
        [
            "pkg:generic/other-pkg@1.2.0",
            "pkg:generic/example-pkg@9.9.9",
            "pkg:generic/example-pkg",
            "example-pkg",
        ],
    )
    def test_an_incoherent_purl_is_refused_at_build_time(self, purl: str):
        """Reported where it can be fixed, not by the linter afterwards.

        Args:
            purl: A declaration that disagrees with the distribution.
        """
        with pytest.raises(LifecycleBuildError):
            LifecycleBuilder().build(
                package_name="example-pkg",
                version="1.2.0",
                distribution="private",
                purl=purl,
                registry=PRIVATE_INDEX,
                advisory_sources=[
                    {
                        "type": "osv-internal",
                        "url": "https://osv.internal.example.net/v1/query",
                    }
                ],
                update_check={
                    "type": "pep700-index",
                    "url": PRIVATE_INDEX + "example-pkg/",
                },
            )


@pytest.mark.unit
class TestTheBuildPanelStopsNamingPyPI:
    """A project that cannot be uploaded is not told to upload it."""

    @pytest.mark.parametrize(
        ("classifiers", "private"),
        [
            (("Private :: Do Not Upload",), True),
            (("private :: do not upload",), True),
            (("Programming Language :: Python",), False),
            ((), False),
        ],
    )
    def test_the_classifier_is_read(self, classifiers: tuple, private: bool):
        """`Private :: Do Not Upload` is a statement we can act on.

        The existing suppression keyed on `[tool.miri.lifecycle]`,
        which a team shipping no lifecycle document has no reason to
        write, so the panel went on naming PyPI at exactly the projects
        that cannot use it.

        Args:
            classifiers: What the project declares.
            private: Whether that forbids an upload.
        """
        table = ProjectTable(name="x", version="1", classifiers=classifiers)
        assert table.forbids_upload() is private

    def test_a_classifier_alone_suppresses_the_twine_line(self, tmp_path: Path):
        """No `[tool.miri]` table anywhere, and still no PyPI hint."""
        (tmp_path / "pyproject.toml").write_text(
            "[project]\n"
            'name = "example-pkg"\n'
            'version = "1.2.0"\n'
            'classifiers = ["Private :: Do Not Upload"]\n',
            encoding="utf-8",
        )
        assert _declares_private(BuildPlan(project_path=str(tmp_path)))

    def test_a_public_project_still_sees_it(self, tmp_path: Path):
        """The default is unchanged for a package that is on PyPI."""
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "example-pkg"\nversion = "1.2.0"\n',
            encoding="utf-8",
        )
        assert not _declares_private(BuildPlan(project_path=str(tmp_path)))


def test_the_schema_admits_more_than_one_purl_type():
    """The premise of the 019 change, asserted rather than assumed.

    The old message told a reader that `lifecycle-v1.json` required a
    `pkg:pypi` purl. It does not, and a test that only exercised our
    code would never have caught the claim. If the committee ever
    narrows this pattern, this fails and the check goes back.
    """
    schema = json.loads(
        (resources.files("miri_py.schemas") / "lifecycle-v1.json").read_text()
    )
    pattern = schema["properties"]["identity"]["properties"]["purl"]["pattern"]
    assert re.match(pattern, "pkg:generic/example-pkg@1.2.0")
    assert re.match(pattern, "pkg:github/acme/example-pkg@1.2.0")
