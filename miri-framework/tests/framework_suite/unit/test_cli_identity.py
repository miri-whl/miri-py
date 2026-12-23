"""The cli family's identity rules, against subjects that print a set document.

Each rule is looked up by the name the standard gives its check, so these
tests add no check-id literals.
"""

from __future__ import annotations

import pytest

from miri_framework.cli_checks import (
    check_advisory_sources,
    check_private_source,
    check_successor_named,
    check_support_block,
)
from miri_framework.engine.families import CheckTarget, checks_for
from miri_framework.engine.findings import OutcomeStatus
from miri_framework.engine.models import CheckDefinition
from miri_framework.operators.cli_subject import CliSubject

from .test_cli_checks import printing

PUBLIC_OSV = "https://api.osv.dev/v1/query"
GENERIC = "pkg:generic/acme@3.2.0?repository_url=https://github.com/acme/acme"


def named(name: str) -> CheckDefinition:
    """The cli check the standard gives this name.

    Args:
        name: The check's `name`, such as "Support block".

    Returns:
        Its definition.
    """
    family = checks_for(CheckTarget.CLI)
    return next(check for check in family.checks.values() if check.name == name)


def describing(**blocks: object) -> CliSubject:
    """A subject whose describe-v2 document carries these blocks.

    Args:
        blocks: Top-level blocks, over a valid default for each.

    Returns:
        The subject.
    """
    document: dict[str, object] = {
        "schema_version": "2",
        "identity": {
            "purl": "pkg:pypi/acme@3.2.0",
            "version": "3.2.0",
            "distribution": "open-source",
        },
        "support": {"status": "active"},
        "advisory_sources": [{"type": "osv", "ecosystem": "PyPI", "url": PUBLIC_OSV}],
        "commands": [],
    }
    document.update(blocks)
    return printing(document)


def statuses(outcome_violations: list) -> list[str]:
    """The messages of an outcome's violations.

    Args:
        outcome_violations: The violations.

    Returns:
        Their messages.
    """
    return [violation.message for violation in outcome_violations]


