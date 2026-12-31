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
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from miri_framework.reporting.lint_report import (
    LintReport,
    ReportChecklist,
    ReportLinter,
    RunRecord,
)

from ....core.json_types import JsonObject

#: The dist-info member a wheel carries its receipt as.
RECEIPT_FILENAME: Final[str] = "MIRI-CONFORMANCE.json"
#: This document's own format version.
RECEIPT_SCHEMA_VERSION: Final[str] = "1"
#: Who vouched for the result. A self-issued receipt is evidence of
#: having run the linter, never evidence that the result is true.
ISSUER_SELF: Final[str] = "self"
#: How `binds_to` is computed.
DIGEST_ALGORITHM: Final[str] = "sha256"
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


class ReceiptTool(BaseModel):
    """The linter that produced the result.

    Attributes:
        name: Its distribution name.
        version: Its version.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    version: str

    @classmethod
    def from_linter(cls, linter: ReportLinter) -> ReceiptTool:
        """The tool block for the linter a report names.

        Args:
            linter: The report's linter block.

        Returns:
            Its name and version.
        """
        return cls(name=linter.name, version=linter.version)


class ReceiptChecklist(BaseModel):
    """The check definitions the result was scored against.

    Attributes:
        standard_version: The MIRI Standard version.
        checklist_version: The checklist's own version.
        checks_commit_sha: The exact commit of the check definitions.
    """

    model_config = ConfigDict(frozen=True)

    standard_version: str
    checklist_version: str
    checks_commit_sha: str

    @classmethod
    def from_checklist(cls, checklist: ReportChecklist) -> ReceiptChecklist:
        """The checklist block for the one a report was scored against.

        Args:
            checklist: The report's checklist block.

        Returns:
            Its versions and the commit of its definitions.
        """
        return cls(
            standard_version=checklist.standard_version,
            checklist_version=checklist.checklist_version,
            checks_commit_sha=checklist.checks_commit_sha,
        )


class ReceiptRun(BaseModel):
    """What the scoring run could see.

    Attributes:
        execution: Whether examples were executed.
        network: Whether the run could reach the network.
        previous_releases: How many earlier releases it compared against.
        capabilities: The same three, as one line a reader can quote.
    """

    model_config = ConfigDict(frozen=True)

    execution: bool
    network: bool
    previous_releases: int
    capabilities: str

    @classmethod
    def from_run(cls, run: RunRecord) -> ReceiptRun:
        """The run block for what a report's run could see.

        Args:
            run: The report's run record.

        Returns:
            Its capabilities, and the line that sums them up.
        """
        return cls(
            execution=run.execution,
            network=run.network,
            previous_releases=run.previous_releases,
            capabilities=run.describe(),
        )


class ReceiptResult(BaseModel):
    """The claim itself, and what it rests on.

    Attributes:
        conformance: The conformance percentage.
        effective_denominator: The weight that percentage is over.
        grade: The verdict.
        health: The severity-based health score.
        is_conforming: Whether the wheel conforms.
        core_conforming: Whether no Core MUST failed.
        must_failures: The MUST checks that failed.
        unassessed_musts: How many MUST checks were never looked at.
            Shipped beside the number because the number alone cannot
            tell "checked and passed" from "never looked at".
        unassessed_core_musts: How many of those are Core checks, the
            same qualifier for `core_conforming`. None in a receipt
            written before 0.14.1, which did not say.
    """

    model_config = ConfigDict(frozen=True)

    conformance: int
    effective_denominator: float
    grade: str
    health: float
    is_conforming: bool
    core_conforming: bool
    must_failures: list[str]
    unassessed_musts: int
    unassessed_core_musts: int | None = None

    @classmethod
    def from_report(cls, report: LintReport) -> ReceiptResult:
        """The claim a report supports.

        Args:
            report: The scored report.

        Returns:
            Its scores, the MUSTs that failed and how many went unassessed.
        """
        scores = report.scores
        return cls(
            conformance=scores.conformance,
            effective_denominator=scores.effective_denominator,
            grade=scores.grade,
            health=scores.health,
            is_conforming=scores.is_conforming,
            core_conforming=scores.core_conforming,
            must_failures=list(report.must_failures),
            unassessed_musts=scores.undetermined,
            unassessed_core_musts=scores.core_undetermined,
        )


class ReceiptBinding(BaseModel):
    """The digest that ties a receipt to one build.

    Attributes:
        algorithm: How `value` was computed.
        value: The digest over everything the wheel ships but the
            receipt and RECORD.
    """

    model_config = ConfigDict(frozen=True)

    algorithm: str
    value: str


class ConformanceReceipt(BaseModel):
    """The receipt document, as written into a wheel and read back out.

    One model for both directions. The writer used to assemble a nested
    dict literal and the reader walked it back with `isinstance` checks
    and `.get(key, 0)`, so the shape was stated twice and a receipt with
    no `conformance` read back as a claim of 0%. A receipt that does not
    validate against this model is now unreadable, which is what it is.

    Field order is the published key order: `as_document` dumps in
    declaration order, and a wheel's RECORD hashes those bytes.

    Attributes:
        schema_version: This document's format version.
        issuer: Who vouched for the result. Stated first and never
            omitted: a reader must not have to infer that nobody
            independent checked this.
        tool: The linter that produced the result.
        checklist: The check definitions it was scored against.
        run: What the scoring run could see.
        result: The claim.
        binds_to: The digest that ties it to one build.
        generated_at: When the result was produced.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: str = RECEIPT_SCHEMA_VERSION
    issuer: str = ISSUER_SELF
    tool: ReceiptTool
    checklist: ReceiptChecklist
    run: ReceiptRun
    result: ReceiptResult
    binds_to: ReceiptBinding
    generated_at: str

    @classmethod
    def of(cls, report: LintReport, binds_to: str) -> ConformanceReceipt:
        """The receipt for one scored wheel.

        Args:
            report: The lint-report-v1 result for this wheel.
            binds_to: The content digest this receipt is valid for.

        Returns:
            The receipt.
        """
        return cls(
            tool=ReceiptTool.from_linter(report.linter),
            checklist=ReceiptChecklist.from_checklist(report.checklist),
            run=ReceiptRun.from_run(report.run),
            result=ReceiptResult.from_report(report),
            binds_to=ReceiptBinding(algorithm=DIGEST_ALGORITHM, value=binds_to),
            generated_at=report.generated_at,
        )

    def as_document(self) -> JsonObject:
        """The receipt as the JSON object a wheel carries.

        Returns:
            Every field, in declaration order.
        """
        return self.model_dump(mode="json")


