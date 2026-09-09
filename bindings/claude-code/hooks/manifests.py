"""Recognizing a dependency change in a Claude Code edit (§6.1).

This is the *binding's* knowledge, not the contract's. §6.1 is explicit
that the manifest list belongs to the binding — "another host or
ecosystem will have a different one" — and that a binding MUST publish
its list rather than leave it to be inferred, "because a manifest the
binding does not recognize is a `dependency.add` that silently never
fires."

Nothing here decides what to *say*. It answers one question — did this
edit change a dependency, and which one — and hands the answer to the
contract engine. Every judgement about whether a finding is warranted
lives on the other side of `miri trigger`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final, NamedTuple

# The published list (§6.1). Python-ecosystem manifests this binding
# recognizes; a file outside it is a dependency change we do not see, and
# saying so is the point of publishing it.
DEPENDENCY_MANIFESTS: Final[tuple[str, ...]] = (
    "pyproject.toml",
    "setup.cfg",
    "setup.py",
    "Pipfile",
    "environment.yml",
)
REQUIREMENTS_PATTERN: Final[re.Pattern[str]] = re.compile(r"^requirements.*\.txt$")

# A requirement line: a distribution name, then anything that constrains
# it. Deliberately loose about the constraint — we compare specifiers for
# equality rather than parsing them, because what matters is "did this
# change", not "to what".
REQUIREMENT: Final[re.Pattern[str]] = re.compile(
    r"""^\s*['"]?
        (?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)
        \s*(?P<extras>\[[^\]]*\])?
        \s*(?P<spec>[=<>!~^@][^'"#;]*)?
    """,
    re.VERBOSE,
)

# Lines that are never a requirement, whatever they look like.
SKIPPED_PREFIXES: Final[tuple[str, ...]] = ("#", "-", "[", "@")


class Requirement(NamedTuple):
    """One declared dependency, as written in a manifest.

    Attributes:
        name: The **distribution** name — `miri-py`, not `miri_py`. The
            contract's `subject.package` wants an import name, and the
            join between them lives in the installed distribution's
            metadata. That is why `dependency.add` is not implementable
            here: a package being added is not installed, so there is
            nothing to join through. Reported upstream; see the binding
            README.
        spec: The version constraint, verbatim and unparsed.
    """

    name: str
    spec: str


def is_dependency_manifest(path: str) -> bool:
    """Whether an edited file is one this binding watches.

    Args:
        path: The edited file's path.

    Returns:
        True for a recognized manifest.
    """
    name = Path(path).name
    return name in DEPENDENCY_MANIFESTS or bool(REQUIREMENTS_PATTERN.match(name))


def requirements_in(text: str) -> dict[str, str]:
    """Every requirement a manifest text declares.

    Deliberately format-agnostic rather than a TOML/INI/YAML parser. A
    hook runs on the critical path of the user's edit, the edit may be a
    fragment rather than a whole file, and a parse failure on a
    half-written manifest would be a hook that breaks while someone is
    typing. Matching requirement-shaped lines degrades to finding fewer
    of them, which is the safe direction.

    Args:
        text: Manifest content, whole or partial.

    Returns:
        Distribution name to version specifier, the specifier empty when
        the requirement is unconstrained.
    """
    found: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(SKIPPED_PREFIXES):
            continue
        match = REQUIREMENT.match(stripped)
        if match is None:
            continue
        name = match.group("name")
        # A bare TOML key (`name = "mypkg"`) matches the requirement shape
        # but is metadata about the project, not a dependency of it.
        if "=" in stripped and stripped.split("=", 1)[0].strip() == name:
            if not _looks_like_a_version(stripped.split("=", 1)[1]):
                continue
        found[name] = (match.group("spec") or "").strip().strip(",")
    return found


def _looks_like_a_version(value: str) -> bool:
    """Whether a TOML right-hand side constrains a version.

    Args:
        value: The text after `=`.

    Returns:
        True when it reads as a version constraint rather than a name or
        a description.
    """
    cleaned = value.strip().strip("'\"")
    return bool(re.match(r"^[\^~>=<0-9*]", cleaned))


class DependencyChange(NamedTuple):
    """What one edit did to the declared dependencies.

    Attributes:
        version_changed: Requirements whose specifier moved. These are
            observable AND checkable: the old version is installed, so
            its metadata can be read.
        added: Requirements that appeared. Recognized and reported, but
            not currently emittable as events — see `Requirement.name`.
    """

    version_changed: tuple[Requirement, ...]
    added: tuple[Requirement, ...]

    def is_empty(self) -> bool:
        """Whether this edit touched no dependency at all.

        Returns:
            True when there is nothing for the contract to answer.
        """
        return not self.version_changed and not self.added


def diff_requirements(before: str, after: str) -> DependencyChange:
    """What changed between two versions of a manifest.

    Args:
        before: The manifest's current content.
        after: The proposed content.

    Returns:
        The change. Removals are not reported: the contract has no kind
        for them, and inventing one would be the approximation §6.2
        forbids.
    """
    old = requirements_in(before)
    new = requirements_in(after)

    changed = tuple(
        Requirement(name, spec)
        for name, spec in sorted(new.items())
        if name in old and old[name] != spec
    )
    added = tuple(
        Requirement(name, spec) for name, spec in sorted(new.items()) if name not in old
    )
    return DependencyChange(version_changed=changed, added=added)
