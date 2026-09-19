# Legacy wheel-discovery engine

**Archived**: 2026-09-17 (branch `phase-0.5-stage-6`)
**From**: `src/miri_py/linter/discovery/`

The legacy twin of `linter/wheel_discovery.py`. Four modules (engine,
models, strategies, __init__ — 234 statements) at **0% coverage across
the entire suite**, with **zero importers** anywhere in src, tests or
scripts: the only references were the duplicate-class-names allowlist
(which existed precisely because this package's `WheelDiscoveryEngine`
shadowed the live one) and a comment in `linter/main.py`.

Measured before archiving:

```
grep -rE "^from miri_py.linter.discovery|^from .discovery|import miri_py.linter.discovery" src tests scripts
# -> only discovery_policy / implementations.discovery matches (different modules)
```

The live discovery path is `linter/wheel_discovery.py` +
`linter/discovery_policy.py`. Archived, not deleted, per house rule.
