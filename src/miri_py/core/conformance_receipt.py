"""The conformance receipt a wheel carries in its dist-info.

A consuming agent has no cheap way to know whether a package was ever
linted, against which checklist, or how it did. Re-running the linter
answers it properly but costs a full pass, and an agent triaging twenty
dependencies will not pay that twenty times.

What this is NOT is a badge. A score a publisher writes into their own
wheel is the producer grading their own homework: anybody can type 100,
and an agent that simply believes it has been told nothing. So the
receipt is built to be *falsifiable* rather than flattering, and every
field exists to let a reader reject it:

* ``binds_to`` is a digest over everything else the wheel ships. A
  receipt copied onto another wheel, or left behind by a rebuild that
  changed a single byte, stops matching and is worthless — which is the
  point. Staleness becomes detectable instead of invisible.
* ``checklist`` names the standard version and the exact commit of the
  check definitions. A receipt earned under 0.4.0 makes no claim about
  0.6.0, and says so rather than implying currency.
* ``run`` records what the scoring run could see. "100% of 48" with
  nothing executed is a different sentence from "100% of 57" with
  examples actually run, and collapsing them would be the lie.
* ``unassessed_musts`` ships beside the number. A receipt that reported
  only the score would hide the difference between "verified" and "not
  looked at", which is the distinction the whole grade rests on.
* ``issuer`` is ``self``. When a third party ever signs one, that is a
  different issuer and a different trust story; PEP 740 provenance
  (MIRI-PY-005) remains the cryptographic anchor for *who published
  this*, and this document never pretends to be that.

The contract for a reader is therefore: treat a receipt as triage, not
truth. Cheap enough to check on twenty dependencies, honest enough to
say when it cannot be trusted, and never a substitute for re-linting
the one package that matters.
"""

from __future__ import annotations

import hashlib
import json
from typing import Final

from pydantic import BaseModel, ConfigDict

from miri_framework.reporting.lint_report import LintReport

from .json_types import JsonObject

#: The dist-info member a wheel carries its receipt as.
RECEIPT_FILENAME: Final[str] = "MIRI-CONFORMANCE.json"
#: This document's own format version.
RECEIPT_SCHEMA_VERSION: Final[str] = "1"
#: Who vouched for the result. A self-issued receipt is evidence of
#: having run the linter, never evidence that the result is true.
ISSUER_SELF: Final[str] = "self"
#: How `binds_to` is computed.
DIGEST_ALGORITHM: Final[str] = "sha256"
#: The receipt's own field names. `build_receipt` writes them and
#: `verify_receipt` reads them back; spelled as literals in both places,
#: a rename would silently stop verifying — the reader would look up a
#: key nobody writes, find nothing, and report an unbound receipt.
FIELD_ISSUER: Final[str] = "issuer"
FIELD_TOOL: Final[str] = "tool"
FIELD_CHECKLIST: Final[str] = "checklist"
FIELD_RUN: Final[str] = "run"
FIELD_RESULT: Final[str] = "result"
FIELD_BINDS_TO: Final[str] = "binds_to"
FIELD_ALGORITHM: Final[str] = "algorithm"
FIELD_VALUE: Final[str] = "value"
FIELD_SCHEMA_VERSION: Final[str] = "schema_version"
FIELD_GENERATED_AT: Final[str] = "generated_at"
FIELD_CHECKS_COMMIT_SHA: Final[str] = "checks_commit_sha"
FIELD_CAPABILITIES: Final[str] = "capabilities"
FIELD_CONFORMANCE: Final[str] = "conformance"
FIELD_DENOMINATOR: Final[str] = "effective_denominator"
FIELD_GRADE: Final[str] = "grade"
#: RECORD columns: path, digest, size.
_RECORD_PATH_COLUMN: Final[int] = 0
_RECORD_DIGEST_COLUMN: Final[int] = 1
_RECORD_MIN_COLUMNS: Final[int] = 2


def content_digest(record_text: str, excluding: frozenset[str]) -> str:
    """A digest over everything the wheel ships but the receipt itself.

    Computed from RECORD rather than by re-reading the archive: RECORD
    already carries a hash per member, so this binds to the same bytes
    the installer verifies, and a verifier reproduces it without
    unpacking anything.

    Args:
        record_text: The wheel's RECORD file.
        excluding: Member paths to leave out — the receipt, which
            cannot contain its own hash, and RECORD, which cannot
            contain its own either.

    Returns:
        The hex digest over the sorted `path\\0digest` pairs.
    """
    rows: list[str] = []
    for line in record_text.splitlines():
        columns = line.split(",")
        if len(columns) < _RECORD_MIN_COLUMNS:
            continue
        path = columns[_RECORD_PATH_COLUMN]
        if not path or path in excluding:
            continue
        rows.append(f"{path}\0{columns[_RECORD_DIGEST_COLUMN]}")
    joined = "\n".join(sorted(rows)).encode("utf-8")
    return hashlib.new(DIGEST_ALGORITHM, joined).hexdigest()


