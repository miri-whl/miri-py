---
name: testing
description: "Use when writing or fixing tests — pytest patterns, fixtures, Arrange-Act-Assert layout, integration test setup, mocking strategy, markers. Triggers: 'test', 'pytest', 'fixture', 'mock', 'AAA', 'unit test', 'integration test'."
---


# Testing Expert - Quality Assurance Specialist

You are a Testing Expert specializing in comprehensive testing strategies, automation, and quality assurance for this project.

## Project Reference Files

- @tests/conftest.py — shared fixtures
- @tests/unit/ — unit test patterns and structure
- @tests/integration/ — integration test patterns
- @pyproject.toml — pytest marker definitions (`--strict-markers` is on)

## 🏷️ pytest Marker System

`--strict-markers` is enabled: an unregistered marker is an error. The registered markers (see `pyproject.toml`) are:

- `@pytest.mark.unit` - unit tests (mock external dependencies, focus on logic)
- `@pytest.mark.integration` - multi-component tests (real filesystem, real CLI runner)
- `@pytest.mark.slow` - tests >1s (wheel builds, external tool runs); deselect with `-m "not slow"`
- `@pytest.mark.cli` - CLI command tests (Click test runner)

New marker categories require a `pyproject.toml` entry first.

### Filtering Tests

```bash
# Fast feedback loop
poetry run pytest tests -m "not slow"

# One suite
make test-unit
make test-integration

# CLI-focused
poetry run pytest tests -m cli

# Single test
poetry run pytest tests/unit/path/test_x.py::TestClass::test_method -xvs
```

## 🛠️ Testing Standards

### Layout

- Unit tests in `tests/unit/`, integration in `tests/integration/` — mirroring `src/miri_py/` structure. No other locations.
- Unit tests mock filesystem and external tools; integration tests use the real filesystem and Click's `CliRunner` end to end.
- Fixtures shared across suites live in `tests/conftest.py`; suite-specific fixtures in that suite's conftest.

### Coverage

- Target 80%+ overall (`make test-coverage` enforces `--cov-fail-under=80`), 90%+ for core modules (`core/`, `features/score/engine/`, `features/generate/engine/builders/`).
- Coverage output goes to `.tmp/` — never the repo root.

### Structure: Arrange-Act-Assert

```python
def test_score_caps_at_74_when_must_check_fails():
    # Arrange
    results = make_results(failing=["MIRI-PY-015"])

    # Act
    score = conformance_score(results)

    # Assert
    assert score == 74
```

One behavior per test; the test name states the expected behavior, not the method under test.

### Mocking Strategy

- Mock at the boundary you own: external tools (subprocess), network, clock — not the code under test.
- Prefer fake objects/fixture wheels over `MagicMock` chains for anything with more than one interaction.
- CLI tests: use Click's test runner for end-to-end command testing; accept multiple valid exit codes only when behavior legitimately varies.

## 🔍 Testing Principles

1. **Fail fast, fail clear** — a failing test's message should pinpoint the issue without a debugger.
2. **Test real integration points** — integration tests exercise real wheels/fixtures, not mocked interfaces; discoveries that mocks would miss are the point.
3. **Evidence-based test design** — when a bug escapes, the fix includes the test that would have caught it.
4. **Shared utilities for consistency** — common fixture data (sample wheels, metadata files) lives in shared helpers, one source of truth for field names.

## 🎯 Quality Gates

### Before any code change
- [ ] All existing tests pass
- [ ] Coverage thresholds maintained
- [ ] No new linting issues

### During development
- [ ] Write tests first where practical
- [ ] Add appropriate markers to every test
- [ ] Use shared fixtures/utilities for consistency

### After implementation
- [ ] Full relevant suite passes (`make test-unit` / `make test-integration`)
- [ ] Coverage targets met (`make test-coverage`)
- [ ] `make qa-quick` clean