class ReceiptVerdict(BaseModel):
    """What a reader may conclude from a wheel's receipt.

    Attributes:
        present: The wheel carries one at all.
        parsed: It is readable JSON of the expected shape.
        binds: Its digest matches this wheel's current contents — the
            one thing a reader can check without trusting anybody.
        checklist_sha: The check definitions it was scored against.
        capabilities: What the scoring run could see.
        conformance: The claimed percentage, None when there is no
            readable receipt to claim one.
        denominator: The weight that claim was over, None likewise.
        grade: The claimed verdict.
        reason: Why it cannot be relied on, empty when it binds.
    """

    model_config = ConfigDict(frozen=True)

    present: bool = False
    parsed: bool = False
    binds: bool = False
    checklist_sha: str = ""
    capabilities: str = ""
    conformance: int | None = None
    denominator: float | None = None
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

    @classmethod
    def from_receipt(cls, receipt: ConformanceReceipt, actual: str) -> ReceiptVerdict:
        """The verdict on a readable receipt.

        Args:
            receipt: The receipt the wheel carries.
            actual: The digest of the wheel's contents today.

        Returns:
            The claim, and whether it binds to these contents.
        """
        claimed = receipt.binds_to.value
        return cls(
            present=True,
            parsed=True,
            binds=bool(claimed) and claimed == actual,
            checklist_sha=receipt.checklist.checks_commit_sha,
            capabilities=receipt.run.capabilities,
            conformance=receipt.result.conformance,
            denominator=receipt.result.effective_denominator,
            grade=receipt.result.grade,
            reason="" if claimed == actual else "content digest differs",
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
        receipt = ConformanceReceipt.model_validate_json(raw_receipt)
    except ValidationError as error:
        return ReceiptVerdict(present=True, reason=_first_problem(error))

    # The receipt cannot hash itself, and RECORD cannot hash itself.
    actual = content_digest(
        record_text,
        excluding=frozenset(
            path
            for path in _record_paths(record_text)
            if path.endswith(RECEIPT_FILENAME) or path.endswith("/RECORD")
        ),
    )
    return ReceiptVerdict.from_receipt(receipt, actual)


def _first_problem(error: ValidationError) -> str:
    """The first thing wrong with an unreadable receipt, in one line.

    Args:
        error: Why the receipt did not validate.

    Returns:
        The location and message of its first error.
    """
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"])
    return f"{where}: {first['msg']}" if where else first["msg"]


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
