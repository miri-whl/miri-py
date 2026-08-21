"""Tests for the harness's pure parts: symmetry, symbols, integrity."""

import pytest
from harness.conditions import (
    CONDITIONS,
    PROMPT_TEMPLATE,
    Condition,
    assemble_prompt,
)
from harness.runner_support import Transcript, UnfundedAdapter
from harness.symbol_check import check_symbols


class TestConditionSymmetry:
    """Conditions differ only in information, never in framing."""

    def test_all_seven_conditions_defined(self):
        """The pre-registered matrix is complete."""
        assert set(CONDITIONS) == set(Condition)

    def test_single_prompt_template(self):
        """One template, two slots — framing cannot vary by condition."""
        assert PROMPT_TEMPLATE.count("{task}") == 1
        assert PROMPT_TEMPLATE.count("{context}") == 1

    def test_prompt_is_identical_when_context_is_identical(self):
        """The assembled prompt depends only on task and context."""
        a = assemble_prompt("Do the thing.", "ctx")
        b = assemble_prompt("Do the thing.", "ctx")
        assert a == b

    def test_stale_condition_only_differs_by_version_offset(self):
        """Stale vs full MIRI: same documents, shifted version — no other
        switch may differ (the harm condition isolates staleness)."""
        full = CONDITIONS[Condition.FULL_MIRI]
        stale = CONDITIONS[Condition.STALE_MIRI]
        assert full.metadata_documents == stale.metadata_documents
        assert full.convention_disclosed == stale.convention_disclosed
        assert stale.metadata_version_offset == -1

    def test_organic_condition_only_differs_by_disclosure(self):
        """Organic vs full MIRI: same information, undisclosed convention."""
        full = CONDITIONS[Condition.FULL_MIRI]
        organic = CONDITIONS[Condition.ORGANIC_DISCOVERY]
        assert full.metadata_documents == organic.metadata_documents
        assert full.metadata_version_offset == organic.metadata_version_offset
        assert organic.convention_disclosed is False


class TestSymbolCheck:
    """The hallucinated-symbol metric on real and fake references."""

    def test_real_symbols_pass(self):
        """Existing attributes of a real package are not hallucinations."""
        code = "import json\nprint(json.dumps({}))\n"
        report = check_symbols(code, "json")
        assert "json.dumps" in report.referenced
        assert report.hallucinated == ()
        assert report.hallucination_rate == 0.0

    def test_fabricated_symbols_are_caught(self):
        """A nonexistent attribute is flagged."""
        code = "import json\njson.dumps_pretty({})\n"
        report = check_symbols(code, "json")
        assert "json.dumps_pretty" in report.hallucinated
        assert report.hallucination_rate > 0.0

    def test_from_import_members_are_resolved(self):
        """from-imports are checked at their dotted origin."""
        code = "from json import dumps, no_such_member\n"
        report = check_symbols(code, "json")
        assert "json.no_such_member" in report.hallucinated
        assert "json.dumps" in report.referenced

    def test_aliases_are_followed(self):
        """import-as aliases root the attribute chains."""
        code = "import json as j\nj.phantom_loads('{}')\n"
        report = check_symbols(code, "json")
        assert "json.phantom_loads" in report.hallucinated

    def test_unrelated_code_is_ignored(self):
        """Symbols on other packages are out of scope for this package."""
        code = "import os\nos.no_such_thing()\n"
        report = check_symbols(code, "json")
        assert report.referenced == ()


class TestIntegrity:
    """The invalid pilot's failure modes are structurally impossible."""

    def test_unfunded_adapter_refuses(self):
        """No results can exist before the run is authorized."""
        from pathlib import Path

        with pytest.raises(NotImplementedError, match="preregistration"):
            UnfundedAdapter().run("prompt", Path("."), seed=0)

    def test_api_mode_cannot_be_invented(self):
        """api_mode accepts only real or replay — no 'simulated'."""
        with pytest.raises(ValueError):
            Transcript(api_mode="simulated")
