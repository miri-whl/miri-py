# MIRI for Claude Code

The first binding of the MIRI Consumption Map to a coding agent.

`miri mcp` already lets an agent *ask* about a package's metadata. This
plugin answers the harder question: **what makes it ask?** Nothing in the
ecosystem does, which is why a package can ship perfect metadata that is
never read while every score in the standard stays green.

## What it does

Two triggers, both on dependency changes:

| When | Reads | Tells you |
| --- | --- | --- |
| Before a version changes | Map tasks 3.5 + 3.3 | deprecation, a successor in a foreign purl namespace, whether a migration guide exists |
| After a package is added | Map task 3.5 | the same, for what just landed |

It stays silent otherwise. A healthy package produces no output at all.

## What it will not do

- **It never blocks.** It reports; the decision stays yours. The
  do-not-act-without-confirmation obligation lives on the consumer
  (MIRI-CONSUMER-032), not on a notification channel.
- **It never speaks in the package's voice.** Everything relayed is quoted
  as the package's own claim. Unrequested text arriving mid-task is the
  ideal shape for an injected instruction, so this matters more here than
  when you asked.
- **It never reproduces an antipattern's `right_code`.** That field is
  remediation-shaped, which is exactly why an attacker writes into it.
- **The publisher cannot make it fire.** No shipped field decides whether,
  when, or how loudly a trigger runs. Otherwise a package could demand your
  agent's attention.
- **It never breaks your command.** Any failure exits silently.

## Install

Requires `miri` on `PATH`. miri-py is not on PyPI during incubation, so
install it from the repository: see [install](../../docs/install.md). Then:

```bash
claude --plugin-dir /path/to/miri-py/bindings/claude-code
```

The plugin also registers the `miri-context` MCP server, so the six
Discovery Contract operations are available as tools in the same session.

## Try it

```bash
miri consume <package> --task 3.5     # the standing question, asked on purpose
miri consume <package> --task 3.1     # what a package offers, first contact
```

## Binding document

The five things Agent Integration Contract §5 requires a binding to specify — host, kind
mapping, unsupported kinds and why, how output reaches the agent, and how to turn it off —
are in [BINDING.md](BINDING.md).

## Status

Draft, tracking `agent-integration-binding-proposal.md`. Two of the six
Consumption Map triggers are implemented — the two proposed as REQUIRED.
The remaining four are SHOULD and wait on the `patterns` and `graph`
derived views (0.4.0): a trigger that inlines a whole document to
approximate a routing view is the context tax this design exists to avoid.

### Findings from building it

Two things the taxonomy got wrong, reported upstream rather than worked
around:

1. **Task 3.5 cannot fire before an install.** The taxonomy asks for the
   moment "before the dependency exists" — but a package that is not yet
   installed ships nothing a local surface can read. It fires after the
   install instead, which is still before any code is written against it.
2. **Task 3.3 does not read `lifecycle`.** The Map's upgrade task reads
   migration-guide, cross-reference and resolve. Follow it exactly and you
   can upgrade a deprecated package onto a foreign-namespace successor —
   the producer standard's highest-severity documented attack — and never
   be told, because those facts live in 3.5. This binding runs both tasks
   on a version change rather than reproducing the gap.
