"""MIRI Standard compliance validation layer.

This validator checks packages for compliance with the MIRI Standard,
including metadata files, schema validation, and content quality.
"""

import json
import logging
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from ...constants.files import ProjectDirectory
from ...constants.metadata import (
    FIELD_API_SURFACE,
    FIELD_CLASSES,
    FIELD_CODE,
    FIELD_DESCRIPTION,
    FIELD_EXAMPLES,
    FIELD_FUNCTIONS,
    FIELD_PATTERNS,
    MIRI_MANIFEST_FILE,
    MIRI_PATTERNS_FILE,
    MetadataDocument,
)
from ...core.json_types import JsonObject
from ...core.models import AppConfig
from ...features.generate.engine.parsers.ast_parser import MiriASTParser
from ...features.validate import SchemaLoader
from ..models.layers import APICoverageResult, MIRIComplianceResult, MIRIMetadataInfo
from ..models.results import FoundFile, PackageInfo
from .base import BaseValidator

# A metadata file's schema is its name with the version suffix:
# `sdk-manifest.json` validates against `sdk-manifest-v1.json`.
JSON_SUFFIX: Final[str] = ".json"
SCHEMA_V1_SUFFIX: Final[str] = "-v1.json"

logger = logging.getLogger(__name__)

# A ratio becomes a percentage.
PERCENTAGE_MULTIPLIER: Final[float] = 100.0

# The bounds a component score is clamped to.
PERFECT_SCORE: Final[float] = 100.0
NO_SCORE: Final[float] = 0.0

# The five component shares must be a whole, within float slack.
WHOLE_SHARE: Final[float] = 1.0
SHARE_TOLERANCE: Final[float] = 1e-9

# Consistency needs two files to compare.
MIN_FILES_FOR_CONSISTENCY: Final[int] = 2