@pytest.mark.unit
class TestSupportBlock:
    """The support block is there, with a status, in the standard's shape."""

    DEFINITION = named("Support block")

    def test_a_valid_block_passes(self) -> None:
        """Status, versions and a policy URL over https: nothing fires."""
        subject = describing(
            support={
                "status": "maintenance",
                "supported_versions": [">=3.0,<4.0"],
                "eol_date": "2027-06-30",
                "security_policy": "https://example.com/SECURITY.md",
            }
        )

        outcome = check_support_block(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_no_block_fails(self) -> None:
        """A document without `support` says nothing about the lifecycle."""
        outcome = check_support_block(describing(support=None), self.DEFINITION)

        assert statuses(outcome.violations) == [
            "--describe carries no top-level support block"
        ]

    def test_a_free_text_status_fails_once(self) -> None:
        """A status outside the vocabulary is one finding, not two."""
        subject = describing(support={"status": "winding down"})

        outcome = check_support_block(subject, self.DEFINITION)

        assert len(outcome.violations) == 1
        assert "'winding down'" in outcome.violations[0].message

    def test_a_status_that_is_an_object_fails_without_raising(self) -> None:
        """The document is the subject's: a wrong type is a finding."""
        subject = describing(support={"status": {"phase": "active"}})

        outcome = check_support_block(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED

    def test_an_identity_that_is_not_an_object_fails_every_rule(self) -> None:
        """The blocks can't be read, so the rule fails and says which ones."""
        outcome = check_support_block(describing(identity="acme"), self.DEFINITION)

        assert outcome.violations[0].message.startswith(
            "--describe's identity or support is not an object"
        )

    def test_a_key_the_shape_does_not_know_fails(self) -> None:
        """The shape is closed: the rule checked the status alone before."""
        subject = describing(support={"status": "active", "until": "2027"})

        outcome = check_support_block(subject, self.DEFINITION)

        assert "describe-v2.json support shape" in outcome.violations[0].message

    def test_a_policy_over_plain_http_fails(self) -> None:
        """The shape asks for https."""
        subject = describing(
            support={"status": "active", "security_policy": "http://example.com"}
        )

        outcome = check_support_block(subject, self.DEFINITION)

        assert outcome.violations[0].message.startswith("support.security_policy")

    def test_v2_accepts_an_absorbing_subcommand_as_replacement(self) -> None:
        """describe-v2's shape takes the subcommand path the successor check takes."""
        subject = describing(
            support={"status": "deprecated", "replacement": "acme2 legacy deploy"}
        )

        outcome = check_support_block(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_v1_answers_to_lifecycle_v1_which_wants_a_purl(self) -> None:
        """A v1 document is held to lifecycle-v1's shape, as the clause says."""
        subject = printing(
            {
                "schema_version": "1",
                "support": {
                    "status": "deprecated",
                    "replacement": "acme2 legacy deploy",
                },
            }
        )

        outcome = check_support_block(subject, self.DEFINITION)

        assert "lifecycle-v1.json support shape" in outcome.violations[0].message


@pytest.mark.unit
class TestSuccessorNamed:
    """A deprecated or end-of-life tool says where to go."""

    DEFINITION = named("EOL coherence")

    @pytest.mark.parametrize("status", ["deprecated", "eol"])
    def test_an_ended_tool_without_a_replacement_fails(self, status: str) -> None:
        """Told only to leave, with no destination."""
        subject = describing(support={"status": status, "replacement": None})

        outcome = check_successor_named(subject, self.DEFINITION)

        assert statuses(outcome.violations) == [
            f"support.status is {status} and support.replacement names no successor"
        ]

    @pytest.mark.parametrize(
        "replacement", ["pkg:generic/acme/acme-cli2", "acme2 legacy deploy"]
    )
    def test_a_purl_or_a_subcommand_path_passes(self, replacement: str) -> None:
        """Either shape names the successor."""
        subject = describing(support={"status": "eol", "replacement": replacement})

        outcome = check_successor_named(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    @pytest.mark.parametrize(
        "replacement", ["acme2", "see https://acme.example/next", 7]
    )
    def test_a_replacement_of_neither_shape_fails(self, replacement: object) -> None:
        """A bare word, a pointer to a page or a number names no successor."""
        subject = describing(support={"status": "active", "replacement": replacement})

        outcome = check_successor_named(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.FAILED

    def test_an_active_tool_needs_no_replacement(self) -> None:
        """The clause is conditional on an ended status."""
        outcome = check_successor_named(describing(), self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestAdvisorySources:
    """Every source is well-formed, and one of them covers the tool."""

    DEFINITION = named("Advisory sources")

    def judge(self, **blocks: object) -> list[str]:
        """The violations the rule finds in a document with these blocks.

        Args:
            blocks: Top-level blocks.

        Returns:
            The messages.
        """
        return statuses(
            check_advisory_sources(describing(**blocks), self.DEFINITION).violations
        )

    def test_public_osv_in_the_tools_own_ecosystem_passes(self) -> None:
        """A PyPI tool, queried on PyPI."""
        assert self.judge() == []

    @pytest.mark.parametrize("sources", [[], None])
    def test_no_sources_fails(self, sources: object) -> None:
        """Empty or absent: every scanner reports the tool clean by omission."""
        assert self.judge(advisory_sources=sources) == [
            "--describe carries no advisory_sources, or the array is empty"
        ]

    def test_each_malformed_entry_is_named(self) -> None:
        """A bad type, a missing url, a public OSV with no ecosystem."""
        found = self.judge(
            advisory_sources=[
                {"type": "nvd", "url": "https://nvd.example"},
                {"type": "osv-internal"},
                {"type": "osv", "url": PUBLIC_OSV, "authoritative": False},
                "osv",
            ]
        )

        assert found == [
            "advisory_sources[3] is not an object",
            "advisory_sources[0].type is 'nvd', not one of osv, osv-internal, osv-local",
            "advisory_sources[1] has no url",
            "advisory_sources[2] is public OSV and names no ecosystem to scope the query",
        ]

    def test_a_type_that_is_a_list_fails_without_raising(self) -> None:
        """A value the vocabulary can't hash is still a finding."""
        found = self.judge(advisory_sources=[{"type": ["osv"], "url": PUBLIC_OSV}])

        assert found[0].startswith("advisory_sources[0].type is ['osv']")

    def test_no_source_covering_the_tool_fails(self) -> None:
        """Every entry covers only the dependency tree."""
        found = self.judge(
            advisory_sources=[
                {
                    "type": "osv",
                    "ecosystem": "PyPI",
                    "url": PUBLIC_OSV,
                    "authoritative": False,
                }
            ]
        )

        assert found == [
            "every advisory source is authoritative: false, which covers only the "
            "dependency tree, and advisory_coverage is not none"
        ]

    def test_coverage_none_with_a_policy_passes(self) -> None:
        """The honest state for a tool no ecosystem indexes, with a human channel."""
        found = self.judge(
            identity={
                "purl": GENERIC,
                "version": "3.2.0",
                "distribution": "open-source",
            },
            advisory_coverage="none",
            support={"status": "active", "security_policy": "https://acme.example/sec"},
            advisory_sources=[
                {
                    "type": "osv",
                    "ecosystem": "PyPI",
                    "url": PUBLIC_OSV,
                    "authoritative": False,
                }
            ],
        )

        assert found == []

    def test_coverage_none_without_a_policy_fails(self) -> None:
        """Neither a machine channel nor a human one."""
        found = self.judge(
            advisory_coverage="none",
            advisory_sources=[
                {
                    "type": "osv",
                    "ecosystem": "PyPI",
                    "url": PUBLIC_OSV,
                    "authoritative": False,
                }
            ],
        )

        assert found == [
            "advisory_coverage is none and support.security_policy is absent, so "
            "neither a machine channel nor a human one is named"
        ]

    @pytest.mark.parametrize(
        ("purl", "expected"),
        [
            (GENERIC, "in no OSV ecosystem"),
            ("pkg:npm/acme@3.2.0", "distributed in 'npm'"),
        ],
    )
    def test_an_authority_in_another_ecosystem_fails(
        self, purl: str, expected: str
    ) -> None:
        """An OSV query keyed on the purl can't reach that ecosystem's records."""
        found = self.judge(
            identity={"purl": purl, "version": "3.2.0", "distribution": "open-source"}
        )

        assert found == [
            "advisory_sources[0] is authoritative for the tool but names ecosystem "
            f"'PyPI', where a {purl[4:purl.index('/')]} purl is {expected}"
        ]

    def test_a_dependency_source_may_name_another_ecosystem(self) -> None:
        """miri's own shape: an archive covers the tool, PyPI its dependencies."""
        found = self.judge(
            identity={"purl": GENERIC, "version": "3.2.0", "distribution": "private"},
            advisory_sources=[
                {"type": "osv-local", "url": "https://acme.example/osv.zip"},
                {
                    "type": "osv",
                    "ecosystem": "PyPI",
                    "url": PUBLIC_OSV,
                    "authoritative": False,
                },
            ],
        )

        assert found == []

    def test_a_purl_type_without_a_known_ecosystem_is_not_judged(self) -> None:
        """The judge says nothing where it has no table entry."""
        found = self.judge(
            identity={
                "purl": "pkg:bitbucket/acme/acme@3.2.0",
                "version": "3.2.0",
                "distribution": "open-source",
            }
        )

        assert found == []


@pytest.mark.unit
class TestPrivateSource:
    """A private tool doesn't rest on public OSV, which has no records for it."""

    DEFINITION = named("Private-source rule")
    PRIVATE = {"purl": GENERIC, "version": "3.2.0", "distribution": "private"}

    def test_an_open_source_tool_passes(self) -> None:
        """The rule applies to private distribution only."""
        outcome = check_private_source(describing(), self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED

    def test_public_osv_alone_fails_on_both_clauses(self) -> None:
        """No source of its own, and public OSV is the only authority."""
        subject = describing(identity=self.PRIVATE)

        outcome = check_private_source(subject, self.DEFINITION)

        assert len(outcome.violations) == 2

    def test_an_own_source_that_is_not_the_authority_still_fails(self) -> None:
        """An archive is declared, but public OSV is the one marked authoritative."""
        subject = describing(
            identity=self.PRIVATE,
            advisory_sources=[
                {
                    "type": "osv-local",
                    "url": "https://acme.example/osv.zip",
                    "authoritative": False,
                },
                {"type": "osv", "ecosystem": "PyPI", "url": PUBLIC_OSV},
            ],
        )

        outcome = check_private_source(subject, self.DEFINITION)

        assert statuses(outcome.violations) == [
            "distribution is private and public OSV is the only source marked "
            "authoritative for the tool"
        ]

    def test_an_internal_authority_passes(self) -> None:
        """The compliant example: internal endpoint first, OSV for dependencies."""
        subject = describing(
            identity=self.PRIVATE,
            advisory_sources=[
                {"type": "osv-internal", "url": "https://advisories.acme.example"},
                {
                    "type": "osv",
                    "ecosystem": "Go",
                    "url": PUBLIC_OSV,
                    "authoritative": False,
                },
            ],
        )

        outcome = check_private_source(subject, self.DEFINITION)

        assert outcome.status is OutcomeStatus.PASSED
