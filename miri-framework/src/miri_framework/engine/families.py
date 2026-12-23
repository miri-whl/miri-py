"""Access to every vendored check family, by target.

The standard defines four independent families — `python-wheel`, `cli`,
`surface`, `consumer` — each on its own 100-point scale. miri-py
*implements* a scorer for `python-wheel` only; the other three are
families miri-py is the SUBJECT of (our CLI, our context server, our
consumer). They are vendored so conformance tests can cite a check by id
and assert against its real level and weight instead of restating the
standard in prose that silently goes stale.

The mirror is written only by ``scripts/sync_checks.py``; every family
verifies its own content hash on load, so a hand-edit fails loudly here
rather than quietly changing what we claim to satisfy.
"""

from __future__ import annotations

import json
from enum import StrEnum
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Final, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ..config import DEFINITIONS_FROM_STANDARD, StandardPin, current
from ..constants import PROVENANCE_FILENAME
from ..json_types import JsonObject
from .models import CheckDefinition, CheckProvenance
from .registry import CheckRegistryError

#: Where the definitions come from, recorded in every provenance block.
UPSTREAM_REPO: Final[str] = "miri-whl/miri-standard"

#: Keys of the standard package's manifest, named once. A literal in
#: index position fails silently when the shape moves: the key is absent
#: and the read is a KeyError at best, a wrong default at worst.
FIELD_COMMIT_SHA: Final[str] = "checks_commit_sha"
FIELD_STANDARD_VERSION: Final[str] = "standard_version"
FIELD_CONTENT_SHA256: Final[str] = "content_sha256"
FIELD_GENERATED_AT: Final[str] = "generated_at"
#: Keys of one row of its `families` block.
FIELD_DIRECTORY: Final[str] = "directory"
FIELD_CHECKLIST_VERSION: Final[str] = "checklist_version"
ERROR_NOT_THE_PINNED_PACKAGE: Final[str] = (
    "the installed miri-standard-checks package says it was built at "
    "{commit} with content {digest}, but this release was tested against "
    "{pinned_commit} with content {pinned_digest} (the standard block of "
    "miri.yaml, which `make sync-checks` writes); reinstall the package "
    "this release depends on rather than scoring against other rules"
)

REQUIREMENT_LEVEL_MUST: Final[str] = "MUST"
FAMILY_TOTAL_WEIGHT: Final[int] = 100


class CheckTarget(StrEnum):
    """The four targets the standard scores, and their mirror locations.

    ``python-wheel`` lives at the historical mirror root; the others live
    in ``data/<target>/``.
    """

    PYTHON_WHEEL = "python-wheel"
    CLI = "cli"
    SURFACE = "surface"
    CONSUMER = "consumer"

    @property
    def subdir(self) -> str:
        """The family's subdirectory under ``data/``.

        Returns:
            Empty string for python-wheel (the historical root), else the
            target name.
        """
        return "" if self is CheckTarget.PYTHON_WHEEL else self.value

    @property
    def package_dir(self) -> str:
        """The directory holding this family in the standard's package.

        The standard ships `checks/python`, `checks/cli` and
        `checks/consumption`; surface and consumer share the last and
        are told apart by id prefix, not by directory. A vendored mirror
        could give each family a directory of its own because the mirror
        was ours to arrange; the installed package is not.

        Returns:
            The directory name under ``checks/``.
        """
        if self is CheckTarget.PYTHON_WHEEL:
            return "python"
        if self is CheckTarget.CLI:
            return "cli"
        return "consumption"

    @property
    def id_prefix(self) -> str:
        """What every check id in this family starts with.

        Returns:
            The prefix, e.g. ``MIRI-SURFACE-``.
        """
        return {
            CheckTarget.PYTHON_WHEEL: "MIRI-PY-",
            CheckTarget.CLI: "MIRI-CLI-",
            CheckTarget.SURFACE: "MIRI-SURFACE-",
            CheckTarget.CONSUMER: "MIRI-CONSUMER-",
        }[self]

    @property
    def id_prefixes(self) -> tuple[str, ...]:
        """Every prefix a check in this family starts with.

        A family's extension checks (health only, weight 0) take the
        family's name with an X: `MIRI-CLIX-001` belongs to the cli
        family. The loader read only `MIRI-CLI-`, so 0.10.0's first CLIX
        check was dropped without a word, and its weight of 0 left the
        family's total unchanged, which is why nothing noticed.

        Returns:
            The core prefix and the extension prefix.
        """
        return (self.id_prefix, f"{self.id_prefix.rstrip('-')}X-")

    @property
    def manifest_key(self) -> str:
        """How the standard's manifest names this family.

        Returns:
            The id prefix without its trailing dash, e.g. ``MIRI-PY``.
        """
        return self.id_prefix.rstrip("-")


