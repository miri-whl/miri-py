# Troubleshooting

## "load_rules needs a registry or an explicit id set"

The engine was asked to load rules without knowing which checks are
active. Boot first: `configure_from_package("<product>")`, or pass
`active_ids` explicitly.

## RuleError: operator ... is not in the vocabulary

The rule file names an operator `operators-v1.json` does not declare.
An unknown operator aborts the run rather than skipping the check — a
skipped check would silently forfeit weight the rule believed it was
verifying.

## RuleError: unimportable native binding

A `native` rule names `module:function` that does not resolve in this
environment. The loader refuses to run: a missing implementation must
fail loudly, never report the check as skipped.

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

## Consumer-family rules fail with launch errors

The consumption fixtures are not installed. Build and install them from
the vendored pack (`greet-bare`, `greet-miri`, `greet-adversarial`) so
the subject CLI resolves real distributions.
