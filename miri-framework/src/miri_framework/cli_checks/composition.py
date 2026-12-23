"""Whether a directly distributed CLI says what it is built from.

A tool shipped as a binary from its repository, rather than through a
registry, is invisible to a scanner unless it carries its module list or
names an SBOM. This rule reads `identity` from `--describe`, and finds the SBOM
through `remote` and reads it through `sbom`.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Final

from ..artifact import ArtifactContext
from ..engine.findings import CheckOutcome, SkipReason
from ..engine.models import CheckDefinition
from ..operators.cli_subject import CliSubject
from .blocks import fail, read_declared
from .describe import subject_of
from .remote import Found, is_remote, look_up
from .sbom import sbom_problems

LOCATION_IDENTITY: Final[str] = "identity"
NOT_IN_SCOPE: Final[str] = (
    "identity.purl is not a pkg:generic purl with repository_url, so the tool is "
    "distributed through a registry and the composition check does not apply"
)
NO_SBOM: Final[str] = (
    "identity.sbom is absent and identity.build_info.embedded_modules is not true, "
    "so a scanner can't see what the binary contains"
)
NO_VERSION: Final[str] = "identity.version is absent, so no release can be matched"
EMBEDDED: Final[str] = (
    "identity.build_info.embedded_modules is true; the judge takes the "
    "declaration and does not open the binary"
)


def program_folder(subject: CliSubject) -> Path | None:
    """The folder of the subject's program, where a relative SBOM path starts.

    Args:
        subject: The CLI under judgement.

    Returns:
        The folder, or None when the program can't be found.
    """
    if not subject.argv:
        return None
    found = shutil.which(subject.argv[0])
    return Path(found).resolve().parent if found else None


def check_composition_legible(
    context: ArtifactContext, definition: CheckDefinition
) -> CheckOutcome:
    """A directly distributed binary carries its module list or names an SBOM.

    Conditional: only a `pkg:generic` purl with `repository_url` is in
    scope, and any other is excluded with the reason. In scope, the tool
    passes when `identity.build_info.embedded_modules` is true (taken as
    declared), or when `identity.sbom` names a CycloneDX or SPDX document
    for the release under test. Fetching a URL needs `--network`. An answer
    the judge can't read, such as GitHub's 404 to a request without a
    token, is a forfeit, not a failure.

    Args:
        context: The subject, as the runner passes it.
        definition: The check.

    Returns:
        Excluded out of scope; skipped as network unavailable when the
        SBOM couldn't be read; failed or passed otherwise.
    """
    subject = subject_of(context)
    read = read_declared(subject, definition)
    if isinstance(read, CheckOutcome):
        return read
    identity = read[1].identity
    if not identity.distributed_directly():
        return CheckOutcome.excluded(definition, NOT_IN_SCOPE)
    if identity.build_info is not None and identity.build_info.embedded_modules is True:
        return CheckOutcome.passed(definition, evidence=EMBEDDED)
    if not isinstance(identity.sbom, str) or not identity.sbom:
        return fail(definition, [NO_SBOM], LOCATION_IDENTITY)
    if not isinstance(identity.version, str) or not identity.version:
        return fail(definition, [NO_VERSION], LOCATION_IDENTITY)
    if is_remote(identity.sbom) and not subject.network:
        return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)
    lookup = look_up(identity.sbom, program_folder(subject))
    if lookup.found is Found.UNKNOWN:
        return CheckOutcome.skipped(definition, SkipReason.NETWORK_UNAVAILABLE)
    if lookup.found is Found.MISSING:
        return fail(definition, [lookup.why], LOCATION_IDENTITY)
    problems = sbom_problems(lookup.content, identity.version, identity.sbom)
    if problems:
        return fail(definition, problems, LOCATION_IDENTITY)
    return CheckOutcome.passed(definition, evidence=identity.sbom)
