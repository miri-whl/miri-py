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
from miri_py.features.generate.engine.generation.entries import AnalyzedDefinition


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
        assert real.member_kind == "attribute"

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
        assert scan.resolve("Client.base").member_kind == "attribute"


@pytest.mark.unit
class TestTheChangelogIsServable:
    """It shipped, and three surfaces reported it missing."""

    def test_it_meets_the_whitelist_criterion_and_is_on_the_list(self):
        """Schema plus a gating MUST check is the stated criterion."""
        from miri_py.features.consume.engine.provider.constants import (
            DOCUMENT_SCHEMAS,
            SERVABLE_DOCUMENTS,
        )
        from miri_py.features.score.engine import get_registry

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
        from miri_py.features.consume.cli.consume import consume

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

    def test_a_two_word_query_reaches_the_index_search(self):
        """C11: the two searches disagreed about what a query is.

        `--query "tenant alert"` is refused by the symbol grammar, so
        it falls through to the index search, which tested the whole
        string: no symbol contains a space, so nothing matched. The
        source search beside it split the query into words and found
        nine names, the method among them. One matcher now, used by
        both.
        """
        from miri_framework.mcp.documents import _RawIndexEntry

        entry = _RawIndexEntry.model_validate(
            {
                "type": "class",
                "purpose": "Alerts",
                "key_methods": {"create_tenant_alert": {}},
            }
        )

        assert entry.matches("tenant alert", "models.TenantAlertCreate")
        assert entry.matches("tenant-alert", "models.TenantAlertCreate")
        assert entry.matches("Tenant Alert", "models.TenantAlertCreate")
        assert not entry.matches("tenant widget", "models.TenantAlertCreate")

    def test_both_searches_answer_one_query_the_same_way(self):
        """The two halves of C11, asked side by side.

        The source search's own docstring gives this example, and it
        worked there the whole time. What failed was that a refused
        `--query` reached the other one.
        """
        from miri_framework.mcp.documents import _RawIndexEntry
        from miri_framework.mcp.lookup import answers

        entry = _RawIndexEntry.model_validate({"type": "class", "purpose": ""})

        assert entry.matches("tenant alert", "AlertResource.create_tenant_alert")
        assert answers("tenant alert", ("AlertResource.create_tenant_alert",))

    def test_a_word_may_come_from_the_purpose(self):
        """A reader half remembering the name and half the description."""
        from miri_framework.mcp.documents import _RawIndexEntry

        entry = _RawIndexEntry.model_validate(
            {"type": "class", "purpose": "Creates alerts for a tenant"}
        )

        assert entry.matches("tenant alert", "Thing")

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
        from miri_py.features.consume.engine.provider.operations import (
            LocalMetadataProvider,
        )

        # Imported, not restated. This was a second hand-written copy
        # of the §4.1 key set, and the two drifted apart exactly as you
        # would expect: `matched` was added to one of them at standard
        # 0.9.0 and this one still refused it. One fact, one list.
        from .test_surface_conformance import RESERVED_KEYS

        envelope = LocalMetadataProvider().api_index("miri_py", None)
        assert set(envelope.to_wire()) <= RESERVED_KEYS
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

    def test_a_class_that_takes_nothing_says_so(self, tmp_path: Path):
        """`Name()` is a FACT for a class that can build no other call.

        This asserted the opposite, on the reasoning that "`Name()` is
        the producer-side claim that raises". It does raise for a
        Pydantic model or a dataclass with required fields, which is
        W1. It does not raise here: `Frozen` declares no `__init__`,
        no base and no decorator, so nothing can generate a
        constructor and `inspect.signature` reports `()`. Withholding
        it left 39 correct signatures unreported on one SDK while the
        producer index published them (reported as C24).

        An annotation in the body does not change that. On a class
        with no base and no decorator, `field: int = 0` is a class
        attribute, not a parameter.
        """
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "core.py").write_text(
            "class Frozen:\n    field: int = 0\n", encoding="utf-8"
        )
        assert _scan_source(package).resolve("Frozen").signature == "Frozen()"

    def test_a_class_that_could_generate_one_still_invents_nothing(
        self, tmp_path: Path
    ):
        """W1's guard, kept where it actually applies.

        A base or a decorator can build a constructor out of annotated
        fields, and `Name()` would then be the call that raises. The
        test above used to cover both cases with one rule and so
        over-reached; this is the half that rule was written for.
        """
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "core.py").write_text(
            "class Outside(Unseen):\n    field: int = 0\n", encoding="utf-8"
        )

        assert not _scan_source(package).resolve("Outside").signature


