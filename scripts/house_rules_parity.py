"""Compare each house-rules rule with the audit it is to replace.

Temporary, for step H1 of docs/project/house-rules/plan.md: step H2 moves the
gates onto `house-rules check` one rule at a time, and step H3 deletes this
script. It runs each old audit's own collection code and
`house-rules check --format json`, and prints, per rule, the findings each
side has that the other lacks, by file and line.

The audits name a line by a different convention from ast-grep. The two
annotation audits give a return annotation the `def` line, and
`raw_json_dict_audit.py` gives the whole statement's first line, where a rule
names the line its match starts on. A finding the two sides place on
different lines of the same annotation is listed as "same annotation, other
line", apart from the real differences.

The Claude edit hook (`scripts/claude_hooks.py`) counts per file, not per
line, so its shape and `Any` counts are compared file by file. The hook's
`BOUNDARY` modules are left out of the shape comparison, because
`house-rules.toml` exempts the same modules.

Run: `poetry run python scripts/house_rules_parity.py`. It exits 1 when any
rule differs from its audit by more than the line convention.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import sysconfig
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Final, TypeAlias

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
SCRIPTS: Final[Path] = ROOT / "scripts"
TREES: Final[tuple[str, ...]] = ("src/miri_py", "miri-framework/src/miri_framework")
#: How the old audits print a path, by the folder their path starts from.
MIRI_PY_TREE: Final[str] = "src/miri_py"
FRAMEWORK_TREE: Final[str] = "miri-framework/src/miri_framework"
MIRI_PY_PACKAGE: Final[str] = "miri_py/"
FRAMEWORK_PACKAGE: Final[str] = "miri_framework/"
PATH_SEPARATOR: Final[str] = "/"
GENERATED_NAME: Final[str] = "_miri.py"
PYTHON_GLOB: Final[str] = "*.py"
TEXT_ENCODING: Final[str] = "utf-8"

RUNNER: Final[str] = "house-rules"
RUNNER_ARGS: Final[tuple[str, ...]] = ("check", "--format", "json")
#: `check` exits 1 while a rule has no ceiling, which is every rule in H1.
RUNNER_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 1})
KEY_FINDINGS: Final[str] = "findings"
KEY_RULE_ID: Final[str] = "rule_id"
KEY_PATH: Final[str] = "path"
KEY_LINE: Final[str] = "line"
KEY_TEXT: Final[str] = "text"

RULE_BARE: Final[str] = "bare-container-annotation"
RULE_ANY: Final[str] = "any-in-annotation"
RULE_RAW: Final[str] = "raw-json-dict"
RULE_SHAPE: Final[str] = "isinstance-shape-test"

SCRIPT_BARE: Final[str] = "bare_generic_audit"
SCRIPT_UNTYPED: Final[str] = "untyped_audit"
SCRIPT_RAW: Final[str] = "raw_json_dict_audit"
SCRIPT_HOOKS: Final[str] = "claude_hooks"
#: The hook's own names for its two counts, `SHAPE` and `ANY_ANNOTATION`.
HOOK_SHAPE_ATTR: Final[str] = "SHAPE"
HOOK_ANY_ATTR: Final[str] = "ANY_ANNOTATION"
#: The hook counts an annotation that names `Any`; the rule's text holds it.
ANY_NAME: Final[re.Pattern[str]] = re.compile(r"\bAny\b")

EXIT_EQUAL: Final[int] = 0
EXIT_DIFFERENT: Final[int] = 1
INDENT: Final[str] = "    "

#: One finding's place: repo-relative path and line, from 1.
Place: TypeAlias = tuple[str, int]


@dataclass(frozen=True)
class Comparison:
    """One rule set beside one audit.

    Attributes:
        rule: The rule's id.
        audit: What the rule is compared with.
        audit_count: How many findings the audit has.
        rule_count: How many findings the rule has.
        only_audit: The audit's findings the rule lacks.
        only_rule: The rule's findings the audit lacks.
        moved: Findings both have, on different lines of one annotation, as
            (path, audit line, rule line).
    """

    rule: str
    audit: str
    audit_count: int
    rule_count: int
    only_audit: tuple[Place, ...]
    only_rule: tuple[Place, ...]
    moved: tuple[tuple[str, int, int], ...]

    @property
    def equal(self) -> bool:
        """Whether nothing differs beyond the line convention.

        Returns:
            True when each side's findings are the other's.
        """
        return not self.only_audit and not self.only_rule


def _load(name: str) -> ModuleType:
    """Import one of the old audits from `scripts/`.

    Args:
        name: The module's name, without `.py`.

    Returns:
        The module.
    """
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return __import__(name)


def _from_tree_parent(path: str) -> str:
    """Make a path the audits print relative to the trees' parents repo-relative.

    `untyped_audit.py` prints `miri_py/...` and `miri_framework/...`.

    Args:
        path: The path as the audit printed it.

    Returns:
        The path from the repo root.
    """
    if path.startswith(FRAMEWORK_PACKAGE):
        return FRAMEWORK_TREE + PATH_SEPARATOR + path.removeprefix(FRAMEWORK_PACKAGE)
    return MIRI_PY_TREE + PATH_SEPARATOR + path.removeprefix(MIRI_PY_PACKAGE)


def _from_source_root(path: str) -> str:
    """Make a path `raw_json_dict_audit.py` prints repo-relative.

    It prints a path below `src/` (`miri_framework/...`) for the framework,
    and below `src/miri_py/` (`features/...`) for miri-py.

    Args:
        path: The path as the audit printed it.

    Returns:
        The path from the repo root.
    """
    if path.startswith(FRAMEWORK_PACKAGE):
        return _from_tree_parent(path)
    return MIRI_PY_TREE + PATH_SEPARATOR + path


def run_rules() -> list[dict[str, object]]:
    """Run `house-rules check --format json` from the repo root.

    Returns:
        The findings that count, as the runner wrote them.

    Raises:
        SystemExit: The runner failed or wrote something unreadable.
    """
    runner = Path(sysconfig.get_path("scripts")) / RUNNER
    ran = subprocess.run(  # noqa: S603 - our own runner, fixed arguments
        [str(runner), *RUNNER_ARGS],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if ran.returncode not in RUNNER_EXIT_CODES:
        raise SystemExit(f"{RUNNER} failed ({ran.returncode}):\n{ran.stderr}")
    report = json.loads(ran.stdout)
    findings: list[dict[str, object]] = report[KEY_FINDINGS]
    return findings


def _places(findings: Iterable[dict[str, object]], rule: str) -> list[Place]:
    """The places of one rule's findings.

    Args:
        findings: Every finding the runner wrote.
        rule: The rule's id.

    Returns:
        Path and line of each of the rule's findings.
    """
    return [
        (str(finding[KEY_PATH]), int(str(finding[KEY_LINE])))
        for finding in findings
        if finding[KEY_RULE_ID] == rule
    ]


def bare_places() -> list[Place]:
    """What `bare_generic_audit.py` finds.

    Returns:
        Path and line of each bare container it counts.
    """
    audit = _load(SCRIPT_BARE)
    return [(bare.path, bare.line) for bare in audit.collect()]


def untyped_places() -> list[Place]:
    """What `untyped_audit.py` finds.

    Returns:
        Path and line of each annotation it counts.
    """
    audit = _load(SCRIPT_UNTYPED)
    return [
        (_from_tree_parent(site.path), site.line)
        for source in audit.SRCS
        for site in audit.scan(source).sites
    ]


def raw_places() -> list[Place]:
    """What `raw_json_dict_audit.py` finds, run from the repo root as CI does.

    Returns:
        Path and line of each raw mapping it counts.
    """
    audit = _load(SCRIPT_RAW)
    return [(_from_source_root(site.path), site.line) for site in audit._sites()]


def _anchors(path: Path) -> list[tuple[int, int, int]]:
    """Each annotation's audit line and the lines it spans.

    Args:
        path: A source file.

    Returns:
        For each parameter, return and assignment: the line an audit names
        it by, and the first and last line of the annotation or statement.
    """
    spans: list[tuple[int, int, int]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding=TEXT_ENCODING))):
        if isinstance(node, ast.arg) and node.annotation is not None:
            annotation = node.annotation
            spans.append((node.lineno, annotation.lineno, _end(annotation)))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.returns is not None:
                spans.append((node.lineno, node.returns.lineno, _end(node.returns)))
        elif isinstance(node, ast.AnnAssign | ast.Assign):
            spans.append((node.lineno, node.lineno, _end(node)))
    return spans


def _end(node: ast.expr | ast.stmt) -> int:
    """A node's last line.

    Args:
        node: The node.

    Returns:
        Its end line, or its first line when the parser gave none.
    """
    return node.end_lineno if node.end_lineno is not None else node.lineno


def _pair_moved(
    only_audit: Counter[Place], only_rule: Counter[Place]
) -> list[tuple[str, int, int]]:
    """Pair the findings that sit on two lines of one annotation.

    Removes each pair from both counters.

    Args:
        only_audit: The audit's unmatched findings.
        only_rule: The rule's unmatched findings.

    Returns:
        Path, audit line and rule line of each pair.
    """
    moved: list[tuple[str, int, int]] = []
    shared = {path for path, _ in only_audit} & {path for path, _ in only_rule}
    for path in sorted(shared):
        for anchor, first, last in _anchors(ROOT / path):
            audit_place = (path, anchor)
            rule_place = next(
                (
                    place
                    for place in sorted(only_rule)
                    if place[0] == path
                    and first <= place[1] <= last
                    and only_rule[place] > 0
                ),
                None,
            )
            if only_audit[audit_place] <= 0 or rule_place is None:
                continue
            only_audit[audit_place] -= 1
            only_rule[rule_place] -= 1
            moved.append((path, anchor, rule_place[1]))
    return moved


def compare(
    rule: str, audit: str, audit_places: list[Place], rule_places: list[Place]
) -> Comparison:
    """Set one audit's findings beside one rule's, by file and line.

    Args:
        rule: The rule's id.
        audit: What the rule is compared with.
        audit_places: The audit's findings.
        rule_places: The rule's findings.

    Returns:
        The comparison.
    """
    audit_count, rule_count = Counter(audit_places), Counter(rule_places)
    only_audit, only_rule = audit_count - rule_count, rule_count - audit_count
    moved = _pair_moved(only_audit, only_rule)
    return Comparison(
        rule=rule,
        audit=audit,
        audit_count=len(audit_places),
        rule_count=len(rule_places),
        only_audit=tuple(sorted((+only_audit).elements())),
        only_rule=tuple(sorted((+only_rule).elements())),
        moved=tuple(moved),
    )


def _source_files() -> list[Path]:
    """Every module the audits and the runner read.

    Returns:
        The two trees' modules, generated discovery modules left out.
    """
    return [
        path
        for tree in TREES
        for path in sorted((ROOT / tree).rglob(PYTHON_GLOB))
        if path.name != GENERATED_NAME
    ]


def compare_hook(
    rule: str,
    kind_attr: str,
    findings: list[dict[str, object]],
    keep: Callable[[dict[str, object]], bool],
) -> Comparison:
    """Set the edit hook's count of one kind beside a rule's, file by file.

    Args:
        rule: The rule's id.
        kind_attr: The hook's constant naming the kind it counts.
        findings: Every finding the runner wrote.
        keep: Which of the rule's findings the hook would count.

    Returns:
        The comparison, with each differing file's surplus listed at line 0.
    """
    hook = _load(SCRIPT_HOOKS)
    kind = getattr(hook, kind_attr)
    skipped = rule == RULE_SHAPE
    audit_counts: Counter[str] = Counter()
    for path in _source_files():
        relative = path.relative_to(ROOT).as_posix()
        if skipped and _is_boundary(hook, relative):
            continue
        audit_counts[relative] += hook._findings(path.read_text(TEXT_ENCODING))[kind]
    rule_counts = Counter(
        str(finding[KEY_PATH])
        for finding in findings
        if finding[KEY_RULE_ID] == rule and keep(finding)
    )
    only_audit = +(audit_counts - rule_counts)
    only_rule = +(rule_counts - audit_counts)
    return Comparison(
        rule=rule,
        audit=f"{SCRIPT_HOOKS}.py {kind}, by file",
        audit_count=sum(audit_counts.values()),
        rule_count=sum(rule_counts.values()),
        only_audit=tuple(sorted((path, 0) for path in only_audit.elements())),
        only_rule=tuple(sorted((path, 0) for path in only_rule.elements())),
        moved=(),
    )


def _is_boundary(hook: ModuleType, relative: str) -> bool:
    """Whether the edit hook lets a module test shapes.

    Args:
        hook: `scripts/claude_hooks.py`, imported.
        relative: The module's repo-relative path.

    Returns:
        True for a module in `BOUNDARY` or under `BOUNDARY_FOLDERS`.
    """
    return relative in hook.BOUNDARY or relative.startswith(hook.BOUNDARY_FOLDERS)


def _names_any(finding: dict[str, object]) -> bool:
    """Whether an `any-in-annotation` finding names `Any`, as the hook counts.

    Args:
        finding: One finding.

    Returns:
        True when the annotation's text holds the name `Any`.
    """
    return ANY_NAME.search(str(finding[KEY_TEXT])) is not None


def _counts_all(finding: dict[str, object]) -> bool:
    """Keep every finding.

    Args:
        finding: One finding.

    Returns:
        True.
    """
    return True


def render(comparison: Comparison) -> list[str]:
    """Print one comparison.

    Args:
        comparison: The comparison.

    Returns:
        Its lines.
    """
    verdict = "equal" if comparison.equal else "DIFFERENT"
    lines = [
        f"{comparison.rule} vs {comparison.audit}: audit {comparison.audit_count}, "
        f"rule {comparison.rule_count}, {verdict}"
    ]
    for heading, places in (
        ("only the audit has", comparison.only_audit),
        ("only the rule has", comparison.only_rule),
    ):
        if places:
            lines.append(f"{INDENT}{heading} ({len(places)}):")
            lines += [f"{INDENT * 2}{path}:{line}" for path, line in places]
    if comparison.moved:
        lines.append(f"{INDENT}same annotation, other line ({len(comparison.moved)}):")
        lines += [
            f"{INDENT * 2}{path}: audit line {audit}, rule line {rule}"
            for path, audit, rule in comparison.moved
        ]
    return lines


def main() -> int:
    """Compare every rule that replaces an audit, and print the differences.

    Returns:
        0 when every rule matches its audit, 1 otherwise.
    """
    findings = run_rules()
    comparisons = [
        compare(
            RULE_BARE,
            f"{SCRIPT_BARE}.py",
            bare_places(),
            _places(findings, RULE_BARE),
        ),
        compare(
            RULE_ANY,
            f"{SCRIPT_UNTYPED}.py",
            untyped_places(),
            _places(findings, RULE_ANY),
        ),
        compare(
            RULE_RAW,
            f"{SCRIPT_RAW}.py",
            raw_places(),
            _places(findings, RULE_RAW),
        ),
        compare_hook(RULE_SHAPE, HOOK_SHAPE_ATTR, findings, _counts_all),
        compare_hook(RULE_ANY, HOOK_ANY_ATTR, findings, _names_any),
    ]
    for comparison in comparisons:
        print("\n".join(render(comparison)))
    same = all(comparison.equal for comparison in comparisons)
    return EXIT_EQUAL if same else EXIT_DIFFERENT


if __name__ == "__main__":
    raise SystemExit(main())
