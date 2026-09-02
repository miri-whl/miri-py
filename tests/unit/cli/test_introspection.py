"""Tests for the introspection trio: --describe, changelog, check-update.

MIRI-CLI-015 (describe), 017 (version coherence), 025 (check-update),
029 (changelog --since).
"""

import json
from pathlib import Path

import jsonschema
import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

REPO_ROOT = Path(__file__).resolve().parents[3]
DESCRIBE_SCHEMA = json.loads(
    (REPO_ROOT / "src" / "miri_py" / "schemas" / "cli-describe-v1.json").read_text()
)


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


class TestDescribe:
    """MIRI-CLI-015/017: the introspection document."""

    def test_describe_validates_against_schema(self, runner):
        """--describe emits a cli-describe-v1 document."""
        result = runner.invoke(miri, ["--describe"])
        assert result.exit_code == 0
        document = json.loads(result.stdout)
        jsonschema.validate(document, DESCRIBE_SCHEMA)

    def test_identity_version_matches_version_flag(self, runner):
        """MIRI-CLI-017: identity.version equals the --version output."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        version_line = runner.invoke(miri, ["--version"]).stdout.strip()
        assert version_line == f"miri {described['identity']['version']}"

    def test_every_registered_command_is_described(self, runner):
        """The described surface covers the real command group."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        names = {command["name"] for command in described["commands"]}
        for expected in ("score", "lint", "generate", "check-update", "changelog"):
            assert expected in names

    def test_lint_carries_deprecated_lifecycle(self, runner):
        """The deprecated surface is machine-readable, not just prose."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        lint = next(c for c in described["commands"] if c["name"] == "lint")
        assert lint["lifecycle"]["status"] == "deprecated"
        assert lint["lifecycle"]["replacement"] == "score"

    def test_root_json_flag_is_recorded(self, runner):
        """MIRI-CLI-009: commands record the shared --json spelling."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        score = next(c for c in described["commands"] if c["name"] == "score")
        flag_names = {flag["name"] for flag in score["flags"]}
        assert "--json" in flag_names


class TestChangelog:
    """MIRI-CLI-029: the machine-readable change feed."""

    def test_since_filters_releases(self, runner):
        """--since returns only later releases."""
        result = runner.invoke(miri, ["changelog", "--since", "0.1.0", "--json"])
        payload = json.loads(result.stdout)
        assert payload["ok"] is True
        versions = [release["version"] for release in payload["releases"]]
        assert versions == ["0.2.0"]

    @pytest.mark.conformance("MIRI-CLI-032", "MIRI-CLI-036")
    def test_deprecations_are_structured(self, runner):
        """Deprecated surfaces carry when, until when, and what replaces.

        MIRI-CLI-032 requires deprecated_since and removed_in/replacement;
        MIRI-CLI-036 requires the deprecation to appear in the changelog of
        the release that announced it.
        """
        result = runner.invoke(miri, ["changelog", "--json"])
        payload = json.loads(result.stdout)
        latest = payload["releases"][-1]
        assert {
            "surface": "lint",
            "deprecated_since": "0.2.0",
            "removed_in": "0.3.0",
            "replacement": "score",
        } in latest["deprecated"]
        assert latest["version"] == "0.2.0"

    def test_since_beyond_latest_is_empty(self, runner):
        """A --since at or past the newest release yields no entries."""
        result = runner.invoke(miri, ["changelog", "--since", "0.2.0", "--json"])
        payload = json.loads(result.stdout)
        assert payload["releases"] == []


