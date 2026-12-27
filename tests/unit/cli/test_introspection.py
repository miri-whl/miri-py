"""Tests for the introspection trio: --describe, changelog, check-update.

MIRI-CLI-015 (describe), 017 (version coherence), 025 (check-update),
029 (changelog --since).
"""

import json
from http import HTTPStatus
from pathlib import Path

import jsonschema
import pytest
from click.testing import CliRunner
from packaging.version import Version

from miri_framework.cli.describe import DescribeCommand, DescribeDocument
from miri_framework.json_types import JsonValue
from miri_py.app.cli import miri

REPO_ROOT = Path(__file__).resolve().parents[3]
DESCRIBE_SCHEMA = json.loads(
    (REPO_ROOT / "src" / "miri_py" / "schemas" / "describe-v2.json").read_text()
)


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


class TestDescribe:
    """MIRI-CLI-015/017: the introspection document."""

    def test_describe_validates_against_schema(self, runner):
        """--describe emits a describe-v2 document."""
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
        for expected in ("score", "generate", "check-update", "changelog"):
            assert expected in names

    def test_a_removed_surface_is_no_longer_described(self, runner):
        """0.7.0 removed `lint`, so --describe must stop advertising it.

        This asserted the opposite until the promise was kept: that
        `lint` carried a deprecated lifecycle. A surface that is gone
        must not still appear, or an agent reading --describe will
        invoke something that no longer exists.
        """
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        assert "lint" not in {c["name"] for c in described["commands"]}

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
        assert versions, "a --since before the newest release returns some"
        assert "0.1.0" not in versions, "--since is exclusive of its argument"
        # Compared as versions: as strings, 0.12.0 sorts before 0.2.0.
        assert versions == sorted(versions, key=Version), "releases come newest last"

    @pytest.mark.conformance("MIRI-CLI-032", "MIRI-CLI-036")
    def test_deprecations_are_structured(self, runner):
        """Deprecated surfaces carry when, until when, and what replaces.

        MIRI-CLI-032 requires deprecated_since and removed_in/replacement;
        MIRI-CLI-036 requires the deprecation to appear in the changelog of
        the release that announced it.
        """
        result = runner.invoke(miri, ["changelog", "--json"])
        payload = json.loads(result.stdout)
        announced_in = next(
            release for release in payload["releases"] if release["version"] == "0.2.0"
        )
        entry = next(
            item for item in announced_in["deprecated"] if item["surface"] == "lint"
        )
        assert entry["deprecated_since"] == "0.2.0"
        assert entry["replacement"] == "score"
        # The removal date is not pinned: 0.3.0 never shipped, so the
        # promise was re-dated when the version line jumped to 0.6.0.
        # What MIRI-CLI-032 requires is that a removal IS promised and
        # still lies ahead, not that it names any particular release.
        assert entry["removed_in"] > announced_in["version"]

    def test_since_beyond_latest_is_empty(self, runner):
        """A --since at or past the newest release yields no entries."""
        newest = json.loads(runner.invoke(miri, ["changelog", "--json"]).stdout)[
            "releases"
        ][-1]["version"]
        result = runner.invoke(miri, ["changelog", "--since", newest, "--json"])
        payload = json.loads(result.stdout)
        assert payload["releases"] == []


