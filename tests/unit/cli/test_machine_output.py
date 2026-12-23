"""Tests for the CLI machine-output contract (MIRI-CLI-008/009/010/013).

Every core command must accept the shared `--json` flag, emit a single JSON
document on stdout stamped with a top-level `schema_version`, and report
failures as {"ok": false, "error": {"code": ...}} envelopes.
"""

import json

import click
import pytest
from click.testing import CliRunner

from miri_framework.cli.output import SCHEMA_VERSION
from miri_py.app.cli import miri


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


def parse_payload(output: str) -> dict:
    """Parse stdout as one JSON document (leading whitespace allowed)."""
    return json.loads(output)


class TestJsonFlag:
    """The same --json flag works on every command and at the root."""

    def test_version_json(self, runner):
        result = runner.invoke(miri, ["version", "--json"])
        assert result.exit_code == 0
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["ok"] is True
        assert payload["name"] == "miri"
        assert payload["version"]

    def test_root_json_flag_inherited(self, runner):
        result = runner.invoke(miri, ["--json", "version"])
        assert result.exit_code == 0
        payload = parse_payload(result.stdout)
        assert payload["ok"] is True
        assert payload["command"] == "version"

    def test_check_json(self, runner, tmp_path):
        result = runner.invoke(miri, ["check", str(tmp_path), "--json"])
        assert result.exit_code in (0, 1)
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["ok"] is True
        assert "is_compliant" in payload
        assert isinstance(payload["errors"], list)

    def test_validate_json_single_document(self, runner, tmp_path):
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "dummy_pkg"\nversion = "0.1.0"\n'
        )
        result = runner.invoke(miri, ["validate", str(tmp_path), "--json"])
        assert result.exit_code in (0, 1)
        # json.loads rejects trailing data, so this asserts exactly one document
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["command"] == "validate"
        assert "is_compliant" in payload

    def test_init_json(self, runner, tmp_path):
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "dummy_pkg"\nversion = "0.1.0"\n'
        )
        pkg_dir = tmp_path / "src" / "dummy_pkg"
        pkg_dir.mkdir(parents=True)
        (pkg_dir / "__init__.py").write_text("")
        result = runner.invoke(miri, ["init", str(tmp_path), "--json"])
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        if result.exit_code == 0:
            assert payload["ok"] is True
            assert payload["command"] == "init"
        else:
            assert payload["ok"] is False
            assert payload["error"]["code"] == "INIT_FAILED"


class TestErrorEnvelope:
    """Failures emit ok:false with a stable machine error.code."""

    def test_invalid_path_error_envelope(self, runner, tmp_path):
        """`lint` was the vehicle until 0.7.0 removed it; `score`
        rejects an unreadable path through the same envelope."""
        result = runner.invoke(miri, ["score", "/nope.whl", "--json"])
        assert result.exit_code == 2
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["ok"] is False
        assert payload["error"]["code"] == "VALIDATION"
        assert payload["error"]["legacy_code"] == "INVALID_PACKAGE_PATH"
        assert payload["error"]["message"]

    def test_error_prose_not_on_stdout(self, runner, tmp_path):
        result = runner.invoke(miri, ["score", "/nope.whl", "--json"])
        # stdout must be exactly one parseable JSON document — the Rich
        # guidance must not precede or follow it. Asserted on the shape
        # rather than on a phrase: the human message is also the
        # envelope's `error.message`, so looking for its words finds
        # them legitimately inside the document.
        parse_payload(result.stdout)
        stripped = result.stdout.strip()
        assert stripped.startswith("{") and stripped.endswith(
            "}"
        ), "prose surrounds the JSON document on stdout"


class TestParseErrorEnvelope:
    """MIRI-CLI-013, the parse half (round-4): argument-parse failures
    must route through the envelope, not Click's standalone prose."""

    def _run_main(self, argv, monkeypatch, capsys):
        """Invoke the real entry point with a patched argv."""
        import sys as sys_module

        from miri_py.app.cli import main

        monkeypatch.setattr(sys_module, "argv", ["miri", *argv])
        with pytest.raises(SystemExit) as excinfo:
            main()
        out, err = capsys.readouterr()
        code = excinfo.value.code
        return (0 if code is None else code), out, err

    def test_unknown_flag_json_gets_envelope(self, monkeypatch, capsys):
        """`miri --json score --bogus` emits VALIDATION on stdout, exit 2."""
        code, out, err = self._run_main(
            ["--json", "score", "--bogus-flag"], monkeypatch, capsys
        )
        assert code == 2
        payload = json.loads(out)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "VALIDATION"
        assert payload["error"]["legacy_code"] == "USAGE_ERROR"
        assert "No such option" in payload["error"]["message"]

    def test_missing_argument_json_gets_envelope(self, monkeypatch, capsys):
        """A missing required argument is a usage error in the envelope."""
        code, out, err = self._run_main(["--json", "score"], monkeypatch, capsys)
        assert code == 2
        assert json.loads(out)["error"]["code"] == "VALIDATION"

    def test_unknown_flag_human_stays_prose(self, monkeypatch, capsys):
        """Without --json the failure stays human prose on stderr."""
        code, out, err = self._run_main(["score", "--bogus-flag"], monkeypatch, capsys)
        assert code == 2
        assert out == ""
        assert "No such option" in err

    def test_help_still_exits_zero(self, monkeypatch, capsys):
        """Non-standalone mode must not break --help."""
        code, out, err = self._run_main(["--help"], monkeypatch, capsys)
        assert code == 0
        assert "Usage" in out or "MIRI" in out


