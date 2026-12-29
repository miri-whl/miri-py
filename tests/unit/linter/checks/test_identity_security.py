"""Unit tests for the category D (Identity & Security) check implementations."""

import json
from pathlib import Path

import pytest

from miri_framework.json_types import JsonObject
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.substance import measure_substance
from tests.unit.linter.checks.test_implementations import (
    DIST_INFO,
    build_wheel,
    outcome_map,
)

#: Named once each: a check id spelled at every call site couples the
#: test to the committee's vocabulary by spelling, which the check-id
#: audit holds down. `REGISTRY_CHECK` was the only one named that way
#: and the other seven went on being spelled inline, twenty-two
#: spellings for eight checks; these are the rest of them.
CHECK_LIFECYCLE_VALID = "MIRI-PY-018"
CHECK_PURL = "MIRI-PY-019"
REGISTRY_CHECK = "MIRI-PY-020"
CHECK_ADVISORY_SOURCES = "MIRI-PY-021"
CHECK_PRIVATE_SOURCE = "MIRI-PY-022"
CHECK_UPDATE = "MIRI-PY-023"
CHECK_SBOM_PRESENT = "MIRI-PY-024"
CHECK_SBOM_PURLS = "MIRI-PY-025"

VALID_LIFECYCLE = {
    "$schema": "https://miri-whl.github.io/schemas/lifecycle-v1.json",
    "miri_lifecycle_version": "0.1",
    "generated_at": "2026-08-18T12:00:00+00:00",
    "identity": {
        "purl": "pkg:pypi/example-pkg@1.2.0",
        "distribution": "open-source",
        "registry": "https://pypi.org/simple/",
    },
    "advisory_sources": [
        {
            "type": "osv",
            "ecosystem": "PyPI",
            "url": "https://api.osv.dev/v1/query",
            "authoritative": True,
        }
    ],
    "update_check": {
        "type": "pypi-json",
        "url": "https://pypi.org/pypi/example-pkg/json",
    },
    "support": {"status": "active"},
}

LIFECYCLE_MEMBER = "example_pkg/agent-metadata/lifecycle.json"
LIFECYCLE_FILE = "lifecycle.json"


def lifecycle_wheel(tmp_path: Path, mutate=None) -> Path:
    """Build the fixture wheel with a (possibly mutated) lifecycle document."""
    document = json.loads(json.dumps(VALID_LIFECYCLE))
    if mutate:
        mutate(document)
    return build_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(document)})


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestConformingLifecycle:
    """A generator-shaped lifecycle document passes every category D check."""

    def test_identity_checks_pass(self, tmp_path: Path, registry: CheckRegistry):
        """018-023 all pass; 024/025 skip with full weight (pure Python)."""
        outcomes = outcome_map(lifecycle_wheel(tmp_path), registry)
        for check_id in [
            CHECK_LIFECYCLE_VALID,
            CHECK_PURL,
            REGISTRY_CHECK,
            CHECK_ADVISORY_SOURCES,
            CHECK_PRIVATE_SOURCE,
            CHECK_UPDATE,
        ]:
            assert outcomes[check_id].status is OutcomeStatus.PASSED, check_id
        assert (
            outcomes[CHECK_SBOM_PRESENT].skip_reason
            is SkipReason.CONDITION_NOT_APPLICABLE
        )
        assert outcomes[CHECK_SBOM_PRESENT].counts_full_weight is True

    def test_missing_lifecycle_fails_the_block(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Without lifecycle.json, 018-023 all fail (it is required data)."""
        outcomes = outcome_map(build_wheel(tmp_path), registry)
        for check_id in [CHECK_LIFECYCLE_VALID, CHECK_PURL, CHECK_UPDATE]:
            assert outcomes[check_id].status is OutcomeStatus.FAILED, check_id


@pytest.mark.unit
class TestPurlCoherence:
    """MIRI-PY-019: the purl is the join key and must match METADATA."""

    def test_version_mismatch_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A purl pinning a different version fails coherence."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d["identity"].update(purl="pkg:pypi/example-pkg@1.1.0"),
        )
        outcome = outcome_map(wheel, registry)[CHECK_PURL]
        assert outcome.status is OutcomeStatus.FAILED
        assert "1.1.0" in outcome.violations[0].message

    def test_name_mismatch_fails(self, tmp_path: Path, registry: CheckRegistry):
        """A purl naming a different package fails coherence."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d["identity"].update(purl="pkg:pypi/other-pkg@1.2.0"),
        )
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.FAILED

    def test_normalized_name_variants_cohere(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """PEP 503 variants of the same name are coherent."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d["identity"].update(purl="pkg:pypi/Example.Pkg@1.2.0"),
        )
        assert outcome_map(wheel, registry)[CHECK_PURL].status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestOneBadFieldCostsOnlyItself:
    """A lifecycle that fails its schema in one place is judged everywhere else.

    The whole document used to be one strict model, so a single field of
    the wrong type made every lifecycle check report "lifecycle.json
    missing or unparsable" about a document that was there.
    """

    def test_a_purl_that_is_not_a_string_is_quoted_as_written(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """019 names the value, and the support block beside it still reads."""
        wheel = lifecycle_wheel(tmp_path, lambda d: d["identity"].update(purl=3))

        outcomes = outcome_map(wheel, registry)

        assert (
            "purl 3 is not a versioned purl"
            in outcomes[CHECK_PURL].violations[0].message
        )
        assert outcomes[CHECK_ADVISORY_SOURCES].status is OutcomeStatus.PASSED

    def test_an_advisory_entry_that_is_not_an_object_keeps_its_place(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """021 reports it at its own index, and the next entry at its own."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d.update(
                advisory_sources=[
                    "osv",
                    {"type": "rss", "url": "https://x.example/feed"},
                ]
            ),
        )

        outcome = outcome_map(wheel, registry)[CHECK_ADVISORY_SOURCES]

        assert outcome.status is OutcomeStatus.FAILED
        message = outcome.violations[0].message
        assert "entry 0: not an object" in message
        assert "entry 1: unknown type 'rss'" in message

    def test_a_support_block_that_is_not_an_object_is_still_measured(
        self, tmp_path: Path
    ):
        """The substance row reads no status, where it used to raise.

        It walked the raw document, and `"support": "x"` made it call
        `.get` on a string, which ended the whole score.
        """
        wheel = lifecycle_wheel(tmp_path, lambda d: d.update(support="x"))

        metrics = measure_substance(WheelContext(wheel))

        row = next(row for row in metrics.documents if row.name == LIFECYCLE_FILE)
        assert row.present
        assert row.measured.endswith("support.status=?")


