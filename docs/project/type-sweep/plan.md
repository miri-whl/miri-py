# Type sweep: model the data, drop the isinstance checks

**Status**: 🚧 T0 built on December 23 (gates and hooks); T1 next
**Priority**: HIGH. It runs before the rest of J4, whose history rules would read more `--describe` JSON.
**Estimated duration**: seven steps, one commit each
**Branch**: `feat/shared-layout-j4-rules`, after the J4 lifecycle commit (the owner chose to keep one branch)
**Predecessor**: `vocabulary-and-encapsulation-audit-2026-09-09.md`, whose Finding 7 (`Any`) was left at 96

## Why this phase exists

The code tests the types of values that should already have one. There are 582 `isinstance` calls in
`src/miri_py` and `miri-framework/src`, and 338 of them narrow a value whose declared type is `Any`,
`JsonValue` or a union with `Any`. The declared types are honest: basedpyright's
`reportUnnecessaryIsInstance` finds only two calls that a declared type already answers. The checks pile up
because raw JSON, TOML and YAML pass through the code as dicts, and each reader walks them with `.get()` and
`isinstance` instead of reading a model. CLAUDE.md forbids this ("`model_validate` at the boundary").

The earlier passes missed it because of what the two gates count:

- `scripts/untyped_audit.py` counts `Any` and `object` written in an annotation. It skips `JsonValue` on
  purpose, and it can't see a bare `dict`, `list` or `tuple`, which means `Any` inside. There are 42 of those.
- `scripts/raw_json_dict_audit.py` asks for the `JsonObject` alias instead of `dict[str, JsonValue]`.

Changing `dict[str, Any]` to `JsonObject` satisfies both gates and leaves the data unmodelled. `JsonValue` is a
union, so every read of it then needs an `isinstance`.

The worst single source is `WheelContext.agent_metadata_json`
(`src/miri_py/features/score/engine/context.py:340`), which returns a bare `tuple`. CLAUDE.md names
`context.py` as the single reader of the wheel, and its 30 callers get `Any`.

The models mostly exist already, on the writing side: `DescribeDocument` and `DescribeCommand` in
`miri_framework/cli/describe.py`, and `SdkManifest`, `UsagePatternsDocument` and `MigrationGuide` in
generate's builders. The checks that read those documents back don't use them.

## Baseline, measured on December 23 at `90f63a9`

| Measure | Count |
|---|---|
| `isinstance` calls | 582 |
| on `Any` / `JsonValue` / `Any \| None` | 161 / 155 / 22, so **338** |
| on AST nodes | 157 |
| on a union of our own classes | 79 |
| on one class, narrowing to a subclass | 8 |
| calls basedpyright finds unnecessary | 2, plus 2 comparisons that never change |
| bare `dict`, `list` or `tuple` annotations | 42 |
| enums with no methods | 76 of 119 |
| `outcome.status is OutcomeStatus.X` outside `CheckOutcome` | 15 |
| models with no methods | 188 of 402 Pydantic models, 28 of 66 dataclasses |

Where the 338 loose calls are:

| Source of the data | Calls | Step |
|---|---|---|
| agent-metadata JSON in the score engine | 113 | T3 |
| consume brief and the MCP context server | 73 | T4 |
| `--describe` and changelog JSON (`cli_checks`, `operators/cli*`) | 65 | T1 |
| pyproject, version, schema and config | 30 | T5 |
| generate | 25 | T5 |
| other | 18 | T5 |
| `linter/`, deleted in 0.14.0 | 8 | none |
| analyze | 6 | T5 |

`poetry run python scripts/isinstance_audit.py --detail` lists every loose call.

## Decided by the owner on December 23

1. **Order.** The sweep runs before the rest of J4, starting with the `--describe` and changelog documents,
   which the J4 history rules will read.
2. **Foreign documents parse item by item.** A `--describe`, changelog or agent-metadata document comes from
   someone else's wheel or CLI. At the boundary, each entry is validated into a strict model, and an entry
   that fails becomes a typed problem the check can report. Past the boundary, code sees only models. A
   strict model for the whole document would lose the verdicts on every good entry because of one bad one.
3. **Unions become result objects.** A result-or-error union (`Ran | str`, `tuple[...] | CheckOutcome`,
   `str | Problem`) becomes one result class with methods. The consume envelopes get methods on a shared
   base, so callers stop asking which class they hold.
4. **Ratchets in `make audits` and CI.** Unnecessary `isinstance` and bare generics are gated at 0; the
   loose `isinstance` count gets a ceiling that each step lowers.

## Steps

Each step is one commit, ends with `make qa-quick`, `make mypy-check`, `make test-ci` and `make audits`
green, and lowers the loose ceiling to what it measures.

### T0. Measure and gate ✅ built December 23

