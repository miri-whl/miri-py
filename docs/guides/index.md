# Using miri-py

The [README](https://github.com/miri-whl/miri-py#readme) is the reference: every command, every flag, what
each one does. These guides are the other half — each one starts from something
you are trying to do and walks it end to end with real output.

They document **the tool**. What conformance *means*, why a check exists, and
what the committee decided are questions for
[the standard](https://miri-whl.github.io) — these pages link there rather than
restating it.

## Guides

| If you want to… | Read |
|---|---|
| Make a package your agents can actually use | [Make a wheel agent-ready](make-a-wheel-agent-ready.md) |
| Stop a bad release from reaching the index | [Gate your release](gate-your-release.md) |
| Decide whether to depend on somebody else's package | [Evaluate a dependency](evaluate-a-dependency.md) |
| Understand what the report is telling you to fix | [Read the report](read-the-report.md) |

## The two commands almost everything is built on

Most of what follows is one of these two, with flags:

```bash
miri build      # produce a wheel that carries its own metadata
miri score      # measure a wheel — yours or anyone's — against the checklist
```

`miri score` exits `0` for a conforming wheel and `1` otherwise, so it drops
into CI unchanged. Everything else — the PDF, the JSON, the work order, the
comparison between runs — is a view over the same measurement.

## What the tool will not do

Worth knowing before you start, because these are deliberate:

- **It does not judge quality.** It measures whether documents are present,
  internally consistent, and current. Whether your examples teach the right
  thing is a question for a reviewer.
- **It does nothing over the network by default**, and runs no code from the
  wheel by default. Both are opt-in (`--network`, `--execute`) because scoring
  an untrusted wheel should not execute it by accident.
- **It never guesses.** A check it could not assess is reported as forfeited,
  and a MUST it could not assess leaves the grade `undetermined` rather than
  passing quietly. Not knowing is not the same as passing.