class CheckFamily(BaseModel):
    """One vendored family: its definitions and its provenance."""

    model_config = ConfigDict(frozen=True)

    target: CheckTarget = Field(default=CheckTarget.PYTHON_WHEEL)
    # `default_factory=CheckProvenance` could only ever raise:
    # `CheckProvenance` declares seven required fields, so calling it
    # with no arguments is a `ValidationError`. The one construction
    # site always passes a provenance, so the default was never
    # reached — it was a trap, not a default.
    provenance: CheckProvenance
    checks: dict[str, CheckDefinition] = Field(default_factory=dict)

    def get(self, check_id: str) -> CheckDefinition:
        """Look up one definition by id.

        Args:
            check_id: A committee check id belonging to this family.

        Returns:
            The standard's definition.

        Raises:
            KeyError: When the family has no such check — which is the
                point: a conformance test naming a stale id fails.
        """
        return self.checks[check_id]

    def ids(self) -> tuple[str, ...]:
        """Every active check id, sorted.

        Returns:
            The family's check ids.
        """
        return tuple(sorted(self.checks))

    def must_ids(self) -> tuple[str, ...]:
        """Every MUST-level check id, sorted.

        A single MUST failure caps any family's score below Silver, so
        these are the ids conformance work must clear first.

        Returns:
            The MUST-level check ids.
        """
        return tuple(
            sorted(
                check_id
                for check_id, definition in self.checks.items()
                if definition.level.value == REQUIREMENT_LEVEL_MUST
            )
        )

    def total_weight(self) -> int:
        """Sum of the family's active weights.

        Returns:
            The total, which the standard fixes at 100 per family.
        """
        # `withdrawn` arrived with 0.6.0: an id stays forever, its
        # weight leaves. Summing everything counted MIRI-PY-016 twice
        # over — once as history, once as weight.
        return sum(
            definition.weight
            for definition in self.checks.values()
            if definition.is_active
        )


@cache
def _installed_standard() -> ModuleType:
    """The standard's check package, imported lazily.

    Imported here rather than at module scope so the failure names the
    cause: a framework installed without the definitions package should
    say the rules are missing, not fail to import.

    Returns:
        The `miri_standard_checks` module.

    Raises:
        CheckRegistryError: When it is not installed.
    """
    try:
        # No py.typed marker on the package, so mypy cannot analyse
        # it; the ignore is scoped to this one import rather than
        # widened in configuration. Reported upstream.
        import miri_standard_checks  # type: ignore[import-untyped]
    except ImportError as error:  # pragma: no cover - install-time defect
        raise CheckRegistryError(
            "the MIRI check definitions are not installed: "
            "`pip install --index-url https://miri-whl.github.io/simple/ "
            "miri-standard-checks`. It is served from the standard's own "
            "index rather than PyPI, so the index must be named. The rules "
            "are the standard's and are read from its published package, "
            "not carried in this repository."
        ) from error
    # cast, not Any: the module has no py.typed marker (reported
    # upstream), so the import is untyped and the declared return type
    # is the honest statement of what comes back.
    return cast(ModuleType, miri_standard_checks)


@cache
def standard_schema(name: str) -> JsonObject:
    """One of the standard's JSON Schemas, as its installed package ships it.

    A rule that validates part of a subject's output against the standard
    reads the schema here, from the same package the checks come from, so
    the two cannot drift apart. Cached and shared: a caller must not change
    what it gets.

    Args:
        name: The schema's file name, such as `describe-v2.json`.

    Returns:
        The schema.
    """
    return cast(JsonObject, _installed_standard().schema(name))


