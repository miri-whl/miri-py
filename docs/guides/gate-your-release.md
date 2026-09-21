# Gate Your Release

You ship an SDK. Somebody renames a class, the tests pass, the wheel builds, and
the changelog says nothing about it. Downstream finds out weeks later, in their
integration, as a bug with no obvious cause.

This guide wires miri-py into CI so that release never leaves the machine.

## The gate

```bash
miri build --attest --verify --previous-release dist/example-sdk-1.3.0-py3-none-any.whl
```

- **`--verify`** ends the build with exit code `1` when any MUST check fails, and
  names each failure.
- **`--previous-release`** supplies the comparison. Omit it and the build looks
  for the newest older wheel of the same distribution beside the output, and
  prints which one it picked.
- **`--attest`** writes a conformance receipt into the wheel's dist-info.

**The wheel is still written when verification fails.** An artifact you can open
is how you find out *why* it failed — deleting it would leave you with an exit
code and nothing to inspect. CI reads the exit code and does not publish.

## Why the previous release matters more than anything else here

Five checks exist specifically to catch a release that changed something and
never said so: silent removals, changelog validity, version silence, uncovered
delta, dangling claims.

**All five compare two releases.** Without a previous wheel they do not pass —
they report `previous_release_unavailable`, forfeit, and leave the grade
`undetermined`. A pipeline that never supplies one never runs them, and the
absence looks exactly like success if you only read the number.

This is the single most common way a MIRI setup ends up doing less than its
owner believes.

## Where the previous wheel comes from

The index already holds the thing you last shipped, which is the definition of
"previous release":

```yaml
- name: Fetch the previous release
  run: |
    mkdir -p previous
    pip download --no-deps --only-binary :all: --dest previous \
      "example-sdk==${{ env.PREVIOUS_VERSION }}"

- name: Build and verify
  run: miri build --attest --verify --previous-release previous/*.whl

- name: Publish
  run: twine upload dist/*.whl        # only reached when verify passed
```

Caching the wheel as a CI artifact also works and avoids the network, but drifts
if anyone ever publishes outside CI.

**On a first release there is no previous wheel.** That is not a failure — the
freshness checks are conditional, they report their condition unmet, and nothing
is owed. Do not fabricate an empty changelog to satisfy a check that is not
asking.

## What the gate does not catch

The build gate compares two *artifacts*. It sees interface changes. It is
structurally blind to a bug fix that changed behaviour without changing the API
surface — which is most of what a changelog is for.

For that you need a check on the *repository*, where the git history is, and it
has to run before the build:

- [towncrier](https://towncrier.readthedocs.io/) — every change adds a news
  fragment; CI fails a pull request that touches source without one. The
  changelog is assembled at release, so it cannot drift and cannot conflict.
- A changelog-enforcer action — the blunt version: fail when `src/**` changed and
  the changelog did not.

Use both. They catch different failures:

| | Caught by | Runs |
|---|---|---|
| Changed something, wrote nothing | towncrier / enforcer | Pull request |
| Wrote something that misses half the change | `miri build --verify` | Build |
| Wrote something that names a symbol that no longer exists | `miri build --verify` | Build |

## Scoring instead of gating

If you would rather not change your build, `miri score` is already a gate — it
exits `1` for a non-conforming wheel:

```bash
python -m build
miri score dist/*.whl --previous-release previous/*.whl
```

The difference is only where the failure happens and whether the wheel carries a
receipt.

## The receipt

`--attest` writes `MIRI-CONFORMANCE.json` into the wheel: the result, the
checklist commit it was scored against, what the run could see, and a digest
binding it to the wheel's own contents.

It is **self-issued**, and it says so. Anyone can write a number into their own
wheel, so it is built to be checked rather than believed — a consumer recomputes
the digest and learns whether the claim even describes that build. It is evidence
you ran the linter over exactly those bytes, not proof the result is favourable.
Cryptographic proof of *who published a wheel* is
[PEP 740](https://peps.python.org/pep-0740/) provenance, which is a different
mechanism.

## Reading a failure

```text
❌ Verification failed — these MUST checks did not pass:
   example_sdk-2.0.0-py3-none-any.whl: MIRI-PY-043
The wheel was still written so you can inspect it. Run `miri score` on it for
the full report and the fix for each failure.
```

Run `miri score` on the wheel it kept. The report names the exact symbols that
changed and went unmentioned, which is the list you paste into the changelog.
