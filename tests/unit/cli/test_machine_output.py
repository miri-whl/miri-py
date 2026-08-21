"""Tests for the CLI machine-output contract (MIRI-CLI-008/009/010/013).

Every core command must accept the shared `--json` flag, emit a single JSON
document on stdout stamped with a top-level `schema_version`, and report
failures as {"ok": false, "error": {"code": ...}} envelopes.
"""

import json

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri
from miri_py.cli.output import SCHEMA_VERSION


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

    def test_lint_invalid_path_error_envelope(self, runner, tmp_path):
        not_a_pkg = tmp_path / "notes.txt"
        not_a_pkg.write_text("not a package")
        result = runner.invoke(miri, ["lint", str(not_a_pkg), "--json"])
        assert result.exit_code == 1
        payload = parse_payload(result.stdout)
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["ok"] is False
        assert payload["error"]["code"] == "INVALID_PACKAGE_PATH"
        assert payload["error"]["message"]

    def test_error_prose_not_on_stdout(self, runner, tmp_path):
        not_a_pkg = tmp_path / "notes.txt"
        not_a_pkg.write_text("not a package")
        result = runner.invoke(miri, ["lint", str(not_a_pkg), "--json"])
        # stdout must be exactly one parseable JSON document — the Rich
        # "Invalid package path" guidance must not precede or follow it.
        parse_payload(result.stdout)
        assert "Invalid package path" not in result.stdout
