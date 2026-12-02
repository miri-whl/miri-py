"""Telling a producer what to fix first, for any output channel.

This shaping lived inside `pdf_report` and rendered to one surface. The
consequence was measurable: a wheel with no `agent-metadata/` scores 13
MUST failures, and `miri score` printed thirteen rows reading
"✗ fail  lifecycle.json" with no instruction anywhere — while the
definitions carrying `suggested_fix`, and the cascade that reduces those
thirteen to a single root, were already loaded in memory. The remedy
existed and reached only the PDF.

Two jobs live here, and they are separate on purpose:

- `cascade_root` and `first_move` answer "what do I fix first?". Twelve
  of those thirteen failures are children of MIRI-PY-006; a report that
  lists them as thirteen pieces of work is wrong about the size of the
  job, not merely verbose.
- `localize` answers "what does that mean for *my* wheel?", rewriting
  the standard's stranger-package examples into the scored artifact's
  own identity — while refusing to rewrite the one case where doing so
  would assert an API the wheel may not have.

`pdf_report` re-exports the private spellings it used to define, so the
dotted paths its tests reach by stay valid.
"""

from __future__ import annotations

import re
from typing import Final

from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry
from .lint_report import (
    FirstMove,
    FirstMoveGroup,
    LintReport,
    ReportArtifact,
    WireStatus,
)

# The command that regenerates the metadata artifacts the generated-doc
# checks look for — shown up top when those checks fail. It names no
# installer: miri-py is not on PyPI, and a report whose headline advice
# is a command that 404s teaches the reader to distrust the rest of it.
GENERATE_COMMAND: Final[str] = "miri build"

# Example-identity tokens that appear in standard check examples. Cards
# substitute the scored wheel's real identity so a developer never has to
# translate stranger packages ({{...}} placeholders are the standard's
# template-ready convention; the named tokens cover current YAML copy).
_VERSION_SUFFIX: Final[str] = r"(?:[-@=]=?\d[\w.!+-]*)?"
#: A dotted access straight after an example package name. Everything
#: after the dot is a symbol this code cannot verify against the wheel,
#: so the name in front of it stays generic.
_SYMBOL_ACCESS: Final[re.Pattern[str]] = re.compile(r"\.[A-Za-z_][A-Za-z0-9_]*")

_EXAMPLE_NAME_PATTERN: Final[re.Pattern[str]] = re.compile(
    # Upstream standardized on example-internal / example-sdk(-ng) at
    # 58b44cd; the acme/weather tokens are kept defensively for older
    # check text.
    r"\b(?:example[-_]sdk(?:[-_]ng)?|example[-_]internal"
    r"|acme[-_]billing|weather[-_]sdk(?:[-_]ng)?)" + _VERSION_SUFFIX
)
_EXAMPLE_PURL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"pkg:pypi/[A-Za-z0-9._-]+@[A-Za-z0-9.!+_-]+"
)


def localize(text: str, artifact: ReportArtifact) -> str:
    """Substitute the scored wheel's identity into standard example text.

    Args:
        text: Example or fix copy from a check definition.
        artifact: The report's artifact object (name/version/purl).

    Returns:
        The text with placeholder tokens ({{package}}, {{version}},
        {{purl}}), example purls, and known stranger-package names
        replaced by the wheel's real identity. Unknown text is unchanged.
    """
    name = artifact.name.strip()
    version = artifact.version.strip()
    purl = (artifact.purl or "").strip()
    if not name:
        return text
    # The importable spelling: what example code must use. Hyphenated
    # distribution names are not Python identifiers, and substituting
    # one into `except example_sdk.Error:` shipped a SyntaxError as our
    # own prescribed fix.
    import_name = artifact.import_name.strip() or re.sub(r"[-_.]+", "_", name).lower()
    escaped = re.sub(r"[-_.]+", "_", name)
    localized = (
        text.replace("{{package}}", name)
        .replace("{{version}}", version)
        .replace("{{purl}}", purl)
    )
    if purl:
        localized = _EXAMPLE_PURL_PATTERN.sub(purl, localized)

    def _identity(match: re.Match[str]) -> str:
        token = match.group(0)
        if _asserts_a_symbol(localized, match.end()):
            # `example_sdk.AuthenticationError` is honest generic
            # boilerplate — a reader takes it as "your SDK's auth
            # error". Renaming the prefix turns it into a claim that
            # THIS package has that class, and the standard's templates
            # are full of symbols no particular wheel defines. A review
            # panel read a tinystat report prescribing
            # `tinystat.AuthenticationError` for a statistics library.
            #
            # We cannot check the symbol here — this function has the
            # artifact's identity, not its api_index — so the honest
            # move is to leave the placeholder visible. A mixed card
            # that says `tinystat` where we know and `example_sdk`
            # where we are quoting a template is not inconsistent; it
            # is the difference being shown.
            return token
        if any(ch.isdigit() for ch in token) and version:
            # A versioned token is a wheel-file reference; `name@version`
            # is not a filename anything accepts.
            return f"{escaped}-{version}-py3-none-any.whl"
        if "_" in token:
            # Underscore spelling marks code and wheel-path contexts.
            return import_name
        return name

    return _EXAMPLE_NAME_PATTERN.sub(_identity, localized)


