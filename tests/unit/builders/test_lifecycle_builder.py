"""Unit tests for the lifecycle.json builder."""

import pytest

from miri_py.builders.lifecycle_builder import (
    DISTRIBUTION_PRIVATE,
    LifecycleBuilder,
    LifecycleBuildError,
)


@pytest.fixture()
def builder() -> LifecycleBuilder:
    """A builder with the vendored schema loaded."""
    return LifecycleBuilder()


@pytest.mark.unit
class TestOpenSourceDefaults:
    """Spec §4.1: open-source defaults are injected automatically."""

    def test_minimal_build_is_schema_valid(self, builder: LifecycleBuilder):
        """Name and version alone produce a valid document."""
        document = builder.build("Example.Package", "2.1.0")
        assert document["miri_lifecycle_version"] == "0.1"
        assert document["generated_at"]

    def test_purl_uses_normalized_name(self, builder: LifecycleBuilder):
        """The purl carries the PEP 503 normalized project name."""
        document = builder.build("Example.Package", "2.1.0")
        assert document["identity"]["purl"] == "pkg:pypi/example-package@2.1.0"

    def test_public_osv_injected(self, builder: LifecycleBuilder):
        """The public OSV endpoint with ecosystem PyPI is the default source."""
        document = builder.build("pkg", "1.0.0")
        source = document["advisory_sources"][0]
        assert source["type"] == "osv"
        assert source["ecosystem"] == "PyPI"
        assert source["authoritative"] is True

    def test_update_check_defaults_to_pypi_json(self, builder: LifecycleBuilder):
        """update_check points at the package's PyPI JSON API."""
        document = builder.build("Example.Package", "1.0.0")
        assert document["update_check"] == {
            "type": "pypi-json",
            "url": "https://pypi.org/pypi/example-package/json",
        }

    def test_support_defaults_to_active(self, builder: LifecycleBuilder):
        """The support block defaults to active status."""
        assert builder.build("pkg", "1.0.0")["support"] == {"status": "active"}

    def test_source_repository_included_when_known(self, builder: LifecycleBuilder):
        """A repository URL from pyproject lands in identity."""
        document = builder.build(
            "pkg", "1.0.0", source_repository="https://github.com/x/pkg"
        )
        assert document["identity"]["source_repository"] == "https://github.com/x/pkg"


@pytest.mark.unit
class TestPrivateDistribution:
    """Spec §5: private packages must declare their own sources."""

    def test_private_requires_explicit_values(self, builder: LifecycleBuilder):
        """Private distribution without sources is a build error, not a guess."""
        with pytest.raises(LifecycleBuildError, match="private distribution"):
            builder.build("pkg", "1.0.0", distribution=DISTRIBUTION_PRIVATE)

    def test_private_with_explicit_values_builds(self, builder: LifecycleBuilder):
        """Fully-specified private packages produce valid documents."""
        document = builder.build(
            "acme-billing",
            "3.2.0",
            distribution=DISTRIBUTION_PRIVATE,
            registry="https://pypi.internal.acme.example/simple/",
            advisory_sources=[
                {
                    "type": "osv-internal",
                    "url": "https://osv.internal.acme.example/v1/query",
                    "authoritative": True,
                }
            ],
            update_check={
                "type": "pep700-index",
                "url": "https://pypi.internal.acme.example/simple/",
            },
        )
        assert document["identity"]["distribution"] == "private"


@pytest.mark.unit
class TestValidationGate:
    """An invalid document is a build failure, never an artifact."""

    def test_invalid_support_status_rejected(self, builder: LifecycleBuilder):
        """A support status outside the schema enum fails the build."""
        with pytest.raises(LifecycleBuildError, match="schema validation"):
            builder.build("pkg", "1.0.0", support={"status": "abandoned"})
