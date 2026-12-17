"""The 0.10.7 usability round: C13 to C19.

Each of these is a line miri printed that a reader could not act on as
written, or a fact miri held and did not pass along.

- **C13** derived `pkg:pypi/name@version` from an installed
  distribution and printed it as the package's identity. Nothing in
  that wheel says PyPI. The publishers had just removed the same
  claim by shipping no lifecycle document, and miri put it back.
- **C14** left 90 of one SDK's 1,288 class entries carrying a
  signature while `miri consume` printed the constructor for all of
  them from the same tree. Producer and consumer, one fact, two
  rules, for the sixth time.
- **C16** wrote a reach path's root as `ModularClient()`, a complete
  call that raises `TypeError` on a client with required arguments.
  That is the `Name()` claim four rounds of signature work removed.
- **C17** offered paths through private attributes, which are not a
  supported way in.
- **C18** named every usage pattern mentioning a symbol in one
  sentence: about seventy titles for a client class, with the one a
  reader wanted last.
- **C19** said nothing when the plugin launching the server was a
  different release from the miri it launched. One reporter ran 0.7.1
  against a 0.10.7 checkout for seven weeks.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from miri_framework.consume.brief.readers import (
    MAX_NAMED_PATTERNS,
    patterns_naming,
)
from miri_framework.consume.models import ConsumptionBrief
from miri_framework.json_types import JsonValue
from miri_framework.mcp.envelope import DocumentEnvelope
from miri_framework.mcp.handshake import (
    PLUGIN_VERSION_ENV,
    InitializeResult,
    plugin_is_stale,
)
from miri_framework.mcp.reachability import ROOT_CALL, attribute_edges, reach_paths
from miri_py._version import package_version
from miri_py.cli.commands.consume_render import _identity_line
from miri_py.features.generate.engine.generation.entries import ApiEntryBuilder
from miri_py.features.generate.engine.parsers.analysis.results import (
    ClassAnalysis,
    FileAnalysis,
)
from miri_py.features.generate.engine.parsers.ast_parser import MiriASTParser

CLIENT_SOURCE = """
class AlertResource:
    def __init__(self, client):
        self.client = client


class _Internal:
    def __init__(self, client):
        self.client = client


class _TypedNamespace:
    def __init__(self, client):
        self.alerts = AlertResource(client)


class ModularClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self.typed = _TypedNamespace(self)
        self._hidden = _Internal(self)
