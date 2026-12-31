"""Unit tests for the lifecycle.json builder."""

import json
from importlib import resources

import pytest

from miri_framework.constants import SUPPORT_STATUSES_NEEDING_REPLACEMENT
from miri_py.core.lifecycle import SupportStatus
from miri_py.features.generate.engine.builders.lifecycle_builder import (
    DISTRIBUTION_PRIVATE,
    SCHEMA_LIFECYCLE,
    SCHEMAS_PACKAGE,
    LifecycleBuilder,
    LifecycleBuildError,
)
from miri_py.features.score.engine.constants import SUPPORT_STATUSES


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


@pytest.mark.unit
class TestSupportVocabulary:
    """One statement of the support statuses, checked against the schema."""

    def test_enum_matches_the_schema_it_is_validated_against(self) -> None:
        """`SupportStatus` may not carry a value the schema rejects.

        It carried `unsupported` where the schema says `eol`, which made
        the terminal status unbuildable: every document the builder
        returns is schema-validated first, so a `SupportBlock` at that
        status raised `LifecycleBuildError` rather than generating.
        Nothing set a status yet, so the generator always ran on the
        `active` default and never reached it.
        """
        schema = json.loads(
            resources.files(SCHEMAS_PACKAGE).joinpath(SCHEMA_LIFECYCLE).read_text()
        )
        declared = schema["properties"]["support"]["properties"]["status"]["enum"]

        assert {status.value for status in SupportStatus} == set(declared)

    def test_every_status_the_enum_declares_builds(self) -> None:
        """Each member survives the builder's own validation gate."""
        builder = LifecycleBuilder()
        for status in SupportStatus:
            support = {"status": status.value}
            if status.needs_replacement():
                support["replacement"] = "pkg:pypi/successor@1.0.0"
            document = builder.build("pkg", "1.0.0", support=support)
            assert document["support"]["status"] == status.value

    def test_the_linter_reads_the_vocabulary_the_generator_writes(self) -> None:
        """The checks' status set is the generator's enum, not a copy."""
        assert {status.value for status in SupportStatus} == SUPPORT_STATUSES
        assert {
            SupportStatus.DEPRECATED.value,
            SupportStatus.EOL.value,
        } == SUPPORT_STATUSES_NEEDING_REPLACEMENT
