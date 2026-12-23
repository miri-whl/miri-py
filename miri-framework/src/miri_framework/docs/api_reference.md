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

Booting is the whole of setup — everything below reads the wiring this
established:

```python
from miri_framework.config import (
    FrameworkConfigError,
    configure_from_package,
    current,
)

try:
    configure_from_package("miri_py")
except FrameworkConfigError as error:
    raise SystemExit(f"no usable miri.yaml: {error}")

wiring = current()
print(wiring.product_distribution, wiring.family_config("cli").definitions_dir)
```

## The rule engine

- `miri_framework.engine.rules.load_rules(...)` — validate and compile
  every rule file against `rule-v1.json` + `operators-v1.json`; an
  unknown operator, a duplicate rule, or an unimportable `native`
  binding raises `RuleError` and the run does not continue.
- `miri_framework.engine.runner.run_family_checks(family, subject=None)`:
  run a behavioural family against a `CliSubject`, or against the
  family's configured subject when None. A check with no rule reports
  skipped with its weight forfeited, never silently passed.
- Operators: `native`, `document.schema_valid`, `cli.invoke`
  (argv/stdin/exit-code/stdout-JSON dotted-path grammar/stream
  regexes), `mcp.invoke` (one JSON-RPC exchange judged on the raw
  response and the section-4 envelope).
- `cli.invoke` names a subject's commands by what they are. `command`
  (`mutating`, `destructive`; `{}` admits any) chooses from the
  subject's `--describe`, and `{command}` stands for the first command
  admitted, or for each with `each: true`. `{removed_surface}` stands for
  each surface the subject declares removed (none makes the rule not
  applicable), `{declared_codes}` in an `in` list for the codes it adds,
  and `{describe:<dotted.path>}` for a value in its `--describe`.
- `miri_framework.operators.cli_subject`: `CliSubject(argv,
  declarations)` is the program a cli run judges, and it reads its
  `--describe` once. `load_declarations(path)` reads the subject's
  `miri-cli.json` (a missing file declares nothing), and
  `declarations_schema()` is that file's JSON Schema, shipped as
  `operators/miri-cli-v1.json`.

Running a family returns outcomes, never a verdict — grading is a
separate decision made from them:

```python
from miri_framework.engine.rules import RuleError
from miri_framework.engine.runner import run_family_checks

try:
    outcomes = run_family_checks("cli")
except RuleError as error:
    raise SystemExit(f"rule file is not usable: {error}")

for outcome in outcomes:
    print(outcome.check_id, outcome.status.value)
```

## Scoring and reporting

- `miri_framework.scoring` — the two-score model: additive conformance
  over assessed weight and severity-based health; `GradeBand` includes
  `undetermined`, the verdict when a MUST was forfeited.
- `miri_framework.cli.conformance.build_report(family, outcomes,
  subject=None)`: the graded family report, with its counts,
  `must_forfeited` and the verdict in the scorer's own vocabulary. A
  conditional check whose condition does not apply counts as covered.

The two scores answer different questions, so build both from the same
outcomes. A skipped check is not a failure: it leaves the denominator
rather than costing points, which is how a run reports full marks and
still withholds the verdict.

```python
from miri_framework.engine.findings import (
    CheckOutcome,
    OutcomeStatus,
    Severity,
    SkipReason,
    Violation,
)
from miri_framework.scoring import health_score

outcomes = [
    CheckOutcome(check_id="MIRI-PY-001", status=OutcomeStatus.PASSED),
    CheckOutcome(
        check_id="MIRI-PY-007",
        status=OutcomeStatus.FAILED,
        violations=[
            Violation(
                check_id="MIRI-PY-007",
                severity=Severity.HIGH,
                message="api_index entry names a module that does not import",
            )
        ],
    ),
    CheckOutcome(
        check_id="MIRI-PY-015",
        status=OutcomeStatus.SKIPPED,
        skip_reason=SkipReason.EXECUTION_DISABLED,
    ),
]

health = health_score(outcomes)
print(health.score, health.method, health.profile, health.violation_count)
```

`build_lint_report(outcomes, registry, name, version)` turns the same
outcomes plus a `CheckRegistry` into a `LintReport` — the wire document
(`lint-report-v1`) the console, HTML and PDF renderers all read, carrying
`ReportArtifact`, `SubstanceMetrics` and the per-section `SectionScore`
rows.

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

A provider answers absence as absence. `ok` stays true and `present`
goes false, so the agent stops looking instead of retrying an error:

```python
from miri_framework.mcp.envelope import AbsentEnvelope, DocumentEnvelope

def document(package: str, name: str, shipped: dict):
    if name not in shipped:
        return AbsentEnvelope(
            package=package, name=name, reason="the package ships no such document"
        )
    return DocumentEnvelope(
        package=package, name=name, document=shipped[name], present=True
    )
```

URLs read out of package metadata are untrusted input. Classify them
before anything dereferences one:

```python
from miri_framework.consume import UrlDisposition, guard_all

for verdict in guard_all(["https://example.com/docs", "javascript:alert(1)"]):
    emittable = verdict.disposition is UrlDisposition.INERT
    print(verdict.raw, verdict.disposition.value, "show" if emittable else "refuse")
```

`INERT` means the guard found nothing against the URL. It parses, its
scheme is allowed, it carries no credentials, and it does not point at a
private, loopback, link-local or cloud-metadata address. The guard
resolves no hostname and fetches nothing. It makes no claim about where
the URL leads. This value was called `inert-safe` in 0.8.7 and earlier.

The task step lists are data, not advice — `TASK_STEPS` gives the
ordered `StepSpec` rows for each `TaskId`, each naming its action and
the vehicle that carries it:

```python
from miri_framework.consume import TASK_STEPS, TaskId

for step in [s for s in TASK_STEPS if s.task is TaskId.FIRST_USE]:
    print(step.ordinal, step.action.value, step.vehicle.value, step.purpose)
```

## Where the surface lives

215 public symbols, by subsystem — the module to import from when you
know what you want:

- **engine** (39): `CheckRegistry`, `CheckDefinition`, `CheckProvenance`,
  `CheckOutcome`, `Violation`, `Severity`, `SkipReason`, `OutcomeStatus`,
  `Tier`, `CheckPolicy`, `CheckFamily`, `CheckTarget`, `CheckScoring`,
  `SeveritySpec`, `Requirement`, `CheckExamples`, `CheckUrls`.
- **scoring** (36): `health_score`, `conformance_score`, `HealthScore`,
  `ConformanceScore`, `GradeBand`, `ScoringConfig`, `ScoreExplanation`,
  `ScoreDisposition`, `ViolationSeverity`, `ViolationCount`,
  `TieredPenaltySystem`, `RiskWeightedComposite`, `ExponentialDecaySystem`,
  `QualityLevel`, `AnnexParameters`, `MethodSettings`.
- **reporting** (35): `build_lint_report`, `LintReport`, `ReportArtifact`,
  `SubstanceMetrics`, `SubstanceDocument`, `LayoutNode`, `WheelLayout`,
  `SectionTier`, `CategoryTable`, `CheckRow`, `FailureCard`, `FirstMove`,
  `ConformanceDetail`, `HealthDetail`, `EnvironmentalSkip`,
  `PdfRenderError`, `ChromeNotFoundError`.
- **mcp** (36): `MetadataProvider`, `DocumentEnvelope`, `AbsentEnvelope`,
  `ListEnvelope`, `PackageRow`, `ApiIndexEnvelope`, `GraphEnvelope`,
  `PatternsEnvelope`, `ResolveEnvelope`, `ErrorEnvelope`,
  `InitializeResult`, `ServerCapabilities`, `ServerInfo`, `ToolArguments`,
  `JsonRpcRequest`, `DiscoveryErrorCode`, `InvocationLog`.
- **consume** (38): `BriefBuilder`, `ConsumptionBrief`, `TASK_STEPS`,
  `TaskId`, `StepSpec`, `StepAction`, `StepOutcome`, `StepStatus`,
  `Vehicle`, `guard_all`, `GuardedUrl`, `UrlDisposition`, `Antipattern`,
  `TestDouble`, `TestPattern`, `SymbolFinding`, `SymbolStatus`,
  `DocumentState`, `LifecycleFacts`, `RetrievalMode`, `Attribution`.
- **integration** (10): `AgentEvent`, `EventSubject`, `EventKind`,
  `EventPhase`, `PackageKind`, `TriggerEngine`, `TriggerResponse`,
  `Finding`, `FindingLevel`.
- **config** (14): `configure`, `configure_from_package`, `current`,
  `FrameworkConfig`, `FamilyConfig`, `FrameworkConfigError`,
  `ArtifactContext`, `SupportStatus`, `SectionScore`, `section_scores`,
  `normalize_name`, `same_distribution`, `utc_stamp`.
- **operators** (5): `invoke`, `schema_valid`, `dig`, `field_violations`,
  `Absent` — the vocabulary rule files compile against.
