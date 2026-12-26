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

  style stopc fill:#ffffff,stroke:#c8102e,stroke-width:2px,color:#c8102e
  style stopp fill:#ffffff,stroke:#c8102e,stroke-width:2px,color:#c8102e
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
        rev: v0.8.0            # a released tag, so the hook is pinned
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

## When it fails, what do you open?

The hook names the failing checks and stops. Ten check ids on a terminal leave you without a place to start.
The wheel it built is still on disk, so score it into a report you can read and share:

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl --format html -o miri-report.html
```

`miri score` takes one wheel, and a `dist/*.whl` glob exits `2` the moment `dist/` holds a second version.
Where the version is not known in advance, select exactly one. `sort -V` compares version numbers rather than
text, which is the difference between picking `0.10.0` and picking `0.9.0`:

```bash
miri score "$(find dist -name '*.whl' | sort -V | tail -1)" --format html -o miri-report.html
```

Either way it writes one self-contained file: the verdict, every failing check with its fix, the cheapest-first work
order, and the per-artifact inventory with a "what to do" column. It is the same document `--format pdf`
prints, which means it needs no browser installed and opens anywhere, the way a coverage report does.

Three formats, for three readers:

| Format | For |
|---|---|
| `--format html` | a person working through the failures, or a CI artifact somebody opens later |
| `--format json` | a script that gates on a field |
| `--format pdf` | a report to attach to a release or send on. Needs Chrome on the machine |

In CI, write the report before the job exits and upload it:

```yaml
      - name: Score the wheel
        if: always()
        run: miri score "$(find dist -name '*.whl' | sort -V | tail -1)" --format html -o miri-report.html
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: miri-report
          path: miri-report.html
```

`if: always()` matters. A failing gate is exactly when you want the report, and without it the upload is
skipped on the failure that produced it.

## What even the push hook cannot tell you

`miri build --verify` scores offline and runs no code from the wheel. The checks that run your package's code
or compare it with the previous release need more than that:

| Needs | Checks | Why the hook cannot do it |
|---|---|---|
| Executing the wheel | `MIRI-PY-015`, `035`, `036`, `040` | runs your package's code; wrong thing for a git hook to do silently |
| The previous release | `MIRI-PY-009`, `030`, `034`, `043` | the hook has no idea which wheel you last shipped |

Those lists are the `requirements` field of the vendored check definitions. `MIRI-PY-041` is not among them:
it is conditional on a second release existing, which is a different thing from needing the wheel.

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

**Hold a line above the MUST gate.** By default a run fails on a MUST and lets a SHOULD through, which is
why our own wheel exits `0` while failing `MIRI-PY-045`. To make SHOULD failures block too:

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl --fail-on should
```

**Set a floor on the score.** `--fail-under` exits `1` below a Conformance percentage:

```bash
miri score dist/mypkg-1.0.0-py3-none-any.whl \
  --execute --yes --previous-release prev/mypkg-0.9.0-py3-none-any.whl --fail-under 95
```

It refuses an `UNDETERMINED` verdict, because Conformance is a percentage of what the run could assess. With
MUSTs unassessed the denominator shrinks and a thinly-measured wheel reads high. Give the run its missing
capabilities, or pass `--allow-undetermined` to gate on the number anyway and accept what it means.

**Your project is not at the repository root.** `miri validate .` validates the directory you point it at.
When the package is generated elsewhere, point both hooks at it:

```yaml
      - id: miri-validate
        entry: miri validate .generated/client-sdk
      - id: miri-verify-wheel
        entry: miri build --verify --project-path .generated/client-sdk
```

A generated tree that is wiped on every build has nothing to validate at commit time. Drop `miri-validate`
and keep the push hook, which builds the project before it scores it.

**You already have your own hooks.** A repository that sets `core.hooksPath`, or that manages
`.git/hooks/pre-push` itself, never runs the hook pre-commit installed, and pre-commit will not say so.
Call the command from the hook you already have:

```bash
# in your own pre-push hook
miri build --verify --project-path . || exit 1
```

Check which one git is using before you debug a hook that never ran:

```bash
git config core.hooksPath        # empty means .git/hooks
ls .git/hooks/pre-push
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