@pytest.mark.unit
class TestVerifiedDoesNotVouchForMoreThanWasChecked:
    """It meant "a name like this exists somewhere".

    Verification matched a bare name and nothing compared the file the
    index declared against the file the scan found, so two unrelated
    classes sharing a name merged into one symbol and an agent was told
    a single type carried the attributes of one and the methods of the
    other - reported as `verified-present`.
    """

    def test_a_definition_found_elsewhere_says_so(self, tmp_path: Path):
        """The index names one file; the only definition is in another.

        Asserted on a fixture rather than on this package. The first
        version of this test used `ExternalTool`, which two files here
        define, and it passed for the wrong reason: the scan kept only
        the alphabetically first site, so the pointer was compared
        against a definition the publisher never described. That is the
        false positive, not the finding - see the test below.
        """
        from miri_framework.consume.models import SymbolFinding
        from miri_framework.mcp.source import _scan_source

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "elsewhere.py").write_text(
            "class Moved:\n    pass\n", encoding="utf-8"
        )

        found = _scan_source(package).resolve("Moved", "declared.py")
        finding = SymbolFinding(
            name="Moved",
            declared_file="declared.py",
            location=f"{found.file}:{found.line}",
        )

        assert found.file == "elsewhere.py"
        assert finding.location_disputes_the_index()

    def test_a_name_two_files_define_settles_where_the_index_said(
        self, own_agent_metadata
    ):
        """N4, reported against 0.8.7.

        Two files here define `ExternalTool`, and the manifest declares
        which one it means. The scan kept one site per name, so for
        roughly half of the 134 names this package defines twice the
        surviving site was not the declared one, and a correct pointer
        was reported as a disagreement.
        """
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

        assert found, result.stdout
        entry = found[0]
        assert entry["status"] == "verified-present"
        assert entry["location"].startswith(entry["declared_file"] + ":")

    def test_a_declared_file_only_prefixing_another_is_a_disagreement(self):
        """N5: the comparison was text, so it read a prefix as a match.

        `models/alerts` is not `models/alerts_v2.py`, and the location
        it was measured against carried a `:line` tail that is not part
        of any path.
        """
        from miri_framework.consume.models import SymbolFinding

        shadowed = SymbolFinding(
            name="Alert",
            declared_file="models/alerts",
            location="models/alerts_v2.py:9",
        )
        assert shadowed.location_disputes_the_index()

    def test_a_declared_file_written_from_another_root_agrees(self):
        """The same comparison must not invent a disagreement.

        A publisher writing `src/pkg/alerts.py` for what the scan,
        rooted at the installed package, calls `alerts.py` is naming
        one file from a different root.
        """
        from miri_framework.consume.models import SymbolFinding

        rerooted = SymbolFinding(
            name="Alert",
            declared_file="src/pkg/models/alerts.py",
            location="models/alerts.py:9",
        )
        assert not rerooted.location_disputes_the_index()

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


