# Test Data

This directory contains test data for MIRI linter validation testing.

## Wheels

### Good Wheels (Pass Most Validations)
- `dulwich-0.24.1-cp313-cp313-macosx_11_0_arm64.whl` - Well-formed wheel with proper structure
  - ✅ Passes twine check
  - ✅ Passes check-wheel-contents
  - ✅ Passes pydistcheck
  - Contains license files and proper metadata

### Problematic Wheels (Trigger Validation Issues)
- `setuptools-40.0.0-py2.py3-none-any.whl` - Older wheel with known issues
  - ✅ Passes twine check
  - ✅ Passes check-wheel-contents
  - ❌ Fails pydistcheck (paths with spaces)
  - Issues: Contains file paths with spaces which violate best practices

## Usage

Use these wheels to test different validation scenarios:

```bash
# Test with good wheel
poetry run miri lint test-data/wheels/dulwich-0.24.1-cp313-cp313-macosx_11_0_arm64.whl --enhanced

# Test with problematic wheel
poetry run miri lint test-data/wheels/setuptools-40.0.0-py2.py3-none-any.whl --enhanced
```

## Adding New Test Wheels

When adding new test wheels:

1. Document what validation issues they trigger
2. Test with all external tools manually first
3. Update this README with findings
4. Consider both positive and negative test cases

## External Tool Testing

Manual testing commands for reference:

```bash
# Test all tools on a wheel
poetry run twine check test-data/wheels/WHEEL_NAME.whl
poetry run check-wheel-contents test-data/wheels/WHEEL_NAME.whl
poetry run pydistcheck test-data/wheels/WHEEL_NAME.whl
poetry run pyroma test-data/wheels/WHEEL_NAME.whl  # Note: doesn't work with wheels
```