"""


@pytest.fixture
def edges() -> dict[str, tuple[tuple[str, str], ...]]:
    """The attribute edges of a client-shaped module.

    Returns:
        Owner class to its (attribute, constructed class) pairs. The
        reader yields flat triples, so they are grouped here, the way
        the scan groups them.
    """
    grouped: dict[str, tuple[tuple[str, str], ...]] = {}
    for owner, attribute, made in attribute_edges(ast.parse(CLIENT_SOURCE)):
        grouped[owner] = (*grouped.get(owner, ()), (attribute, made))
    return grouped


@pytest.mark.unit
class TestTheRootOfAPathIsNotACall:
    """C16: `ModularClient()` was code, and it did not run."""

    def test_the_root_says_instance_not_call(self, edges: dict) -> None:
        """An ellipsis, so nothing reads as a complete constructor.

        Args:
            edges: The fixture edges.
        """
        assert reach_paths("AlertResource", edges) == (
            f"ModularClient{ROOT_CALL}.typed.alerts",
        )

    def test_the_form_is_not_an_empty_argument_list(self, edges: dict) -> None:
        """The exact spelling a reporter copied and watched fail.

        Args:
            edges: The fixture edges.
        """
        for path in reach_paths("AlertResource", edges):
            assert "ModularClient()." not in path

    def test_a_brief_names_the_root_with_its_constructor(self) -> None:
        """The block the reporter asked for, carried on the brief."""
        brief = ConsumptionBrief.model_validate(
            {
                "reach_roots": [
                    {
                        "name": "ModularClient",
                        "signature": "(base_url: str, api_key: str)",
                    }
                ]
            }
        )

        assert brief.reach_roots[0].name == "ModularClient"
        assert "base_url" in brief.reach_roots[0].signature


@pytest.mark.unit
class TestAPrivateAttributeIsNotAWayIn:
    """C17: a path a reader is not meant to use is not an answer."""

    def test_a_private_hop_is_left_out(self, edges: dict) -> None:
        """`ModularClient()._hidden` is not offered.

        Args:
            edges: The fixture edges.
        """
        assert reach_paths("_Internal", edges) == ()

    def test_a_public_attribute_on_a_private_class_still_counts(
        self, edges: dict
    ) -> None:
        """The ATTRIBUTE is the private thing, not the class.

        `_TypedNamespace` is private by name and reached through
        `.typed`, which is public, so the path stands. Filtering on the
        class name instead would have taken `client.typed.alerts` away,
        which is the path the whole feature exists for.

        Args:
            edges: The fixture edges.
        """
        assert reach_paths("_TypedNamespace", edges) == (
            f"ModularClient{ROOT_CALL}.typed",
        )


@pytest.mark.unit
class TestAnUndeclaredIdentityIsNotAPyPIClaim:
    """C13: the purl said PyPI about a wheel that says nothing."""

    def test_a_declared_identity_prints_as_its_purl(self) -> None:
        """Where the package declared one, nothing changes."""
        brief = ConsumptionBrief(
            package="p", purl="pkg:pypi/thing@1.0.0", purl_declared=True
        )

        assert _identity_line(brief) == "pkg:pypi/thing@1.0.0"

    def test_a_derived_identity_drops_the_registry(self) -> None:
        """The coordinates, and a statement that nothing declared them."""
        brief = ConsumptionBrief(
            package="p", purl="pkg:pypi/thing@1.0.0", purl_declared=False
        )

        line = _identity_line(brief)

        assert line.startswith("thing 1.0.0")
        assert "pkg:pypi" not in line
        assert "undeclared" in line

    def test_the_wire_keeps_the_purl(self) -> None:
        """§4.1.1 keys trust on the derived purl, so it stays a purl.

        The header drops the prefix. The envelope does not: a surface
        that stopped emitting a purl would break the field every
        consumer reads for identity.
        """
        envelope = DocumentEnvelope(purl="pkg:pypi/thing@1.0.0")

        assert envelope.to_wire()["purl"] == "pkg:pypi/thing@1.0.0"

    def test_silence_and_agreement_are_told_apart(self) -> None:
        """The conflation that made C13 invisible.

        `purl_mismatch` is null for a document that agrees AND for one
        that says nothing, so nothing could tell a declared identity
        from a derived one.

        Read from the DOCUMENT, not from a new envelope key. The first
        fix carried a `purl_declared` at the envelope's top level,
        which §4.1's exhaustive table does not reserve, so it violated
        MIRI-SURFACE-003 for a fact the brief could already derive
        from the document it holds.
        """
        from miri_framework.consume.brief.published import PublishedLifecycle

        agreed = PublishedLifecycle.of({"identity": {"purl": "pkg:pypi/thing@1.0.0"}})
        silent = PublishedLifecycle.of({"support": {"status": "active"}})
        malformed = PublishedLifecycle.of({"identity": {"purl": "   "}})

        assert agreed.declares_an_identity() is True
        assert silent.declares_an_identity() is False
        assert malformed.declares_an_identity() is False

    def test_the_envelope_carries_no_key_for_it(self) -> None:
        """§4.1's table is exhaustive, so the fact travels elsewhere.

        Asserted rather than assumed: the first fix for C13 added this
        key, our own reserved-key test was widened to admit it, and
        the violation was only found by auditing against the standard
        afterwards.
        """
        wire = DocumentEnvelope(purl="pkg:pypi/thing@1.0.0").to_wire()

        assert "purl_declared" not in wire


@pytest.mark.unit
class TestTheProducerWritesWhatTheConsumerKnows:
    """C14: both halves read the constructor through one reader."""

    @pytest.fixture
    def package(self, tmp_path: Path) -> Path:
        """A package of field-constructed classes.

        Args:
            tmp_path: Per-test directory.

        Returns:
            The package directory.
        """
        root = tmp_path / "fx"
        root.mkdir()
        (root / "__init__.py").write_text("", encoding="utf-8")
        (root / "models.py").write_text(
            "from dataclasses import dataclass, field\n\n\n"
            "@dataclass(frozen=True)\n"
            "class Widget:\n"
            '    """A widget."""\n\n'
            "    size: int = 0\n"
            "    tags: list[str] = field(default_factory=list)\n",
            encoding="utf-8",
        )
        return root

    def test_a_field_built_constructor_reaches_the_index(
        self, package: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The producer declined these; the consumer never did.

        Args:
            package: The fixture package.
            monkeypatch: For the scan cache.
        """
        monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
        builder = ApiEntryBuilder(package_dir=package)
        analysed = _analysis(package / "models.py", "Widget")

        signature = builder.constructor_signature(
            "Widget", analysed, package / "models.py"
        )

        assert signature is not None
        assert signature.startswith("Widget(")
        assert "size" in signature

    def test_no_file_means_no_fallback(self, package: Path) -> None:
        """Without a file there is no way to say WHICH class.

        A same-named class in another module would otherwise be
        answered for, which is the X1 defect this project has paid for
        before.

        Args:
            package: The fixture package.
        """
        builder = ApiEntryBuilder(package_dir=package)
        analysed = _analysis(package / "models.py", "Widget")

        assert builder.constructor_signature("Widget", analysed, None) is None


