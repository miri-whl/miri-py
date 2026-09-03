# Security Policy

## Reporting a vulnerability

Report privately — do not open a public issue.

- **Preferred:** [GitHub private vulnerability reporting](https://github.com/miri-whl/miri-py/security/advisories/new)
  on this repository.
- **Alternative:** email `security@patitur.com`.

Include the version you tested, how to reproduce, and what an attacker
gains. A proof of concept helps; a working exploit is not required.

## What to expect

| Stage | Target |
|-------|--------|
| Acknowledgement | 3 business days |
| Initial assessment (severity, affected versions) | 10 business days |
| Fix or documented mitigation for HIGH/CRITICAL | 30 days from assessment |
| Public advisory | With the fix release, or 90 days, whichever is first |

If a report is declined, you get the reasoning, not silence.

## Scope

`miri-py` reads packages and, under explicit opt-in flags, contacts the
network or runs artifact code. The boundaries that matter:

- **`miri score` is offline and executes nothing by default.** Reaching
  the network needs `--network`; running a wheel's own code needs
  `--execute` plus interactive consent (`--yes` or `MIRI_EXECUTE=1`).
- **`--execute` is not a sandbox.** It runs the target wheel's code in a
  child process with your privileges, and the CLI says so at the point of
  use. Score untrusted wheels in a disposable container. A wheel that
  does something unpleasant under `--execute` is that wheel's behaviour,
  not a vulnerability here.
- **In scope:** anything that escapes those boundaries — code executed
  without `--execute`, a network request made without `--network`, a path
  traversal out of a package directory, a crafted `agent-metadata/`
  document that causes miri-py to read or write outside the target, or a
  metadata document whose contents are followed as instructions rather
  than reported as data.
- **Also in scope:** the MCP surface (`miri mcp`). It is read-only and
  import-free by design; anything that makes it import a package,
  dereference a symlink out of a package root, or serve a document
  outside the Discovery Contract §3.2 whitelist is a vulnerability.

## Supported versions

Pre-1.0. Security fixes land on the latest released version only.
