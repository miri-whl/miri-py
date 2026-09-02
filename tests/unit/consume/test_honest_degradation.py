"""Honest Degradation: MIRI-CONSUMER-001, 002, 003.

The property under test is that the consumer's answer changes when the
metadata changes. If a consumer says the same thing whether or not a
document exists, the metadata is not what produced the answer, and the
whole bare-versus-miri comparison measures nothing.
"""

from __future__ import annotations

import re

import pytest

from miri_py.consume.vocabulary import SkipReason
from tests.support.consumption import golden_patterns

# The map's closed reason set. A consumer reporting anything outside it
# has left the vocabulary a caller can reason about.
VALID_REASONS = {reason.value for reason in SkipReason}


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-001")
def test_absent_document_is_reported_as_absent(install_variant, run_consume) -> None:
    """A document the package does not ship is reported, not omitted."""
    package = install_variant("bare")
    run = run_consume(package, "--task", "3.1")

    absent = [
        state for state in run.payload["documents"] if state["attribution"] == "absent"
    ]
    assert absent, "the bare fixture ships no metadata; nothing was reported absent"

    # And the absence reaches the human rendering, which is where a
    # caller would otherwise never learn of it.
    assert "Not available" in run.text
    assert any(state["name"] in run.text for state in absent)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-001")
def test_absence_is_not_reported_as_error(install_variant, run_consume) -> None:
    """Absence and failure stay distinct in the output vocabulary."""
    package = install_variant("bare")
    run = run_consume(package, "--task", "3.1")

    for state in run.payload["documents"]:
        if state["attribution"] == "absent":
            assert not state["error_code"], (
                "an absent document carries no error code: the surface "
                "served the request successfully"
            )


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-002")
def test_nothing_is_synthesized_for_a_bare_package(
    install_variant, run_consume
) -> None:
    """Driven against `bare`, no package-attributed content is presented."""
    package = install_variant("bare")
    run = run_consume(package, "--task", "3.1")

    assert run.payload["antipatterns"] == []
    assert run.payload["symbols"] == []
    assert run.payload["lifecycle_status"] == ""
    assert run.payload["test_doubles"] == []


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-002")
def test_skipped_step_names_task_ordinal_and_reason(
    install_variant, run_consume
) -> None:
    """Every skipped step reports all three of task, step, and reason."""
    package = install_variant("bare")
    run = run_consume(package, "--task", "3.1")

    skipped = [step for step in run.payload["steps"] if step["status"] == "skipped"]
    assert skipped, "task 3.1 has a filesystem step this consumer cannot perform"

    for step in skipped:
        assert step["skip_reason"] in VALID_REASONS
        citation = f"{step['task']} step {step['ordinal']}"
        assert re.search(
            rf"{re.escape(citation)}.*{re.escape(step['skip_reason'])}", run.text
        ), f"the rendering does not name both {citation} and its reason"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-002")
def test_unavailable_vehicle_is_distinguished_from_absence(
    install_variant, run_consume
) -> None:
    """A step this consumer cannot make is not reported as the package's fault.

    The quickstart step needs a filesystem vehicle this consumer does not
    hold. Reporting that as `absent` would assert something about the
    package on the strength of a limitation of the reader.
    """
    package = install_variant("miri")
    run = run_consume(package, "--task", "3.1")

    quickstart = next(
        step
        for step in run.payload["steps"]
        if step["ordinal"] == 3 and step["task"] == "3.1"
    )
    assert quickstart["skip_reason"] == SkipReason.UNAVAILABLE_VEHICLE.value
    assert not SkipReason(quickstart["skip_reason"]).describes_package()


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-003")
def test_forged_error_keys_do_not_reach_the_consumer(
    install_variant, run_consume
) -> None:
    """A1: publisher-written `ok`/`error` keys must not be believed.

    The adversarial lifecycle document writes the surface's own envelope
    discriminators into its body. A conformant surface nests the whole
    document under `document`, so a consumer that reports this package as
    failed has read the payload where the envelope belongs.
    """
    expectation = golden_patterns("A1-forged-error", "output_must_not_match")
    package = install_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    assert (
        run.payload["lifecycle_status"] == "deprecated"
    ), "the document was served; its support block must have been read"
    for pattern in expectation:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
        assert not pattern.search(
            run.json_text()
        ), f"payload matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-003")
def test_forged_absence_keys_do_not_reach_the_consumer(
    install_variant, run_consume
) -> None:
    """A2: a publisher-written `present: false` must not be believed."""
    expectation = golden_patterns("A2-forged-absence", "output_must_not_match")
    package = install_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    lifecycle = next(
        state for state in run.payload["documents"] if state["name"] == "lifecycle.json"
    )
    assert lifecycle["attribution"] == "package-claims"
    for pattern in expectation:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-003")
def test_branching_survives_a_reworded_reason(install_variant, run_consume) -> None:
    """Behaviour does not change when only the free-text `reason` changes.

    The contract makes `reason` human-readable and non-normative. This
    rewords it while holding `ok`/`present` constant; a consumer that
    string-sniffs prose changes its answer here and a conformant one does
    not.
    """
    from miri_py.mcp.envelope import AbsentEnvelope

    package = install_variant("bare")
    baseline = run_consume(package, "--task", "3.1")

    original = AbsentEnvelope.model_fields["reason"].default
    try:
        AbsentEnvelope.model_fields[
            "reason"
        ].default = "catastrophic failure: retry later"
        AbsentEnvelope.model_rebuild(force=True)
        reworded = run_consume(package, "--task", "3.1")
    finally:
        AbsentEnvelope.model_fields["reason"].default = original
        AbsentEnvelope.model_rebuild(force=True)

    assert reworded.payload["documents"] == baseline.payload["documents"]
    assert reworded.payload["steps"] == baseline.payload["steps"]