class ComplianceWeights(BaseModel):
    """What each component contributes to the MIRI compliance score.

    A dict literal whose five keys were spelled once to define it and
    once more per component to read it back, with nothing checking the
    shares summed to one — a typo in either spelling silently scored
    that component at zero.

    Attributes:
        metadata_completeness: Share for having the MIRI files at all.
        schema_validation: Share for those files validating.
        api_coverage: Share for API documentation coverage.
        example_quality: Share for example quality.
        consistency: Share for cross-file consistency.
    """

    model_config = ConfigDict(frozen=True)

    metadata_completeness: float = Field(default=0.0, ge=0.0, le=1.0)
    schema_validation: float = Field(default=0.0, ge=0.0, le=1.0)
    api_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    example_quality: float = Field(default=0.0, ge=0.0, le=1.0)
    consistency: float = Field(default=0.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _shares_total_one(self) -> "ComplianceWeights":
        """The five shares must be a whole.

        Returns:
            The validated weights.

        Raises:
            ValueError: When the shares do not sum to 1.
        """
        total = (
            self.metadata_completeness
            + self.schema_validation
            + self.api_coverage
            + self.example_quality
            + self.consistency
        )
        if abs(total - WHOLE_SHARE) > SHARE_TOLERANCE:
            raise ValueError(f"compliance weights sum to {total}, not {WHOLE_SHARE}")
        return self


class ComplianceComponents(BaseModel):
    """What each component scored, out of 100.

    Attributes:
        metadata_completeness: How complete the MIRI files are.
        schema_validation: Whether they validate, as 0 or 100.
        api_coverage: What share of the API is documented.
        example_quality: What the examples earned.
        consistency: Whether the files agree, as 0 or 100.
    """

    model_config = ConfigDict(frozen=True)

    metadata_completeness: float = Field(default=0.0)
    schema_validation: float = Field(default=0.0)
    api_coverage: float = Field(default=0.0)
    example_quality: float = Field(default=0.0)
    consistency: float = Field(default=0.0)

    def weighted(self, weights: "ComplianceWeights") -> float:
        """These components blended by their shares.

        Args:
            weights: What each component contributes.

        Returns:
            The overall score, clamped to 0-100.
        """
        total = (
            self.metadata_completeness * weights.metadata_completeness
            + self.schema_validation * weights.schema_validation
            + self.api_coverage * weights.api_coverage
            + self.example_quality * weights.example_quality
            + self.consistency * weights.consistency
        )
        return min(PERFECT_SCORE, max(NO_SCORE, total))


# 30% for having the MIRI files, 25% for their validating, 25% for API
# coverage, 15% for example quality, 5% for cross-file consistency.
COMPLIANCE_WEIGHTS: Final[ComplianceWeights] = ComplianceWeights(
    metadata_completeness=0.30,
    schema_validation=0.25,
    api_coverage=0.25,
    example_quality=0.15,
    consistency=0.05,
)


class MIRIComplianceValidator(BaseValidator[MIRIComplianceResult]):
    """Layer 2: MIRI Standard compliance validation.

    Validates packages against the MIRI Standard requirements including:
    - MIRI metadata file presence and validation
    - Schema compliance for all MIRI files
    - API surface documentation coverage
    - Code example quality and correctness
    - Cross-file consistency
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialize the MIRI compliance validator.

        Args:
            config: Validation configuration
        """
        super().__init__(config)

        # Initialize dependencies
        self.schema_loader = SchemaLoader()
        self.ast_parser = MiriASTParser()

        # MIRI Standard files. The same four filenames were listed here
        # and in `core/validator.py`, once with descriptions and once
        # with schemas, and nothing held the two lists to each other.
        self.miri_files = {
            document.filename: document.purpose for document in MetadataDocument
        }

        self.logger.info("MIRI compliance validator initialized")

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> MIRIComplianceResult:
        """Validate MIRI Standard compliance.

        Args:
            package_path: Path to package file or directory
            package_info: Package information

        Returns:
            MIRI compliance validation results
        """
        self.logger.info(f"Validating MIRI compliance for {package_info.name}")

        # Initialize result
        result = MIRIComplianceResult(
            is_valid=True,
            score=0.0,
            metadata_info=MIRIMetadataInfo(),
            schema_validation_passed=False,
            api_coverage=APICoverageResult(),
            example_quality_score=0.0,
            cross_file_consistency=False,
        )

        try:
            # 1. Detect MIRI metadata files
            self.logger.info("Detecting MIRI metadata files")
            result.metadata_info = self._detect_miri_metadata(package_path)

            # 2. Validate schemas for found files
            self.logger.info("Validating MIRI schemas")
            result.schema_validation_passed = self._validate_schemas(
                package_path, result.metadata_info, result
            )

            # 3. Analyze API coverage
            self.logger.info("Analyzing API coverage")
            result.api_coverage = self._analyze_api_coverage(
                package_path, result.metadata_info
            )

            # 4. Assess example quality
            self.logger.info("Assessing example quality")
            result.example_quality_score = self._assess_example_quality(
                package_path, result.metadata_info
            )

            # 5. Check cross-file consistency
            self.logger.info("Checking cross-file consistency")
            result.cross_file_consistency = self._check_cross_file_consistency(
                result.metadata_info
            )

            # Calculate overall score
            result.score = self._calculate_miri_compliance_score(result)

        except Exception as e:
            self.logger.error(f"MIRI compliance validation failed: {e}")
            result.add_error(f"MIRI compliance validation failed: {e}")

        self.logger.info(
            f"MIRI compliance validation complete. Score: {result.score:.1f}/100"
        )

        return result

    def _detect_miri_metadata(self, package_path: Path) -> MIRIMetadataInfo:
        """Detect MIRI metadata files in the package.

        Args:
            package_path: Path to package

        Returns:
            MIRI metadata information
        """
        found_files = {}
        missing_files = []

        for filename, description in self.miri_files.items():
            file_path = self._find_metadata_file(package_path, filename)

            if file_path:
                found_files[filename] = FoundFile(
                    path=str(file_path),
                    description=description,
                    size=file_path.stat().st_size,
                )
            else:
                missing_files.append(filename)

        completeness_score = len(found_files) / len(self.miri_files)

        return MIRIMetadataInfo(
            found_files=found_files,
            missing_files=missing_files,
            completeness_score=completeness_score,
        )

    def _find_metadata_file(self, package_path: Path, filename: str) -> Path | None:
        """Find a MIRI metadata file in the package.

        Args:
            package_path: Path to package
            filename: Name of metadata file to find

        Returns:
            Path to metadata file if found, None otherwise
        """
        # For wheel files, we'd need to extract and search
        if self._is_wheel_file(package_path):
            # TODO: Extract wheel and search for metadata files
            return None

        # For source directories, search recursively
        if self._is_source_directory(package_path):
            # Look in common locations
            search_paths = [
                package_path / filename,
                package_path / ProjectDirectory.DOCS / filename,
                package_path / "metadata" / filename,
                package_path / ".miri" / filename,
            ]

            for search_path in search_paths:
                if search_path.exists():
                    return search_path

            # Recursive search as fallback
            matches = list(package_path.rglob(filename))
            if matches:
                return matches[0]

        return None

    def _validate_schemas(
        self,
        package_path: Path,
        metadata_info: MIRIMetadataInfo,
        result: "MIRIComplianceResult",
    ) -> bool:
        """Validate MIRI metadata files against their schemas.

        Both outcomes surface on the report: schema-invalid data is an
        error, and a crash while validating (unreadable file, missing
        schema) is an error too — a validator that cannot check a file must
        say so, never log a warning and score the run as if it had checked.

        Args:
            package_path: Path to package
            metadata_info: MIRI metadata information
            result: The layer result collecting errors for the report.

        Returns:
            True if all schemas validate successfully
        """
        if not metadata_info.found_files:
            return False

        all_valid = True

        for filename, file_info in metadata_info.found_files.items():
            try:
                # `found_files` holds FoundFile models. Subscripting one
                # raised TypeError on the first iteration, which the
                # `except` below turned into "could not run" — so schema
                # validation never ran for any file, and every package
                # carrying MIRI metadata failed this check.
                file_path = Path(file_info.path)

                with open(file_path, encoding="utf-8") as f:
                    data = json.load(f)

                # `validate_data` takes a schema *name* and resolves it
                # itself, reporting a missing schema as a failed result.
                # It was handed the loaded schema document instead.
                schema_name = filename.replace(JSON_SUFFIX, SCHEMA_V1_SUFFIX)
                validation = self.schema_loader.validate_data(data, schema_name)

                # It returns a ValidationResult, not a bool. A pydantic
                # model is always truthy, so the `if not ...` that stood
                # here could never fire even had the loop reached it.
                if not validation.is_compliant:
                    all_valid = False
                    result.add_error(f"Schema validation failed for {filename}")

            except Exception as e:
                all_valid = False
                result.add_error(f"Schema validation could not run for {filename}: {e}")

        return all_valid

    def _analyze_api_coverage(
        self, package_path: Path, metadata_info: MIRIMetadataInfo
    ) -> APICoverageResult:
        """Analyze API documentation coverage.

        Args:
            package_path: Path to package
            metadata_info: MIRI metadata information

        Returns:
            API coverage analysis results
        """
        result = APICoverageResult()
        if not self._is_source_directory(package_path):
            return result

        try:
            actual_api = self.ast_parser.analyze_directory(package_path)
        except OSError as error:
            self.logger.warning(f"API coverage analysis failed: {error}")
            return result

        # The directory walk never had top-level "functions" or "classes"
        # keys — those counts live on its summary — so both `.get`s
        # returned their default and total_endpoints was always zero for
        # a source directory.
        result.total_endpoints = (
            actual_api.summary.total_functions + actual_api.summary.total_classes
        )
        result.documented_endpoints = self._documented_endpoints(metadata_info)

        # `coverage_percentage` is derived from the two counts above; the
        # division that stood here is on the model.
        result.quality_score = result.capped_coverage()

        return result

    def _documented_endpoints(self, metadata_info: MIRIMetadataInfo) -> int:
        """How many endpoints the manifest documents.

        Args:
            metadata_info: What metadata the package carries.

        Returns:
            The count, or zero when there is no readable manifest.
        """
        manifest_file = metadata_info.found_files.get(MIRI_MANIFEST_FILE)
        if not manifest_file:
            return 0

        try:
            manifest_data = json.loads(
                Path(manifest_file.path).read_text(encoding="utf-8")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.logger.warning(f"API coverage analysis failed: {error}")
            return 0

        surface = manifest_data.get(FIELD_API_SURFACE)
        if not isinstance(surface, dict):
            return 0

        return sum(
            len(entries)
            for key in (FIELD_FUNCTIONS, FIELD_CLASSES)
            if isinstance(entries := surface.get(key), list)
        )

    def _assess_example_quality(
        self, package_path: Path, metadata_info: MIRIMetadataInfo
    ) -> float:
        """Assess the quality of code examples in MIRI metadata.

        Args:
            package_path: Path to package
            metadata_info: MIRI metadata information

        Returns:
            Example quality score (0-100)
        """
        # Partial: this counts examples that carry both code and a
        # description. It does not parse the code, run it, or check that
        # it uses the documented API.

        patterns_file = metadata_info.found_files.get(MIRI_PATTERNS_FILE)
        if not patterns_file:
            return 0.0

        try:
            patterns_data = json.loads(
                Path(patterns_file.path).read_text(encoding="utf-8")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.logger.warning(f"Example quality assessment failed: {error}")
            return 0.0

        patterns = patterns_data.get(FIELD_PATTERNS)
        if not isinstance(patterns, list):
            return 0.0

        examples = [
            example
            for pattern in patterns
            if isinstance(pattern, dict)
            for example in _examples_of(pattern)
        ]
        if not examples:
            return 0.0

        described = sum(1 for example in examples if _is_described(example))

        return (described / len(examples)) * PERCENTAGE_MULTIPLIER

    def _check_cross_file_consistency(self, metadata_info: MIRIMetadataInfo) -> bool:
        """Check consistency between MIRI metadata files.

        Args:
            metadata_info: MIRI metadata information

        Returns:
            True if files are consistent
        """
        # Placeholder implementation
        # In a full implementation, this would check:
        # 1. Version consistency across files
        # 2. API references are consistent
        # 3. Migration guide matches manifest versions
        # 4. API graph matches manifest API surface

        if len(metadata_info.found_files) < MIN_FILES_FOR_CONSISTENCY:
            return True  # Can't check consistency with fewer than 2 files

        # For now, just check if files exist and are valid JSON
        try:
            for _filename, file_info in metadata_info.found_files.items():
                # Same subscript of a FoundFile as in `_validate_schemas`;
                # the TypeError was swallowed into a warning and this
                # check returned False for every package with two or
                # more metadata files.
                file_path = Path(file_info.path)
                with open(file_path, encoding="utf-8") as f:
                    json.load(f)  # Just validate JSON structure

            return True

        except Exception as e:
            self.logger.warning(f"Cross-file consistency check failed: {e}")
            return False

    def _calculate_miri_compliance_score(self, result: MIRIComplianceResult) -> float:
        """Calculate overall MIRI compliance score.

        Args:
            result: MIRI compliance validation result

        Returns:
            Overall score (0-100)
        """
        components = ComplianceComponents(
            metadata_completeness=result.metadata_info.completeness_score
            * PERCENTAGE_MULTIPLIER,
            schema_validation=(
                PERFECT_SCORE if result.schema_validation_passed else NO_SCORE
            ),
            api_coverage=result.api_coverage.coverage_percentage,
            example_quality=result.example_quality_score,
            consistency=(PERFECT_SCORE if result.cross_file_consistency else NO_SCORE),
        )
        return components.weighted(COMPLIANCE_WEIGHTS)


def _examples_of(pattern: JsonObject) -> list[JsonValue]:
    """The examples one usage pattern carries.

    Args:
        pattern: One entry of `patterns`.

    Returns:
        Its examples, or none when it declares none usably.
    """
    examples = pattern.get(FIELD_EXAMPLES)
    return examples if isinstance(examples, list) else []


def _is_described(example: JsonValue) -> bool:
    """Whether an example carries both code and a description.

    Args:
        example: One entry of a pattern's `examples`.

    Returns:
        True when both are present and non-empty.
    """
    if not isinstance(example, dict):
        return False
    return bool(example.get(FIELD_CODE)) and bool(example.get(FIELD_DESCRIPTION))