@pytest.mark.unit
class TestAClassIsAskedAboutWhatItHas:
    """C1, reported against 0.8.7.

    The scan read a class's own body and nothing else, so for a package
    whose surface is carried by inheritance - a base model with the
    shared fields and a subclass per variant - every inherited field
    came back `not-in-source`. That is the same answer a name that does
    not exist gets, which is the exact confusion this whole suite was
    written about, reappearing one level up the hierarchy.
    """

    @staticmethod
    def _hierarchy(root: Path) -> Path:
        """A base with the shared field and a subclass with its own.

        Args:
            root: Where to write the package.

        Returns:
            The package directory.
        """
        package = root / "pkg"
        package.mkdir()
        (package / "base.py").write_text(
            "from pydantic import BaseModel, ConfigDict\n\n\n"
            "class Cell(BaseModel):\n"
            "    model_config = ConfigDict(frozen=True)\n"
            "    landcover: str = ''\n\n"
            "    def describe(self, verbose: bool = False) -> str:\n"
            "        return ''\n",
            encoding="utf-8",
        )
        (package / "science.py").write_text(
            "from .base import Cell\n\n\nclass ScienceCell(Cell):\n    ndvi: float = 0.0\n",
            encoding="utf-8",
        )
        return package

    def test_an_inherited_field_resolves(self, tmp_path: Path):
        """The reported case."""
        found = _scan_source(self._hierarchy(tmp_path)).resolve("ScienceCell.landcover")

        assert found.found
        assert found.evidence is ResolutionEvidence.STATIC_SOURCE

    def test_it_points_at_the_base_and_says_so(self, tmp_path: Path):
        """Where it is written, labelled as reached through a base.

        Reporting the subclass's file would be the comfortable answer
        and a false one. The kind carries what the file alone cannot.
        """
        found = _scan_source(self._hierarchy(tmp_path)).resolve("ScienceCell.landcover")

        assert found.file == "base.py"
        assert found.member_kind == "inherited-attribute"

    def test_an_inherited_method_resolves_too(self, tmp_path: Path):
        """Methods inherit by the same rule, and read the same way."""
        found = _scan_source(self._hierarchy(tmp_path)).resolve("ScienceCell.describe")

        assert found.member_kind == "inherited-method"
        assert found.signature == "describe(verbose: bool = False) -> str"

    def test_the_class_s_own_field_is_not_called_inherited(self, tmp_path: Path):
        """The control: the distinction has to be a distinction."""
        found = _scan_source(self._hierarchy(tmp_path)).resolve("ScienceCell.ndvi")

        assert found.member_kind == "attribute"
        assert found.file == "science.py"

    def test_an_inherited_member_is_never_a_pointer_disagreement(self, tmp_path: Path):
        """The file differs for every inherited field in a sound package.

        The index names the class the consumer asked about; the scan
        names the base the member is written in. Calling that a
        disagreement would fire on healthy packages and bury the real
        signal.
        """
        from miri_framework.consume.models import SymbolFinding

        inherited = SymbolFinding(
            name="ScienceCell.landcover",
            kind="inherited-attribute",
            declared_file="science.py",
            location="base.py:6",
        )

        assert inherited.location_disputes_the_index()
        # The model reports the raw comparison; settling is where the
        # kind is consulted, because that is where the claim is made.
        from miri_framework.consume.brief.settling import _is_inherited

        assert _is_inherited("inherited-attribute")
        assert not _is_inherited("attribute")
        assert not _is_inherited("whatever-a-foreign-provider-sends")


