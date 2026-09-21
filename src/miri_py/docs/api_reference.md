# miri-py API reference (embedded)

The authoritative machine-readable API index is `agent-metadata/sdk-manifest.json`
in this wheel, generated from the source at build time. The entry points:

- `miri_py.linter.checks.get_registry()` — the vendored MIRI Standard check
  definitions with provenance (checklist version + upstream commit SHA).
- `miri_py.linter.checks.runner.run_checks(wheel_path, registry, capabilities)` —
  run the 43 active checks against a wheel; capabilities default to
  offline/static.
- `miri_py.linter.checks.report.build_report(...)` — the lint-report-v1 document
  with the Conformance and Health scores.
- `miri_py.core.generator.MetadataGenerator` — generate `agent-metadata/`
  documents from a project's source (evidence-based; nothing invented).
- `miri_py.core.wheel_enhancer.enhance_wheel(wheel_path)` — inject the
  example index into a built (unsigned) wheel, RECORD-coherently.

See `examples/quickstart.py` in this package for a runnable starting point,
and the project README for the CLI (`miri score`, `miri generate`, `miri build`).