- [x] `scripts/isinstance_audit.py`: copies the sources, wraps each `isinstance` argument in `reveal_type`,
      runs basedpyright (a new dev dependency, configured in `[tool.basedpyright]` with only its three
      "unnecessary test" rules on) and groups the calls by revealed type. Ceiling **336** loose calls.
- [x] `scripts/bare_generic_audit.py`: a container annotation with no parameters. It counted 68, not the
      42 a first grep found (it missed `Final[dict]`, `set | None` and nested ones). Ceiling **39**.
- [x] The 2 unnecessary calls and the 2 comparisons that never change are fixed; `basedpyright` gates
      them at 0.
- [x] 25 bare annotations typed. The rest can't be typed honestly without the models later steps add:
      typing `agent_metadata_json` as `tuple[JsonValue, str | None]` gave 71 mypy errors in its callers
      (T3), and `engine/rules.py` and `engine/policy.py` as `JsonObject` gave 35 (T5). So bare generics
      are a ceiling each step lowers, not a gate at 0.
- [x] The two generated `_miri.py` copies are not counted: their `get_agent_metadata() -> dict` follows the
      standard's own example (`def get_agent_metadata() -> Dict`), and the template writes it into every
      producer's package. Changing it is the owner's call.
- [x] All three in `ci.yml` and `make audits`.
- [x] `.pre-commit-config.yaml` runs CI's commands (ruff with pyproject's rules, mypy, `make audits`, fast
      tests) and is installed in this clone. Its ruff hook had carried its own ignore list, which switched
      off F401, F821, F841, E722 and B007; mypy was commented out; no audit ran.
- [x] `.claude/settings.json` (new) runs `scripts/claude_hooks.py`: after each edit to a source file, a
      check that the file has no more bare containers, dict/list shape tests or `Any` annotations than at
      HEAD; at the end of a turn that changed Python, the three gates, blocking once.

### T1. `--describe` and changelog (65 calls)

- [ ] One reader per document, shared by every check: `--describe` parsed into `DescribeCommand` entries
      item by item, reusing the writer's models where a check doesn't judge a field's presence. Where a check
      does judge it (032 judges a missing `deprecated_since`), the reader's model allows it to be absent.
- [ ] Rewrite `operators/cli_subject.py`, `cli_checks/*` and `operators/cli.py` on the reader, my J4
      lifecycle code included (`surfaces.py`, `lifecycle.py`, `deprecation.py`).
- [ ] Replace the result-or-error unions in `cli_checks` with result objects.
- [ ] Done when: no loose `isinstance` left in `cli_checks/` or `operators/cli*`, and conformance on miri and
      both fixcli variants unchanged.

### T2. Outcome and enum leaks

- [ ] `CheckOutcome.passed`, `.failed` and `.skipped`; the 15 outside comparisons use them.
- [ ] Enum-keyed tables defined outside their enum that describe the enum itself (the two `Severity` tables
      in `engine/models.py:105` and `scoring/__init__.py:266` first) become enum properties. Tables that
      choose presentation (colours, labels in a CLI) stay in the front end, because the layer rules keep
      presentation off domain types.

### T3. Agent-metadata documents in the score engine (113 calls)

- [ ] `WheelContext` gains one typed reader per document (SDK manifest, API index, usage patterns, migration
      guide, lifecycle), item by item as in decision 2.
- [ ] The document models move to where both generate and score may import them. `tests/unit/test_layout.py`
      decides the place; the move is proposed to the owner before it's made.
- [ ] Rewrite the implementations and probes on the readers.

### T4. Consume brief and the MCP context server (73 calls)

- [ ] The envelope union gets methods on a shared base (decision 3). `consume/brief/builder.py` holds 21 of
      the tests.
- [ ] `consume/brief/readers.py` and `published.py` read models.

### T5. Everything else (79 calls)

- [ ] pyproject, version, schema and config readers; generate; analyze; the rest.
- [ ] `linter/` is left alone: 0.14.0 deletes it.

### T6. Logic outside its model

- [ ] Hand-check about 10 candidates where a function outside a model computes from its fields: `docs_row`
      (`DocsLens`), `_layout_row` (`LayoutLens`), `examples_row` (`ExamplesLens`), `verify_symbol`
      (`IndexClaim`), `_report_outcome` (`CheckOutcome`) and the rest of the lens's list. Renderers and `of()`
      mappers stay where they are.

## Done when

- Loose `isinstance` calls are 0, apart from a short allowlist in the audit script, each entry with its
  reason (a generic JSON walker such as canonical hashing, for example).
- Unnecessary `isinstance` 0, bare generics 0, both gated.
- Conformance on miri, the fixcli variants and the dogfood pins are unchanged at every step.

## Open

- Whether the discovery-module template should declare `get_agent_metadata() -> dict[str, JsonValue]`
  (or the standard's example should change first). Until then the two generated copies stay out of the
  bare-container count.
- A write-up for the other teams, once the hooks have held through a few steps here.
