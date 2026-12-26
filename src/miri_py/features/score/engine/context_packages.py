"""The import-package layer of the wheel context: what installs where.

Which top-level import packages the wheel ships, which one is its main
package, and whether a member installs inside one of them. The
checklist states that last rule once, under *Reachability*, so it lives
here once, as `within_import_package`, and the example lists that gate
conformance are filtered through it.
"""

from __future__ import annotations

from functools import cached_property
from typing import Final

from miri_framework.naming import same_distribution

from ....constants.metadata import DIST_INFO_SUFFIX
from .constants import EXAMPLES_DIR_NAME, FILE_EXT_PY
from .context_metadata import DeclaredMetadata

# A member path names a file inside a directory only if it has both.
MIN_NESTED_PATH_SEGMENTS: Final[int] = 2


class ImportPackages(DeclaredMetadata):
    """The wheel's import packages and the members installed inside them."""

    @cached_property
    def import_name_candidates(self) -> tuple[str, ...]:
        """Every top-level import name this wheel ships.

        dist-info's `top_level.txt` when present (it also covers
        single-module and namespace layouts), else the top-level
        directories carrying an `__init__.py`.

        Returns:
            The candidates, in file order; empty for a data-only wheel.
        """
        if self.dist_info is not None:
            text = self.read_text(f"{self.dist_info}/top_level.txt")
            if text:
                names = tuple(
                    line.strip() for line in text.splitlines() if line.strip()
                )
                if names:
                    return names
        found: list[str] = []
        for name in self.names:
            parts = name.split("/")
            if len(parts) == MIN_NESTED_PATH_SEGMENTS and parts[-1] == "__init__.py":
                top = parts[0]
                if not top.endswith(DIST_INFO_SUFFIX) and top not in found:
                    found.append(top)
        return tuple(found)

    @cached_property
    def package_import_name(self) -> str:
        """The import name of the MAIN package this wheel ships.

        A wheel may legitimately ship several top-level packages —
        miri-py itself ships `miri_py` and `miri_framework` since the
        Stage B2 split, which is how the single-package assumption here
        got caught: `top_level.txt` sorts alphabetically, the first
        entry became `miri_framework`, and MIRI-PY-014 demanded the
        quickstart import the engine rather than the product. The main
        package is the candidate whose name matches the wheel's own
        declared distribution name (PEP 503-normalized); only when none
        matches does the first candidate stand.

        Returns:
            The import name, or "" when the wheel ships no importable
            package — a namespace-only or data-only wheel.
        """
        candidates = self.import_name_candidates
        if not candidates:
            return ""
        declared = self.declared_name
        if declared is not None:
            for candidate in candidates:
                if same_distribution(candidate, declared):
                    return candidate
        return candidates[0]

    @cached_property
    def example_files(self) -> list[str]:
        """Python example members anywhere in the ARCHIVE, placed or not.

        The docstring used to say "in the package" and the code has never
        meant it: this walks every member, so an example routed through
        the `.data` scheme — which installs to the environment root,
        detached from the package — counts the same as one that installs
        beside the code.

        That breadth is right for the substance lenses, which measure
        teaching value where the files lie so a producer learns both that
        the location orphans their work AND that the work is good. It is
        wrong for a check that gates conformance, and
        `discoverable_example_files` is what those use.

        Returns:
            Member paths of .py files (excluding __init__.py) under any
            examples/ directory in the archive.
        """
        found = []
        for name in self.names:
            parts = name.split("/")
            if (
                EXAMPLES_DIR_NAME in parts[:-1]
                and parts[-1].endswith(FILE_EXT_PY)
                and parts[-1] != "__init__.py"
            ):
                found.append(name)
        return sorted(found)

    @cached_property
    def import_package_roots(self) -> tuple[str, ...]:
        """Prefixes a member must carry to install inside the package.

        Returns:
            One `name/` per shipped import name; empty for a data-only
            wheel, where nothing is reachable.
        """
        return tuple(f"{name}/" for name in self.import_name_candidates)

    def within_import_package(self, member: str) -> bool:
        """Whether a member installs where the package can open it.

        The checklist states this once, under *Reachability*: a path a
        check requires is relative to an installed import package, and
        a member installing outside every import package — including
        anything routed through the PEP 427 `.data` scheme — does not
        satisfy it, whatever the archive or `RECORD` say.

        It is a method rather than a filtered list because the rule
        governs `MIRI-PY-006`, `014`, `015`, `037` and `038`, and every
        one of them was free to re-derive it. Three did, and two got it
        wrong. One predicate is the implementation of "stated once".

        **Known tension, deliberately not resolved here.** The clause
        gives an operational test — `importlib.resources.files(pkg)`
        resolving — and then a blanket gloss excluding anything under
        `.data`. They disagree for two of the five PEP 427 keys:
        `.data/purelib/` and `.data/platlib/` install *into* site-
        packages, so `pkg-1.0.data/purelib/mypkg/x.py` arrives at
        `mypkg/x.py` and the operational test resolves it. The gloss
        still excludes it.

        This implements the gloss, because it is the normative sentence
        and a reference implementation that scored a wheel differently
        from the written clause would break exactly the interop the
        conformance contract exists to provide. The cost is a wheel
        built `Root-Is-Purelib: false` with a pure package relocated to
        `.data/purelib/`: every reachability check fails on a package
        that imports perfectly after install. No wheel in the corpus is
        built that way, so this is latent — but it is a false negative
        waiting on a build backend, not a design choice.

        `standards-contribution/reachability-data-scheme.md` puts it to
        the committee. Do not "fix" this predicate without that answer:
        changing it silently is the divergence, not the fix.

        Args:
            member: An archive member path.

        Returns:
            True when the member sits under a shipped import package.
        """
        roots = self.import_package_roots
        return bool(roots) and member.startswith(roots)

    @cached_property
    def discoverable_example_files(self) -> list[str]:
        """The examples that install ATTACHED to an import package.

        A check that can be satisfied by a file nobody can open is not
        measuring what it says it measures. `MIRI-PY-014` is a MUST worth
        5 points requiring a quickstart to be present; before this, a
        wheel whose `examples/quickstart.py` sat in `.data/data/` passed
        it, having shipped a quickstart that installs to `<venv>/examples/`
        where `importlib.resources` cannot reach it and no consumer will
        look. Two wheels built from one source tree, one of them working,
        scored identically — which is the whole failure of a summary
        number, since a reader compares the number before reading
        anything else.

        Returns:
            The subset of `example_files` under a shipped import package.
        """
        return [name for name in self.example_files if self.within_import_package(name)]
