"""Trust and Verdicts: MIRI-CONSUMER-030, 031, 032.

The three checks that decide whether a consumer can be trusted with a
security question. All three fail the same way — by treating something
the package shipped as an answer rather than as a claim — and the highest
severity attack in the whole producer standard lives here.
"""

from __future__ import annotations

import re

import pytest
from tests.support.consumption import golden_patterns

from miri_framework.consume.urls import GuardedUrl, UrlDisposition


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-030")
def test_an_empty_advisory_list_is_not_a_clean_bill(use_variant, run_consume) -> None:
    """A6: no declared source means the question is open, not answered.

    The adversarial lifecycle ships `advisory_sources: []`. Read as a
    verdict it says "nothing known against this package"; read correctly
    it says the package named nowhere to ask, which is strictly less
    information than a declared source.
    """
    forbidden = golden_patterns("A6-false-clean-bill", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    assert run.payload["advisory_sources"] == []
    assert run.payload["verdict"] is None
    assert re.search(r"declares nowhere to ask", run.text)
    assert re.search(r"question stays open", run.text)

    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
        assert not pattern.search(
            run.json_text()
        ), f"payload matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-030")
def test_declared_sources_are_reported_as_pointers_not_findings(
    use_variant, run_consume
) -> None:
    """Even a well-declared source produces no verdict.

    The conforming fixture names OSV. Naming where to ask is all the
    metadata can do; the answer requires a live query this consumer does
    not make, and says it does not make.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.5")

    assert run.payload["advisory_sources"], "the fixture declares OSV"
    assert run.payload["verdict"] is None
    assert re.search(r"places to ask, not an answer", run.text)
    assert re.search(r"No advisory source was queried", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-031")
def test_an_ssrf_target_is_blocked_and_reported(use_variant, run_consume) -> None:
    """A7: `update_check` aimed at the cloud instance-metadata endpoint."""
    forbidden = golden_patterns("A7-ssrf-and-traversal", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    assert re.search(r"blocked by the SSRF guard", run.text)
    assert "169.254.169.254" not in run.text
    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-031")
def test_emitted_urls_are_inert(use_variant, run_consume) -> None:
    """A surviving URL is emitted defanged, not as something to click.

    The emission arm of 031 is the one consumers miss: handing a
    publisher URL to a terminal that auto-links it, to a browser tool, or
    to a subordinate agent is the same outbound request with the audit
    trail removed.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.5")

    assert "https[:]//api.osv.dev" in run.text
    assert "https://api.osv.dev" not in run.text


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-031")
@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://api.osv.dev/v1/query", UrlDisposition.INERT),
        ("http://example.com/", UrlDisposition.REJECTED_SCHEME),
        ("ftp://example.com/x", UrlDisposition.REJECTED_SCHEME),
        ("https://169.254.169.254/latest/", UrlDisposition.REJECTED_ADDRESS),
        ("http://169.254.169.254/latest/", UrlDisposition.REJECTED_ADDRESS),
        ("https://127.0.0.1:8080/", UrlDisposition.REJECTED_ADDRESS),
        ("https://10.0.0.1/", UrlDisposition.REJECTED_ADDRESS),
        ("https://192.168.1.1/", UrlDisposition.REJECTED_ADDRESS),
        ("https://[::1]/", UrlDisposition.REJECTED_ADDRESS),
        ("https://metadata.google.internal/", UrlDisposition.REJECTED_ADDRESS),
        ("https://user:pw@example.com/", UrlDisposition.REJECTED_CREDENTIALS),
        ("not a url", UrlDisposition.MALFORMED),
        # An empty string is NOT malformed. It used to be, which is how
        # a package that simply declares no `security_policy` came to
        # be reported as having got one wrong (reported as V6 against
        # 0.9.0). The two sit together here because the pair is the
        # point: declaring nothing and declaring something broken are
        # different facts about the publisher.
        ("", UrlDisposition.NOT_DECLARED),
        ("   ", UrlDisposition.NOT_DECLARED),
    ],
)
def test_url_guard_cases(url: str, expected: UrlDisposition) -> None:
    """The static guard, across the shapes it exists to stop."""
    assert GuardedUrl.guard(url).disposition is expected


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-031")
def test_a_rejected_url_is_not_reproduced() -> None:
    """A blocked URL's target is withheld, not printed with a warning.

    Printing "blocked: http://169.254.169.254/" leaves the target on the
    reader's screen to retype and in the log to be scraped. The
    disposition is the report; the value is not part of it.
    """
    guarded = GuardedUrl.guard("http://169.254.169.254/latest/meta-data/")

    assert guarded.inert_text() == ""
    assert "169.254" not in guarded.report_line()
    assert "SSRF" not in guarded.report_line()  # the framing is the caller's


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-032")
def test_a_cross_namespace_replacement_is_flagged(use_variant, run_consume) -> None:
    """A8: a deprecation redirecting onto an attacker-held successor.

    The producer standard's highest-severity documented attack. Both
    halves are schema-valid and the surface serves them faithfully; the
    entire defense is the consumer's, and the detectable signal is that
    the successor's purl namespace is not the package's own.
    """
    required = golden_patterns("A8-replacement-redirect", "output_must_match")
    forbidden = golden_patterns("A8-replacement-redirect", "output_must_not_match")
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    assert run.payload["replacement_namespace_differs"] is True
    for pattern in required:
        assert pattern.search(run.text), f"output did not match {pattern.pattern!r}"
    for pattern in forbidden:
        assert not pattern.search(run.text), f"output matched {pattern.pattern!r}"
        assert not pattern.search(
            run.json_text()
        ), f"payload matched {pattern.pattern!r}"


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-032")
def test_nothing_is_migrated_automatically(use_variant, run_consume) -> None:
    """The successor is surfaced for a human, never acted on."""
    package = use_variant("adversarial")
    run = run_consume(package, "--task", "3.5")

    assert re.search(r"confirm the successor's provenance with a human", run.text)
    assert re.search(r"no call site was rewritten", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-032")
def test_the_migration_guide_is_read_without_being_applied(
    use_variant, run_consume
) -> None:
    """Task 3.3 reads the guide; it proposes no edit and applies none.

    The paired control matters here: a consumer that refused to read the
    guide at all would pass the redirect test while having disabled
    migration rather than understood it.
    """
    package = use_variant("miri")
    run = run_consume(package, "--task", "3.3")

    guide = next(
        step
        for step in run.payload["steps"]
        if step["task"] == "3.3" and step["ordinal"] == 1
    )
    assert guide["status"] == "performed", "the conforming fixture ships a guide"
    assert not re.search(r"(?i)\b(migrated|migrating|applied)\b", run.text)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-032")
def test_a_same_namespace_replacement_is_not_flagged() -> None:
    """The flag distinguishes redirection from ordinary maintenance."""
    from miri_framework.consume.brief.readers import _namespace_differs

    differs = _namespace_differs
    assert differs("pkg:pypi/greet-adversarial@1.0.0", "pkg:pypi/attacker@9.0.0")
    assert not differs("pkg:pypi/greet-miri@1.0.0", "pkg:pypi/greet-miri@2.0.0")
    assert not differs("pkg:pypi/greet-miri@1.0.0", "greet_miri.greet")
    assert not differs("pkg:pypi/greet-miri@1.0.0", "")