def _refuse_unpinned(commit: str, digest: str, pin: StandardPin) -> None:
    """Refuse a checks package other than the one the product pins.

    The package's own digest check passes a manifest rewritten with a new
    digest, so the commit and the digest are compared with the pin the
    product carries, which nothing in the package can change.

    Args:
        commit: The commit the installed package's manifest names.
        digest: The content digest it names.
        pin: What the product was tested against.

    Raises:
        CheckRegistryError: When either differs.
    """
    if (commit, digest) == (pin.checks_commit_sha, pin.content_sha256):
        return
    raise CheckRegistryError(
        ERROR_NOT_THE_PINNED_PACKAGE.format(
            commit=commit,
            digest=digest,
            pinned_commit=pin.checks_commit_sha,
            pinned_digest=pin.content_sha256,
        )
    )


def family_source(target: CheckTarget) -> tuple[Path, CheckProvenance]:
    """Where one family's definitions live, and what vouches for them.

    The definitions come from the standard's installed package. It
    verifies its own contents — `verify_content()` recomputes the digest
    its manifest declares — which replaces the hash this module used to
    compute over a vendored mirror. The mirror's hash guarded against
    hand-edits of files in this repository; the package is guarded
    earlier and better, by the resolver checking the wheel digest the
    release published.

    A product may still override `definitions_dir` to a directory of its
    own; the override wins when it exists, so a family the standard does
    not publish stays possible.

    Args:
        target: The family to locate.

    Returns:
        Its directory, and the provenance to record for it.

    Raises:
        CheckRegistryError: When the package is absent, its contents
            do not match the digest it declares, or it is not the
            package the product pins.
    """
    declared = current().definitions_dir
    override = declared / target.subdir if target.subdir else declared
    if declared != DEFINITIONS_FROM_STANDARD and override.is_dir():
        record = json.loads((override / PROVENANCE_FILENAME).read_text())
        return override, CheckProvenance.model_validate(record)

    standard = _installed_standard()
    if not standard.verify_content():
        raise CheckRegistryError(
            "the installed miri-standard-checks package does not match "
            "the content digest its own manifest declares; reinstall it "
            "rather than trusting the rules it carries"
        )
    manifest = standard.manifest()
    pin = current().standard_pin
    if pin is not None:
        _refuse_unpinned(
            str(manifest.get(FIELD_COMMIT_SHA)),
            str(manifest.get(FIELD_CONTENT_SHA256)),
            pin,
        )
    family = standard.families()[target.manifest_key]
    directory = standard.root() / family[FIELD_DIRECTORY]
    definitions = [
        path
        for prefix in target.id_prefixes
        for path in directory.glob(f"{prefix}*.yaml")
    ]
    return directory, CheckProvenance(
        upstream_repo=UPSTREAM_REPO,
        upstream_path=family[FIELD_DIRECTORY],
        commit_sha=str(manifest[FIELD_COMMIT_SHA]),
        standard_version=str(manifest[FIELD_STANDARD_VERSION]),
        checklist_version=str(family[FIELD_CHECKLIST_VERSION]),
        synced_at=str(manifest[FIELD_GENERATED_AT]),
        content_sha256=str(manifest[FIELD_CONTENT_SHA256]),
        check_count=len(definitions),
    )


def load_family(target: CheckTarget) -> CheckFamily:
    """Load one vendored check family, verifying its integrity.

    Args:
        target: Which family to load.

    Returns:
        The family, cached after first load.

    Raises:
        CheckRegistryError: When the mirror does not match its recorded
            content hash, or its weights do not sum to 100.
    """
    data_dir, provenance = family_source(target)

    checks: dict[str, CheckDefinition] = {}
    for entry in sorted(data_dir.iterdir(), key=lambda item: item.name):
        if not entry.name.endswith(".yaml"):
            continue
        definition = CheckDefinition.model_validate(yaml.safe_load(entry.read_text()))
        # Surface and consumer share one directory in the standard's
        # package, so the family is the prefix, not the folder.
        if not definition.id.startswith(target.id_prefixes):
            continue
        checks[definition.id] = definition

    family = CheckFamily(target=target, provenance=provenance, checks=checks)
    if family.total_weight() != FAMILY_TOTAL_WEIGHT:
        raise CheckRegistryError(
            f"{target.value}: active weights sum to {family.total_weight()}, "
            f"expected {FAMILY_TOTAL_WEIGHT}"
        )
    return family


def checks_for(target: CheckTarget) -> CheckFamily:
    """The vendored family for one target.

    Args:
        target: Which family to load.

    Returns:
        The family (cached).
    """
    return load_family(target)