def _asserts_a_symbol(text: str, end: int) -> bool:
    """Whether the token at `end` is the prefix of an API claim.

    `example_sdk.Client` names something; `example_sdk` alone names a
    package. Substituting the first asserts that the target wheel
    defines that symbol, which nothing here has checked.

    Args:
        text: The text being localized.
        end: Index just past the matched token.

    Returns:
        True when a dot and an identifier follow immediately.
    """
    return bool(_SYMBOL_ACCESS.match(text, end))


def cascade_root(check_id: str, failed_ids: set[str]) -> str:
    """The ultimate root of a failed check's prerequisite chain.

    Args:
        check_id: The failed check.
        failed_ids: All failed check ids in this report.

    Returns:
        The furthest ancestor whose own prerequisite did not fail (the
        check itself when it has no failed prerequisite).
    """
    return get_policy().cascade_root(check_id, frozenset(failed_ids))


def _group(
    registry: CheckRegistry, artifact: ReportArtifact, root: str, clears: list[str]
) -> FirstMoveGroup:
    """One root cause with its fix copy attached.

    Localized once, here, rather than in each renderer. The fix text is
    the whole point of the block, and looking it up per channel is what
    left the terminal and the JSON with none of it.

    Args:
        registry: Canonical definitions.
        artifact: What was scored, for substituting its identity in.
        root: The root check id.
        clears: The cascade children it clears.

    Returns:
        The group.
    """
    definition = registry.get(root)
    return FirstMoveGroup(
        root=root,
        name=definition.name,
        clears=clears,
        suggested_fix=localize(definition.suggested_fix, artifact),
        steps=[localize(step, artifact) for step in definition.remediation],
    )


def first_move(
    report: LintReport, registry: CheckRegistry, failed_ids: set[str]
) -> FirstMove | None:
    """The root-cause triage block: N MUST failures → M root artifacts.

    Args:
        report: The lint-report-v1 document.
        registry: Canonical definitions for names.
        failed_ids: All failed check ids in this report.

    Returns:
        One group per root MUST failure with the cascade children it
        clears; None when the wheel has no MUST failures. The generate
        command appears only when a root is a metadata artifact the
        build tooling produces.
    """
    must_failures = list(report.must_failures)
    if not must_failures:
        return None
    groups: dict[str, list[str]] = {}
    for check_id in must_failures:
        root = cascade_root(check_id, failed_ids)
        groups.setdefault(root, [])
        if check_id != root:
            groups[root].append(check_id)
    ordered = sorted(groups.items(), key=lambda item: -len(item[1]))
    artifact_checks = get_policy().metadata_artifact_checks
    show_command = any(root in artifact_checks for root, _ in ordered)
    substance = report.scores.substance
    layout_note = ""
    orphaned = substance.layout_orphaned_payload if substance is not None else 0
    if substance is not None and (substance.layout_misplaced_files or orphaned):
        # Both counts, named. This said "2 teaching file(s)" while the
        # work order two sections later said "3 file(s) to move", and a
        # reader comparing them concluded the report could not count.
        # The third file was package data, which is not a teaching file
        # — so the number was right and the sentence was incomplete.
        payload_note = (
            f", and {orphaned} package data file(s) the code opens at "
            "runtime — those raise FileNotFoundError after a clean install"
            if orphaned
            else ""
        )
        layout_note = (
            f"Before the command: {substance.layout_misplaced_files} teaching "
            f"file(s) ({substance.layout_misplaced_bytes // 1024}KB) ship in "
            f"the PEP 427 .data scheme{payload_note}, so pip installs them "
            "outside the package where no importing reader finds them "
            "(orphaned). Mirror them into the import package first — the "
            "MOVES list in the Substance layout row names every move — then "
            "run the command below so the build attaches and verifies them."
        )
    return FirstMove(
        total=len(must_failures),
        groups=[
            _group(registry, report.artifact, root, clears) for root, clears in ordered
        ],
        command=GENERATE_COMMAND if show_command else "",
        layout_note=localize(layout_note, report.artifact),
    )


def failed_ids(report: LintReport) -> set[str]:
    """Every check that failed in this report.

    Args:
        report: The lint report.

    Returns:
        Their check ids.
    """
    return {
        entry.check_id for entry in report.outcomes if entry.status is WireStatus.FAIL
    }
