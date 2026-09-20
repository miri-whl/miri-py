# miri-framework API reference

The kernel every miri-* tool shares. A product supplies configuration
and data; the framework supplies the machinery.

## Booting

- `miri_framework.config.configure_from_package(package)` — read the
  product's `miri.yaml` (engine assets, product distribution, one block
  per check family: definitions dir, rules dir, optional subject argv).
- `miri_framework.config.current()` — the resolved wiring;
  `current().family_config(name)` for one family,
  `current().product_distribution` for the product's identity.

## The rule engine

- `miri_framework.engine.rules.load_rules(...)` — validate and compile
  every rule file against `rule-v1.json` + `operators-v1.json`; an
  unknown operator, a duplicate rule, or an unimportable `native`
  binding raises `RuleError` and the run does not continue.
- `miri_framework.engine.runner.run_family_checks(family)` — execute a
  behavioural family against its configured subject; a check with no
  rule reports skipped with its weight forfeited, never silently passed.
- Operators: `native`, `document.schema_valid`, `cli.invoke`
  (argv/stdin/exit-code/stdout-JSON dotted-path grammar/stream
  regexes), `mcp.invoke` (one JSON-RPC exchange judged on the raw
  response and the section-4 envelope).

## Scoring and reporting

- `miri_framework.scoring` — the two-score model: additive conformance
  over assessed weight and severity-based health; `GradeBand` includes
  `undetermined`, the verdict when a MUST was forfeited.
- `miri_framework.cli.conformance.build_report(family, outcomes)` — the
  graded family report: counts, `must_forfeited`, and the verdict in
  the scorer's own vocabulary.

## The CLI kit

- `miri_framework.cli.output` — the machine envelope: stamped
  `schema_version`, closed `ErrorCode` vocabulary with derived
  suggestions, `emit_success` / `emit_error`.
- `miri_framework.cli.context` — the shared command context
  (`MIRIContext`; `MIRIContext.of(ctx)` is the one way to read it).
  CLI surface is shell-consumed and so excluded from api_index (§5.4).
- `miri_framework.cli.describe` / `.deprecations` — the `--describe`
  document generated from live click objects, and the canonical
  retiring-surface record (`DeprecationRecord`).
- `miri_framework.cli.doctor` / `.distribution` — diagnostic and
  release-lifecycle payload shapes.

## The consumption side

- `miri_framework.mcp` — the MCP wire layer behind a provider protocol;
  `serve(provider)` never constructs its own source.
- `miri_framework.consume` — the brief builder (`BriefBuilder(provider)`)
  and its vocabulary: attribution, retrieval modes, pointer
  confinement.
- `miri_framework.integration` — agent-event-v1 models
  (`AgentEvent`, `EventSubject` with the `package_kind` conditional
  grammar) and the trigger engine (`TriggerEngine(builder)`).