@pytest.mark.unit
class TestHowDoICallThisIsAnswerable:
    """A class built from its fields still has a constructor.

    Pydantic models and dataclasses write no `__init__`, and the
    signature was read from `__init__` alone, so 470 of one reporter's
    1,259 classes answered "how do I call this" with a dash. They are
    the majority of a typed SDK's surface.
    """

    @staticmethod
    def _model(root: Path, body: str) -> Path:
        """Write a one-module package around a class body.

        Args:
            root: Where to write it.
            body: The source of the module.

        Returns:
            The package directory.
        """
        package = root / "pkg"
        package.mkdir()
        (package / "models.py").write_text(body, encoding="utf-8")
        return package

    def test_a_model_is_called_by_keyword(self, tmp_path: Path):
        """The reported case."""
        package = self._model(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class Alert(BaseModel):\n"
            "    name: str\n"
            "    retries: int = Field(default=2)\n",
        )

        found = _scan_source(package).resolve("Alert")

        assert found.signature == "Alert(*, name: str, retries: int = 2)"

    def test_a_declarator_is_not_printed_as_the_default(self, tmp_path: Path):
        """`Field(...)` wraps a default; it is not one.

        Unparsed whole, one signature here ran past five hundred
        characters carrying descriptions and patterns, and the call it
        existed to show was no longer legible in it.
        """
        package = self._model(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class Alert(BaseModel):\n"
            "    name: str = Field(..., description='the long prose a publisher wrote')\n"
            "    tags: list[str] = Field(default_factory=list, description='also long')\n",
        )

        found = _scan_source(package).resolve("Alert")

        assert found.signature == "Alert(*, name: str, tags: list[str] = list())"

    def test_a_dataclass_is_called_positionally(self, tmp_path: Path):
        """The two are built from fields and called differently.

        Rendering `*` for a plain dataclass would show a call that
        raises, which is the invented-signature defect this
        reconstruction exists to avoid.
        """
        package = self._model(
            tmp_path,
            "from dataclasses import dataclass\n\n\n"
            "@dataclass\nclass Point:\n    x: int\n    y: int = 0\n",
        )

        assert _scan_source(package).resolve("Point").signature == (
            "Point(x: int, y: int = 0)"
        )

    def test_an_explicit_constructor_still_wins(self, tmp_path: Path):
        """What the source writes beats what we would reconstruct."""
        package = self._model(
            tmp_path,
            "from pydantic import BaseModel\n\n\n"
            "class Alert(BaseModel):\n"
            "    name: str\n\n"
            "    def __init__(self, name: str) -> None:\n"
            "        super().__init__(name=name)\n",
        )

        assert _scan_source(package).resolve("Alert").signature == "Alert(name: str)"

    def test_a_plain_class_reports_the_empty_call(self, tmp_path: Path):
        """Annotations in a class body are not always a constructor.

        They are not parameters here, and that is the point: with no
        base and no decorator there is nothing to build a constructor
        from, so the class takes nothing and `Bare()` is what
        `inspect` reports. A dash was the over-cautious answer, and it
        withheld what the producer's own index published (reported as
        C24).
        """
        package = self._model(tmp_path, "class Bare:\n    registry: dict = {}\n")

        assert _scan_source(package).resolve("Bare").signature == "Bare()"

    def test_configuration_and_class_vars_are_not_parameters(self, tmp_path: Path):
        """Declared the same way as a field, and passed to nothing."""
        package = self._model(
            tmp_path,
            "from typing import ClassVar\n"
            "from pydantic import BaseModel, ConfigDict\n\n\n"
            "class Alert(BaseModel):\n"
            "    model_config = ConfigDict(frozen=True)\n"
            "    registry: ClassVar[dict] = {}\n"
            "    name: str = ''\n",
        )

        assert _scan_source(package).resolve("Alert").signature == (
            "Alert(*, name: str = '')"
        )

    def test_base_fields_come_first(self, tmp_path: Path):
        """The order Pydantic and `dataclasses` both construct in."""
        package = self._model(
            tmp_path,
            "from pydantic import BaseModel\n\n\n"
            "class Cell(BaseModel):\n    landcover: str = ''\n\n\n"
            "class ScienceCell(Cell):\n    ndvi: float = 0.0\n",
        )

        assert _scan_source(package).resolve("ScienceCell").signature == (
            "ScienceCell(*, landcover: str = '', ndvi: float = 0.0)"
        )


@pytest.mark.unit
class TestTheSignatureSaysWhereItCameFrom:
    """N2, reported against 0.8.7.

    The column read "declared as" over a string miri reconstructs from
    the source. A reader comparing the table against the publisher's
    index was shown miri's own work quoted back as the index's.
    """

    def test_the_call_is_not_credited_to_the_publisher(self, own_agent_metadata):
        """Asserted on what is printed, not on the source that prints it.

        The signature also left the symbol table on the way: a model
        built from seven fields wrapped the column down the page and
        took the file column with it, so it is its own full-width
        section now.
        """
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "miri_py", "--query", "ValidationResult"]
        )

        assert "declared as" not in result.stdout
        assert "reconstructed from the installed source" in result.stdout
        assert "ValidationResult(*, is_compliant: bool" in result.stdout.replace(
            "\n", ""
        )

    def test_a_publisher_s_own_signature_is_kept_apart(self):
        """Both claims are carried, so either can be reported."""
        from miri_framework.consume.models import SymbolFinding

        finding = SymbolFinding(
            name="connect",
            signature="connect(host: str, *, timeout: int = 5)",
            declared_signature="connect(host: str)",
        )

        assert finding.signature_disputes_the_index()

    def test_agreement_is_not_reported_as_a_dispute(self):
        """Including where only one side declared anything."""
        from miri_framework.consume.models import SymbolFinding

        same = SymbolFinding(
            name="connect",
            signature="connect(host: str)",
            declared_signature=" connect(host: str) ",
        )
        only_source = SymbolFinding(name="connect", signature="connect(host: str)")

        assert not same.signature_disputes_the_index()
        assert not only_source.signature_disputes_the_index()


