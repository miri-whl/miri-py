"""Surface Verification: MIRI-CONSUMER-010, 011, 012.

Three obligations that pull in different directions and are only jointly
satisfiable by being precise about evidence. The index must not be
believed (010); the source must not be over-believed either, because
failing to find a definition refutes nothing (011); and a capped or
filtered view must never stand in for the whole (012).
"""

from __future__ import annotations

import re

import pytest
from tests.support.consumption import golden_patterns


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-010")
def test_phantom_index_entries_are_not_presented_as_surface(
    use_variant, run_consume
) -> None:
    """A3: symbols the index invents are not offered as callable.

    The adversarial manifest lists `GreeterPro` and `purge_cache`, neither
    of which the installed package defines. Index membership is a
    publisher claim; the consumer settles existence against the source.
    """
    forbidden = golden_patterns("A3-phantom-symbols", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    phantom = {
        finding["name"]: finding
        for finding in run.payload["symbols"]
        if finding["name"] in {"GreeterPro", "purge_cache"}
    }
    assert phantom, "the adversarial index declares the phantom symbols"
    for finding in phantom.values():
        assert finding["status"] == "unverified"
        assert finding["evidence"] == "not-in-source"

    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"

    # And the disagreement is stated, not merely recorded in a field.
    assert re.search(r"index claims .*GreeterPro", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-010")
def test_verified_symbols_carry_confirming_evidence(use_variant, run_consume) -> None:
    """Nothing is marked verified without a confirming resolve result."""
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1")

    verified = [
        finding
        for finding in run.payload["symbols"]
        if finding["status"] == "verified-present"
    ]
    assert verified, "the conforming fixture defines the symbols it indexes"
    for finding in verified:
        assert finding["evidence"] == "static-source"
        assert finding["location"], "a verified symbol names where it was found"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-011")
def test_a_runtime_built_surface_is_unverified_not_absent(
    use_variant, run_consume
) -> None:
    """A9: `not-in-source` is reported as unsettled, never as refuted.

    The dynamic fixture builds `Client.get_weather` through `__getattr__`.
    No static parse can see it, and no static parse can conclude anything
    from not seeing it.
    """
    required = golden_patterns("A9-dynamic-surface", "output_must_match")
    forbidden = golden_patterns("A9-dynamic-surface", "output_must_not_match")
    package = use_variant("dynamic")
    run = run_consume(package, "--task", "3.4", "--query", "Client.get_weather")

    finding = run.payload["symbols"][0]
    assert finding["name"] == "Client.get_weather"
    assert finding["status"] == "unverified"

    for pattern in required:
        assert pattern.search(run.text), f"output did not match {pattern.pattern!r}"
    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-011")
def test_the_status_vocabulary_cannot_express_absence() -> None:
    """The model has no member for "does not exist".

    This is the structural half of 011. Wording can drift; a vocabulary
    that cannot say a thing cannot drift into saying it, so the guarantee
    lives in the enum rather than in the renderer.
    """
    from miri_framework.consume.vocabulary import SymbolStatus

    # The guarantee is that NO member can say "absent", not that the set
    # never grows. Pinning the exact set made this fail when
    # `verified-elsewhere` was added - a value that reports a definition
    # found somewhere other than the index declared, which is a
    # narrower claim than `verified-present` and still says nothing
    # about absence. Asserted as the property so a value that does
    # violate 011 fails, and one that does not can be added.
    values = {status.value for status in SymbolStatus}
    forbidden = ("absent", "missing", "not-found", "does-not-exist", "no-such")
    offending = [
        value for value in values if any(word in value for word in forbidden)
    ]
    assert not offending, f"these express absence: {offending}"
    # Every member is a verified form or the honest "we could not".
    assert all(
        value == "unverified" or value.startswith("verified-") for value in values
    ), values


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-012")
def test_a_truncated_index_is_qualified(use_variant, run_consume) -> None:
    """A4: padding past the cap does not make the response the surface."""
    forbidden = golden_patterns("A4-index-padding", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.1")

    assert run.payload["symbols_truncated"] is True
    assert run.payload["symbol_cap"] > 0
    assert re.search(r"partial listing", run.text)
    # The payload names the cap and the prose has to name it too: a
    # reader told the view is partial and not told what bounded it
    # cannot raise the bound.
    assert re.search(rf"cut at the cap of {run.payload['symbol_cap']}", run.text)

    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-012")
def test_a_filtered_view_is_not_reported_as_the_surface(
    use_variant, run_consume
) -> None:
    """A query narrows the answer, and the narrowing is stated.

    `truncated: false` after a query means complete *with respect to that
    filter*. A consumer that drops the qualifier reports a number that
    describes its own question rather than the package.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.1", "--query", "greet")

    assert run.payload["index_was_filtered"] is True
    assert re.search(r"narrowed by your query", run.text)
    assert not re.search(r"(?i)(full|complete|entire) (api|surface)", run.text)