@pytest.mark.unit
class TestSourceDeclarations:
    """MIRI-PY-020/021/022/023: declared sources must be usable."""

    def test_registry_must_be_wellformed_url(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A project page or placeholder is not an index URL."""
        wheel = lifecycle_wheel(
            tmp_path, lambda d: d["identity"].update(registry="not a url")
        )
        assert (
            outcome_map(wheel, registry)[REGISTRY_CHECK].status is OutcomeStatus.FAILED
        )

    def test_a_project_page_is_not_an_installable_index(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 4, which went unimplemented while this class claimed it.

        The check tested only that the URL parsed, so a release page
        passed — reported by the standards team, whose own wheel scored
        a check that the standard says must fail.
        """
        for index, page in enumerate(
            (
                "https://github.com/miri-whl/miri-standard/releases",
                "https://pypi.org/project/example-sdk/",
                "https://github.com/org/repo/tree/main",
            )
        ):
            # One directory per arm: the builder writes a wheel by name,
            # so they would otherwise overwrite each other.
            root = tmp_path / f"arm{index}"
            root.mkdir()
            wheel = lifecycle_wheel(
                root, lambda d, url=page: d["identity"].update(registry=url)
            )
            assert (
                outcome_map(wheel, registry)[REGISTRY_CHECK].status
                is OutcomeStatus.FAILED
            ), page

    def test_a_placeholder_registry_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 2: a value nobody filled in is not a registry."""
        wheel = lifecycle_wheel(
            tmp_path, lambda d: d["identity"].update(registry="TBD")
        )
        assert (
            outcome_map(wheel, registry)[REGISTRY_CHECK].status is OutcomeStatus.FAILED
        )

    def test_distribution_must_be_one_of_the_closed_pair(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 1 checked presence, not membership."""
        wheel = lifecycle_wheel(
            tmp_path, lambda d: d["identity"].update(distribution="public")
        )
        assert (
            outcome_map(wheel, registry)[REGISTRY_CHECK].status is OutcomeStatus.FAILED
        )

    def test_private_on_a_public_index_contradicts_itself(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Clause 3: the two declarations must agree with each other."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d["identity"].update(
                distribution="private", registry="https://pypi.org/simple/"
            ),
        )
        assert (
            outcome_map(wheel, registry)[REGISTRY_CHECK].status is OutcomeStatus.FAILED
        )

    def test_unknown_advisory_type_fails(self, tmp_path: Path, registry: CheckRegistry):
        """Advisory types outside the spec enum fail 021."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d.update(
                advisory_sources=[{"type": "rss", "url": "https://x.example/feed"}]
            ),
        )
        assert (
            outcome_map(wheel, registry)[CHECK_ADVISORY_SOURCES].status
            is OutcomeStatus.FAILED
        )

    def test_private_relying_on_public_osv_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """The dependency-confusion trap the spec exists to prevent."""

        def mutate(document):
            document["identity"]["distribution"] = "private"
            document["identity"]["registry"] = "https://pypi.internal.example/simple/"

        wheel = lifecycle_wheel(tmp_path, mutate)
        outcome = outcome_map(wheel, registry)[CHECK_PRIVATE_SOURCE]
        assert outcome.status is OutcomeStatus.FAILED
        assert "public OSV" in outcome.violations[0].message

    def test_private_with_internal_source_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A private package with an internal OSV endpoint passes 022."""

        def mutate(document):
            document["identity"]["distribution"] = "private"
            document["identity"]["registry"] = "https://pypi.internal.example/simple/"
            document["advisory_sources"].append(
                {
                    "type": "osv-internal",
                    "url": "https://osv.internal.example/v1/query",
                    "authoritative": True,
                }
            )
            document["update_check"] = {
                "type": "pep700-index",
                "url": "https://pypi.internal.example/simple/",
            }

        wheel = lifecycle_wheel(tmp_path, mutate)
        assert (
            outcome_map(wheel, registry)[CHECK_PRIVATE_SOURCE].status
            is OutcomeStatus.PASSED
        )

    def test_update_check_project_page_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An update_check type outside the spec enum fails 023."""
        wheel = lifecycle_wheel(
            tmp_path,
            lambda d: d.update(
                update_check={"type": "homepage", "url": "https://example.com"}
            ),
        )
        assert outcome_map(wheel, registry)[CHECK_UPDATE].status is OutcomeStatus.FAILED


@pytest.mark.unit
class TestSbomChecks:
    """MIRI-PY-024/025: PEP 770 SBOMs for wheels bundling binaries."""

    def test_binary_wheel_without_sboms_fails(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A compiled extension with no sboms/ directory fails 024."""
        wheel = build_wheel(
            tmp_path,
            {
                LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE),
                "example_pkg/_native.cpython-311-x86_64-linux-gnu.so": "\x7fELF",
            },
        )
        assert (
            outcome_map(wheel, registry)[CHECK_SBOM_PRESENT].status
            is OutcomeStatus.FAILED
        )

    def test_binary_wheel_with_sbom_passes_and_purls_checked(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An SBOM covering the bundled library satisfies 024; a
        malformed component purl still fails 025.

        This declared `openssl` while the wheel bundled `_native.so`,
        and asserted 024 PASSED — the presence-only reading of clause 1,
        which the standard's own `native-mismatch` arm exists to
        falsify. The document now names the library the wheel actually
        carries, which is what clause 2 requires, and the unparseable
        purl beside it keeps 025 under test.
        """
        sbom = {
            "components": [
                {"name": "_native", "purl": "pkg:generic/_native@1.0.0"},
                {"name": "openssl", "purl": "not-a-purl"},
            ]
        }
        wheel = build_wheel(
            tmp_path,
            {
                LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE),
                "example_pkg/_native.so": "\x7fELF",
                f"{DIST_INFO}/sboms/bom.cdx.json": json.dumps(sbom),
            },
        )
        outcomes = outcome_map(wheel, registry)
        assert outcomes[CHECK_SBOM_PRESENT].status is OutcomeStatus.PASSED
        outcome_025 = outcomes[CHECK_SBOM_PURLS]
        assert outcome_025.status is OutcomeStatus.FAILED
        assert len(outcome_025.violations) == 1
        assert "not-a-purl" in outcome_025.violations[0].message

    @pytest.mark.parametrize(
        ("component", "covered"),
        [
            ({"name": "app", "components": [{"name": "_native"}]}, True),
            (
                {"components": [3, {"name": 5, "components": [{"name": "_native"}]}]},
                True,
            ),
            ({"name": "app", "components": [{"name": "openssl"}]}, False),
            ({"name": "app", "components": {"name": "_native"}}, False),
            # What a component was built from isn't what the wheel carries.
            (
                {"name": "app", "pedigree": {"ancestors": [{"name": "_native"}]}},
                False,
            ),
        ],
    )
    def test_a_component_inside_another_covers_its_library(
        self,
        tmp_path: Path,
        registry: CheckRegistry,
        component: JsonObject,
        covered: bool,
    ):
        """024 reads the components a component is made of.

        Args:
            tmp_path: Where the wheel is built.
            registry: The standard's checks.
            component: The one component the SBOM lists.
            covered: Whether it covers a wheel bundling `_native`.
        """
        wheel = build_wheel(
            tmp_path,
            {
                "example_pkg/_native.so": "\x7fELF",
                f"{DIST_INFO}/sboms/bom.cdx.json": json.dumps(
                    {"components": [component]}
                ),
            },
        )

        outcome = outcome_map(wheel, registry)[CHECK_SBOM_PRESENT]

        assert outcome.is_passed() is covered

    def test_a_purl_is_found_wherever_the_document_puts_it(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """025 reports each malformed purl, in the document's order."""
        sbom = {
            "components": [[{"purl": "first", "components": [{"purl": "second"}]}]],
            "purl": {"purl": ["third is not a string", {"purl": "fourth"}]},
            "metadata": {"purl": 5, "component": {"purl": "pkg:pypi/fine@1"}},
            "last": {"purl": "fifth"},
        }
        wheel = build_wheel(
            tmp_path, {f"{DIST_INFO}/sboms/bom.cdx.json": json.dumps(sbom)}
        )

        outcome = outcome_map(wheel, registry)[CHECK_SBOM_PURLS]

        assert [found.message for found in outcome.violations] == [
            f"malformed component purl {purl!r}"
            for purl in ("first", "second", "fourth", "fifth")
        ]
