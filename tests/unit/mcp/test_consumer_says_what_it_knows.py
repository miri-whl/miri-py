"""The surface must not answer a question it did not ask.

A consumer team ran 0.8.6 against a real 1,350-entry SDK and found the
same defect in four places: the tool HAD the information and withheld
it, answering with something a reader takes for a fact.

- a class attribute that exists resolved `not-in-source`, the identical
  answer a name that does not exist gets, so "I cannot look this up"
  read as "it is not there"
- `changelog.json` shipped in the wheel and three surfaces called it
  missing
- an error suggested `miri mcp list`, which is not a command, for a
  capability the CLI did not expose at all

The principle this project states is that an honest gap beats a
confident guess. Each of these broke it, and a reader trusts the
accounting precisely because the rest of it looks rigorous.
Several tests here consume THIS package's own metadata. That directory
is a gitignored build artifact and is absent from a clean checkout, so
they need the `own_agent_metadata` fixture; without it they pass
locally, where someone has run a build, and fail on first push. The
fixture's own docstring says exactly that, and four of these tests did
it anyway.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from miri_framework.mcp.envelope import ResolutionEvidence
from miri_framework.mcp.source import _definitions_in, _scan_source


@pytest.mark.unit
class TestAttributesResolve:
    """A field is what you came for; it must not read as absent."""

    def test_an_annotated_field_resolves_with_its_declaration(self):
        """The annotation is the answer to "what type is this"."""
        tree = ast.parse(
            "class Cell:\n"
            "    coverage_class: str | None = None\n"
            "    landcover_class: int\n"
            "    plain = 3\n"
        )
        found = dict(_definitions_in(tree, "models/terrain.py"))
        assert found["Cell.coverage_class"].signature == ("coverage_class: str | None")
        assert found["Cell.landcover_class"].signature == "landcover_class: int"
        assert found["Cell.plain"].signature == "plain"

    def test_a_real_field_and_an_absent_one_now_differ(self, tmp_path: Path):
        """They were byte-identical, which is the whole defect."""
        package = tmp_path / "pkg"
        package.mkdir()
        (package / "models.py").write_text(
            "class Cell:\n    coverage_class: str | None = None\n", encoding="utf-8"
        )
        scan = _scan_source(package)

        real = scan.resolve("Cell.coverage_class")
        assert real.found is True
        assert real.evidence is ResolutionEvidence.STATIC_SOURCE
        assert real.kind == "attribute"

        absent = scan.resolve("Cell.no_such_field")
        assert absent.found is False
        assert absent.evidence is ResolutionEvidence.NOT_IN_SOURCE

    def test_methods_still_resolve_as_methods(self, tmp_path: Path):
        """Collecting attributes must not reclassify what worked."""
        package = tmp_path / "pkg"
        package.mkdir()
        (package / "api.py").write_text(
            "class Client:\n"
            "    base: str = ''\n"
            "    def send(self, body: bytes) -> int:\n        return 0\n",
            encoding="utf-8",
        )
        scan = _scan_source(package)
        assert scan.resolve("Client.send").kind == "method"
        assert scan.resolve("Client.base").kind == "attribute"


@pytest.mark.unit
class TestTheChangelogIsServable:
    """It shipped, and three surfaces reported it missing."""

    def test_it_meets_the_whitelist_criterion_and_is_on_the_list(self):
        """Schema plus a gating MUST check is the stated criterion."""
        from miri_py.linter.checks import get_registry
        from miri_py.mcp.provider.constants import (
            DOCUMENT_SCHEMAS,
            SERVABLE_DOCUMENTS,
        )

        assert "changelog.json" in SERVABLE_DOCUMENTS
        assert DOCUMENT_SCHEMAS["changelog.json"] == "changelog-v1.json"
        gating = {
            check.name.lower()
            for check in get_registry().active()
            if check.level.value == "MUST"
        }
        assert any("changelog" in name for name in gating)

    def test_the_schema_it_names_is_vendored(self):
        """A whitelist entry with no schema cannot be validated."""
        schemas = Path(__file__).resolve().parents[3] / "src/miri_py/schemas"
        assert (schemas / "changelog-v1.json").is_file()


@pytest.mark.unit
class TestTheCliCanAnswerItsOwnSuggestion:
    """An error must not name a command that does not exist."""

    def test_consume_offers_a_list_flag(self):
        """`list` existed only over MCP, where a stuck reader is not."""
        from miri_py.cli.commands.consume_cmd import consume

        assert any(parameter.name == "list_packages" for parameter in consume.params)

    def test_no_source_suggests_the_command_that_does_not_exist(self):
        """`miri mcp list` is not a command and never was."""
        root = Path(__file__).resolve().parents[3]
        offenders = [
            path.relative_to(root)
            for path in (root / "src").rglob("*.py")
            if "miri mcp list" in path.read_text(encoding="utf-8")
        ]
        assert not offenders, f"these suggest a non-command: {offenders}"


@pytest.mark.unit
class TestTheHelpCountsItsOwnOperations:
    """Help said six while eight were served.

    A number written in prose beside a list that grows is a copy, and
    this one had been wrong since `patterns` and `graph` were added.
    """

    def test_the_help_names_every_operation_the_surface_serves(self):
        """Derived from the surface, not from the sentence."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        described = CliRunner(mix_stderr=False).invoke(miri, ["mcp", "--json"])
        import json

        operations = set(json.loads(described.stdout)["operations"])

        helped = CliRunner(mix_stderr=False).invoke(miri, ["mcp", "--help"])
        missing = {
            operation for operation in operations if operation not in helped.stdout
        }
        assert not missing, f"help does not name: {sorted(missing)}"