class TestCheckUpdate:
    """MIRI-CLI-025: release-manifest comparison."""

    def test_manifest_unreachable_is_tristate_null(self, runner, monkeypatch):
        """Offline/unpublished → update_available null + exit 0 (CLI-027).

        Not knowing is a successful answer, never an error envelope.
        """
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
        assert payload["urgency"] == "none"

    def test_newer_release_reports_update(self, runner, monkeypatch):
        """A newer manifest version reports update_available with hint."""
        from miri_py.linter.checks.implementations import network

        body = json.dumps({"info": {"version": "99.0.0"}})
        monkeypatch.setattr(
            network,
            "http_fetch",
            lambda url, accept=None, json_body=None: network.FetchResult(
                200, body if json_body is None else '{"vulns": []}'
            ),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["update_available"] is True
        assert payload["urgency"] == "routine"
        assert payload["current"] == payload["current"].strip()
        assert payload["install_hint"].startswith("pip install")

    def test_up_to_date_reports_none_urgency(self, runner, monkeypatch):
        """Current == latest → no update, urgency none."""
        from miri_py.core.version_manager import VersionManager
        from miri_py.linter.checks.implementations import network

        body = json.dumps({"info": {"version": VersionManager.get_version()}})
        monkeypatch.setattr(
            network,
            "http_fetch",
            lambda url, accept=None, json_body=None: network.FetchResult(
                200, body if json_body is None else '{"vulns": []}'
            ),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        payload = json.loads(result.stdout)
        assert payload["update_available"] is False
        assert payload["urgency"] == "none"


class TestDescribeSafetyFields:
    """MIRI-CLI-040/041: machine-readable destructive/mutating annotations.

    Feature-detected against the vendored cli-describe-v1 schema: the
    fields were stripped while the schema was additionalProperties:false
    without them, and emit since the 0.2-draft re-pin declared them.
    """

    def test_fields_track_the_vendored_schema(self, runner):
        """Safety fields appear exactly when the schema declares them,
        and the document validates either way."""
        from miri_py.cli.describe import _schema_declares_safety_fields

        declared = _schema_declares_safety_fields()
        result = runner.invoke(miri, ["--describe"])
        document = json.loads(result.stdout)
        for command in document["commands"]:
            assert ("destructive" in command) is declared
            assert ("mutating" in command) is declared
        jsonschema.validate(document, DESCRIBE_SCHEMA)

    def test_annotations_light_up_when_schema_declares_them(self, monkeypatch):
        """With a declaring schema, score --execute is flagged destructive."""
        from miri_py.cli import describe
        from miri_py.cli.main import miri as group

        monkeypatch.setattr(describe, "_schema_declares_safety_fields", lambda: True)
        document = describe.build_describe_document(group)

        by_name = {command["name"]: command for command in document["commands"]}
        assert by_name["score"]["destructive"] is True
        execute_flag = next(
            flag for flag in by_name["score"]["flags"] if flag["name"] == "--execute"
        )
        assert execute_flag["destructive"] is True
        assert by_name["build"]["mutating"] is True
        assert by_name["version"]["destructive"] is False


class TestSafetyFieldDetector:
    """Round-4 regression: the detector must read Draft-07 `definitions`."""

    def test_reads_draft07_definitions(self):
        from miri_py.cli.describe import _declares_safety_fields

        schema = {"definitions": {"flag": {"properties": {"destructive": {}}}}}
        assert _declares_safety_fields(schema) is True

    def test_reads_newer_defs_spelling(self):
        from miri_py.cli.describe import _declares_safety_fields

        schema = {"$defs": {"flag": {"properties": {"destructive": {}}}}}
        assert _declares_safety_fields(schema) is True

    def test_real_vendored_schema_is_read_not_missed(self):
        """Against the real schema the answer reflects its content — and
        flips to True the moment upstream declares the field (no code
        change at that re-pin)."""
        import json as json_module
        from importlib import resources

        from miri_py.cli.describe import (
            _declares_safety_fields,
            _schema_declares_safety_fields,
        )

        schema = json_module.loads(
            (
                resources.files("miri_py") / "schemas" / "cli-describe-v1.json"
            ).read_text()
        )
        declared = "destructive" in schema.get("definitions", {}).get("flag", {}).get(
            "properties", {}
        )
        assert _declares_safety_fields(schema) is declared
        assert _schema_declares_safety_fields() is declared


class TestDeprecationCoherence:
    """MIRI-CLI-031/032/036/038: one record, two surfaces, no drift."""

    @pytest.mark.conformance("MIRI-CLI-031", "MIRI-CLI-032")
    def test_describe_lifecycle_is_fully_populated(self, runner):
        """Every deprecated command carries a complete lifecycle block."""
        from miri_py.cli.deprecations import DEPRECATIONS

        result = runner.invoke(miri, ["--describe"])
        document = json.loads(result.stdout)
        by_name = {command["name"]: command for command in document["commands"]}

        for entry in DEPRECATIONS:
            lifecycle = by_name[entry.surface]["lifecycle"]
            assert lifecycle["status"] == "deprecated"
            # MIRI-CLI-032 fires when deprecated_since is absent, or when
            # neither removed_in nor replacement is populated.
            assert lifecycle["deprecated_since"] == entry.deprecated_since
            assert lifecycle["removed_in"] or lifecycle["replacement"]

    @pytest.mark.conformance("MIRI-CLI-038")
    def test_every_replacement_names_a_live_surface(self, runner):
        """A replacement must name a command --describe still advertises."""
        from miri_py.cli.deprecations import DEPRECATIONS

        result = runner.invoke(miri, ["--describe"])
        document = json.loads(result.stdout)
        names = {command["name"] for command in document["commands"]}

        for entry in DEPRECATIONS:
            assert entry.replacement in names

    @pytest.mark.conformance("MIRI-CLI-035")
    def test_grace_period_spans_at_least_one_minor(self):
        """A deprecated surface survives >= 1 minor release before removal."""
        from packaging.version import Version

        from miri_py.cli.deprecations import DEPRECATIONS

        for entry in DEPRECATIONS:
            if not entry.removed_in:
                continue
            deprecated = Version(entry.deprecated_since)
            removed = Version(entry.removed_in)
            assert (removed.major, removed.minor) > (deprecated.major, deprecated.minor)

    @pytest.mark.conformance("MIRI-CLI-036")
    def test_describe_and_changelog_cannot_disagree(self, runner):
        """The same record feeds both surfaces, so both must list it."""
        from miri_py.cli.deprecations import DEPRECATIONS

        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        deprecated_in_describe = {
            command["name"]
            for command in described["commands"]
            if (command.get("lifecycle") or {}).get("status") == "deprecated"
        }
        changelog = json.loads(runner.invoke(miri, ["changelog", "--json"]).stdout)
        announced = {
            entry["surface"]
            for release in changelog["releases"]
            for entry in release["deprecated"]
        }

        expected = {entry.surface for entry in DEPRECATIONS}
        assert deprecated_in_describe == expected
        assert announced == expected
