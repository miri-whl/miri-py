# dead-linter-config

`miri_py.linter.config` — `LinterConfig`, `get_config`, `set_config`,
`reset_config`. Removed 2026-09-11.

**It configured nothing.** No module under `src/` imported it and no code
path called `get_config()`, so a caller could do this:

```python
set_config(LinterConfig(strict_mode=True, verbose=True,
                        scoring_method="package_quality_strict"))
```

…and every subsequent lint produced byte-identical output. Measured
before removal: the same wheel scored 36.5 with those settings applied
and 36.5 with them reset.

That is worse than unused code. All four names were in this project's own
published `sdk-manifest.json`, so the API index advertised a
configuration surface to agents, and an agent that read the manifest and
set a value would have believed it had changed the linter's behaviour.
The same shape as `CodeAnalyzer`, which advertised source analysis and
returned an empty measurement — see the note in `archive/README.md`.

Two of its fields, `enable_rules` and `rule_directories`, configured the
rule engine archived in `legacy-rule-engine/`, which is the likeliest
reason the module stopped being wired in and nobody noticed.

Its 222-line test file is here too. Every one of those tests passed:
they constructed the model, set fields, read them back, and asserted the
values round-tripped. None asserted that anything downstream behaved
differently, which is why a config that configured nothing kept a green
suite.