@pytest.mark.unit
class TestTheIndexSaysWhatItSearched:
    """An empty view read as absence; a capped one hid its extent."""

    def test_a_method_name_finds_the_class_that_declares_it(self):
        """3,899 methods were unsearchable through the index."""
        from miri_framework.mcp.documents import _RawIndexEntry

        entry = _RawIndexEntry.model_validate(
            {
                "type": "class",
                "purpose": "Alerts",
                "key_methods": {"create_device_alert": {}, "list_alerts": {}},
            }
        )
        assert entry.matches("create_device_alert", "AlertResource")
        assert entry.matches("device_alert", "AlertResource")
        assert not entry.matches("nothing_like_this", "AlertResource")

    def test_a_malformed_method_map_is_tolerated(self):
        """A junk key must not fail the entry beside it."""
        from miri_framework.mcp.documents import _RawIndexEntry

        entry = _RawIndexEntry.model_validate(
            {"type": "class", "purpose": "p", "key_methods": "not a map"}
        )
        assert entry.method_names() == ()
        assert entry.matches("p", "Thing")

    def test_the_envelope_still_emits_only_reserved_keys(self, own_agent_metadata):
        """Why the extent is NOT published, recorded as a test.

        A capped view says `truncated: true, cap: 25` and cannot
        distinguish 26 matches from 1,350; an empty one says
        `truncated: false`, which reads as absence although this
        operation never proves absence. Both were reported against
        0.8.6 and both want a count.

        There is nowhere to put one. §4.1 reserves the envelope's
        top-level keys, and `reason` is declared "free text for humans;
        consumers MUST NOT branch on it", so a number there is not a
        number an agent may act on. This test exists so the next person
        to reach for a top-level field finds the reason rather than the
        failure, and takes it to the committee instead.
        """
        from miri_py.mcp.provider.operations import LocalMetadataProvider

        reserved = {
            "schema_version",
            "ok",
            "present",
            "package",
            "purl",
            "name",
            "reason",
            "truncated",
            "cap",
            "error",
            "packages",
            "document",
            "entries",
        }
        envelope = LocalMetadataProvider().api_index("miri_py", None)
        assert set(envelope.to_wire()) <= reserved
        assert envelope.truncated is True


