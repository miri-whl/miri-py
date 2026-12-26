# Upgrading

A new release can change what `check` counts: it can add a rule, or widen one. house-rules never lets a count it has
no record for pass. Each rule carries a `revision`, starting at 1, and each ceiling records the revision its count was
taken at.

After an upgrade, `check` fails on:

- a new rule, which has no ceiling here;
- a rule whose revision changed since its ceiling was recorded.

It names the command that fixes each one:

```
house-rules: no-print is new in house-rules 0.2.0 and has no ceiling here.
Run `house-rules baseline no-print` and commit the change in its own PR.
```

Pin house-rules to a tag in the dependency line, never to a branch. A branch moves, so a rule could change between
two runs of `check` with no PR to show why the count rose.

An upgrade goes in its own PR:

1. Change the tag in the dependency line.
2. Install, and run `house-rules check`.
3. Run `house-rules baseline` for each rule it names, or fix the new findings, or turn the rule off with `off`.
4. Run `house-rules config` again if the repo uses its merged config. It also removes the files an older version
   wrote where they no longer belong.
5. Commit `house-rules.toml` with the version change, so the reviewer sees each new count beside the version that
   caused it.

Each kind of release changes the version and the revision this way:

| Change | Version part | Revision |
|---|---|---|
| A new rule | minor | 1 |
| A rule that finds more, from a fixed miss or a wider pattern | minor | +1 |
| A rule that finds less, from a fixed false alarm | patch | unchanged; counts fall and `check` says to lower the ceiling |
| A new message, note or test | patch | unchanged |
| A rule removed or renamed, a config key changed, a command changed | major | none |
| A new pinned `ast-grep-cli` | minor | +1 on every rule whose count it changes |

Before 1.0.0 a major change bumps the minor part, and the release notes say so. Tags read `house-rules-vX.Y.Z`.
