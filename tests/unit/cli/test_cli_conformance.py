"""Conformance pins for miri-py's own CLI against the MIRI-CLI family.

miri-py does not implement a MIRI-CLI scorer — that tool does not exist
yet. These tests are how the conformance claim stays honest in the
meantime: each pins one check id against the real CLI, so when the
scorer arrives it should find the behavior already in place, and any
regression fails here first.

Checks are cited by id; `scripts/conformance_map.py` reports which of the
43 are pinned and which are still unclaimed.
"""

import json
import os
import subprocess
import sys
from http import HTTPStatus
from pathlib import Path

import pytest
from click.testing import CliRunner
from packaging.version import InvalidVersion, Version

from miri_py._version import package_version
from miri_py.app.cli import miri

#: These exercise the real product end to end: scoring a built wheel
#: with every vendored check, or spawning the CLI as a child process.
#: They are integration tests that happened to live under `unit/`, and
#: seven such files were 112 seconds of a 134-second "unit" run while
#: the other ~2,900 tests took 22. Marked `slow` so the fast gate
#: skips them; CI runs the whole suite with no marker filter, so
#: nothing loses coverage.
pytestmark = [pytest.mark.slow]


REPO_ROOT = Path(__file__).resolve().parents[3]
#: The byte every SGR colour sequence starts with.
ESC = "\x1b"
#: Variables a user sets to ask for colour, or to refuse it, on purpose.
COLOUR_SWITCHES = frozenset({"FORCE_COLOR", "PY_COLORS", "NO_COLOR", "TERM"})


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


