"""Unit tests for the declarative implementation bindings."""

import pytest

from miri_py.linter.checks import CheckRegistry
from miri_py.linter.checks.bindings import (
    BindingError,
    _resolve,
    get_bindings,
    load_bindings,
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestBindingLoader:
    """bindings.yaml is the single source of implementation wiring."""

    def test_all_bindings_resolve(self, registry: CheckRegistry):
        """Every declared binding imports and resolves to a callable."""
        bindings = load_bindings(registry)
        assert len(bindings) == 25
        assert all(callable(impl) for impl in bindings.values())

    def test_bindings_target_active_checks(self, registry: CheckRegistry):
        """Every bound ID exists and is active in the vendored registry."""
        for check_id in load_bindings(registry):
            assert check_id in registry
            assert registry.get(check_id).is_active

    def test_get_bindings_is_singleton(self, registry: CheckRegistry):
        """get_bindings caches one verified table per process."""
        assert get_bindings(registry) is get_bindings(registry)

    def test_malformed_path_raises(self):
        """A path without module:function form fails loudly."""
        with pytest.raises(BindingError, match="module:function"):
            _resolve("no.colon.here")

    def test_missing_module_raises(self):
        """An unimportable module fails loudly, unlike the legacy rule engine."""
        with pytest.raises(BindingError, match="not importable"):
            _resolve("miri_py.linter.checks.nonexistent:thing")

    def test_missing_attribute_raises(self):
        """A module without the named function fails loudly."""
        with pytest.raises(BindingError, match="has no"):
            _resolve("miri_py.linter.checks.implementations:no_such_check")