class TestErrorEnvelopeRichness:
    """MIRI-CLI-014: failures carry retryable and contextual suggestions."""

    def _error(self, argv, monkeypatch, capsys):
        """Invoke the real entry point and return the error object."""
        import sys as sys_module

        from miri_py.app.cli import main

        monkeypatch.setattr(sys_module, "argv", ["miri", *argv])
        with pytest.raises(SystemExit):
            main()
        out, _ = capsys.readouterr()
        return json.loads(out)["error"]

    @pytest.mark.conformance("MIRI-CLI-014")
    def test_every_error_carries_retryable_and_suggestions(self, monkeypatch, capsys):
        """The two fields are always present on a failure envelope."""
        error = self._error(["--json", "score", "/nope.whl"], monkeypatch, capsys)
        assert error["retryable"] is False
        assert error["suggestions"]
        assert all(isinstance(item, str) and item for item in error["suggestions"])

    @pytest.mark.conformance("MIRI-CLI-014")
    def test_suggestions_are_derived_from_the_failure(self, monkeypatch, capsys):
        """A usage error names the command that actually failed.

        The check fires on "static boilerplate not derived from the
        failing context", so the same code on a different command must
        produce a different suggestion.
        """
        score_error = self._error(
            ["--json", "score", "--bogus-flag"], monkeypatch, capsys
        )
        generate_error = self._error(
            ["--json", "generate", "--bogus-flag"], monkeypatch, capsys
        )
        assert score_error["code"] == generate_error["code"] == "VALIDATION"
        assert "miri score --help" in score_error["suggestions"][0]
        assert "miri generate --help" in generate_error["suggestions"][0]
        assert score_error["suggestions"] != generate_error["suggestions"]

    @pytest.mark.conformance("MIRI-CLI-014")
    def test_transient_and_permanent_failures_are_distinguishable(self):
        """Only genuinely transient codes are retryable."""
        from miri_framework.cli.output import ErrorCode

        assert ErrorCode.TRANSIENT.is_retryable() is True
        assert ErrorCode.UPDATE_CHECK_UNAVAILABLE.is_retryable() is True
        # A gated run refused because another is under way succeeds later.
        assert ErrorCode.BUSY.is_retryable() is True
        for code in (
            ErrorCode.VALIDATION,
            ErrorCode.FLAG_REMOVED,
            ErrorCode.CONFIRMATION_REQUIRED,
            ErrorCode.USAGE_ERROR,
            ErrorCode.INVALID_PACKAGE_PATH,
            ErrorCode.VALIDATION_ERROR,
            ErrorCode.EXECUTE_NOT_CONFIRMED,
        ):
            assert code.is_retryable() is False


class TestEveryCommandSpeaksJson:
    """MIRI-CLI-008/009: the flag exists everywhere, spelled one way.

    Both checks are stated over the commands `--describe` enumerates, so
    that is what these tests enumerate. Naming commands individually would
    let a newly added one satisfy the suite by not being listed in it —
    the failure mode the checks are worded to catch.
    """

    @pytest.mark.conformance("MIRI-CLI-008")
    def test_every_described_command_accepts_the_json_flag(self, runner):
        """No enumerated command rejects `--json` as an unknown flag."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        missing = [
            command["name"]
            for command in described["commands"]
            if "--json" not in {flag["name"] for flag in command["flags"]}
        ]
        assert missing == [], f"commands with no JSON output mode: {missing}"

    @pytest.mark.conformance("MIRI-CLI-009")
    def test_no_command_requires_a_different_flag_for_machine_output(self, runner):
        """No command makes a caller reach machine output another way.

        The check fires on divergence — "`--json` on some, `--output
        json` or `--format=json` on others" — so what must hold is that
        `--json` works everywhere. Three commands additionally accept
        `--format json`, which predates the shared flag; that is a
        redundant alias rather than a per-command variant, and it is
        recorded here so a future reader knows it was weighed. Retiring
        it needs a release to announce the deprecation in.
        """
        from miri_py.app.cli import miri as root

        aliased: list[str] = []
        for name, command in sorted(root.commands.items()):
            flags = {
                option
                for parameter in command.params
                if isinstance(parameter, click.Option)
                for option in parameter.opts
            }
            has_shared = "--json" in flags
            format_choices = {
                choice
                for parameter in command.params
                if isinstance(parameter, click.Option)
                and isinstance(parameter.type, click.Choice)
                and parameter.name in {"format", "output_format"}
                for choice in parameter.type.choices
            }
            if "json" in format_choices:
                assert (
                    has_shared
                ), f"{name} offers machine output only through --format json"
                aliased.append(name)
        assert aliased == ["analyze-code", "score"], (
            "the set of commands carrying the legacy --format json alias "
            f"changed: {aliased}. A new one is a divergence, not an alias."
        )

    @pytest.mark.conformance("MIRI-CLI-008")
    def test_json_mode_output_parses_strictly(self, runner, tmp_path):
        """A command's JSON mode emits one document a strict parser accepts."""
        for argv in (
            ["version"],
            ["changelog"],
            ["check", str(tmp_path)],
            ["doctor"],
        ):
            result = runner.invoke(miri, [*argv, "--json"])
            payload = json.loads(result.stdout)
            assert payload["schema_version"] == SCHEMA_VERSION
