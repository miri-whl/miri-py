"""The report says what the wheel is, in the wheel's own words."""

from pathlib import Path

import pytest
from tests.unit.linter.checks.test_implementations import DIST_INFO, build_wheel

from framework_suite.support import WheelContext, run_checks
from miri_framework.engine import CheckRegistry
from miri_framework.reporting.lint_report import ReportArtifact
from miri_framework.reporting.report import build_lint_report

RICH_METADATA = (
    "Metadata-Version: 2.1\n"
    "Name: example-pkg\n"
    "Version: 1.2.0\n"
    "Summary: A library for doing the thing\n"
    "Author: The Example Authors\n"
    "License: MIT\n"
    "Requires-Python: >=3.11\n"
    "Home-page: https://example.invalid/pkg\n"
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestReadingTheDescription:
    """METADATA quoted, not derived."""

    def test_every_field_is_read(self, tmp_path: Path):
        """The report named the artifact and said nothing about it."""
        wheel = build_wheel(tmp_path, {f"{DIST_INFO}/METADATA": RICH_METADATA})
        artifact = WheelContext(wheel).report_artifact()
        assert artifact.name == "example-pkg"
        assert artifact.version == "1.2.0"
        assert artifact.summary == "A library for doing the thing"
        assert artifact.author == "The Example Authors"
        assert artifact.license == "MIT"
        assert artifact.requires_python == ">=3.11"
        assert artifact.homepage == "https://example.invalid/pkg"

    def test_license_expression_is_the_24_spelling(self, tmp_path: Path):
        """Core metadata 2.4 renamed the header; both must be read."""
        wheel = build_wheel(
            tmp_path,
            {
                f"{DIST_INFO}/METADATA": (
                    "Metadata-Version: 2.4\nName: example-pkg\nVersion: 1.2.0\n"
                    "License-Expression: Apache-2.0\n"
                )
            },
        )
        assert WheelContext(wheel).report_artifact().license == "Apache-2.0"

    def test_project_url_supplies_the_home_page(self, tmp_path: Path):
        """A modern wheel declares Project-URL instead of Home-page."""
        wheel = build_wheel(
            tmp_path,
            {
                f"{DIST_INFO}/METADATA": (
                    "Metadata-Version: 2.1\nName: example-pkg\nVersion: 1.2.0\n"
                    "Project-URL: Changelog, https://example.invalid/changes\n"
                    "Project-URL: Homepage, https://example.invalid/home\n"
                )
            },
        )
        artifact = WheelContext(wheel).report_artifact()
        assert artifact.homepage == "https://example.invalid/home"

    def test_unknown_is_not_a_value(self, tmp_path: Path):
        """Core metadata writes UNKNOWN where nothing was declared."""
        wheel = build_wheel(
            tmp_path,
            {
                f"{DIST_INFO}/METADATA": (
                    "Metadata-Version: 2.1\nName: example-pkg\nVersion: 1.2.0\n"
                    "Summary: UNKNOWN\nAuthor: UNKNOWN\n"
                )
            },
        )
        artifact = WheelContext(wheel).report_artifact()
        assert artifact.summary == ""
        assert artifact.author == ""

    def test_a_bare_wheel_describes_nothing(self, tmp_path: Path):
        """A wheel declaring none of it gets no block, not an empty one."""
        wheel = build_wheel(tmp_path)
        assert not WheelContext(wheel).report_artifact().has_description()

    def test_identity_falls_back_to_the_filename(self, tmp_path: Path):
        """A wheel with no METADATA name or version is named by its file."""
        wheel = build_wheel(
            tmp_path, {f"{DIST_INFO}/METADATA": "Metadata-Version: 2.1\n"}
        )
        artifact = WheelContext(wheel).report_artifact()
        assert artifact.name and artifact.version
        assert wheel.name.startswith(f"{artifact.name}-{artifact.version}-")


@pytest.mark.unit
class TestPublishingTheDescription:
    """It rides in the report, and identity stays authoritative."""

    def test_the_description_reaches_the_report(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """`build_lint_report` accepts the described artifact."""
        wheel = build_wheel(tmp_path, {f"{DIST_INFO}/METADATA": RICH_METADATA})
        described = WheelContext(wheel).report_artifact()
        report = build_lint_report(
            run_checks(wheel, registry),
            registry,
            "example-pkg",
            "1.2.0",
            artifact=described,
        )
        assert report.artifact.summary == "A library for doing the thing"
        assert report.artifact.has_description()
        assert report.as_document()["artifact"]["summary"]

    def test_identity_arguments_win(self, tmp_path: Path, registry: CheckRegistry):
        """`build_report` is published API and callers pass name/version."""
        wheel = build_wheel(tmp_path)
        report = build_lint_report(
            run_checks(wheel, registry),
            registry,
            "authoritative",
            "9.9.9",
            artifact=ReportArtifact(name="ignored", version="0.0.1", summary="kept"),
        )
        assert report.artifact.name == "authoritative"
        assert report.artifact.version == "9.9.9"
        assert report.artifact.summary == "kept"

    def test_the_artifact_alone_names_the_report(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A caller holding the artifact passes it, not its fields.

        `score` passed `artifact.name, artifact.version` beside the
        artifact itself; the identity now comes from the artifact when
        no argument overrides it, and its own purl survives.

        Args:
            tmp_path: Where the wheel is built.
            registry: The vendored registry.
        """
        wheel = build_wheel(tmp_path)
        described = ReportArtifact(
            name="from-artifact",
            version="2.0.0",
            purl="pkg:pypi/from-artifact@2.0.0",
            summary="kept",
        )

        report = build_lint_report(
            run_checks(wheel, registry), registry, artifact=described
        )

        assert report.artifact == described

    def test_a_missing_identity_argument_keeps_the_artifacts_own(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Only the identity arguments given override the artifact.

        Args:
            tmp_path: Where the wheel is built.
            registry: The vendored registry.
        """
        wheel = build_wheel(tmp_path)

        report = build_lint_report(
            run_checks(wheel, registry),
            registry,
            artifact_version="3.0.0",
            artifact=ReportArtifact(name="kept-name", version="0.0.1"),
        )

        assert report.artifact.name == "kept-name"
        assert report.artifact.version == "3.0.0"
