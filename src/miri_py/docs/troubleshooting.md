# Troubleshooting miri-py

## `miri score` says NON-CONFORMING but I need details
Run with `--json` and read `outcomes[]` — each failed check carries its
violations with locations. Every check ID links to its committee definition
via the report's `checklist.docs_base_url`.

## Checks are "forfeited (skipped)"
Capability-gated checks (network, execution, previous-release) forfeit
their weight in the default offline posture — the offline ceiling is
Silver. Grant capabilities explicitly (`--network`, `--execute`,
`--previous-release`) to run them; read the `--execute` warning first,
it runs the wheel's code.

## `CheckRegistryError: mirror does not match its provenance record`
The vendored check definitions were edited by hand. They are written only
by `scripts/sync_checks.py`; re-run the sync instead of editing
`features/score/engine/data/`.

## `enhance_wheel` refuses my wheel
- "carries RECORD signature(s)": enhance before signing — rewriting a
  signed archive would invalidate its signature.
- "enhancement budget": the archive exceeds the 512 MiB decompression cap.

## Network checks fail with "does not resolve" for a working URL
The fetcher is SSRF-hardened: HTTPS only, and hosts must resolve to
public addresses. Private/loopback/link-local targets are refused by
design.

## Import errors after installing
miri-py requires Python 3.11+ (`requires-python`). Older interpreters
fail on stdlib features such as `tomllib` and `enum.StrEnum`.
