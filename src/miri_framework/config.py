"""Family wiring: where definitions, policy, rules and schemas live.

The framework knows nothing about wheels and nothing about miri_py.
Everything family-specific reaches it through this configuration,
loaded from a product's ``miri.yaml`` — the one file the engine reads
unprompted once a product points at it. An engine accessor called
before configuration raises rather than guessing: absent wiring is not
default wiring.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Final

import yaml

FILE_CONFIG: Final[str] = "miri.yaml"

KEY_FAMILY: Final[str] = "family"
KEY_FAMILIES: Final[str] = "families"
KEY_ENGINE: Final[str] = "engine"
KEY_DEFINITIONS: Final[str] = "definitions"
KEY_POLICY: Final[str] = "policy"
KEY_RULES: Final[str] = "rules"
KEY_SCHEMAS: Final[str] = "schemas"
KEY_EXPECTED_ACTIVE: Final[str] = "expected_active"
KEY_EXPECTED_WEIGHT: Final[str] = "expected_total_weight"
KEY_ASSETS_PACKAGE: Final[str] = "assets_package"
KEY_LOGO: Final[str] = "logo"
KEY_PRODUCT_DIST: Final[str] = "product_distribution"


class FrameworkConfigError(Exception):
    """The engine was asked to run without valid wiring."""


@dataclass(frozen=True)
class FrameworkConfig:
    """Resolved wiring for one family.

    Attributes:
        family: The family this process scores (e.g. python-wheel).
        definitions_dir: The vendored committee definitions.
        policy_dir: The family's policy YAML (profiles, relations,
            capabilities).
        rules_dir: The family's rule files.
        schemas_dir: The family's document schemas.
        expected_active_checks: How many active checks the definitions
            must contain — registry validation data.
        expected_total_weight: What the active weights must sum to.
        assets_package: Package holding report branding assets.
        product_distribution: The installed distribution whose version
            stamps report provenance (scored by <product> <version>).
        logo_filename: The report logo inside the assets package.
    """

    family: str
    definitions_dir: Path
    policy_dir: Path
    rules_dir: Path
    schemas_dir: Path
    expected_active_checks: int
    expected_total_weight: int
    assets_package: str
    logo_filename: str
    product_distribution: str


_current: FrameworkConfig | None = None


def configure(config: FrameworkConfig) -> None:
    """Install the wiring for this process.

    Args:
        config: The resolved configuration.
    """
    global _current
    _current = config


def current() -> FrameworkConfig:
    """The installed wiring.

    Returns:
        The configuration.

    Raises:
        FrameworkConfigError: When nothing configured this process — the
            engine must not guess where a family's data lives.
    """
    if _current is None:
        raise FrameworkConfigError(
            "the framework is not configured: no miri.yaml was loaded. "
            "Import the product package (it configures on import), or "
            "call miri_framework.config.configure_from_package()."
        )
    return _current


def configure_from_package(package: str) -> FrameworkConfig:
    """Load ``miri.yaml`` from a product package and install it.

    Relative paths in the file resolve against the package directory,
    so the wiring travels with the installed product.

    Args:
        package: The product package shipping miri.yaml (e.g. miri_py).

    Returns:
        The installed configuration.

    Raises:
        FrameworkConfigError: When the file is missing or malformed.
    """
    root = Path(str(resources.files(package)))
    path = root / FILE_CONFIG
    if not path.is_file():
        raise FrameworkConfigError(f"{package} ships no {FILE_CONFIG}")
    document = yaml.safe_load(path.read_text())
    if not isinstance(document, dict):
        raise FrameworkConfigError(f"{path} must be a mapping")
    try:
        family = document[KEY_FAMILY]
        block = document[KEY_FAMILIES][family]
        engine = document.get(KEY_ENGINE, {})
        config = FrameworkConfig(
            family=family,
            definitions_dir=root / block[KEY_DEFINITIONS],
            policy_dir=root / block[KEY_POLICY],
            rules_dir=root / block[KEY_RULES],
            schemas_dir=root / block[KEY_SCHEMAS],
            expected_active_checks=int(block[KEY_EXPECTED_ACTIVE]),
            expected_total_weight=int(block[KEY_EXPECTED_WEIGHT]),
            assets_package=engine.get(KEY_ASSETS_PACKAGE, package),
            logo_filename=engine.get(KEY_LOGO, ""),
            product_distribution=engine.get(KEY_PRODUCT_DIST, package),
        )
    except KeyError as error:
        raise FrameworkConfigError(f"{path}: missing key {error}")
    for label, directory in (
        (KEY_DEFINITIONS, config.definitions_dir),
        (KEY_POLICY, config.policy_dir),
        (KEY_RULES, config.rules_dir),
        (KEY_SCHEMAS, config.schemas_dir),
    ):
        if not directory.is_dir():
            raise FrameworkConfigError(
                f"{path}: {label} points at {directory}, which is not a "
                "directory - the wiring names a place that does not exist"
            )
    configure(config)
    return config