@pytest.mark.unit
class TestTheWarningCountIsAMeasurementOrNothing:
    """`0 author warning(s)` over 21 warnings is the worst kind."""

    def test_prose_warnings_are_counted_conservatively(self):
        """Few markers on purpose: this number reaches a reader."""
        from miri_framework.consume.brief.readers import warning_prose_count

        entries = [
            {"id": "a", "description": "⚠️ sort order sets the sign."},
            {"id": "b", "description": "An ordinary read."},
            {"id": "c", "description": "Caution: series are not backfilled."},
        ]
        assert warning_prose_count(entries) == 2

    def test_a_malformed_entry_is_skipped_not_counted(self):
        """A publisher document can hold anything."""
        from miri_framework.consume.brief.readers import warning_prose_count

        assert warning_prose_count(["not a dict", None, 7]) == 0

    @pytest.mark.parametrize(
        ("structured", "prose", "expected"),
        [
            (3, 0, "3 author warning(s)"),
            (0, 21, "no structured antipatterns"),
            (0, 0, "no author warnings declared"),
        ],
    )
    def test_the_detail_never_asserts_a_zero_it_did_not_measure(
        self, structured: int, prose: int, expected: str
    ):
        """Three distinct cases that all used to read as a zero."""
        from miri_framework.consume.brief.builder import BriefBuilder

        entries = [
            {"id": str(index), "description": "⚠ warning"} for index in range(prose)
        ]
        detail = BriefBuilder.__dict__["_warning_detail"](object(), entries, structured)
        assert expected in detail


@pytest.mark.unit
class TestTheBriefReportsTheCutItMade:
    """Two caps applied and only one was reported.

    The envelope caps at 25 and flags against that; the brief then keeps
    12. A query matching 17 entries showed 12 rows and reported
    `symbols_truncated: false` - and that flag is the only machine
    signal a consumer has, so an agent read the short list as complete
    (found by an independent review of 0.8.6).
    """

    def test_a_filtered_view_over_the_brief_cap_reports_truncation(
        self, own_agent_metadata
    ):
        """17 matches, 12 shown: truncated, at the cap that bit."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "miri_py", "--query", "pattern", "--json"]
        )
        brief = json.loads(result.stdout)
        assert brief["symbols_truncated"] is True
        # The tighter of the two caps, because naming the looser one
        # describes a bound that did not apply.
        assert brief["symbol_cap"] == len(brief["symbols"])

    def test_a_small_result_is_not_called_truncated(self, own_agent_metadata):
        """The flag has to stay false when nothing was dropped.

        This passed on a clean checkout for the wrong reason: with no
        `agent-metadata/` there is no index, so nothing is dropped and
        the flag is false whatever the code does. `own_agent_metadata`
        is what makes the assertion mean something.
        """
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "miri_py", "--query", "attest_wheels", "--json"]
        )
        brief = json.loads(result.stdout)
        assert brief["symbols_truncated"] is False


@pytest.mark.unit
class TestModuleScopeResolves:
    """The collapse that was left one scope up.

    Class attributes were made resolvable; module-level bindings and
    modules themselves were not, so `DEFAULT_APP_NAME` and every
    `type: module` entry answered `not-in-source` - the answer a name
    that does not exist gets. This project keeps its constants in
    `constants/` by convention, so nearly all of its named values were
    reported absent.
    """

    def test_a_module_level_constant_resolves_with_its_type(self, tmp_path: Path):
        """The annotation is why you asked for the constant."""
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "constants.py").write_text(
            "from typing import Final\n\nDEFAULT_HOST: Final[str] = 'localhost'\n",
            encoding="utf-8",
        )
        found = _scan_source(package).resolve("DEFAULT_HOST")
        assert found.found is True
        assert found.kind == "constant"
        assert "Final[str]" in (found.signature or "")

    def test_a_module_resolves_under_its_dotted_path(self, tmp_path: Path):
        """The index files modules this way, so it must be askable."""
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        (package / "parsers").mkdir(parents=True)
        (package / "parsers" / "reader.py").write_text("x = 1\n", encoding="utf-8")
        scan = _scan_source(package)
        assert scan.resolve("pkg.parsers.reader").kind == "module"
        assert scan.resolve("parsers.reader").kind == "module"

    def test_an_absent_name_is_still_absent(self, tmp_path: Path):
        """Registering more names must not blind the phantom check."""
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "real.py").write_text("REAL = 1\n", encoding="utf-8")
        assert _scan_source(package).resolve("INVENTED").found is False


@pytest.mark.unit
class TestTheResolveStepKeepsWhatCameBefore:
    """It assigned over the routing findings and kept the detail."""

    def test_the_named_symbol_is_added_not_substituted(self, own_agent_metadata):
        """Step 3 said "12 settled" while one survived to output."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri,
            ["consume", "miri_py", "--task", "3.4", "--query", "score", "--json"],
        )
        brief = json.loads(result.stdout)
        # The routing step's own count must be reachable in the output.
        assert len(brief["symbols"]) > 1
        assert brief["symbols"][0]["name"] == "score"
        assert len({entry["name"] for entry in brief["symbols"]}) == len(
            brief["symbols"]
        )


