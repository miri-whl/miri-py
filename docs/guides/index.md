# Using miri-py

Each guide starts from something you are trying to do and walks it end to end with real output. For the full list of
commands and flags, run `miri --help` and `miri <command> --help`.

The guides document **the tool**. What conformance means, why a check exists and how the standard is governed are
questions for [the standard](https://miri-whl.github.io). These pages link there instead of restating it.

## Guides

| If you want to… | Read |
|---|---|
| Make a package your agents can use | [Make a wheel agent-ready](make-a-wheel-agent-ready.md) |
| Catch mistakes on your own machine, before the push | [Check it before you push](check-before-you-push.md) |
| Stop a bad release from reaching the index | [Gate your release](gate-your-release.md) |
| Decide whether to depend on somebody else's package | [Evaluate a dependency](evaluate-a-dependency.md) |
| Read an installed package as an agent would | [Read an installed package](read-an-installed-package.md) |
| Connect an agent to miri for the first time | [Getting started over MCP](getting-started-mcp.md) |
| Let an agent score and build your project for you | [Drive miri from an agent](drive-miri-from-an-agent.md) |
| Understand what the report is telling you to fix | [Read the report](read-the-report.md) |
| See how the pieces fit together | [Where miri-py fits](where-miri-fits.md) |

## The two commands almost everything is built on

Most of what follows is one of these two, with flags:

```bash
miri build      # produce a wheel that carries its own metadata
miri score      # measure one wheel, yours or anyone's, against the checklist
```

The PDF, the JSON, the work order and the comparison between runs are all views over the same measurement.

### Exit codes and CI

`miri score` exits `1` when a MUST check failed and `0` otherwise. Exit `0` includes an **UNDETERMINED** verdict. That
verdict means no MUST failed but at least one MUST could not be assessed. This is deliberate: exit `1` is kept for a
wheel that was found wanting, and not knowing is a successful answer. Usage errors exit `2`.

A default run is offline and runs no code from the wheel. The standard expects such a run to be UNDETERMINED, and in
practice it always is: MIRI-PY-015, 035, 036 and 040 need to execute the wheel, and MIRI-PY-009, 030, 034 and 043
need the previous release. For a default run, exit `0` means "no MUST failed". It does not mean "conforming".

A CI gate that needs a verdict has to add both inputs and then check the verdict itself:

```bash
miri score dist/example_sdk-1.4.0-py3-none-any.whl \
  --previous-release previous/example_sdk-1.3.0-py3-none-any.whl \
  --execute --yes \
  --format json -o report.json
python -c 'import json, sys; sys.exit(json.load(open("report.json"))["scores"]["grade"] == "undetermined")'
```

`--execute` runs the wheel's code with the job's privileges, and its network block is best-effort.
Run it in a disposable container. On a test SDK's second release, `--previous-release` alone gave
UNDETERMINED (91% of 58.0, 3 MUST not assessed), and adding `--execute --yes` gave CONFORMING (93%
of 68.0). A first release has no previous wheel to give, and it stays UNDETERMINED until the
second release; see [Gate your release](gate-your-release.md#on-a-first-release).

## What the tool will not do

These limits are deliberate:

- **It does not judge quality.** It measures whether documents are present, internally consistent and current. A
  reviewer has to judge whether your examples teach the right thing.
- **It does nothing over the network by default**, and it runs no code from the wheel by default. Both are opt-in
  (`--network`, `--execute`), because scoring an untrusted wheel should not execute it by accident.
- **It never guesses.** A check it could not assess is reported as forfeited. A MUST it could not assess leaves the
  verdict UNDETERMINED instead of passing quietly.
