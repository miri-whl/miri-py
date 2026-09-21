# Booting a product

`examples/quickstart.py` builds wiring in memory and stops before running
a family. This is the rest of that path: what a real product ships, and
why the kernel refuses anything less.

## The one file the kernel reads unprompted

A product ships `miri.yaml` beside its package root. Nothing in engine
code names any of these locations — the wiring travels inside the wheel,
so the tool works the same however it was installed.

```yaml
family: python-wheel
engine:
  assets_package: demo_product
  logo: logo.png
  product_distribution: demo-product
families:
  python-wheel:
    definitions: checks/data
    policy: policy
    rules: policy/rules/python-wheel
    schemas: schemas
    expected_active: 43
    expected_total_weight: 100
  cli:
    definitions: checks/data/cli
    rules: policy/rules/cli
    # How to invoke the subject under test; {python} becomes the
    # running interpreter. Artifact families omit this and open a file.
    subject: ["{python}", "-m", "demo_product"]
```

Relative paths resolve against the product package's installed
directory. Load it with:

```python
from miri_framework.config import configure_from_package

config = configure_from_package("demo_product")
```

## Why the sketch cannot run a family

`run_family_checks(family)` reaches `load_family`, which does three
things before returning a single check:

1. Reads every `*.yaml` in the family's definitions directory and
   validates each against the `CheckDefinition` model.
2. Reads the family's provenance file and compares a content hash over
   the directory against the hash recorded there.
3. Requires the active weights to sum to 100.

A mismatch raises `CheckRegistryError` rather than scoring. That is
deliberate: a score is only meaningful against definitions the committee
published, so the registry refuses to grade against definitions that
drifted, and it cannot be talked out of it by a plausible-looking
directory. It is also why no example forges one — an example that
demonstrated bypassing provenance would be teaching the wrong lesson.

## Running a family

With a real product configured:

```python
from miri_framework.cli.conformance import build_report
from miri_framework.engine.runner import run_family_checks

outcomes = run_family_checks("cli")
report = build_report("cli", outcomes)
print(f"{report.passed} pass / {report.failed} fail — grade: {report.grade}")
```

A check with no rule yet reports skipped with its weight forfeited.
Coverage stays visible rather than being silently passed, and a
forfeited MUST withdraws the verdict: the run reports `undetermined`
rather than claiming a conformance it never assessed.

## Failure modes, and what they mean

| Raised | Means |
|---|---|
| `FrameworkConfigError: not configured` | Nothing called `configure`; the engine will not guess a default location |
| `FrameworkConfigError: declares no family` | `miri.yaml` has no such block — absent wiring is not default wiring |
| `CheckRegistryError: does not match its provenance` | The vendored definitions drifted from the recorded hash |
| `RuleError` | A rule file is invalid or names an unimportable binding; the run stops rather than continuing past it |