@pytest.mark.unit
class TestOneLineIsNotSeventyTitles:
    """C18: a line nobody reads to the end states nothing."""

    def _patterns(self, count: int) -> list[JsonValue]:
        """Patterns all mentioning one symbol, hardest first.

        Args:
            count: How many to build.

        Returns:
            The entries, as the document carries them.
        """
        levels = ("advanced", "intermediate", "beginner")
        return [
            {
                "id": f"p{index}",
                "name": f"Pattern {index}",
                "complexity": levels[index % len(levels)],
                "code": "ModularClient(url, key)",
            }
            for index in range(count)
        ]

    def test_the_line_is_capped(self) -> None:
        """Seventy titles in one sentence is not an answer."""
        named = patterns_naming(self._patterns(70), "ModularClient")

        assert len(named.names) == MAX_NAMED_PATTERNS
        assert named.total == 70

    def test_the_count_before_the_cap_survives(self) -> None:
        """Six patterns and six of seventy are different facts.

        This is the conflation `symbols_truncated` exists to prevent
        one section up, and capping would have reintroduced it.
        """
        named = patterns_naming(self._patterns(70), "ModularClient")

        assert named.total > len(named.names)

    def test_the_beginner_patterns_lead(self) -> None:
        """A reader asking about a symbol wants the one introducing it."""
        named = patterns_naming(self._patterns(9), "ModularClient")

        assert named.names[0] == "Pattern 2"

    def test_an_undeclared_level_sorts_last(self) -> None:
        """Only a pattern that SAYS it is for beginners can be offered."""
        entries: list[JsonValue] = [
            {"id": "u", "name": "Unlabelled", "code": "Thing()"},
            {"id": "b", "name": "Basic", "complexity": "beginner", "code": "Thing()"},
        ]

        named = patterns_naming(entries, "Thing")

        assert named.names == ("Basic", "Unlabelled")


@pytest.mark.unit
class TestAStalePluginSaysSo:
    """C19: two installs, one of them seven weeks old, and no word."""

    def test_a_mismatch_is_reported(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The reporter's own pair: plugin 0.7.1, miri 0.10.7.

        Args:
            monkeypatch: For the launcher's environment variable.
        """
        monkeypatch.setenv(PLUGIN_VERSION_ENV, "0.7.1")

        result = InitializeResult.of("0.10.7")

        assert result.server_info.plugin_mismatch is True
        assert "0.7.1" in result.instructions
        assert "0.10.7" in result.instructions

    def test_matching_versions_say_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No instruction block where there is nothing to instruct.

        Args:
            monkeypatch: For the launcher's environment variable.
        """
        monkeypatch.setenv(PLUGIN_VERSION_ENV, "0.10.7")

        result = InitializeResult.of("0.10.7")

        assert result.server_info.plugin_mismatch is False
        assert "instructions" not in result.as_document()

    def test_no_plugin_is_not_a_mismatch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A miri started directly has no launcher to disagree with.

        Args:
            monkeypatch: For the launcher's environment variable.
        """
        monkeypatch.delenv(PLUGIN_VERSION_ENV, raising=False)

        assert plugin_is_stale("0.10.7") is False

    def test_the_launcher_declares_its_own_version(self) -> None:
        """The plugin's manifest and the launcher agree.

        The launcher reads the version from the manifest rather than
        carrying its own copy, so a release bumps one file.
        """
        manifest = json.loads(
            Path("plugins/miri/.claude-plugin/plugin.json").read_text(encoding="utf-8")
        )

        assert manifest["version"] == package_version()


def _analysis(source: Path, name: str) -> ClassAnalysis:
    """The AST analysis of one class in one file.

    Args:
        source: The module file.
        name: The class's name.

    Returns:
        The analysed class.

    Raises:
        AssertionError: When the file does not analyse, or declares no
            such class.
    """
    analysed = MiriASTParser().analyze_file(source)
    assert isinstance(analysed, FileAnalysis), analysed
    return analysed.classes[name]
