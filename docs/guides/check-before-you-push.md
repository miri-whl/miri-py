# Check It Before You Push

You rename a method, the tests pass, you push, and CI tells you eleven minutes later that the changelog
does not mention it. That is the good case. The bad case is that CI was never wired up, and the first
person to find out is downstream.

This guide puts miri-py in the loop where the mistake is still cheap: your own machine, before the push.

## Two stages, because there are two questions

Running the whole check on every commit is the obvious first move, and it does not work.

miri-py has two engines. One reads your **source tree**. The other reads a **wheel**. They answer different
questions, and only one of them is fast:

```mermaid
flowchart TB
  subgraph commit["ON COMMIT · seconds"]
    direction TB
    src["source tree"] --> val["miri validate<br/>structure · metadata schemas"]
    val -->|"malformed"| stopc["exits 1 · commit blocked"]
    val -->|"well-formed"| okc["commit proceeds"]
  end

  subgraph push["ON PUSH · a minute or so"]
    direction TB
    okc --> bld["miri build --verify<br/>builds the wheel, scores it"]
    bld -->|"a MUST failed"| stopp["exits 1 · push blocked<br/>wheel kept for inspection"]
    bld -->|"nothing failed"| okp["push proceeds"]
  end

  okp --> ci["CI · the full gate<br/>--execute · --previous-release"]

  style stopc fill:#fde,stroke:#c44
  style stopp fill:#fde,stroke:#c44
```

The commit hook cannot verify a wheel, because at commit time there is no wheel. Building one on every
commit is how a hook gets switched off within a week.

## Set it up

miri-py is installed in your environment already (see [Install](../install.md)). Point pre-commit at the
`miri` you have, by adding this to `.pre-commit-config.yaml` in your project:

```yaml
repos:
  - repo: local
    hooks:
      - id: miri-validate
        name: "MIRI: project structure and metadata schemas"
        entry: miri validate .
        language: system
        pass_filenames: false
        files: '\.(py|toml|json)$'

      - id: miri-verify-wheel
        name: "MIRI: build the wheel and fail on a MUST"
        entry: miri build --verify
        language: system
        pass_filenames: false
        always_run: true
        stages: [pre-push]
```

`language: system` means pre-commit runs the `miri` on your `PATH` rather than installing its own copy.
That keeps the hook on exactly the version you develop against, and it is the form to use while the
miri-py repository is private.

??? note "Once miri-py is published, this gets shorter"

    miri-py ships a `.pre-commit-hooks.yaml`, so when the repository is public and tagged the same two
    hooks reduce to:

    ```yaml
    repos:
      - repo: https://github.com/miri-whl/miri-py
        rev: v0.7.4          # a released tag
        hooks:
          - id: miri-validate
          - id: miri-verify-wheel
    ```

    pre-commit then builds its own isolated virtualenv and installs miri-py into it. Contributors need
    nothing on their `PATH`. Until then the `repo: local` form above is the one that works.

Then install both stages. The second is not installed by default, because `pre-commit install` wires only the
commit hook:

```bash
pre-commit install
pre-commit install --hook-type pre-push
```

`miri-validate` now runs when you commit Python, TOML or JSON, and `miri-verify-wheel` runs when you push.

Try them without committing anything:

```bash
pre-commit run miri-validate --all-files
pre-commit run miri-verify-wheel --all-files --hook-stage pre-push
```

## What each one actually checks

```mermaid
flowchart LR
  subgraph engines["TWO ENGINES, TWO QUESTIONS"]
    direction TB
    A["source tree"] -->|"MiriValidator"| B["is the layout right?<br/>is every document schema-valid?"]
    C["wheel archive"] -->|"checks engine"| D["does it conform<br/>to the checklist?"]
  end

  B -.->|"says nothing about"| D
```

**`miri-validate`** runs `miri validate`. It checks that your project is laid out the way the standard
expects and that every `agent-metadata/*.json` on disk is schema-valid. It is fast because it reads files.

It does **not** assess conformance. The checks engine scores a wheel archive and cannot run on a source
tree at all. No quick conformance check is available here, because the checks need an archive to read.

**`miri-verify-wheel`** runs `miri build --verify`. It builds the wheel, scores it against the checklist,
and exits `1` if any MUST failed, naming each one. The wheel is still written. You can open it and run `miri score` on it for the
full report.

!!! warning "A green commit hook is not a conforming wheel"

    `miri-validate` passing means your metadata is **well-formed**. It does not mean your wheel
    **conforms**. Those are different claims, and only the push hook makes the second one.

## What even the push hook cannot tell you

`miri build --verify` scores offline and runs no code from the wheel. Six checks need more than that:

| Needs | Checks | Why the hook cannot do it |
|---|---|---|
| Executing the wheel | `MIRI-PY-015`, `036`, `040` | runs your package's code; wrong thing for a git hook to do silently |
| The previous release | `MIRI-PY-030`, `041`, `043` | the hook has no idea which wheel you last shipped |

So a passing push hook means **no MUST failed among the checks it could assess**. The verdict will read
`UNDETERMINED`. That is a different answer from failing.

Only CI can supply both inputs and reach a real verdict. [Gate your release](gate-your-release.md)
covers that, and [Exit codes and CI](index.md#exit-codes-and-ci) explains why `UNDETERMINED` exits `0`.

The hooks are the fast filter. CI is the gate.

## Exit codes

Both hooks are ordinary commands, so you can run them anywhere: a Makefile, a shell script, another CI
system.

| Command | `0` | `1` | `2` |
|---|---|---|---|
| `miri validate <path>` | compliant | non-compliant | bad path |
| `miri build --verify` | no MUST failed | a MUST failed | n/a |
| `miri score <wheel>` | no MUST failed (incl. `UNDETERMINED`) | a MUST failed | usage / bad path |

## Tuning it

**Skip a hook once.** When you need the commit to land anyway:

```bash
SKIP=miri-verify-wheel git push
git commit --no-verify        # skips every hook; use sparingly
```

**Make the wheel check manual instead of automatic.** If a minute on push is too much, move it off the
stage and run it when you choose:

```yaml
      - id: miri-verify-wheel
        stages: [manual]
```

```bash
pre-commit run miri-verify-wheel --hook-stage manual
```

**Pass extra flags.** Anything the command accepts:

```yaml
      - id: miri-verify-wheel
        args: [--output-dir, build/wheels]
```

## When something goes wrong

**`miri-validate` fails on a project that has never used miri-py.** Expected, because there is no MIRI
configuration yet. Run `miri init` once, commit what it writes, and the hook goes green. See
[Make a wheel agent-ready](make-a-wheel-agent-ready.md).

**The push hook never runs.** `pre-commit install` does not wire the push stage. Run
`pre-commit install --hook-type pre-push`.

**`unexpected key 'stages'` or a complaint about hook stages.** Your pre-commit is older than `3.2.0`.
The `pre-commit` / `pre-push` stage names landed in that release. Upgrade it. `4.0` removed the older
`commit` / `push` spellings, and no single set of names works on both sides of that line.

**`Your pre-commit configuration is unstaged`.** You edited `.pre-commit-config.yaml` and have not staged it.
pre-commit reads the staged copy, so run `git add .pre-commit-config.yaml` and try again. Every change you make
in the section above needs this.

**The first run takes minutes.** pre-commit is building an isolated virtualenv and installing miri-py into
it. It caches that and reuses it; later runs are quick.