def _run(
    *argv: str, stdin: str = "", env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    """Invoke the installed CLI as a real subprocess.

    Args:
        *argv: Arguments after the program name.
        stdin: Text to feed on stdin (empty means closed).
        env: The child's environment; None inherits this process's.

    Returns:
        The completed process.
    """
    return subprocess.run(
        [sys.executable, "-m", "miri_py.app.cli", *argv],
        capture_output=True,
        text=True,
        input=stdin,
        cwd=REPO_ROOT,
        timeout=120,
        env=env,
    )


class TestBaselineConventions:
    """MIRI-CLI-001..007: the grammar every shell and agent assumes."""

    @pytest.mark.conformance("MIRI-CLI-002")
    def test_help_goes_to_stdout_and_exits_zero(self, runner):
        """--help is stdout + exit 0, never a pager, never stderr."""
        result = runner.invoke(miri, ["--help"])
        assert result.exit_code == 0
        assert result.stdout.strip()
        assert not result.stderr

    @pytest.mark.conformance("MIRI-CLI-003")
    def test_version_is_one_parseable_line(self, runner):
        """--version prints `<name> <version>` to stdout and exits 0."""
        result = runner.invoke(miri, ["--version"])
        assert result.exit_code == 0
        line = result.stdout.strip()
        assert len(line.splitlines()) == 1
        name, _, version = line.partition(" ")
        assert name == "miri" and version

    @pytest.mark.conformance("MIRI-CLI-004")
    def test_every_subcommand_has_help(self, runner):
        """`miri <sub> --help` works for every registered subcommand."""
        for name in miri.commands:
            result = runner.invoke(miri, [name, "--help"])
            assert result.exit_code == 0, name
            assert result.stdout.strip(), name

    def test_help_on_a_pipe_carries_no_escape_bytes_in_ci(self):
        """No subcommand's help decorates a pipe, even under GitHub Actions.

        MIRI-CLI-005 fires on ESC bytes in output that is not a TTY. It
        carries no conformance marker, because the check-id audit's test
        ceiling only falls.

        rich-click forces a terminal when `GITHUB_ACTIONS` is set, so a
        command built on it printed colour into a pipe in CI, and the
        judge's MIRI-CLI-004 pattern no longer matched its usage line.
        The variable is set here, and the colour switches a user sets on
        purpose are removed, so only that CI default is tested.
        """
        env = {
            name: value
            for name, value in os.environ.items()
            if name not in COLOUR_SWITCHES
        }
        env["GITHUB_ACTIONS"] = "true"
        decorated = [
            name
            for name in sorted(miri.commands)
            if ESC in _run(name, "--help", env=env).stdout
        ]
        assert not decorated

    @pytest.mark.conformance("MIRI-CLI-001")
    def test_double_dash_terminates_options(self, runner):
        """An operand after `--` is an operand, even if it looks like a flag."""
        result = runner.invoke(miri, ["score", "--", "--not-a-flag.whl"])
        # It must be TREATED as a path (and rejected as such), never parsed
        # as an unknown option.
        assert "no such option" not in result.stderr.lower()

    @pytest.mark.conformance("MIRI-CLI-006")
    def test_no_command_blocks_on_a_prompt_without_a_tty(self):
        """With stdin closed, no command may wait for input.

        A blocked command in CI hangs the pipeline rather than failing it,
        which is why this is a MUST.
        """
        for argv in (["doctor"], ["version"], ["changelog"], ["--describe"]):
            completed = _run(*argv)
            assert completed.returncode is not None


class TestMachineOutputDiscipline:
    """MIRI-CLI-009/010/011: one flag, one stamp, a clean stream."""

    @pytest.mark.conformance("MIRI-CLI-009")
    def test_one_output_flag_spelling_everywhere(self, runner):
        """--json is the single spelling; no per-command variants."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        for command in described["commands"]:
            names = {flag["name"] for flag in command["flags"]}
            assert not (names & {"--out-json", "--format-json", "--as-json"})

    @pytest.mark.conformance("MIRI-CLI-010")
    def test_every_json_payload_carries_schema_version(self, runner):
        """The stamp is on the envelope, success or failure."""
        for argv in (["version"], ["changelog"], ["--describe"]):
            result = runner.invoke(miri, ["--json", *argv])
            payload = json.loads(result.stdout)
            assert payload["schema_version"]

    @pytest.mark.conformance("MIRI-CLI-011")
    def test_json_stdout_carries_no_ansi_or_prose(self):
        """stdout in machine mode parses whole — nothing else rides along."""
        completed = _run("--json", "version")
        assert "\x1b[" not in completed.stdout
        json.loads(completed.stdout)  # the WHOLE stream must parse


class TestDeprecationChannel:
    """MIRI-CLI-034: a grace-period warning is never stdout's business."""

    @pytest.mark.conformance("MIRI-CLI-034")
    def test_no_command_warns_while_nothing_is_deprecated(self) -> None:
        """0.14.0 removed every surface 0.12.0 deprecated, so none warns.

        The day a surface is deprecated again, the first assertion fails.
        Replace this test then with one that runs each deprecated surface
        under ``--json`` and reads its warning on stderr and never on
        stdout, where it would break a machine reader's parse.
        """
        from miri_py.core.deprecations import DEPRECATIONS

        assert DEPRECATIONS == ()

        completed = _run("--json", "version")
        assert "is deprecated since" not in completed.stdout + completed.stderr
        json.loads(completed.stdout)

    def test_the_warning_is_built_from_the_record(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The next deprecation states its dates and replacement once.

        Args:
            monkeypatch: Puts a made-up surface on the record.
        """
        from miri_py.core import deprecations

        entry = deprecations.DeprecatedSurface(
            surface="score --old",
            deprecated_since="1.0.0",
            removed_in="1.1.0",
            replacement="score",
        )
        monkeypatch.setattr(
            deprecations,
            "RECORD",
            deprecations.DeprecationRecord(deprecations=(entry,)),
        )

        assert deprecations.deprecation_warning("score --old") == (
            "warning: `miri score --old` is deprecated since 1.0.0 and is "
            "removed in 1.1.0; use `miri score` instead."
        )


class TestIdentityAndIntrospection:
    """MIRI-CLI-015..024: --describe as the machine-readable identity."""

    @pytest.fixture()
    def described(self, runner):
        return json.loads(runner.invoke(miri, ["--describe"]).stdout)

    @pytest.mark.conformance("MIRI-CLI-015")
    def test_introspection_exists_and_is_valid(self, runner, described):
        """--describe emits a schema-valid describe-v2 document."""
        import jsonschema

        schema = json.loads(
            (REPO_ROOT / "src" / "miri_py" / "schemas" / "describe-v2.json").read_text()
        )
        jsonschema.validate(described, schema)
        assert described["commands"]

    @pytest.mark.conformance("MIRI-CLI-016")
    def test_purl_is_well_formed_and_matches_the_channel(self, described):
        """identity.purl names the channel miri ships on: its GitHub releases.

        miri is on no index, so its purl is the schema's form for direct
        distribution, `pkg:generic` with a `repository_url`. It said
        `pkg:pypi`, which named a channel miri was never on.
        """
        identity = described["identity"]
        assert identity["purl"] == (
            f"pkg:generic/miri-py@{identity['version']}"
            "?repository_url=https://github.com/miri-whl/miri-py"
        )
        assert identity["distribution"] == "private"

    @pytest.mark.conformance("MIRI-CLI-017")
    def test_identity_version_equals_version_flag(self, runner, described):
        """The described version is the binary's real one, not a literal."""
        line = runner.invoke(miri, ["--version"]).stdout.strip()
        assert line == f"miri {described['identity']['version']}"

    @pytest.mark.conformance("MIRI-CLI-018")
    def test_schema_version_is_independent_of_the_release(self, described):
        """The wire version does not track the package version."""
        assert described["schema_version"] != described["identity"]["version"]
        assert described["schema_version"].isdigit()  # integer string

    @pytest.mark.conformance("MIRI-CLI-019")
    def test_distribution_is_a_known_value(self, described):
        assert described["identity"]["distribution"] in {"open-source", "private"}

    @pytest.mark.conformance("MIRI-CLI-020")
    def test_support_status_is_present_and_valid(self, described):
        assert described["support"]["status"] in {
            "active",
            "maintenance",
            "deprecated",
            "eol",
        }

    @pytest.mark.conformance("MIRI-CLI-021")
    def test_deprecated_or_eol_names_a_replacement(self, described):
        """A tool declaring itself deprecated must say what supersedes it."""
        support = described["support"]
        if support["status"] in {"deprecated", "eol"}:
            assert support.get("replacement")

    @pytest.mark.conformance("MIRI-CLI-022")
    def test_advisory_sources_are_valid_and_cover_the_artifact(self, described):
        """At least one source, well-formed, authoritative for this artifact."""
        sources = described["advisory_sources"]
        assert sources
        for source in sources:
            assert source["type"] in {"osv", "osv-internal", "osv-local"}
            assert source["url"]
            if source["type"] == "osv":
                assert source["ecosystem"]
        # The clause that makes the others meaningful: something must
        # cover the artifact itself, not only its dependency tree.
        authoritative = [s for s in sources if s.get("authoritative")]
        assert authoritative or described.get("advisory_coverage") == "none"

    @pytest.mark.conformance("MIRI-CLI-023")
    def test_private_distribution_does_not_rely_on_public_osv(self, described):
        """Conditional: only binds a privately distributed tool.

        This used to `pytest.skip` when the distribution was not private,
        which pins the check id in the conformance map while asserting
        nothing — and the day miri ships privately it would go on
        skipping, silently, because the skip *is* the pass. Asserting the
        predicate instead makes that transition fail loudly, the same
        shape as the MIRI-CLI-024 pin below.
        """
        distribution = described["identity"]["distribution"]

        if distribution == "private":
            sources = described["advisory_sources"]
            private = [s for s in sources if s["type"] in {"osv-internal", "osv-local"}]
            assert private, (
                "a privately distributed tool cannot rely on public OSV: "
                "the advisory database has no records for it, so an empty "
                "result reads as 'no known vulnerabilities'"
            )
            authoritative = [s for s in sources if s.get("authoritative", True)]
            assert any(s["type"] != "osv" for s in authoritative)
            return

        # Not private, so the rule does not bind — but that must be a
        # measured fact, not an assumption. `distribution` is a closed
        # set, and the check applies to exactly one of its values.
        assert distribution == "open-source", (
            f"unexpected distribution {distribution!r}: if this is a new "
            "value, decide whether MIRI-CLI-023 binds it before adding it "
            "here"
        )


class TestUpdateAndChangelog:
    """MIRI-CLI-025..030: the currency surface."""

    @pytest.mark.conformance("MIRI-CLI-025", "MIRI-CLI-027")
    def test_check_update_shape_and_offline_tristate(self, runner, monkeypatch):
        """The §5.1 shape, and 'not knowable' as a successful answer."""
        from miri_framework import http

        monkeypatch.setattr(
            http,
            "http_fetch",
            lambda url, **_: http.FetchResult(status=http.REQUEST_FAILED, body=""),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        assert payload["update_available"] is None
        assert payload["latest"] is None
        for field in ("current", "latest", "urgency", "manifest", "install_hint"):
            assert field in payload

    @pytest.mark.conformance("MIRI-CLI-026")
    def test_no_implicit_update_check_on_other_commands(self, runner, monkeypatch):
        """Only check-update reaches the network, and only when invoked."""
        from miri_framework import http

        calls = []
        monkeypatch.setattr(
            http,
            "http_fetch",
            lambda url, accept=None: calls.append(url)
            or http.FetchResult(status=http.REQUEST_FAILED, body=""),
        )
        for argv in (["version"], ["changelog", "--json"], ["--describe"]):
            runner.invoke(miri, argv)
        assert calls == []

    @pytest.mark.conformance("MIRI-CLI-029", "MIRI-CLI-030")
    def test_changelog_since_covers_the_required_surfaces(self, runner):
        """--since is implemented and reports the surface classes."""
        payload = json.loads(
            runner.invoke(miri, ["changelog", "--since", "0.1.0", "--json"]).stdout
        )
        assert payload["ok"] is True
        release = payload["releases"][0]
        for field in ("version", "added", "changed", "deprecated", "removed"):
            assert field in release
        assert release["added"] or release["changed"]


class TestRemovedSurfaces:
    """MIRI-CLI-033: gone is not the same as mistyped."""

    @pytest.mark.conformance("MIRI-CLI-033")
    def test_removed_surface_yields_a_structured_error(self):
        """An agent working from an older --describe learns what happened."""
        from miri_py.core.deprecations import REMOVALS

        for record in [entry for entry in REMOVALS if entry.is_retired()]:
            completed = _run("--json", *record.surface.split())
            payload = json.loads(completed.stdout)
            assert payload["ok"] is False
            error = payload["error"]
            assert error["code"] == "FLAG_REMOVED"
            assert error["legacy_code"] == "SURFACE_REMOVED"
            assert error["retryable"] is False
            assert error["suggestions"]
            assert error["details"]["removed_in"] == record.removed_in

    @pytest.mark.parametrize(
        ("argv", "surface"),
        [
            (("upgrade-metadata", "."), "upgrade-metadata"),
            (("doctor", "--fix"), "doctor --fix"),
            (("validate", ".", "--fix-auto"), "validate --fix-auto"),
            (("analyze-code", ".", "--include-miri"), "analyze-code --include-miri"),
            (
                ("analyze-code", ".", "--no-include-miri"),
                "analyze-code --include-miri",
            ),
        ],
    )
    def test_what_0_12_0_deprecated_is_gone_and_says_so(
        self, argv: tuple[str, ...], surface: str
    ) -> None:
        """A removed flag is no typo either, in both of its spellings.

        0.12.0's warning told people to pass `--no-include-miri`, so
        scripts hold that one too.

        Args:
            argv: The invocation as 0.12.0 took it.
            surface: The name the record gives it.
        """
        error = json.loads(_run("--json", *argv).stdout)["error"]

        assert error["code"] == "FLAG_REMOVED"
        assert error["details"] == {"surface": surface, "removed_in": "0.14.0"}

    def test_an_argument_named_like_a_removed_command_is_not_one(self) -> None:
        """Only the command's own place names a command.

        `miri validate lint`, for a folder that isn't there, answered that
        the lint command was removed.
        """
        error = json.loads(_run("--json", "validate", "lint").stdout)["error"]

        assert error["legacy_code"] == "USAGE_ERROR"
        assert "does not exist" in error["message"]

    def test_a_reintroduced_name_answers_as_its_command(self):
        """A name a later release brought back is live, not removed."""
        from miri_py.core.deprecations import REMOVALS, removal_for

        for record in [entry for entry in REMOVALS if not entry.is_retired()]:
            assert removal_for(record.surface) is None
            payload = json.loads(_run("--json", record.surface).stdout)
            assert payload["ok"] is True

    @pytest.mark.conformance("MIRI-CLI-033")
    def test_a_typo_is_still_a_usage_error(self):
        """The removal path must not swallow ordinary mistakes."""
        payload = json.loads(_run("--json", "nonsense-command").stdout)
        assert payload["error"]["code"] == "VALIDATION"
        assert payload["error"]["legacy_code"] == "USAGE_ERROR"


class TestSafetyAnnotations:
    """MIRI-CLI-040/041: danger and read-vs-write, machine-readable."""

    @pytest.fixture()
    def described(self, runner):
        return json.loads(runner.invoke(miri, ["--describe"]).stdout)

    @pytest.mark.conformance("MIRI-CLI-040")
    def test_destructive_operations_are_flagged(self, described):
        """`score --execute` runs artifact code and says so in data."""
        score = next(c for c in described["commands"] if c["name"] == "score")
        assert score["destructive"] is True
        execute = next(f for f in score["flags"] if f["name"] == "--execute")
        assert execute["destructive"] is True

    @pytest.mark.conformance("MIRI-CLI-041")
    def test_read_versus_write_is_determinable(self, described):
        """Every command declares whether it writes, without running it."""
        by_name = {c["name"]: c for c in described["commands"]}
        for command in described["commands"]:
            assert isinstance(command["mutating"], bool)
        assert by_name["build"]["mutating"] is True
        assert by_name["score"]["mutating"] is False
        assert by_name["version"]["mutating"] is False


class TestSecurityUrgency:
    """MIRI-CLI-028: urgency is computed, not assumed.

    miri's authoritative source is the OSV archive attached to its latest
    release, so these answer the release document and the archive.
    """

    ARCHIVE_URL = "https://api.github.com/repos/miri-whl/miri-py/releases/assets/1"

    def _patched(
        self, monkeypatch, manifest_version: str, covering: list[str], archive_ok=True
    ):
        """Answer the release and its advisory archive from fixtures.

        Args:
            monkeypatch: pytest's monkeypatch.
            manifest_version: The latest release's version.
            covering: Ids of records that cover the running version.
            archive_ok: False to make the archive download fail.
        """
        import io
        import zipfile

        from miri_framework import http

        release = {
            "tag_name": f"v{manifest_version}",
            "assets": [{"name": "osv-advisories.zip", "url": self.ARCHIVE_URL}],
        }
        bundle = io.BytesIO()
        with zipfile.ZipFile(bundle, "w") as archive:
            for advisory_id in covering:
                record = {
                    "id": advisory_id,
                    "affected": [{"versions": [package_version()]}],
                }
                archive.writestr(f"{advisory_id}.json", json.dumps(record))

        monkeypatch.setattr(
            http,
            "http_fetch",
            lambda url, **_: http.FetchResult(
                status=HTTPStatus.OK, body=json.dumps(release)
            ),
        )
        monkeypatch.setattr(
            http,
            "http_fetch_bytes",
            lambda url, **_: http.BinaryFetchResult(
                status=HTTPStatus.OK if archive_ok else http.REQUEST_FAILED,
                content=bundle.getvalue() if archive_ok else b"",
            ),
        )

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_covering_advisory_sets_security_urgency(self, runner, monkeypatch):
        """A record covering the running version outranks 'routine'."""
        self._patched(monkeypatch, "99.0.0", ["MIRI-2026-0001"])
        payload = json.loads(runner.invoke(miri, ["check-update", "--json"]).stdout)
        assert payload["urgency"] == "security"
        assert payload["advisories"] == ["MIRI-2026-0001"]

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_security_outranks_even_when_up_to_date(self, runner, monkeypatch):
        """Being current does not clear an advisory against that version."""
        self._patched(monkeypatch, package_version(), ["MIRI-2026-0007"])
        payload = json.loads(runner.invoke(miri, ["check-update", "--json"]).stdout)
        assert payload["update_available"] is False
        assert payload["urgency"] == "security"
        assert payload["advisories"] == ["MIRI-2026-0007"]

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_no_covering_record_leaves_urgency_routine(self, runner, monkeypatch):
        """An empty archive means routine, not a claim of safety."""
        self._patched(monkeypatch, "99.0.0", [])
        result = runner.invoke(miri, ["check-update", "--json"])
        payload = json.loads(result.stdout)
        assert payload["urgency"] == "routine"
        assert payload["advisories"] == []
        assert "unreachable" not in result.stderr

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_unreachable_source_warns_and_never_claims_clean(self, runner, monkeypatch):
        """Silence from the advisory source is not a clean bill of health."""
        self._patched(monkeypatch, "99.0.0", [], archive_ok=False)
        result = runner.invoke(miri, ["check-update", "--json"])
        payload = json.loads(result.stdout)
        assert payload["advisories"] == []
        # The distinction between "none cover it" and "could not ask"
        # lives on stderr, never in a silently-empty array.
        assert "advisory source unreachable" in result.stderr


class TestCompositionLegibility:
    """MIRI-CLI-024: the composition of a directly distributed tool is legible."""

    @pytest.mark.conformance("MIRI-CLI-024")
    def test_direct_distribution_brings_the_check_into_scope(self) -> None:
        """miri's purl is `pkg:generic` with a `repository_url`: 024 binds.

        This pinned the opposite while the purl said `pkg:pypi`, so the
        day the purl changed it failed, and the check stopped being
        skipped on miri's behalf. It now pins the predicate the other way:
        miri is directly distributed, so it must name an SBOM.
        """
        identity = json.loads(_run("--describe").stdout)["identity"]

        assert identity["purl"].startswith("pkg:generic/")
        assert "?repository_url=" in identity["purl"]

    @pytest.mark.conformance("MIRI-CLI-024")
    def test_the_sbom_named_is_the_one_the_release_attaches(self) -> None:
        """`identity.sbom` names the CycloneDX file release.yml writes.

        The URL can only resolve if the release workflow attaches a file
        by exactly that name, so the two are read together here.
        """
        identity = json.loads(_run("--describe").stdout)["identity"]
        version = identity["version"]
        workflow = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text()

        assert identity["sbom"] == (
            "https://github.com/miri-whl/miri-py/releases/download/"
            f"v{version}/miri_py-{version}.cdx.json"
        )
        assert 'miri_py-${GITHUB_REF_NAME#v}.cdx.json"' in workflow
        assert "dist/*.cdx.json" in workflow


class TestNoSilentRemovals:
    """MIRI-CLI-037 — a MUST that requires a previous release to evaluate."""

    @pytest.mark.conformance("MIRI-CLI-037")
    def test_no_published_command_disappeared_without_deprecation(self) -> None:
        """The real diff, which replaced a pin that said it was coming.

        Until v0.8.0 there was nothing to diff against: miri had never
        been published, so a test here asserted `git tag` was empty and
        carried its own replacement instructions for whoever made the
        first release. v0.8.0 fired it on the day it was tagged. This is
        what it asked for.

        The baseline is the command surface of the published wheel
        itself, recorded from a download that was checked against the
        release's `SHA256SUMS`, not from this working tree. A baseline
        taken from the source it is meant to judge would agree with it
        by construction.

        §6.3-2 admits no excuse once a release exists: a command that
        was advertised in a published release and is gone now must have
        been deprecated first.
        """
        from miri_py.core.deprecations import DEPRECATIONS, REMOVALS

        baseline = json.loads(
            (
                REPO_ROOT
                / "tests"
                / "fixtures"
                / "released_surface"
                / "v0.8.0-describe.json"
            ).read_text()
        )
        advertised = {
            command["name"]
            for command in json.loads(_run("--describe").stdout)["commands"]
        }
        deprecated = {entry.surface for entry in DEPRECATIONS} | {
            entry.surface for entry in REMOVALS if entry.deprecated_since
        }

        gone = [name for name in baseline["commands"] if name not in advertised]
        undeclared = [name for name in gone if name not in deprecated]

        assert not undeclared, (
            f"{', '.join(undeclared)} shipped in {baseline['version']} and is "
            "gone now, with no deprecation — a silent removal (MIRI-CLI-037)"
        )

    @pytest.mark.conformance("MIRI-CLI-037")
    def test_the_baseline_describes_a_release_we_reached(self) -> None:
        """A baseline nobody checks is a baseline that goes stale.

        The file states which release it came from, and the diff above
        is meaningless if that version is one nobody can obtain.

        Checked against the packaged version rather than against
        `git tag`. The first version of this test asked git, passed
        locally, and failed in CI: `actions/checkout` does not fetch
        tags by default, so `git tag` is empty there. A test that
        depends on a checkout option is testing the workflow, and
        fetching tags to satisfy it would have been fixing the symptom
        in the wrong repository.

        A baseline at or below the packaged version names a release
        this project has reached. One above it cannot have been
        published, which is the staleness worth catching: a baseline
        recorded from a version that was never cut.
        """
        baseline = json.loads(
            (
                REPO_ROOT
                / "tests"
                / "fixtures"
                / "released_surface"
                / "v0.8.0-describe.json"
            ).read_text()
        )
        packaged = Version(package_version())

        assert Version(baseline["version"]) <= packaged, (
            f"the baseline claims {baseline['version']}, which is ahead of "
            f"the packaged {packaged} and so was never released"
        )
        assert baseline["commands"], "the baseline records no commands"

    @pytest.mark.conformance("MIRI-CLI-037")
    def test_every_recorded_removal_is_coherent_for_the_first_release(self) -> None:
        """The forward guard: what will judge us the day we publish.

        Our `REMOVALS` records three surfaces dropped in 0.2.0 with no
        deprecation cycle — `serve`, `compare-agents`, `quality-report`
        — all advertised stubs that never did the thing they named. That
        is defensible only because 0.1.0 was never released. Once a
        release exists, §6.3-2 admits no such excuse, and every future
        removal needs a matching deprecation in an earlier release.

        This asserts the invariant rather than the excuse: a removal is
        coherent if it predates the first published release, or if the
        surface was deprecated before it went.
        """
        from miri_py.core.deprecations import REMOVALS

        first_published = _first_published_release()

        for removal in REMOVALS:
            predates_publication = first_published is None or Version(
                removal.removed_in
            ) <= Version(first_published)
            assert predates_publication or removal.deprecated_since, (
                f"{removal.surface} was removed in {removal.removed_in} without "
                "ever being published as deprecated — a silent removal"
            )

    @pytest.mark.conformance("MIRI-CLI-037")
    def test_a_deprecation_never_promises_a_removal_already_past(self) -> None:
        """A stale `removed_in` is a silent removal waiting to happen.

        A surface still present in a release at or after its own
        `removed_in` has broken the promise its lifecycle block made.
        Consumers planned against that date; the check that catches the
        removal is 037, and this is where the drift starts.
        """
        from miri_py.core.deprecations import DEPRECATIONS

        current = json.loads(_run("--describe").stdout)["identity"]["version"]
        advertised = {
            command["name"]
            for command in json.loads(_run("--describe").stdout)["commands"]
        }

        for entry in DEPRECATIONS:
            if entry.surface in advertised and entry.removed_in:
                assert entry.removed_in > current, (
                    f"{entry.surface} promised removal in {entry.removed_in} but "
                    f"is still advertised at {current}"
                )


def _first_published_release() -> str | None:
    """The earliest released version, by git tag.

    Returns:
        The version, or None when nothing has been released — in which
        case no surface has ever been publicly depended on.
    """
    tags = subprocess.run(
        ["git", "tag", "--list", "v*"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=False,
    )
    # Sorted as VERSIONS, not as text. Lexicographically "0.10.0"
    # sorts before "0.8.0", so the first 0.10 tag made the earliest
    # release look like the newest one and a removal from 0.7.0 read
    # as postdating publication. Nothing about the repository changed;
    # the version numbers simply reached two digits.
    versions = [line.lstrip("v") for line in tags.stdout.split()]
    parsed = []
    for version in versions:
        try:
            parsed.append(Version(version))
        except InvalidVersion:
            continue
    return str(min(parsed)) if parsed else None