class TestCheckUpdate:
    """MIRI-CLI-025: release-manifest comparison."""

    def test_manifest_unreachable_is_tristate_null(self, runner, monkeypatch):
        """Offline/unpublished → update_available null + exit 0 (CLI-027).

        Not knowing is a successful answer, never an error envelope.
        """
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
        assert payload["urgency"] == "none"

    def test_newer_release_reports_update(self, runner, monkeypatch):
        """A newer manifest version reports update_available with hint."""
        from miri_framework import http

        body = json.dumps({"tag_name": "v99.0.0", "assets": []})
        monkeypatch.setattr(
            http,
            "http_fetch",
            lambda url, **_: http.FetchResult(status=HTTPStatus.OK, body=body),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["update_available"] is True
        assert payload["urgency"] == "routine"
        assert payload["current"] == payload["current"].strip()
        # Not pinned to an installer. This asserted `pip install`, which
        # is how the hint came to read `pip install --upgrade miri-py`:
        # a command naming a distribution that is not on PyPI and whose
        # name is unregistered there. An agent reads this field and acts
        # on it, so what matters is that it names a source we control.
        assert "github.com/miri-whl" in payload["install_hint"]

    def test_up_to_date_reports_none_urgency(self, runner, monkeypatch):
        """Current == latest → no update, urgency none."""
        from miri_framework import http
        from miri_py.core.version_manager import VersionManager

        body = json.dumps({"tag_name": f"v{VersionManager.get_version()}"})
        monkeypatch.setattr(
            http,
            "http_fetch",
            lambda url, **_: http.FetchResult(status=HTTPStatus.OK, body=body),
        )
        result = runner.invoke(miri, ["check-update", "--json"])
        payload = json.loads(result.stdout)
        assert payload["update_available"] is False
        assert payload["urgency"] == "none"


class TestDescribeV2:
    """--describe is describe-v2: reach, model use and codes on every command.

    MIRI-CLI-040/041 read the safety marks, 041 and 026 read `open_world`,
    CLIX-001 reads `uses_model`, and the judge reads `error_codes` for a v2
    subject in place of miri-cli.json.
    """

    @pytest.fixture(scope="class")
    def document(self) -> dict:
        """miri's own --describe.

        Returns:
            The parsed document.
        """
        result = CliRunner().invoke(miri, ["--describe"])
        return json.loads(result.stdout)

    def test_it_is_v2_and_validates(self, document: dict) -> None:
        """schema_version "2", and the vendored describe-v2 schema accepts it."""
        assert document["schema_version"] == "2"
        jsonschema.validate(document, DESCRIBE_SCHEMA)

    @pytest.mark.conformance("MIRI-CLIX-001")
    def test_every_command_answers_all_four(self, document: dict) -> None:
        """An absent mark is a question nobody answered, so none is absent."""
        for command in document["commands"]:
            for mark in ("mutating", "destructive", "open_world", "uses_model"):
                assert isinstance(command[mark], bool), (command["name"], mark)
            assert "VALIDATION" in command["error_codes"], command["name"]

    def test_the_marks_say_what_the_commands_do(self, document: dict) -> None:
        """score --execute is destructive, build writes and reaches, version does neither."""
        by_name = {command["name"]: command for command in document["commands"]}
        flags = {flag["name"]: flag for flag in by_name["score"]["flags"]}

        assert by_name["score"]["destructive"] is True
        assert flags["--execute"]["destructive"] is True
        assert by_name["build"]["mutating"] is True
        assert by_name["build"]["open_world"] is True
        assert by_name["check-update"]["open_world"] is True
        assert by_name["score"]["open_world"] is False
        assert flags["--network"]["open_world"] is True
        assert by_name["version"]["destructive"] is False
        assert by_name["version"]["open_world"] is False
        assert not any(command["uses_model"] for command in document["commands"])

    @pytest.mark.parametrize("name", ["score", "validate", "analyze-code", "mcp"])
    def test_a_flag_that_writes_is_marked_on_the_flag(
        self, document: dict[str, JsonValue], name: str
    ) -> None:
        """A writing flag carries the mark; its command does not (owner, C4).

        None of these writes on a bare run, and each writes a file through
        a flag: `--output` and score's `--format pdf|html`, validate's
        `--fix-auto`, mcp's `--log`. A command's `mutating` says its
        primary action writes, and MIRI-CLI-039 asks every such command
        for `--dry-run`, so a flag's write stays on the flag.

        Args:
            document: miri's own --describe.
            name: The command.
        """
        command = _command(document, name)
        writers = [flag.name for flag in command.flags if flag.mutating]
        assert writers, name
        assert command.mutating is False, name

    def test_format_writes_a_file_on_score_alone(
        self, document: dict[str, JsonValue]
    ) -> None:
        """`--format pdf|html` writes the report to a file on score alone.

        Args:
            document: miri's own --describe.
        """
        score = {flag.name: flag for flag in _command(document, "score").flags}
        analyze = {flag.name: flag for flag in _command(document, "analyze-code").flags}
        assert score["--format"].mutating is True
        assert analyze["--format"].mutating is False

    def test_a_command_with_no_writing_flag_stays_read_only(
        self, document: dict[str, JsonValue]
    ) -> None:
        """A command with no writing flag has none marked.

        Args:
            document: miri's own --describe.
        """
        for name in ("check", "doctor", "version", "conformance", "consume"):
            command = _command(document, name)
            assert not any(flag.mutating for flag in command.flags), name
            assert command.mutating is False, name


def _command(document: dict[str, JsonValue], name: str) -> DescribeCommand:
    """One command's row in a describe document.

    Args:
        document: The describe document.
        name: The command.

    Returns:
        Its row, read as the describe-v2 model.
    """
    rows = DescribeDocument.model_validate(document).commands
    return next(row for row in rows if row.name == name)


class TestDeprecationCoherence:
    """MIRI-CLI-031/032/036/038: one record, two surfaces, no drift."""

    @pytest.mark.conformance("MIRI-CLI-031", "MIRI-CLI-032")
    def test_describe_lifecycle_is_fully_populated(self, runner):
        """Every deprecated surface carries a complete lifecycle block.

        Commands and flags are both surfaces a caller invokes and both
        carry a lifecycle in describe-v2, so a deprecation is checked
        wherever it lives rather than only on commands.
        """
        from miri_py.core.deprecations import DEPRECATIONS

        result = runner.invoke(miri, ["--describe"])
        document = json.loads(result.stdout)

        for entry in DEPRECATIONS:
            lifecycle = _lifecycle_of(document, entry)
            assert lifecycle is not None, f"{entry.surface} has no lifecycle block"
            assert lifecycle["status"] == "deprecated"
            # MIRI-CLI-032 fires when deprecated_since is absent, or when
            # neither removed_in nor replacement is populated.
            assert lifecycle["deprecated_since"] == entry.deprecated_since
            assert lifecycle["removed_in"] or lifecycle["replacement"]

    @pytest.mark.conformance("MIRI-CLI-038")
    def test_every_replacement_names_a_live_surface(self, runner):
        """A replacement must name a surface --describe still advertises.

        Resolved against commands AND flags: `--json` is as real a
        surface to be sent to as a command name is, and a check that
        looked only at command names would reject a correct pointer.
        """
        from miri_py.core.deprecations import DEPRECATIONS

        result = runner.invoke(miri, ["--describe"])
        document = json.loads(result.stdout)
        live = {command["name"] for command in document["commands"]}
        for command in document["commands"]:
            live.update(flag["name"] for flag in command["flags"])

        for entry in DEPRECATIONS:
            assert entry.replacement in live, (
                f"{entry.surface} points at {entry.replacement}, which "
                "--describe does not advertise"
            )

    @pytest.mark.conformance("MIRI-CLI-035")
    def test_grace_period_spans_at_least_one_minor(self):
        """A deprecated surface survives >= 1 minor release before removal."""
        from packaging.version import Version

        from miri_py.core.deprecations import DEPRECATIONS

        for entry in DEPRECATIONS:
            if not entry.removed_in:
                continue
            deprecated = Version(entry.deprecated_since)
            removed = Version(entry.removed_in)
            assert (removed.major, removed.minor) > (deprecated.major, deprecated.minor)

    @pytest.mark.conformance("MIRI-CLI-036")
    def test_describe_and_changelog_cannot_disagree(self, runner):
        """The same record feeds both surfaces, so both must list it."""
        from miri_py.core.deprecations import DEPRECATIONS

        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        deprecated_in_describe = {
            command["name"]
            for command in described["commands"]
            if (command.get("lifecycle") or {}).get("status") == "deprecated"
        }
        # A flag-scoped deprecation is announced under the surface name
        # the changelog uses (`--format json`), while the lifecycle block
        # hangs on the carrier flag — describe-v2 has no slot for a
        # retiring CHOICE. Resolve through the record so the two surfaces
        # are compared on the same key.
        for entry in DEPRECATIONS:
            if entry.is_command():
                continue
            if _lifecycle_of(described, entry) is not None:
                deprecated_in_describe.add(entry.surface)
        changelog = json.loads(runner.invoke(miri, ["changelog", "--json"]).stdout)
        announced = {
            entry["surface"]
            for release in changelog["releases"]
            for entry in release["deprecated"]
        }

        # The changelog keeps history: a release that announced a
        # deprecation still announces it after a later release keeps the
        # promise, so a surface now REMOVED is still expected here.
        # MIRI-CLI-036 is about the release that announced it, and that
        # release is in the past forever.
        from miri_py.core.deprecations import REMOVALS

        # The two surfaces answer different questions and stopped
        # agreeing the moment a promise was kept. --describe says what
        # is deprecated NOW, so a removed surface must be absent from it
        # or an agent would invoke something that is gone. The changelog
        # says what each release ANNOUNCED, and a past release does not
        # stop having announced it — MIRI-CLI-036 is about the release
        # that made the announcement, and that release is fixed.
        current = {entry.surface for entry in DEPRECATIONS}
        announced_ever = current | {
            entry.surface for entry in REMOVALS if entry.deprecated_since
        }
        assert deprecated_in_describe == current
        assert announced == announced_ever
        # The drift this class exists to catch: anything still advertised
        # as deprecated must also be in the changelog.
        assert deprecated_in_describe <= announced


def _lifecycle_of(document: dict, entry) -> dict | None:
    """The lifecycle block --describe carries for one deprecation record.

    Args:
        document: The parsed --describe document.
        entry: The canonical deprecation record.

    Returns:
        The block, from the command for a command record or from the
        carrier flag for a flag record; None when nothing carries it.
    """
    for command in document["commands"]:
        if entry.is_command():
            if command["name"] == entry.surface:
                return command.get("lifecycle")
            continue
        for flag in command["flags"]:
            if flag["name"] == entry.carrier and flag.get("lifecycle"):
                return flag["lifecycle"]
    return None