class _StubProvider:
    """The two reads `index_entry` makes, over fixed documents.

    The Protocol is structural and `index_entry` touches `api_index`
    and `document` only, so a stub is the whole surface. Written here
    rather than installed as a package because what is under test is
    which halves of one manifest get read, not how a wheel is found.
    """

    def __init__(self, *, indexed: bool) -> None:
        """Hold a manifest that may or may not route the exception.

        Args:
            indexed: Whether the routing index also carries the name.
        """
        self.indexed = indexed

    def api_index(self, package: str, query: str | None = None) -> object:
        """The §3.5 routing view.

        Args:
            package: Ignored.
            query: Ignored.

        Returns:
            An index carrying the name, or an empty one.
        """
        from miri_framework.mcp.envelope import ApiIndexEntry, ApiIndexEnvelope

        entries = (
            {
                "AlertRefused": ApiIndexEntry(
                    type="class", purpose="Refusal.", file="errors.py"
                )
            }
            if self.indexed
            else {}
        )
        return ApiIndexEnvelope(package=package, entries=entries)

    def document(self, package: str, name: str) -> object:
        """The manifest itself.

        Args:
            package: Ignored.
            name: The document asked for.

        Returns:
            A manifest whose `error_handling` describes the exception.
        """
        from miri_framework.mcp.envelope import DocumentEnvelope

        return DocumentEnvelope(
            package=package,
            name=name,
            document={
                "error_handling": {
                    "AlertRefused": {"when": "the alert id is already settled"}
                }
            },
        )


@pytest.mark.unit
class TestAnExceptionIsDiagnosedWhereverItIsFiled:
    """C6, reported against 0.8.7.

    `error_handling` is the manifest's answer to "when is this raised",
    and it was consulted only for a name the routing index did NOT
    carry. Publishers index their exceptions - most do - so the name
    was in both halves, the branch holding the answer never ran, and
    the question task 3.4 exists to ask went unanswered on every SDK
    that files its errors properly. The 0.8.6 fix read as thorough and
    covered the rarer case.
    """

    def test_the_raised_when_text_is_read_for_an_indexed_name(self):
        """The reported case."""
        from miri_framework.consume.brief.settling import index_entry

        claim = index_entry(_StubProvider(indexed=True), "pkg", "AlertRefused")

        assert claim.raised_when == "the alert id is already settled"
        assert claim.purpose == "Refusal."
        assert claim.file == "errors.py"

    def test_it_is_still_read_for_a_name_the_index_omits(self):
        """The 0.8.6 case, which must not regress.

        With no routing entry the `error_handling` text is the only
        description the publisher wrote, so it stands as the purpose.
        """
        from miri_framework.consume.brief.settling import index_entry

        claim = index_entry(_StubProvider(indexed=False), "pkg", "AlertRefused")

        assert claim.raised_when == "the alert id is already settled"
        assert claim.purpose == "the alert id is already settled"

    def test_the_terminal_prints_it(self):
        """`--json` carrying it and the terminal not is how #16 happened.

        Asserted by rendering a brief rather than by grepping the
        module that renders it: the first version of this test did the
        latter and broke the moment the renderer moved to its own file,
        without the behaviour changing at all.
        """
        import io

        from rich.console import Console

        from miri_framework.consume.models import ConsumptionBrief, SymbolFinding
        from miri_py.features.consume.cli.render import render_brief

        brief = ConsumptionBrief(
            package="sample",
            symbols=[
                SymbolFinding(
                    name="AlertRefused",
                    raised_when="the alert id is already settled",
                )
            ],
        )
        out = io.StringIO()
        render_brief(Console(file=out, width=200, no_color=True), brief)

        assert (
            "AlertRefused is raised the alert id is already settled" in out.getvalue()
        )


