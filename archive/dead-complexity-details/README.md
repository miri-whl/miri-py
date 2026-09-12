# ComplexityDetails — archived 2026-09-11

One class and one method, moved rather than deleted.

## Why

`ComplexityMeasurement.as_details()` had **no caller anywhere** — not
under `src/`, not in `tests/`. Every other `as_details` in the package
is consumed by a named field on its parent document:

```
typing_coverage.py:221   ast_details=self.as_details()
style_analyzer.py:196    flake8_details=flake8_result.as_details()
style_analyzer.py:197    black_details=black_result.as_details()
style_analyzer.py:198    isort_details=isort_result.as_details()
security.py:216          bandit_details=self.as_details()
```

`ComplexityMetrics` has no `complexity_details` field, so there was
nowhere for this one to land. It built a document nothing published.

`ComplexityDetails` was referenced only by that method and by its own
definition.

## It was also redundant

Four of its five fields already sit on `ComplexityMetrics`, one of them
under a different name:

| ComplexityDetails | ComplexityMetrics |
|---|---|
| `average_complexity` | `average_complexity` |
| `max_complexity` | `max_complexity` |
| `functions_count` | `functions_analyzed` |
| `note` | `note` |
| `error` | — |

So restoring it would mean deciding which of `functions_count` and
`functions_analyzed` is the name, which is the drift this cleanup
exists to remove.

## If complexity details are wanted later

Add a `complexity_details` field to `ComplexityMetrics` first, so the
document has somewhere to land, and reuse `functions_analyzed` rather
than reintroducing the second spelling.
