# Gate Your Release

You ship an SDK. Somebody renames a class, the tests pass, the wheel builds, and the changelog says nothing about it.
Downstream finds out weeks later, in their integration, as a bug with no obvious cause.

This guide wires miri-py into CI so that release never leaves the machine.

## The gate

```bash
miri build --attest --verify --previous-release previous/example_sdk-1.3.0-py3-none-any.whl
```

- **`--verify`** ends the build with exit code `1` when any MUST check fails, and names each failure.
- **`--previous-release`** supplies the comparison. Omit it and the build looks in the output directory for the
  newest older wheel of the same distribution. Either way it prints the wheel it compared against: `Comparing
  against tinysdk-1.0.0-py3-none-any.whl`.
- **`--attest`** writes a conformance receipt into the wheel's dist-info.

`--verify` scores offline and does not run examples. It fails the build on a MUST that failed. A wheel whose verdict
is UNDETERMINED passes it, as it passes `miri score` (see [Exit codes and CI](index.md#exit-codes-and-ci)).

**The wheel is still written when verification fails.** An artifact you can open is how you find out why it failed.
Deleting it would leave you with an exit code and nothing to inspect. CI reads the exit code and does not publish.

Check what auto-discovery picks. The newest older wheel in `dist/` can be one that failed verification and
never shipped. In a test run, a 1.2.0 build compared itself against a 1.1.0 that had failed `--verify` and was
never published. Pass the wheel you shipped with `--previous-release`.

## Why the previous release matters most

These MUST checks catch a release that changed something and never recorded it:

| Check | Fires when | Without a previous wheel |
|---|---|---|
| MIRI-PY-030 No silent removals | a public interface from the previous release is gone, and no earlier release listed it in `deprecations` | not assessed |
| MIRI-PY-043 Uncovered delta | an interface added, removed or changed since the previous release is named in no `changelog.json` entry for this release | not assessed |
| MIRI-PY-041 changelog.json valid | from the second release on, `changelog.json` is missing or invalid | not assessed by miri-py |
| MIRI-PY-042 Version silence | `changelog.json`'s newest entry is not this wheel's version | runs when `changelog.json` ships |
| MIRI-PY-044 Dangling claim | `changelog.json` names a symbol that exists in neither release | runs when `changelog.json` ships |

The standard lists four checks that need the previous wheel as input: MIRI-PY-009 (`migration-guide.json`, which also
needs `--network`), 030, 034 (the grace period, a SHOULD that needs two previous wheels) and 043. MIRI-PY-041 applies
once a previous release exists, and miri-py holds it back until it has one. A pipeline that never supplies a previous
wheel never runs 030, 041 or 043. They report `previous_release_unavailable`, they are forfeited, and the verdict
stays UNDETERMINED. If you read only the number, that looks like success. A wheel you did supply that cannot answer
the comparison reports `comparison_not_possible` instead, which the adoption section below covers.

## Ship a changelog.json

You write `changelog.json`, because only you know what a release changed. Keep it in your repository, in the
[changelog-v1](https://miri-whl.github.io/schemas/changelog-v1.json) shape, newest release first:

```json
{
  "$schema": "https://miri-whl.github.io/schemas/changelog-v1.json",
  "schema_version": "1",
  "releases": [
    {
      "version": "1.1.0",
      "added": [{"summary": "Client.shout sends a message in capitals", "symbols": ["Client.shout"]}]
    },
    {"version": "1.0.0", "added": [{"summary": "first release"}]}
  ]
}
```

List each public name the release added, changed or removed under `symbols`, spelled as `sdk-manifest.json` spells it.
Then name the file in `pyproject.toml`, relative to the project root:

```toml
[tool.miri.changelog]
source = "changelog.json"
```

`miri generate` and `miri build` check the file against the schema, add the `generated_at` stamp that MIRI-PY-011
(Build-time generation) asks for, and write it to `<package>/agent-metadata/changelog.json`. You can write the next
release's entry before you raise the version: releases newer than the version being built stay out of the wheel, and
`miri generate --dry-run` lists them. A version with no entry stops the run before anything is written.

The setting needs miri 0.14.0. Without it, miri leaves `<package>/agent-metadata/changelog.json` alone, so you keep
the file there yourself and give it a new `generated_at` before each build.

## The gate on a test SDK

Measured on 2026-11-03 with miri-py 0.7.2 and the MIRI Standard 0.8.0, on `tinysdk`, a 20-line test SDK whose one
class `Client` had a classmethod `from_env`:

| Release | What changed | `build --verify` exit | Compared against | MUST checks that failed |
|---|---|---|---|---|
| 1.0.0 | first release | `0` | none found | none (030, 041 and 043 not assessed) |
| 1.1.0 | removed `Client.from_env`; no `changelog.json` | `1` | `tinysdk-1.0.0` (found in `dist/`) | 030, 041, 043 |
| 1.1.0 | removed `Client.from_env`; `changelog.json` silent about it | `1` | `tinysdk-1.0.0` (found in `dist/`) | 030, 043 |
| 1.1.0 | added `Client.shout`; `changelog.json` names it | `0` | `tinysdk-1.0.0` (given with `--previous-release`) | none |

A method removal is caught, and the two checks name it differently because they ask different questions. 030
reports the interface that went: `public interface 'Client.from_env' removed without prior deprecation`. 043 reports
the entry whose shape moved: `api_index changed the shape of 'Client' and no changelog entry names it`. Record either
spelling in `changelog.json` and 044 resolves it, because all three read the same qualified names.

On the first release, the "none found" line appears only with the global verbose flag (`miri -v build --verify`). The
passing 1.1.0 then scored CONFORMING (93% of 68.0) once `miri score` had both `--previous-release` and
`--execute --yes`.

## Where the previous wheel comes from

The index already holds the thing you last shipped, and that is the previous release:

```yaml
- name: Fetch the previous release
  run: |
    mkdir -p previous
    pip download --no-deps --only-binary :all: --dest previous \
      "example-sdk==${{ env.PREVIOUS_VERSION }}"

- name: Build and verify
  run: miri build --attest --verify --previous-release previous/*.whl

- name: Publish    # only reached when verify passed
  run: twine upload "dist/example_sdk-${{ env.VERSION }}-py3-none-any.whl"
```

The glob names one file because `previous/` holds one wheel. Upload the new wheel by name. A `dist/*.whl` glob would
also upload any older wheel left in `dist/` for auto-discovery.

Caching the wheel as a CI artifact also works and avoids the network. It drifts if anyone ever publishes outside CI.

### On a first release

There is no previous wheel on a first release. The standard excludes the previous-release checks only when the linter
can establish that no earlier release exists. When the linter merely cannot find one, it forfeits them. miri-py cannot
tell a first release from a previous wheel it was not given, and it forfeits 030, 041 and 043. The score is the same
either way. The verdict stays UNDETERMINED, `--verify` exits `0`, and the second release is the first one the gate can
check for unrecorded changes. Do not fabricate an empty changelog to satisfy a check that has not run.

### On the first release that carries MIRI

Adopting MIRI on a package that already ships is a different case from a first release, and it looks alarming
because the reasons disagree.

Pass a previous wheel built before you adopted MIRI and you get this:

```
MIRI-PY-030: skipped  comparison_not_possible
MIRI-PY-043: skipped  comparison_not_possible
MIRI-PY-041: fail     a previous release exists and agent-metadata/ ships no changelog.json
```

The wheel was supplied and was readable. `030` and `043` compare the *declared surface* between releases, and the
old wheel has no `sdk-manifest.json` to compare against, so the comparison cannot be made from what you gave them.
`041` asks only whether an earlier release exists, which it does, so it reports against it.

`comparison_not_possible` is the reason for this case: the inputs arrived and cannot answer the question. No
flag recovers it, and the report does not offer one. Until standard 0.8.0 added it, both checks reported
`previous_release_unavailable`, which told you to re-run with the flag you had just used.

This clears itself. Your next release has a MIRI-carrying predecessor, and all three checks start working. Until
then, treat the two forfeits as the cost of adoption and do not write a changelog describing a delta nobody
measured.

## What the gate does not catch

The build gate compares two *artifacts*. It sees changes to the public surface, including a removed method. It cannot
see a bug fix that changed behaviour without changing the API surface, and that is most of what a changelog is for.

The git history lives in the *repository*, and a check there has to run before the build:

- [towncrier](https://towncrier.readthedocs.io/): every change adds a news fragment, and CI fails a pull request that
  touches source without one. The changelog is assembled at release, and it cannot drift or conflict.
- A changelog-enforcer action, the blunt version: fail when `src/**` changed and the changelog did not.

Use both, because they catch different failures:

| | Caught by | Runs |
|---|---|---|
| Changed something, wrote nothing | towncrier / enforcer | Pull request |
| Wrote something that misses half the change | `miri build --verify` | Build |
| Wrote something that names a symbol that no longer exists | `miri build --verify` | Build |

## Scoring instead of gating

If you would rather not change your build, `miri score` exits `1` when a MUST fails:

```bash
python -m build
miri score dist/example_sdk-1.4.0-py3-none-any.whl \
  --previous-release previous/example_sdk-1.3.0-py3-none-any.whl
```

Name the wheel. `miri score` takes one, and a `dist/*.whl` glob exits `2` once `dist/` holds two versions. Like
`--verify`, it exits `0` on UNDETERMINED. [Exit codes and CI](index.md#exit-codes-and-ci) shows how to get a verdict.

The difference from the build gate is where the failure happens and whether the wheel carries a receipt.

## The receipt

`--attest` writes `MIRI-CONFORMANCE.json` into the wheel's dist-info. It records the result, the checklist commit it
was scored against, what the run could see (`execution`, `network`, `previous_releases`) and a digest binding it to
the wheel's own contents.

The receipt is **self-issued** (`"issuer": "self"`). Anyone can write a number into their own wheel. A consumer checks
the receipt by recomputing the digest. A match shows that the claim describes that build. The receipt is evidence that
you ran the linter over those bytes. It does not show that the result is favourable. Cryptographic proof of *who
published a wheel* is [PEP 740](https://peps.python.org/pep-0740/) provenance, a separate mechanism.

## Reading a failure

The 1.1.0 build that removed `Client.from_env` without a changelog ended like this:

```text
❌ Verification failed — these MUST checks did not pass:
   tinysdk-1.1.0-py3-none-any.whl: MIRI-PY-030
   tinysdk-1.1.0-py3-none-any.whl: MIRI-PY-041
   tinysdk-1.1.0-py3-none-any.whl: MIRI-PY-043
The wheel was still written so you can inspect it. Run `miri score` on it for
the full report and the fix for each failure.
```

Run `miri score` on the kept wheel with the same previous release. The report names each symbol that changed and went
unmentioned, in this case `public interface 'Client.from_env' removed without prior deprecation` (030) and `api_index
lost 'Client.from_env' and no changelog entry names it` (043). Add those names to `changelog.json`. A removal that no
earlier release deprecated fails 030 whatever the changelog says. To clear it, restore the interface and mark it
`@deprecated` with a message that names its replacement and the release that removes it. `miri build` lists it under
`deprecations` in this release's `migration-guide.json`, and you remove it in a later release.