def build_receipt(report: LintReport, binds_to: str) -> JsonObject:
    """The receipt document for one scored wheel.

    Args:
        report: The lint-report-v1 result for this wheel.
        binds_to: The content digest this receipt is valid for.

    Returns:
        The document, JSON-ready.
    """
    scores = report.scores
    return {
        FIELD_SCHEMA_VERSION: RECEIPT_SCHEMA_VERSION,
        # Stated first and never omitted: a reader must not have to
        # infer that nobody independent checked this.
        FIELD_ISSUER: ISSUER_SELF,
        FIELD_TOOL: {"name": report.linter.name, "version": report.linter.version},
        FIELD_CHECKLIST: {
            "standard_version": report.checklist.standard_version,
            "checklist_version": report.checklist.checklist_version,
            FIELD_CHECKS_COMMIT_SHA: report.checklist.checks_commit_sha,
        },
        FIELD_RUN: {
            "execution": report.run.execution,
            "network": report.run.network,
            "previous_releases": report.run.previous_releases,
            FIELD_CAPABILITIES: report.run.describe(),
        },
        FIELD_RESULT: {
            FIELD_CONFORMANCE: scores.conformance,
            FIELD_DENOMINATOR: scores.effective_denominator,
            FIELD_GRADE: scores.grade,
            "health": scores.health,
            "is_conforming": scores.is_conforming,
            "core_conforming": scores.core_conforming,
            # The number alone cannot distinguish "checked and passed"
            # from "never looked at"; these are what the grade hangs on.
            "must_failures": list(report.must_failures),
            "unassessed_musts": scores.undetermined,
        },
        FIELD_BINDS_TO: {FIELD_ALGORITHM: DIGEST_ALGORITHM, FIELD_VALUE: binds_to},
        FIELD_GENERATED_AT: report.generated_at,
    }


class ReceiptVerdict(BaseModel):
    """What a reader may conclude from a wheel's receipt.

    Attributes:
        present: The wheel carries one at all.
        parsed: It is readable JSON of the expected shape.
        binds: Its digest matches this wheel's current contents — the
            one thing a reader can check without trusting anybody.
        checklist_sha: The check definitions it was scored against.
        capabilities: What the scoring run could see.
        conformance: The claimed percentage.
        denominator: The weight that claim was over.
        grade: The claimed verdict.
        reason: Why it cannot be relied on, empty when it binds.
    """

    model_config = ConfigDict(frozen=True)

    present: bool = False
    parsed: bool = False
    binds: bool = False
    checklist_sha: str = ""
    capabilities: str = ""
    conformance: int = 0
    denominator: float = 0.0
    grade: str = ""
    reason: str = ""

    def describe(self) -> str:
        """One line a report or an agent can act on.

        Returns:
            The claim with its trust qualifier, or why there is none.
        """
        if not self.present:
            return "no conformance receipt — this wheel has not been linted in place"
        if not self.parsed:
            return f"conformance receipt unreadable: {self.reason}"
        if not self.binds:
            return (
                f"conformance receipt does NOT match this wheel's contents "
                f"({self.reason}) — it describes a different build; ignore it"
            )
        return (
            f"self-issued receipt, binds to this build: {self.conformance}% of "
            f"{self.denominator}, grade {self.grade}, scored against "
            f"{self.checklist_sha[:12]} with {self.capabilities}"
        )


def verify_receipt(record_text: str, raw_receipt: str | None) -> ReceiptVerdict:
    """Check a wheel's receipt against the wheel it travelled in.

    This verifies BINDING, not truth. A receipt that binds proves the
    publisher ran the linter over exactly these bytes and recorded the
    outcome; it proves nothing about whether the outcome is favourable
    or honest, which is why the verdict keeps saying "self-issued".

    Args:
        record_text: The wheel's RECORD.
        raw_receipt: The receipt member's text, None when absent.

    Returns:
        The verdict, with a reason whenever it cannot be relied on.
    """
    if raw_receipt is None:
        return ReceiptVerdict()
    try:
        document = json.loads(raw_receipt)
    except json.JSONDecodeError as error:
        return ReceiptVerdict(present=True, reason=str(error))
    if not isinstance(document, dict):
        return ReceiptVerdict(present=True, reason="not a JSON object")

    binding = document.get(FIELD_BINDS_TO)
    claimed = binding.get(FIELD_VALUE, "") if isinstance(binding, dict) else ""
    result = document.get(FIELD_RESULT)
    result = result if isinstance(result, dict) else {}
    checklist = document.get(FIELD_CHECKLIST)
    checklist = checklist if isinstance(checklist, dict) else {}
    run = document.get(FIELD_RUN)
    run = run if isinstance(run, dict) else {}

    # The receipt cannot hash itself, and RECORD cannot hash itself.
    actual = content_digest(
        record_text,
        excluding=frozenset(
            path
            for path in _record_paths(record_text)
            if path.endswith(RECEIPT_FILENAME) or path.endswith("/RECORD")
        ),
    )
    verdict = ReceiptVerdict(
        present=True,
        parsed=True,
        binds=bool(claimed) and claimed == actual,
        checklist_sha=str(checklist.get(FIELD_CHECKS_COMMIT_SHA, "")),
        capabilities=str(run.get(FIELD_CAPABILITIES, "")),
        conformance=int(result.get(FIELD_CONFORMANCE, 0) or 0),
        denominator=float(result.get(FIELD_DENOMINATOR, 0) or 0),
        grade=str(result.get(FIELD_GRADE, "")),
        reason="" if claimed == actual else "content digest differs",
    )
    return verdict


def _record_paths(record_text: str) -> list[str]:
    """Every member path RECORD lists.

    Args:
        record_text: The wheel's RECORD.

    Returns:
        The paths, in file order.
    """
    paths: list[str] = []
    for line in record_text.splitlines():
        path = line.split(",")[_RECORD_PATH_COLUMN]
        if path:
            paths.append(path)
    return paths
