"""Best practices validation layer.

This validator checks packages against industry best practices including
security, performance, and maintainability standards.
"""

import logging
from pathlib import Path

from pydantic import ValidationError

from ...core.models import AppConfig
from ..analyzers import SecurityAnalyzer
from ..analyzers.base import AnalysisResult
from ..analyzers.findings.documents import SecurityMetrics
from ..models.layers import (
    BestPracticesResult,
    PerformanceMetrics,
    SecurityAssessment,
)
from ..models.results import PackageInfo
from .base import BaseValidator

logger = logging.getLogger(__name__)


class BestPracticesValidator(BaseValidator[BestPracticesResult]):
    """Layer 4: Best practices validation.

    Validates packages against industry best practices:
    - Security assessment (vulnerabilities, secrets)
    - Performance metrics (size, import time, dependencies)
    - Maintainability indicators
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialize the best practices validator.

        Args:
            config: Validation configuration
        """
        super().__init__(config)

        # Initialize real analyzers
        self.security_analyzer = SecurityAnalyzer(config)

        self.logger.info("Best practices validator initialized with real analyzers")

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> BestPracticesResult:
        """Validate best practices compliance.

        Args:
            package_path: Path to package file or directory
            package_info: Package information

        Returns:
            Best practices validation results
        """
        self.logger.info(f"Validating best practices for {package_info.name}")

        # Run real security analysis
        self.logger.info("Running security analysis...")
        security_result = self.security_analyzer.analyze(package_path)

        # `AnalysisResult.metrics` is a dict because it is the published
        # boundary — see `analyzers/findings/__init__`. This is the
        # consumer side of that boundary, so it parses once into the
        # model the analyzer built, rather than reading three string keys
        # back out of a document it already had typed.
        measured = _security_metrics(security_result)

        security_assessment = SecurityAssessment(
            vulnerability_count=measured.vulnerabilities(),
            security_score=measured.score(),
            bandit_issues=measured.issues(),
            dependency_vulnerabilities=[],  # TODO: Implement dependency analysis
        )

        # Performance metrics (basic implementation for now)
        performance_metrics = PerformanceMetrics(
            package_size_mb=package_info.size_bytes / (1024 * 1024),  # ✅ REAL
            import_time_ms=None,  # TODO: Implement import time measurement
            dependency_count=5,  # TODO: Implement dependency counting
            performance_score=85.0,  # TODO: Calculate based on real metrics
        )

        result = BestPracticesResult(
            is_valid=True,
            score=0.0,
            security_assessment=security_assessment,
            performance_metrics=performance_metrics,
            maintainability_score=80.0,  # TODO: Implement maintainability analysis
        )

        # Calculate overall score
        result.score = result.overall_best_practices_score

        self.logger.info(
            f"Best practices validation complete. Score: {result.score:.1f}/100"
        )
        self.logger.info(f"  - Security Score: {measured.score():.1f}/100")
        self.logger.info(f"  - Vulnerabilities Found: {measured.vulnerabilities()}")

        return result


def _security_metrics(result: AnalysisResult) -> SecurityMetrics:
    """The security analyzer's document, as the model that built it.

    Args:
        result: What the analyzer returned.

    Returns:
        Its metrics, or an empty document when the run did not succeed —
        the three defaults the caller used to spell out live on
        `SecurityMetrics` now.
    """
    if not result.success or not result.metrics:
        return SecurityMetrics()

    try:
        return SecurityMetrics.model_validate(result.metrics)
    except ValidationError:
        # A document the analyzer produced should always validate; if it
        # does not, that is a defect in the analyzer, not a reason to
        # report a package as insecure.
        logger.warning("security metrics did not validate; treating as unmeasured")
        return SecurityMetrics()
