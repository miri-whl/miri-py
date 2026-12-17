# Adding a check

The repository is private during incubation, and access is by invitation.

The Miri Standard defines every check that miri-py runs in a YAML file of its own. The standard publishes those
files as the `miri-standard-checks` wheel, and miri-py implements what each definition describes.

## Where the definitions come from

`pyproject.toml` pins `miri-standard-checks` to the 0.8.0 release wheel by URL and SHA-256. At run time
`miri_py.features.score.get_registry()` loads the definitions from that installed package and records the standard
version and commit in its `provenance`. At 0.8.0 the Python wheel family has 45 definitions, of which 43 are active
(`MIRI-PY-010` and `MIRI-PY-016` are withdrawn). Code must not hard-code that count, because it changes between
releases; `get_registry().active()` returns the current set.

A definition fixes the check's ID, level (MUST or SHOULD), weight, severity and its capability requirements
(execution, network, a previous release). Never write an ID the standard has not published, and never assign a
severity or weight in miri-py. `scripts/check_id_audit.py` (run by `make audits` and CI) fails on any `MIRI-*-NNN`
literal that the registry does not define.

`make sync-checks` downloads the pinned checks wheel, verifies its SHA-256, validates every definition against the
standard's check schema, and copies the shared JSON Schemas into `src/miri_py/schemas/`. The definitions themselves
are never copied; miri-py always reads them from the installed package.

## Binding a check to its implementation

Each active check needs one rule file at `src/miri_py/features/score/engine/policy/rules/<family>/<ID>.yaml`. The families
are `python-wheel`, `cli`, `surface` and `consumer`, wired in `src/miri_py/miri.yaml`. A rule names one of four
operators from `miri-framework/src/miri_framework/engine/operators-v1.json`: `document.schema_valid`, `cli.invoke`,
`mcp.invoke` or `native`.

A declarative rule is data. This is the whole rule for `MIRI-PY-008`:

```yaml
check: MIRI-PY-008
rule:
  operator: document.schema_valid
  document: usage-patterns.json
  schema: usage-patterns-v1.json
  required: true
proof:
  fixtures:
    passes:
    - conforming-wheel
    fails:
    - usage-patterns-absent
    - usage-patterns-invalid
```

Every declarative rule lists `proof.fixtures`. `miri-framework/tests/framework_suite/unit/test_rules.py` builds each
fixture wheel and runs the rule against it: a `passes` fixture must pass and a `fails` fixture must fail. Use a
declarative operator when one fits. `scripts/declarative_audit.py` enforces a floor on the declarative count.

A native rule points at Python:

```yaml
check: MIRI-PY-001
rule:
  operator: native
  binding: miri_py.features.score.engine.implementations:check_wheel_structure
```

## Writing a native implementation

A native check is a function with this signature:

```python
def check_wheel_structure(context: WheelContext, definition: CheckDefinition) -> CheckOutcome:
    ...
```

- Put it in the module for its category under `src/miri_py/features/score/engine/implementations/` (for example
  `packaging.py`, `freshness.py`, `network.py`). Re-export it from that package's `__init__.py`; the dotted binding
  then stays stable when a module is split.
- Read the wheel only through `WheelContext` in `checks/context.py`. If a check needs a fact the context does not
  expose, add a property there instead of opening the archive in the check.
- Return a `CheckOutcome` (pass, fail with violations, or skip with a standard reason). Take the check's severity and
  violation units from `definition`.
- Write the docstring with the check ID and Google-style Args and Returns.

The rule loader raises `RuleError` on an unknown operator, an undeclared argument, a field the definition owns, an
unknown check ID, a missing schema or a binding that does not import. An active check with no rule file still runs:
it reports `not_implemented` with a blocker naming the gap.

## Testing

- Add cases to `tests/unit/linter/checks/`. `test_implementations.py` shows the pattern: build a fixture wheel in
  `tmp_path`, run `run_checks` with the registry, and assert on the outcome for the check ID.
- Include at least one case where the check fails, as well as the passing case.
- Run `make test-unit` and `make audits` before you open a pull request.

## When the standard adds a check

1. Move the `miri-standard-checks` pin in `pyproject.toml` and the `CHECKS_WHEEL_URL` and `CHECKS_WHEEL_SHA256`
   values in `make/lint.mk` to the new release in the same change.
2. Run `poetry install` and `make sync-checks`.
3. Update `expected_active` in `src/miri_py/miri.yaml`. The registry refuses to load when the active count differs.
4. Write a rule file and tests for each new definition.
