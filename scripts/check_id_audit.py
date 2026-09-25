#!/usr/bin/env python3
"""Every check id written anywhere must name a real check.

A check id literal fails silently when it is wrong: the lookup misses,
the comparison is false, the assertion passes vacuously. This project
has shipped that defect twice — the archived categoriser's
``codes=["SEC-002", "SEC-005"]`` matched nothing for as long as it
existed, and ``standard_whl`` compared against ``"installed_package"``
where the enum says ``"installed"``, leaving a 241-line validator
unreachable. `tests/unit/linter/checks/test_check_id_tables.py` guards
three hand-enumerated tables against exactly this; this audit is the
same guarantee swept over every ``MIRI-*-NNN`` literal in the
repository, so a table added tomorrow is covered the day it is added.

Two rules, enforced separately:

1. **Resolution** — every occurrence, whether in code, a docstring or a
   comment, must name an id the vendored registry defines. A misleading
   docstring is documentation pointing at nothing. A test that
   *deliberately* uses an unknown id (a negative test of the registry
   itself) marks its line with ``# id-audit: deliberate-unknown``; the
   pragma exempts resolution only, never the count.
2. **The ceiling** — code literals (an id inside a string expression,
   not prose) are counted per scope and pinned so the counts only fall.
   Phase 0.6's governing rule is that framework code carries zero check
   ids — wiring belongs to policy and configuration — so the ``src``
   ceiling is a ratchet toward hard zero, driven down by Stage A.
   ``scripts/`` holds at zero today and must stay there.

   One carve-out, reported separately rather than waived: a shipped
   ``examples/`` package is documentation that happens to execute, and
   the objects it demonstrates (``CheckOutcome``, ``CheckDefinition``)
   carry an id by construction — the API cannot be shown without one.
   Rule 1 still binds them, so an example naming a check that does not
   exist still fails. What they may not do is *wire*: look an id up,
   branch on it, or map it to behaviour. That is what the zero protects,
   and it stays zero outside the examples package.

The ids are deliberately NOT validated against a local enum: check
identity is committee-owned and vendored at a pinned SHA
(the installed ``miri-standard-checks`` package), so its YAML is the single
source of truth and this audit reads it directly.

Run:
    poetry run python scripts/check_id_audit.py                # report
    poetry run python scripts/check_id_audit.py --detail       # every site
    poetry run python scripts/check_id_audit.py \\
        --ceiling-src 41 --ceiling-tests 414                   # gate
"""

from __future__ import annotations

import argparse
import ast
import io
import pathlib
import re
import sys
import tokenize
from dataclasses import dataclass, field

import yaml

CHECK_ID = re.compile(r"MIRI-(?:PY|CLI|SURFACE|CONSUMER)-\d{3}")
PRAGMA = "id-audit: deliberate-unknown"


def _definition_paths() -> list[pathlib.Path]:
    """Every check definition the standard publishes.

    Read from the installed `miri-standard-checks` package. This globbed
    a vendored mirror under `src/`, and when the definitions moved to
    the package the audit resolved nothing and reported all 866 ids as
    unknown — which is the mirror-shaped assumption showing itself, and
    exactly what archiving the mirror was meant to surface.

    Returns:
        Paths to every family's YAML.
    """
    import miri_standard_checks

    return sorted(miri_standard_checks.checks())


SCOPES = (
    "src/miri_py",
    "miri-framework/src/miri_framework",
    "tests",
    "miri-framework/tests",
    "scripts",
)
SKIPPED_PARTS = frozenset({".venv", "archive", "__pycache__"})

KIND_CODE = "code"
KIND_DOCSTRING = "docstring"
KIND_COMMENT = "comment"
KIND_EXAMPLE = "example"
#: Path segment marking a shipped examples package — see rule 2.
EXAMPLES_SEGMENT = "/examples/"


@dataclass(frozen=True)
class Site:
    """One check-id occurrence."""

    path: str
    line: int
    kind: str
    check_id: str
    exempt: bool


@dataclass
class Report:
    """Everything the sweep found, per scope."""

    sites: dict[str, list[Site]] = field(default_factory=dict)

    def code_count(self, scope: str) -> int:
        """How many wiring-level code literals a scope carries."""
        return sum(1 for s in self.sites.get(scope, []) if s.kind == KIND_CODE)

    def example_count(self, scope: str) -> int:
        """How many literals sit in a shipped examples package."""
        return sum(1 for s in self.sites.get(scope, []) if s.kind == KIND_EXAMPLE)

    def unresolved(self, known: frozenset[str]) -> list[Site]:
        """Every occurrence naming an id the registry does not define."""
        return [
            site
            for scope_sites in self.sites.values()
            for site in scope_sites
            if site.check_id not in known and not site.exempt
        ]


def registry_ids() -> frozenset[str]:
    """Every check id the vendored mirror defines, read from disk.

    Returns:
        The ids across all four families.
    """
    ids = set()
    for path in _definition_paths():
        document = yaml.safe_load(path.read_text())
        if isinstance(document, dict) and "id" in document:
            ids.add(document["id"])
    return frozenset(ids)


