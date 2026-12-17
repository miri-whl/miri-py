"""Three operations take a `query`. They had three rules.

C11 reported that `miri_api_index(query="tenant alert")` found nothing
while the source search beside it found nine names, because the index
tested the query as one string and no identifier contains a space.
The fix made `answers` the match rule and its docstring says so: "THE
match rule, and the only one."

It was not the only one. Two more sites went on testing a substring:

- `patterns` filtered on `needle in field.lower()`, so a package whose
  pattern is named "Score a wheel" answered nothing to `score wheel`
  while `api-index` answered the same words.
- `list` filtered on `needle not in package.lower()`, so `miri py`
  found nothing and `miri_py` found the package.

And the sentence an agent reads was left behind entirely: two tool
descriptions still advertised "Optional substring filter" after the
behaviour had stopped being one. A caller who believes that does not
type the two-word query the surface can now answer, which returns the
operation to the state C11 reported while every test passes.

Nothing upstream settles this. `query` appears in the obligations of
MIRI-SURFACE-032 ("a `query` matching nothing"), MIRI-CONSUMER-012
("`truncated: false` after a `query` means complete WITH RESPECT TO
THAT FILTER") and MIRI-CONSUMER-042, and no check or schema says what
matching IS. So two conforming surfaces may answer one word
differently and a consumer cannot tell which it is holding. The ask is
filed; this is our half, which is that one surface answers one way.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.mcp.documents import _PatternFields
from miri_framework.mcp.lookup import answers
from miri_framework.mcp.server import TOOLS
from miri_py.features.consume.engine.provider import MetadataProvider
from miri_py.features.consume.engine.server import InvocationLog, MiriContextServer

#: One pattern, standing in for any. Its id is an identifier and its
#: name and description are prose, which is the distinction the rule
#: turns on.
PATTERN: Final[_PatternFields] = _PatternFields(
    id="score-a-wheel",
    name="Score a wheel",
    description="Run the linter over a built wheel.",
    category="linting",
    complexity="basic",
)

#: Queries a reader would type, and whether the words land. Four of
#: these were answered one way by `api-index` and another by
#: `patterns` before the rule was made one.
CASES: Final[tuple[tuple[str, bool], ...]] = (
    ("score wheel", True),
    ("wheel score", True),
    ("score-a-wheel", True),
    ("SCORE A WHEEL", True),
    ("score_a_wheel", True),
    ("linter wheel", True),
    ("score linter", True),
    ("wheels of a cart", False),
    ("mypy", False),
)


@pytest.fixture()
def surface(tmp_path: Path) -> MiriContextServer:
    """A server over the real environment.

    Args:
        tmp_path: Where the invocation log goes.

    Returns:
        The configured server.
    """
    return MiriContextServer(
        MetadataProvider(), InvocationLog(tmp_path / "invocations.jsonl")
    )


def _call(surface: MiriContextServer, name: str, arguments: dict) -> dict:
    """One tool call, decoded from its §4 envelope.

    Args:
        surface: The server.
        name: The tool name.
        arguments: The tool arguments.

    Returns:
        The decoded envelope.
    """
    response = surface.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return json.loads(response["result"]["content"][0]["text"])


class TestThePatternsFilterUsesTheOneRule:
    """`patterns` was the operation the C11 fix did not reach."""

    @pytest.mark.parametrize(("query", "lands"), CASES)
    def test_a_pattern_answers_the_words_the_index_answers(
        self, query: str, lands: bool
    ) -> None:
        """The filter agrees with `answers` on every case.

        Args:
            query: What the caller asked for.
            lands: Whether its words are answered by the pattern.
        """
        assert PATTERN.matches(None, None, query.lower()) is lands

    def test_a_substring_test_would_fail_these(self) -> None:
        """The cases bite: substring matching answers differently.

        Without this the parametrized test above passes against a
        filter that never changed, because most queries a reader
        writes happen to be substrings too.
        """
        fields = (PATTERN.id, PATTERN.name, PATTERN.description)
        disagreed = [
            query
            for query, _ in CASES
            if any(query.lower() in field.lower() for field in fields)
            != answers(query, (PATTERN.id,), f"{PATTERN.name}\n{PATTERN.description}")
        ]
        assert disagreed, "no case distinguishes the two rules any more"

    def test_code_is_still_outside_the_query(self) -> None:
        """§3.7 excludes `code`, and widening the rule must not admit it."""
        pattern = _PatternFields(id="p", name="A pattern", description="Does a thing.")
        assert pattern.matches(None, None, "subprocess") is False

    def test_the_other_filters_still_compose(self) -> None:
        """An unmet category excludes however well the words land."""
        assert PATTERN.matches("packaging", None, "score wheel") is False
        assert PATTERN.matches("linting", "advanced", "score wheel") is False


class TestTheListFilterUsesTheOneRule:
    """`list` was the third site, and the shortest to state."""

    @pytest.mark.skipif(
        not (
            Path(__file__).resolve().parents[3] / "src" / "miri_py" / "agent-metadata"
        ).is_dir(),
        reason="miri_py agent-metadata is build-time generated and untracked; "
        "run `miri build` to create it",
    )
    @pytest.mark.parametrize("query", ["miri_py", "miri py", "MIRI-PY", "miripy"])
    def test_a_half_remembered_package_name_is_found(
        self, surface: MiriContextServer, query: str
    ) -> None:
        """Every spelling of one name reaches the same package.

        Args:
            surface: The server.
            query: A spelling of `miri_py` a reader might type.
        """
        envelope = _call(surface, "miri_list_packages", {"query": query})
        assert envelope["ok"] is True
        assert any(row["package"] == "miri_py" for row in envelope["packages"]), query

    def test_a_query_matching_nothing_still_lists_nothing(
        self, surface: MiriContextServer
    ) -> None:
        """A looser rule must not turn a miss into a hit.

        Args:
            surface: The server.
        """
        envelope = _call(surface, "miri_list_packages", {"query": "no_match_zz"})
        assert envelope["ok"] is True
        assert envelope["packages"] == []


class TestTheDescriptionSaysWhatTheCodeDoes:
    """The only sentence about `query` an agent ever reads."""

    def test_every_query_parameter_states_the_one_rule(self) -> None:
        """No operation describes a rule of its own."""
        described = {
            tool.name: tool.inputSchema.get("properties", {})["query"]["description"]
            for tool in TOOLS
            if "query" in tool.inputSchema.get("properties", {})
        }
        assert len(described) >= 3, described
        for name, description in described.items():
            assert "substring" not in description.lower(), name
            assert "word by word" in description, name
            assert "tenant alert" in description, name
