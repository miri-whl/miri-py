# Troubleshooting

## "load_rules needs a registry or an explicit id set"

The engine was asked to load rules without knowing which checks are
active. Boot first: `configure_from_package("<product>")`, or pass
`active_ids` explicitly.

```python
from miri_framework.config import configure_from_package
from miri_framework.engine.rules import get_rules

configure_from_package("miri_py")
rules = get_rules("cli")
print(len(rules), "rule(s) compiled for the cli family")
```

## RuleError: operator ... is not in the vocabulary

The rule file names an operator `operators-v1.json` does not declare.
An unknown operator aborts the run rather than skipping the check — a
skipped check would silently forfeit weight the rule believed it was
verifying.

## RuleError: unimportable native binding

A `native` rule names `module:function` that does not resolve in this
environment. The loader refuses to run: a missing implementation must
fail loudly, never report the check as skipped.

Both rule defects surface as `RuleError`. Catch it at the boundary and
report it — never let it read as a check that merely did not run:

```python
from miri_framework.engine.rules import RuleError
from miri_framework.engine.runner import run_family_checks

try:
    outcomes = run_family_checks("cli")
except RuleError as error:
    raise SystemExit(f"rule file is not usable: {error}")
```

## "no subject configured for this family"

A behavioural rule (cli.invoke / mcp.invoke) ran for a family whose
`miri.yaml` block declares no `subject` argv. Add
`families.<family>.subject`; `{python}` expands to the running
interpreter.

## A family grades `undetermined` with zero failures

Working as specified: a MUST-level check with no rule file forfeits its
weight and withdraws the verdict. Cover the MUSTs or accept the honest
grade — forfeit is not exclusion, and only exclusion can remove an
obligation from the denominator.

To see which checks withdrew the verdict, read the outcomes rather than
the number:

```python
from miri_framework.engine.findings import OutcomeStatus

def unassessed(outcomes):
    return [
        outcome.check_id
        for outcome in outcomes
        if outcome.status is OutcomeStatus.SKIPPED and outcome.skip_reason
    ]
```

## A report renders without a PDF

`PdfRenderError` and `ChromeNotFoundError` mean the HTML was produced
but no browser was found to paginate it. The JSON and console outputs
are unaffected; install a Chromium build, or take `--format json`:

```python
from miri_framework.reporting import ChromeNotFoundError, PdfRenderError

def render(report, renderer):
    try:
        return renderer(report)
    except ChromeNotFoundError:
        return None  # fall back to JSON; the report itself is fine
    except PdfRenderError as error:
        raise SystemExit(f"the page would not paginate: {error}")
```

## Consumer-family rules fail with launch errors

The consumption fixtures are not installed. Build and install them from
the vendored pack (`greet-bare`, `greet-miri`, `greet-adversarial`) so
the subject CLI resolves real distributions.
