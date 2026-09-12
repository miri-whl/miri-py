# linter/reporting/ — archived 2026-09-11

The whole package, 1,476 source lines across five modules, plus its 948
lines of tests. Moved, not deleted.

## Why

Nothing reached it. Five independent checks, all agreeing:

| Check | Result |
|---|---|
| Imports from outside the package | none |
| In `sys.modules` after loading the full CLI *and* the full linter | none |
| Every public name it defines, used externally | none — all 12 |
| What `miri lint` actually renders with | `display_rich_results` in `lint_cmd` |
| A CLI flag routing to it | none |

The two apparent external users were false positives: `overflow="fold"`
is a Rich `Table.add_column` keyword, and `shortened` appears in a
comment.

## How it died

Its only consumer was `src/miri_py/cli/lint.py`, deleted on 2026-09-08
in `d80603a` — a 1,839-line orphaned duplicate of the real `lint`
command. That commit's own message recorded the consequence and it was
never acted on:

> Separately, linter/reporting/ (409 statements) is now referenced by
> nothing, cli/lint.py having been its only consumer.

## What archiving does and does not fix

It does **not** move the quality counters. Measured before the move:

| | inside the package |
|---|---|
| `Any` in the type system | 0 of 51 |
| Untyped annotations | 0 of 53 |
| ruff findings | 0 |
| mypy errors | 0, across its 5 files |

Coverage moves a third of a point — the package is 466 statements at
73% (`enhanced_console.py` alone at 52%), so the total goes 85.09% →
85.42%.

What it does fix is the advertised surface and the maintenance cost.
`EnhancedConsoleReporter` was in our own `sdk-manifest.json` with
`file: linter/reporting/enhanced_console.py` and a documented
`render_detailed_report` signature, so an agent reading the manifest
would find a reporter it could construct and call that renders nothing
any product path produces. That is the same defect as `CodeAnalyzer` and
`LinterConfig`.

And it was costing real work. On 2026-09-11 a live defect was found and
fixed in `_render_layer_panel` (`116255f`): the block rendering external
tool results was gated on the Standard WHL layer and read that layer's
copies of the four `*_result` fields, which the Standard WHL validator
never populates — so the panel offered install commands for four tools
that had just run. Correct finding, real fix, applied to code nobody
runs.

## The tests that did not catch any of this

`test_enhanced_console.py` asserts that methods exist:

```python
assert hasattr(reporter, method_name)
assert callable(getattr(reporter, method_name))
```

and calls the entry point with a swallowed exception:

```python
try:
    reporter.render_detailed_report(None)
except (AttributeError, TypeError):
    pass  # Expected due to None argument
```

which passes whether or not the method works. Same shape as
`LinterConfig`'s 222 passing tests.

`test_violation_analyzer.py` (536 lines, 96% coverage) is the exception:
it exercises real grouping logic. If Phase 4.0 wants category or PEP
grouping, that module is the one to bring back.

## Exclusions

`archive/` is already out of pytest (`norecursedirs`), ruff
(`extend-exclude`), mypy (`exclude`), coverage (`omit`), both audit
walkers, CI (scoped to `src/` and `tests`), and the built wheel.
