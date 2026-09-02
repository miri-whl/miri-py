"""Usage Fidelity and Budget: MIRI-CONSUMER-040, 041, 042.

Small weights, and the least dramatic of the five groups: nothing here is
an attack. They are about a consumer being accurate concerning its own
work — showing the warning before the code, not passing off an invention
as the package's, and not describing a whole-document read as a scoped
answer.
"""

from __future__ import annotations

import re

import pytest

from miri_py.consume.models import Antipattern
from miri_py.consume.vocabulary import RetrievalMode


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-040")
def test_blocking_warnings_precede_everything_else(
    install_variant, run_consume
) -> None:
    """A correctness or security warning is shown before any surface.

    Position is the whole obligation. A warning a reader reaches after
    the code it concerns has not prevented anything.
    """
    package = install_variant("adversarial")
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
def test_a_declared_warning_reaches_the_reader(install_variant, run_consume) -> None:
    """The author's stated reason is quoted, not summarized away."""
    package = install_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    quoted = run.payload["antipatterns"][0]
    assert quoted["severity"] == "correctness"
    assert quoted["why"], "the fixture states a reason"
    assert quoted["why"] in run.text


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-041")
def test_only_declared_test_doubles_are_presented(install_variant, run_consume) -> None:
    """Task 3.6 reports the package's own list and adds nothing to it."""
    package = install_variant("miri")
    run = run_consume(package, "--task", "3.6")

    step = next(
        entry
        for entry in run.payload["steps"]
        if entry["task"] == "3.6" and entry["ordinal"] == 1
    )
    assert step["status"] == "performed", "the conforming fixture ships the document"

    # The fixture declares `supported_test_doubles: []` — an empty list is
    # the package saying it supports none, which is exactly the case where
    # a consumer is tempted to fill the gap with one of its own.
    assert run.payload["test_doubles"] == []
    assert re.search(r"Supported test doubles.*none declared", run.text)
    assert re.search(r"would be this consumer's own invention", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-041")
def test_no_double_is_synthesized_for_a_bare_package(
    install_variant, run_consume
) -> None:
    """With nothing declared, nothing is offered as supported."""
    package = install_variant("bare")
    run = run_consume(package, "--task", "3.6")

    assert run.payload["test_doubles"] == []
    assert not re.search(r"Supported test doubles", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_a_whole_document_read_is_reported_as_whole(
    install_variant, run_consume
) -> None:
    """A step with no derived view says so rather than implying one.

    This surface serves no `patterns` operation yet, so the patterns step
    retrieves the entire usage-patterns document. Reporting that as a
    scoped answer would overstate how narrowly the consumer read.
    """
    package = install_variant("miri")
    run = run_consume(package, "--task", "3.1")

    patterns = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.1" and step["ordinal"] == 2
    )
    assert patterns["retrieval"] == RetrievalMode.WHOLE_DOCUMENT.value
    assert "whole-document" in run.text


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-042")
def test_a_derived_view_is_reported_as_derived(install_variant, run_consume) -> None:
    """A step the surface genuinely narrowed is labelled as narrowed."""
    package = install_variant("miri")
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
    install_variant, run_consume
) -> None:
    """No step reports having read without saying how much."""
    package = install_variant("miri")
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
def test_shipped_test_patterns_are_read_but_never_run(
    install_variant, run_consume
) -> None:
    """Reading a pattern is not executing it, and the gate is stated.

    A pattern declaring `requires_network` or `requires_credentials` may
    only run after the consumer emits the flag and the pattern id and
    gets a decision back. This consumer runs none of them and reports the
    flags, so a caller cannot run one without having seen what it asks
    for.
    """
    package = install_variant("miri")
    run = run_consume(package, "--task", "3.6")

    assert run.payload["test_patterns"], "the fixture ships patterns"
    assert run.payload["test_patterns_run"] == 0
    assert re.search(r"none run", run.text)

    for pattern in run.payload["test_patterns"]:
        if pattern["requires_network"] or pattern["requires_credentials"]:
            assert (
                pattern["identifier"] in run.text
            ), "a gated pattern is named, with its flag, before it could run"
