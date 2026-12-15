"""Best practices validation layer.

This validator checks packages against industry best practices including
security, performance, and maintainability standards.
"""

import logging
from pathlib import Path
from typing import Final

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

#: What a log line says in place of a count nobody took. A
#: number here is a claim; this is the absence of one.
NOT_MEASURED: Final[str] = "not measured"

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

        # `AnalysisResult.metrics` carries the analyzer's typed document,
        # so this reads a named field rather than three string keys out
        # of something it already had typed. The helper exists for the
        # run that produced nothing, which is the only case left.
        measured = _security_metrics(security_result)

        security_assessment = SecurityAssessment(
            vulnerability_count=measured.vulnerabilities(),
            security_score=measured.score(),
            bandit_issues=measured.issues(),
            # Not measured: no dependency advisory lookup runs here.
            # Empty is what the field has always carried; the comment
            # says so rather than implying a clean result.
            dependency_vulnerabilities=[],
        )

        # Only the size is measured. `dependency_count=5` and
        # `performance_score=85.0` were literals under a TODO and were
        # published as though computed; they are left unset now, so an
        # absent value says "not measured" rather than naming a number
        # nobody calculated.
        performance_metrics = PerformanceMetrics(
            package_size_mb=package_info.size_bytes / (1024 * 1024),
        )

        result = BestPracticesResult(
            is_valid=True,
            score=0.0,
            security_assessment=security_assessment,
            performance_metrics=performance_metrics,
        )

        # Calculate overall score
        result.score = result.overall_best_practices_score

        self.logger.info(
            f"Best practices validation complete. Score: {result.score:.1f}/100"
        )
        self.logger.info(f"  - Security Score: {measured.score():.1f}/100")
        # The same rule the performance metrics above follow: an absent
        # value says "not measured" rather than naming a number nobody
        # calculated. This line read `Vulnerabilities Found: 0` for a
        # wheel whose source was never scanned.
        found = measured.vulnerabilities()
        self.logger.info(
            f"  - Vulnerabilities Found: " f"{NOT_MEASURED if found is None else found}"
        )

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
    if not result.produced_metrics():
        return SecurityMetrics()

    try:
        return SecurityMetrics.model_validate(result.metrics)
    except ValidationError:
        # A document the analyzer produced should always validate; if it
        # does not, that is a defect in the analyzer, not a reason to
        # report a package as insecure.
        logger.warning("security metrics did not validate; treating as unmeasured")
        return SecurityMetrics()