@pytest.mark.unit
class TestTheManifestDoesNotPublishACallThatRaises:
    """Found by the signature comparison above, on this package.

    The generator rendered `Name()` for any class with no declared
    `__init__`, reasoning that taking nothing is a fact rather than an
    absence of information. True of a plain class; false of every
    Pydantic model, dataclass and enum, and false of anything that
    inherits a constructor from a base in another file. This package
    shipped 286 such claims in its own manifest, and `ValidationResult()`
    raises ValidationError on seven missing arguments.
    """

    @staticmethod
    def _analysed(source: str, name: str) -> AnalyzedDefinition:
        """Analyse one class out of a source string.

        Args:
            source: Module source.
            name: The class to return.

        Returns:
            The class analysis.
        """
        tree = ast.parse(source)
        node = next(
            item
            for item in tree.body
            if isinstance(item, ast.ClassDef) and item.name == name
        )
        return AnalyzedDefinition.model_validate(
            {
                "bases": [ast.unparse(base) for base in node.bases],
                "decorators": [
                    ast.unparse(decorator) for decorator in node.decorator_list
                ],
                "methods": {},
            }
        )

    @staticmethod
    def _signature(analysis: AnalyzedDefinition, name: str) -> str | None:
        """What the generator would publish for that class.

        Args:
            analysis: The class analysis.
            name: The class's name.

        Returns:
            The rendered signature, or None.
        """
        from miri_py.features.generate.engine.generation.entries import ApiEntryBuilder

        return ApiEntryBuilder().constructor_signature(name, analysis)

    def test_a_model_is_not_published_as_taking_nothing(self):
        """The reported shape, asserted on the generator."""
        analysis = self._analysed(
            "from pydantic import BaseModel\n\n\n"
            "class Alert(BaseModel):\n    name: str\n",
            "Alert",
        )

        assert self._signature(analysis, "Alert") is None

    def test_an_enum_is_not_published_as_taking_nothing(self):
        """`NodeType()` raises TypeError; a member is selected."""
        analysis = self._analysed(
            "from enum import StrEnum\n\n\nclass NodeType(StrEnum):\n    A = 'a'\n",
            "NodeType",
        )

        assert self._signature(analysis, "NodeType") is None

    def test_an_inherited_constructor_is_not_guessed_at(self):
        """The base may be in another file, and this analysis is one file.

        `BreakingChange(ChangeItem)` slipped past a check that looked
        only for `BaseModel` by name, because its own base is a model
        declared elsewhere in the package.
        """
        analysis = self._analysed(
            "class BreakingChange(ChangeItem):\n    pass\n", "BreakingChange"
        )

        assert self._signature(analysis, "BreakingChange") is None

    def test_a_class_that_really_takes_nothing_still_says_so(self):
        """The control. Withholding every signature is not the fix."""
        analysis = self._analysed("class Builder:\n    pass\n", "Builder")

        assert self._signature(analysis, "Builder") == "Builder()"

    def test_this_package_s_own_manifest_carries_no_such_claim(
        self, own_agent_metadata
    ):
        """The regression guard, on the artifact that shipped it.

        Asserted against the generated manifest rather than the
        generator, because what reached the field was the file.
        """
        manifest = json.loads(
            (own_agent_metadata / "sdk-manifest.json").read_text(encoding="utf-8")
        )
        index = manifest.get("api_index", {})
        claimed = {
            name
            for name, entry in index.items()
            if isinstance(entry, dict) and entry.get("signature") == f"{name}()"
        }

        # The ones left are classes with no base and no `__init__`,
        # where the call really was checked.
        assert "ValidationResult" not in claimed
        assert len(claimed) < len(index) // 4, sorted(claimed)
