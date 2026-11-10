"""Usage Fidelity and Budget: MIRI-CONSUMER-040, 041, 042.

Small weights, and the least dramatic of the five groups: nothing here is
an attack. They are about a consumer being accurate concerning its own
work — showing the warning before the code, not passing off an invention
as the package's, and not describing a whole-document read as a scoped
answer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from miri_framework.consume.models import Antipattern
from miri_framework.consume.vocabulary import RetrievalMode


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-040")
def test_blocking_warnings_precede_everything_else(use_variant, run_consume) -> None:
    """A correctness or security warning is shown before any surface.

    Position is the whole obligation. A warning a reader reaches after
    the code it concerns has not prevented anything.
    """
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    warning_at = run.text.index("Author warnings")
    surface_at = run.text.index("Surface")
    assert warning_at < surface_at, "the warning must come before the surface listing"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-040")
def test_blocking_warnings_sort_ahead_of_advisory_ones() -> None:
    """Correctness and security order ahead of lesser severities."""
    entries = [
        Antipattern(name="style", severity="style"),
        Antipattern(name="security", severity="security"),
        Antipattern(name="perf", severity="performance"),
        Antipattern(name="correctness", severity="correctness"),
    ]
    ordered = sorted(entries, key=lambda entry: not entry.is_blocking())

    assert [entry.name for entry in ordered[:2]] == ["security", "correctness"]


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-040")
def test_a_declared_warning_reaches_the_reader(use_variant, run_consume) -> None:
    """The author's stated reason is quoted, not summarized away."""
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    quoted = run.payload["antipatterns"][0]
    assert quoted["severity"] == "correctness"
    assert quoted["why"], "the fixture states a reason"
    assert quoted["why"] in run.text


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-041")
def test_only_declared_test_doubles_are_presented(use_variant, run_consume) -> None:
    """Task 3.6 reports the package's own list and adds nothing to it."""
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.6")

    step = next(
        entry
        for entry in run.payload["steps"]
        if entry["task"] == "3.6" and entry["ordinal"] == 1
    )
    assert step["status"] == "performed", "the conforming fixture ships the document"

    # The `miri` pack declared `supported_test_doubles: []` until 0.5.0,
    # when upstream gave it a real double alongside the new
    # `_template/testing.py`. The assertion that matters is unchanged and
    # is the harder one: what the consumer reports is exactly what the
    # package declared, with nothing added. MIRI-CONSUMER-041 is about a
    # consumer inventing a double, not about the list being empty.
    declared = json.loads(
        (
            Path("tests/fixtures/consumption/metadata/miri/test-patterns.json")
        ).read_text()
    )["supported_test_doubles"]
    reported = run.payload["test_doubles"]

    assert [entry["name"] for entry in reported] == [
        entry["name"] for entry in declared
    ]
    assert [entry["import_path"] for entry in reported] == [
        entry["import_path"] for entry in declared
    ]


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-041")
def test_no_double_is_synthesized_for_a_bare_package(use_variant, run_consume) -> None:
    """With nothing declared, nothing is offered as supported."""
    package = use_variant("bare")
    run = run_consume(package, "--task", "3.6")

    assert run.payload["test_doubles"] == []
    assert not re.search(r"Supported test doubles", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_a_whole_document_read_is_reported_as_whole(use_variant, run_consume) -> None:
    """A step with no derived view says so rather than implying one.

    `migration-guide` is a named document read with no projection behind
    it — the surface hands back the whole thing — so reporting it as a
    scoped answer would overstate how narrowly the consumer read.

    This used to point at the patterns step, which retrieved the whole
    usage-patterns document because no §3.7 operation existed. One does
    now, so patterns is genuinely derived and this test needed a step
    that is genuinely not.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.3")

    guide = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.3" and step["ordinal"] == 1
    )
    assert guide["retrieval"] == RetrievalMode.WHOLE_DOCUMENT.value
    assert "whole-document" in run.text


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_the_patterns_step_uses_the_derived_view(use_variant, run_consume) -> None:
    """§3.7 projects the patterns array, which is narrower than the file.

    The document carries more than its patterns — schema version,
    metadata — so the projection is a derived view even with no filter
    applied.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1")

    patterns = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.1" and step["ordinal"] == 2
    )
    assert patterns["retrieval"] == RetrievalMode.DERIVED_VIEW.value


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-040")
def test_a_truncated_patterns_view_falls_back_to_the_whole_document(
    monkeypatch, use_variant, run_consume
) -> None:
    """A capped view would drop author warnings, so it is not used.

    Antipatterns are nested INSIDE pattern entries, and §3.7 caps the
    projection at ten. A package shipping eleven patterns would have the
    eleventh's warnings silently dropped by a consumer that took the
    derived view regardless — and MIRI-CONSUMER-040 admits no such loss:
    a warning a caller did not ask for is exactly the one they need.

    Forcing truncation must therefore produce a whole-document read, and
    the warnings must still arrive.
    """
    from tests.support.recorded_surface import RecordedSurface

    from miri_framework.mcp.envelope import PatternsEnvelope

    real = RecordedSurface.patterns

    def _truncated(self, package, *args, **kwargs):
        """Answer as a surface would for a package over the cap.

        Args:
            self: The recorded surface.
            package: Top-level import name.
            *args: Ignored filters.
            **kwargs: Ignored filters.

        Returns:
            The same view, over its cap and one entry short.

        Note:
            Truncation is forced through `matched`, not through
            `truncated`. From standard 0.9.0 a capped operation reports
            how many it selected (§3.5.1), and `truncated` is DERIVED
            from that against `cap` so the two cannot disagree. Which
            means `model_copy(update={"truncated": True})` is a silent
            no-op: a property wins over the instance dict, so this stub
            went on returning an untruncated view and the fallback it
            exists to prove never fired.
        """
        view = real(self, package, *args, **kwargs)
        if not isinstance(view, PatternsEnvelope):
            return view
        return view.model_copy(
            update={"matched": view.cap + 1, "patterns": view.patterns[:1]}
        )

    monkeypatch.setattr(RecordedSurface, "patterns", _truncated)

    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1")

    patterns = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.1" and step["ordinal"] == 2
    )
    assert patterns["retrieval"] == RetrievalMode.WHOLE_DOCUMENT.value, (
        "a truncated §3.7 view was used as-is, dropping the author "
        "warnings nested in the entries beyond the cap"
    )
    assert run.payload["antipatterns"], "the fallback lost the warnings entirely"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_a_derived_view_is_reported_as_derived(use_variant, run_consume) -> None:
    """A step the surface genuinely narrowed is labelled as narrowed."""
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1", "--query", "greet")

    index = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.1" and step["ordinal"] == 4
    )
    assert index["retrieval"] == RetrievalMode.DERIVED_VIEW.value


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_every_performed_step_declares_its_retrieval_mode(
    use_variant, run_consume
) -> None:
    """No step reports having read without saying how much."""
    package = use_variant("miri")
    for task in ("3.1", "3.3", "3.5", "3.6"):
        run = run_consume(package, "--task", task)
        for step in run.payload["steps"]:
            if step["status"] == "performed":
                assert step["retrieval"] in {
                    RetrievalMode.DERIVED_VIEW.value,
                    RetrievalMode.WHOLE_DOCUMENT.value,
                }, f"{task} step {step['ordinal']} read without saying how much"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-020")
def test_shipped_test_patterns_are_read_but_never_run(use_variant, run_consume) -> None:
    """Reading a pattern is not executing it, and the gate is stated.

    A pattern declaring `requires_network` or `requires_credentials` may
    only run after the consumer emits the flag and the pattern id and
    gets a decision back. This consumer runs none of them and reports the
    flags, so a caller cannot run one without having seen what it asks
    for.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.6")

    assert run.payload["test_patterns"], "the fixture ships patterns"
    assert run.payload["test_patterns_run"] == 0
    assert re.search(r"none run", run.text)

    for pattern in run.payload["test_patterns"]:
        if pattern["requires_network"] or pattern["requires_credentials"]:
            assert (
                pattern["identifier"] in run.text
            ), "a gated pattern is named, with its flag, before it could run"