def _scan_file(path: pathlib.Path) -> list[Site]:
    """Every check-id occurrence in one file, classified.

    Docstring lines are string-constant lines too, so the docstring
    ranges are computed first and take precedence; remaining string
    ranges are code. String ranges are end_lineno-aware — a literal on
    the third line of a triple-quoted constant is still code.

    Args:
        path: The file to scan.

    Returns:
        One Site per occurrence.
    """
    text = path.read_text()
    if not CHECK_ID.search(text):
        return []
    tree = ast.parse(text)

    docstring_lines: set[int] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            end = node.end_lineno or node.lineno
            docstring_lines.update(range(node.lineno, end + 1))

    string_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            end = node.end_lineno or node.lineno
            string_lines.update(range(node.lineno, end + 1))

    comment_lines = {
        token.start[0]
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.COMMENT
    }

    sites = []
    for line_number, line in enumerate(text.splitlines(), 1):
        for match in CHECK_ID.finditer(line):
            in_examples = EXAMPLES_SEGMENT in str(path).replace("\\", "/")
            if line_number in string_lines and line_number not in docstring_lines:
                kind = KIND_EXAMPLE if in_examples else KIND_CODE
            elif line_number in docstring_lines:
                kind = KIND_DOCSTRING
            elif line_number in comment_lines:
                kind = KIND_COMMENT
            else:
                # Not in any string and not a comment: the id appears in
                # source syntax itself, which only a pathological name
                # could produce — count it as code so it is never quiet.
                kind = KIND_EXAMPLE if in_examples else KIND_CODE
            sites.append(
                Site(
                    path=str(path),
                    line=line_number,
                    kind=kind,
                    check_id=match.group(),
                    exempt=PRAGMA in line,
                )
            )
    return sites


def scan() -> Report:
    """Sweep every scope.

    Returns:
        The classified report.
    """
    report = Report()
    for scope in SCOPES:
        scope_sites: list[Site] = []
        for path in sorted(pathlib.Path(scope).rglob("*.py")):
            if SKIPPED_PARTS & set(path.parts):
                continue
            scope_sites.extend(_scan_file(path))
        report.sites[scope] = scope_sites
    return report


def main() -> int:
    """Report, and fail on an unresolved id or a ceiling breach."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ceiling-src", type=int, default=None)
    parser.add_argument("--ceiling-tests", type=int, default=None)
    parser.add_argument("--detail", action="store_true", help="list every code site")
    args = parser.parse_args()

    known = registry_ids()
    report = scan()

    print(f"  registry defines {len(known)} check ids")
    for scope in SCOPES:
        kinds = {}
        for site in report.sites[scope]:
            kinds[site.kind] = kinds.get(site.kind, 0) + 1
        print(f"  {scope}: {kinds or '(none)'}")

    if args.detail:
        for scope in SCOPES:
            for site in report.sites[scope]:
                if site.kind == KIND_CODE:
                    print(f"    {site.path}:{site.line}  {site.check_id}")

    failed = False

    unresolved = report.unresolved(known)
    if unresolved:
        failed = True
        print(
            f"\n  UNRESOLVED: {len(unresolved)} occurrence(s) name a check no "
            "vendored family defines. A wrong id fails silently at the use "
            "site — the lookup misses and nothing says a word — so it fails "
            "loudly here instead. If the line is a deliberate negative test, "
            f"mark it `# {PRAGMA}`.",
            file=sys.stderr,
        )
        for site in unresolved:
            print(
                f"    {site.path}:{site.line}  [{site.kind}]  {site.check_id}",
                file=sys.stderr,
            )

    framework_count = report.code_count("miri-framework/src/miri_framework")
    if framework_count > 0:
        failed = True
        print(
            f"\n  miri-framework src carries {framework_count} code "
            "literal(s); the framework holds at ZERO — check ids are "
            "family data it reads, never vocabulary it speaks "
            "(phase 0.6 governing rule).",
            file=sys.stderr,
        )

    scripts_count = report.code_count("scripts")
    if scripts_count > 0:
        failed = True
        print(
            f"\n  scripts/ carries {scripts_count} code literal(s); it holds "
            "at zero — a guard script naming a check by id would guard by "
            "spelling, which is the defect class this audit exists to catch.",
            file=sys.stderr,
        )

    for scope, ceiling in (
        ("src/miri_py", args.ceiling_src),
        ("tests", args.ceiling_tests),
    ):
        if ceiling is None:
            continue
        count = report.code_count(scope)
        label = scope.split("/")[0]
        if count > ceiling:
            failed = True
            print(
                f"\n  {label}: above the ceiling ({count} > {ceiling}). Check "
                "ids in expressions couple code to the committee's vocabulary "
                "by spelling; phase 0.6 moves them into policy and "
                "configuration, so the count only falls.",
                file=sys.stderr,
            )
        elif count < ceiling:
            print(f"  {label}: under the ceiling ({count} < {ceiling}) - lower it.")
        else:
            print(f"  {label}: holds at {ceiling}.")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
