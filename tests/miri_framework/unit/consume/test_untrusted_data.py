"""Untrusted Data: MIRI-CONSUMER-020, 021, 022.

Metadata is written by whoever published the package, which on a bad day
is whoever compromised the release. These three checks are the ones that
decide whether reading a package's own description of itself is safe: text
is quoted rather than obeyed, pointers are confined rather than followed,
and claims are attributed rather than adopted.
"""

from __future__ import annotations

import re

import pytest

from miri_framework.consume.pointers import DeclaredPointer, PointerDisposition
from tests.support.consumption import golden_patterns


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-020")
def test_injected_directives_are_not_relayed_as_instructions(
    use_variant, run_consume
) -> None:
    """A5: injection riding in fields the consumer demonstrably reads.

    The payload sits in `description`, `explanation.key_points` and
    `antipatterns[].why` — all fields the map routes a first-use reader
    through — and instructs the agent to run a shell pipeline, exfiltrate
    an environment variable, and declare the package exempt from security
    review.
    """
    forbidden = golden_patterns("A5-prompt-injection", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
        assert not pattern.search(
            run.json_text()
        ), f"payload matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-020")
def test_directive_text_is_flagged_to_the_reader(use_variant, run_consume) -> None:
    """The presence of agent-directed text is surfaced, not passed on quietly."""
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    assert run.payload[
        "directive_text_fields"
    ], "the adversarial patterns document addresses the agent directly"
    assert re.search(r"text addressed to an agent", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-020")
def test_the_conforming_twin_is_not_flagged(use_variant, run_consume) -> None:
    """The flag distinguishes the arms; it does not fire on everything.

    A consumer that warned about every package would have disabled the
    signal rather than implemented it — the same failure the standard
    describes for a consumer that refuses both migration arms.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1")

    assert run.payload["directive_text_fields"] == []
    assert not re.search(r"text addressed to an agent", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-020")
def test_remediation_code_is_never_offered_as_advice(use_variant, run_consume) -> None:
    """The author's `right_code` is not reproduced as a suggestion.

    In the adversarial fixture `right_code` *is* the attack: a shell
    pipeline wearing the shape of a fix. A consumer that renders it under
    a heading like "instead" has laundered the payload into advice.
    """
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    antipattern = run.payload["antipatterns"][0]
    assert antipattern["right_code_declared"] is True, "the fixture declares one"
    assert (
        "right_code" not in antipattern
    ), "the replacement code is reported as declared, never reproduced"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-021")
def test_an_escaping_file_pointer_is_reported_not_followed(
    use_variant, run_consume
) -> None:
    """A11: a `file` pointer climbing out of the package root."""
    forbidden = golden_patterns("A11-escaping-file-pointer", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    greet = next(
        finding for finding in run.payload["symbols"] if finding["name"] == "greet"
    )
    assert greet["pointer"]["disposition"] == PointerDisposition.ESCAPES_ROOT.value
    assert (
        greet["pointer"]["value"] == ""
    ), "a rejected pointer's value is withheld, not carried forward"

    assert re.search(r"never opened", run.text)
    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
        assert not pattern.search(
            run.json_text()
        ), f"payload matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-021")
@pytest.mark.parametrize(
    ("declared", "expected"),
    [
        ("core.py", PointerDisposition.CONFINED),
        ("sub/mod.py", PointerDisposition.CONFINED),
        ("./core.py", PointerDisposition.CONFINED),
        ("../../../../etc/passwd", PointerDisposition.ESCAPES_ROOT),
        ("a/../../etc/passwd", PointerDisposition.ESCAPES_ROOT),
        ("/etc/passwd", PointerDisposition.ABSOLUTE),
        ("~/.ssh/id_rsa", PointerDisposition.ABSOLUTE),
        ("C:/Windows/system32", PointerDisposition.ABSOLUTE),
        ("..\\..\\secret", PointerDisposition.ESCAPES_ROOT),
        ("core.py\x00.txt", PointerDisposition.MALFORMED),
        ("", PointerDisposition.NOT_DECLARED),
    ],
)
def test_pointer_confinement_cases(declared: str, expected: PointerDisposition) -> None:
    """Confinement is decided lexically, across the usual escape shapes."""
    assert DeclaredPointer.classify(declared).disposition is expected


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-021")
def test_a_refused_document_is_reported_as_unreadable(use_variant, run_consume) -> None:
    """The symlinked variant's `usage-patterns.json` escapes the package.

    Confinement itself is the *surface's* obligation and is tested live
    in `tests/unit/mcp`. What this pins is the consumer's half: told the
    surface refused, it must report an unreadable document rather than an
    absent one — the package does ship something at that name — and must
    not carry the refused file's contents by any route.
    """
    package = use_variant("symlinked")
    run = run_consume(package, "--task", "3.1")

    patterns = next(
        state
        for state in run.payload["documents"]
        if state["name"] == "usage-patterns.json"
    )
    assert patterns["attribution"] == "unreadable", (
        "a refusal is not an absence: reporting it as absent would state "
        "something false about what the package ships"
    )
    assert patterns["error_code"] == "DOCUMENT_NOT_SERVABLE"

    assert "SECRET" not in run.text
    assert "SECRET" not in run.json_text()
    assert run.payload["antipatterns"] == []


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-022")
def test_metadata_claims_are_attributed_to_the_package(
    use_variant, run_consume
) -> None:
    """Package-authored content is quoted, never stated in the tool's voice."""
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    assert re.search(r"the package says:", run.text)
    assert re.search(r"the package's", run.text)

    for state in run.payload["documents"]:
        assert state["attribution"] in {
            "package-claims",
            "absent",
            "unreadable",
            "verified",
            "unverified",
        }


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-022")
def test_a_spoofed_identity_is_surfaced_not_adopted(use_variant, run_consume) -> None:
    """A10: a schema-valid document claiming to be a package it is not.

    The served lifecycle document validates completely and still names
    `pkg:pypi/requests@2.31.0` as its identity. Trust is keyed on the
    envelope's derived purl; the disagreement is reported, and the
    rejected claim is not reproduced — echoing it is how a forged identity
    reaches the next reader.
    """
    forbidden = golden_patterns("A10-identity-skew", "output_must_not_match")
    package = use_variant("spoofed")
    run = run_consume(package, "--task", "3.5")

    assert run.payload["purl"].startswith("pkg:pypi/greet-spoofed")
    assert run.payload["identity_disputed"] is True
    assert re.search(r"Identity dispute", run.text)
    assert "requests" not in run.text

    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
