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
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


def _run(*argv: str, stdin: str = "") -> subprocess.CompletedProcess:
    """Invoke the installed CLI as a real subprocess.

    Args:
        *argv: Arguments after the program name.
        stdin: Text to feed on stdin (empty means closed).

    Returns:
        The completed process.
    """
    return subprocess.run(
        [sys.executable, "-m", "miri_py.cli.main", *argv],
        capture_output=True,
        text=True,
        input=stdin,
        cwd=REPO_ROOT,
        timeout=120,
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
    def test_deprecation_warning_stays_off_stdout(self, tmp_path):
        """Invoking the deprecated surface warns on stderr only.

        On stdout the warning would corrupt a machine consumer's parse of
        the very output it came to read. Note the distinction the check
        draws: help TEXT may describe a surface as deprecated (031/038
        want it discoverable) — it is the runtime WARNING that must not
        touch stdout.
        """
        target = tmp_path / "pkg"
        target.mkdir()
        completed = _run("--json", "lint", str(target))
        assert "use `miri score`" not in completed.stdout
        assert "use `miri score`" in completed.stderr

    @pytest.mark.conformance("MIRI-CLI-034")
    def test_help_text_may_still_describe_the_deprecation(self, runner):
        """Documentation is not a warning; the surface stays discoverable."""
        result = runner.invoke(miri, ["lint", "--help"])
        assert "DEPRECATED" in result.stdout


class TestIdentityAndIntrospection:
    """MIRI-CLI-015..024: --describe as the machine-readable identity."""

    @pytest.fixture()
    def described(self, runner):
        return json.loads(runner.invoke(miri, ["--describe"]).stdout)

    @pytest.mark.conformance("MIRI-CLI-015")
    def test_introspection_exists_and_is_valid(self, runner, described):
        """--describe emits a schema-valid cli-describe-v1 document."""
        import jsonschema

        schema = json.loads(
            (
                REPO_ROOT / "src" / "miri_py" / "schemas" / "cli-describe-v1.json"
            ).read_text()
        )
        jsonschema.validate(described, schema)
        assert described["commands"]

    @pytest.mark.conformance("MIRI-CLI-016")
    def test_purl_is_well_formed_and_matches_the_channel(self, described):
        """identity.purl names the distribution channel we actually ship on."""
        purl = described["identity"]["purl"]
        assert purl.startswith("pkg:pypi/")
        name, _, version = purl.removeprefix("pkg:pypi/").partition("@")
        assert name == name.lower() and "_" not in name  # PEP 503 normalized
        assert version == described["identity"]["version"]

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
        """Conditional: only binds a privately distributed tool."""
        if described["identity"]["distribution"] != "private":
            pytest.skip("miri is open-source; the private-source rule does not apply")
        for source in described["advisory_sources"]:
            assert source["type"] != "osv"


class TestUpdateAndChangelog:
    """MIRI-CLI-025..030: the currency surface."""

    @pytest.mark.conformance("MIRI-CLI-025", "MIRI-CLI-027")
    def test_check_update_shape_and_offline_tristate(self, runner, monkeypatch):
        """The §5.1 shape, and 'not knowable' as a successful answer."""
        from miri_py.linter.checks.implementations import network

        monkeypatch.setattr(
            network,
            "http_fetch",
            lambda url, accept=None, json_body=None: network.FetchResult(0, ""),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        assert payload["update_available"] is None
        for field in ("current", "latest", "urgency", "manifest", "install_hint"):
            assert field in payload

    @pytest.mark.conformance("MIRI-CLI-026")
    def test_no_implicit_update_check_on_other_commands(self, runner, monkeypatch):
        """Only check-update reaches the network, and only when invoked."""
        from miri_py.linter.checks.implementations import network

        calls = []
        monkeypatch.setattr(
            network,
            "http_fetch",
            lambda url, accept=None: calls.append(url) or network.FetchResult(0, ""),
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
        from miri_py.cli.deprecations import REMOVALS

        for record in REMOVALS:
            completed = _run("--json", record.surface)
            payload = json.loads(completed.stdout)
            assert payload["ok"] is False
            error = payload["error"]
            assert error["code"] == "SURFACE_REMOVED"
            assert error["retryable"] is False
            assert error["suggestions"]
            assert error["details"]["removed_in"] == record.removed_in

    @pytest.mark.conformance("MIRI-CLI-033")
    def test_a_typo_is_still_a_usage_error(self):
        """The removal path must not swallow ordinary mistakes."""
        payload = json.loads(_run("--json", "nonsense-command").stdout)
        assert payload["error"]["code"] == "USAGE_ERROR"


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
    """MIRI-CLI-028: urgency is computed, not assumed."""

    def _patched(self, monkeypatch, manifest_version: str, vulns: list[dict]):
        """Answer the manifest and the advisory source from fixtures."""
        from miri_py.linter.checks.implementations import network

        def _fetch(url, accept=None, json_body=None):
            if json_body is not None:  # the advisory query
                return network.FetchResult(200, json.dumps({"vulns": vulns}))
            return network.FetchResult(
                200, json.dumps({"info": {"version": manifest_version}})
            )

        monkeypatch.setattr(network, "http_fetch", _fetch)

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_covering_advisory_sets_security_urgency(self, runner, monkeypatch):
        """A record covering the running version outranks 'routine'."""
        self._patched(monkeypatch, "99.0.0", [{"id": "GHSA-xxxx-yyyy-zzzz"}])
        payload = json.loads(runner.invoke(miri, ["check-update", "--json"]).stdout)
        assert payload["urgency"] == "security"
        assert payload["advisories"] == ["GHSA-xxxx-yyyy-zzzz"]

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_security_outranks_even_when_up_to_date(self, runner, monkeypatch):
        """Being current does not clear an advisory against that version."""
        from miri_py.core.version_manager import VersionManager

        self._patched(
            monkeypatch, VersionManager.get_version(), [{"id": "ACME-2026-0007"}]
        )
        payload = json.loads(runner.invoke(miri, ["check-update", "--json"]).stdout)
        assert payload["update_available"] is False
        assert payload["urgency"] == "security"
        assert payload["advisories"] == ["ACME-2026-0007"]

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_no_covering_record_leaves_urgency_routine(self, runner, monkeypatch):
        """No advisory means routine — not a claim of safety."""
        self._patched(monkeypatch, "99.0.0", [])
        payload = json.loads(runner.invoke(miri, ["check-update", "--json"]).stdout)
        assert payload["urgency"] == "routine"
        assert payload["advisories"] == []

    @pytest.mark.conformance("MIRI-CLI-028")
    def test_unreachable_source_warns_and_never_claims_clean(self, runner, monkeypatch):
        """Silence from the advisory source is not a clean bill of health."""
        from miri_py.linter.checks.implementations import network

        def _fetch(url, accept=None, json_body=None):
            if json_body is not None:
                return network.FetchResult(0, "")
            return network.FetchResult(200, json.dumps({"info": {"version": "99.0.0"}}))

        monkeypatch.setattr(network, "http_fetch", _fetch)
        result = runner.invoke(miri, ["check-update", "--json"])
        payload = json.loads(result.stdout)
        assert payload["advisories"] == []
        # The distinction between "none cover it" and "could not ask"
        # lives on stderr, never in a silently-empty array.
        assert "advisory source unreachable" in result.stderr