@pytest.mark.unit
class TestTheBriefCarriesACallSignature:
    """The question the product exists to answer, unanswerable.

    `SymbolFinding` had no field for a signature, so `_verify_symbol`
    discarded one `resolve` had already computed. An agent that read
    everything `consume` offers still had to open the source to learn
    how to call anything, while the MCP operation beside it answered in
    one call (found by an independent review of 0.8.6).
    """

    def test_a_function_reports_how_it_is_called(self, own_agent_metadata):
        """From the installed source, not from the index's claim."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri,
            ["consume", "miri_py", "--task", "3.4", "--query", "score", "--json"],
        )
        found = [
            entry
            for entry in json.loads(result.stdout)["symbols"]
            if entry["name"] == "score"
        ]
        assert found and found[0]["signature"].startswith("score(")

    def test_a_class_reports_its_constructor(self, tmp_path: Path):
        """How you build it is what you asked about a class."""
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "core.py").write_text(
            "class Greeter:\n"
            "    def __init__(self, language: str = 'en') -> None:\n"
            "        pass\n",
            encoding="utf-8",
        )
        found = _scan_source(package).resolve("Greeter")
        assert found.signature == "Greeter(language: str = 'en')"

    def test_a_class_without_one_invents_nothing(self, tmp_path: Path):
        """`Name()` is the producer-side claim that raises."""
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "core.py").write_text(
            "class Frozen:\n    field: int = 0\n", encoding="utf-8"
        )
        assert not _scan_source(package).resolve("Frozen").signature


@pytest.mark.unit
class TestVerifiedDoesNotVouchForMoreThanWasChecked:
    """It meant "a name like this exists somewhere".

    Verification matched a bare name and nothing compared the file the
    index declared against the file the scan found, so two unrelated
    classes sharing a name merged into one symbol and an agent was told
    a single type carried the attributes of one and the methods of the
    other - reported as `verified-present`.
    """

    def test_a_definition_found_elsewhere_says_so(self, own_agent_metadata):
        """Two `ExternalTool` classes exist in this package."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "miri_py", "--query", "ExternalTool", "--json"]
        )
        found = [
            entry
            for entry in json.loads(result.stdout)["symbols"]
            if entry["name"] == "ExternalTool"
        ]
        assert found and found[0]["status"] == "verified-elsewhere"

    def test_the_vocabulary_still_cannot_express_absence(self):
        """MIRI-CONSUMER-011: static analysis never refutes."""
        from miri_framework.consume.vocabulary import SymbolStatus

        values = {status.value for status in SymbolStatus}
        assert not [v for v in values if "absent" in v or "missing" in v]

    def test_a_hostile_declared_path_is_never_carried(self):
        """The disagreement report must not become a leak.

        The declared file is publisher-controlled text, and the
        adversarial fixture's is an escaping path. It reaches both the
        terminal and `--json`, so only a pointer classified `confined`
        is carried; the rest is reported by the pointer section on its
        own terms.
        """
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "greet_adversarial", "--json"]
        )
        assert "etc/passwd" not in result.stdout
        for entry in json.loads(result.stdout)["symbols"]:
            declared = entry.get("declared_file", "")
            assert ".." not in declared and not declared.startswith("/")
