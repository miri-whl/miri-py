"""Family wiring: where definitions, policy, rules and schemas live.

The framework knows nothing about wheels and nothing about miri_py.
Everything family-specific reaches it through this configuration,
loaded from a product's ``miri.yaml`` — the one file the engine reads
unprompted once a product points at it. An engine accessor called
before configuration raises rather than guessing: absent wiring is not
default wiring.
"""

from __future__ import annotations

import sys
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
#: What `definitions_dir` holds when the wiring declares none: the
#: definitions are the standard's and come from its installed package.
#: A sentinel rather than None, and not the empty join `root / ""` —
#: that resolves to the product's own root, which IS a directory, so
#: the engine happily read the package root as a definitions mirror and
#: tried to parse miri.yaml as a check.
DEFINITIONS_FROM_STANDARD: Final[Path] = Path()
KEY_POLICY: Final[str] = "policy"
KEY_RULES: Final[str] = "rules"
KEY_SCHEMAS: Final[str] = "schemas"
KEY_EXPECTED_ACTIVE: Final[str] = "expected_active"
KEY_EXPECTED_WEIGHT: Final[str] = "expected_total_weight"
KEY_ASSETS_PACKAGE: Final[str] = "assets_package"
KEY_LOGO: Final[str] = "logo"
KEY_PRODUCT_DIST: Final[str] = "product_distribution"
KEY_SUBJECT: Final[str] = "subject"
#: A behavioural family's own declarations file (miri-cli.json), for its
#: configured subject: what that subject's `--describe` can't say.
KEY_DECLARATIONS: Final[str] = "declarations"
#: The checks package a product was tested against, named as its
#: manifest names it. Optional: a product that pins nothing is trusted
#: to the package's own digest check.
KEY_STANDARD: Final[str] = "standard"
KEY_CHECKS_COMMIT_SHA: Final[str] = "checks_commit_sha"
KEY_CONTENT_SHA256: Final[str] = "content_sha256"

#: Substituted in a family's subject argv with the running interpreter,
#: so the wiring file stays machine-portable.
PYTHON_PLACEHOLDER: Final[str] = "{python}"


class FrameworkConfigError(Exception):
    """The engine was asked to run without valid wiring."""


@dataclass(frozen=True)
class FamilyConfig:
    """One family's wiring, as far as it declares it.

    Attributes:
        name: The family name.
        definitions_dir: The vendored committee definitions.
        rules_dir: The family's rule files.
        subject: How to invoke the artifact under test, for behavioural
            families (the cli family runs its own product); empty for
            artifact families.
        declarations: The configured subject's declarations file, or
            None when it declares nothing beyond its `--describe`.
    """

    name: str
    definitions_dir: Path
    rules_dir: Path
    subject: tuple[str, ...] = ()
    declarations: Path | None = None


@dataclass(frozen=True)
class StandardPin:
    """The checks package a product was tested against.

    The package verifies its files against the digest its own manifest
    declares, so a manifest rewritten with a new digest still verifies.
    A pin the product carries is what such a package fails against.

    Attributes:
        checks_commit_sha: The standard's commit the package was built at.
        content_sha256: The digest of the package's files.
    """

    checks_commit_sha: str
    content_sha256: str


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
        families: Every family's wiring, by name.
        standard_pin: The checks package the product was tested
            against, or None when it pins none.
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
    families: dict[str, FamilyConfig]
    standard_pin: StandardPin | None = None

    def family_config(self, name: str) -> FamilyConfig:
        """One family's wiring.

        Args:
            name: The family to look up.

        Returns:
            Its configuration.

        Raises:
            FrameworkConfigError: When miri.yaml declares no such
                family — absent wiring is not default wiring.
        """
        try:
            return self.families[name]
        except KeyError:
            raise FrameworkConfigError(
                f"miri.yaml declares no family {name!r}; declared: "
                f"{sorted(self.families)}"
            )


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
        blocks = document[KEY_FAMILIES]
        block = blocks[family]
        engine = document.get(KEY_ENGINE, {})
        pinned = document.get(KEY_STANDARD)
        standard_pin = (
            StandardPin(
                checks_commit_sha=str(pinned[KEY_CHECKS_COMMIT_SHA]),
                content_sha256=str(pinned[KEY_CONTENT_SHA256]),
            )
            if pinned
            else None
        )
        families = {}
        for name, declared in blocks.items():
            subject = tuple(
                sys.executable if part == PYTHON_PLACEHOLDER else part
                for part in declared.get(KEY_SUBJECT, [])
            )
            families[name] = FamilyConfig(
                name=name,
                definitions_dir=(
                    root / declared[KEY_DEFINITIONS]
                    if declared.get(KEY_DEFINITIONS)
                    else DEFINITIONS_FROM_STANDARD
                ),
                rules_dir=root / declared[KEY_RULES],
                subject=subject,
                declarations=(
                    root / declared[KEY_DECLARATIONS]
                    if declared.get(KEY_DECLARATIONS)
                    else None
                ),
            )
        config = FrameworkConfig(
            family=family,
            definitions_dir=(
                root / block[KEY_DEFINITIONS]
                if block.get(KEY_DEFINITIONS)
                else DEFINITIONS_FROM_STANDARD
            ),
            policy_dir=root / block[KEY_POLICY],
            rules_dir=root / block[KEY_RULES],
            schemas_dir=root / block[KEY_SCHEMAS],
            expected_active_checks=int(block[KEY_EXPECTED_ACTIVE]),
            expected_total_weight=int(block[KEY_EXPECTED_WEIGHT]),
            assets_package=engine.get(KEY_ASSETS_PACKAGE, package),
            logo_filename=engine.get(KEY_LOGO, ""),
            product_distribution=engine.get(KEY_PRODUCT_DIST, package),
            families=families,
            standard_pin=standard_pin,
        )
    except KeyError as error:
        raise FrameworkConfigError(f"{path}: missing key {error}")
    # `definitions` is optional and omitting it is the normal case: the
    # check definitions belong to the standard and are read from its
    # published package, which a product depends on rather than copies.
    # A product that ships definitions of its own still names them, and
    # then the path must exist like any other.
    required = [
        (KEY_POLICY, config.policy_dir),
        (KEY_RULES, config.rules_dir),
        (KEY_SCHEMAS, config.schemas_dir),
    ]
    if block.get(KEY_DEFINITIONS):
        required.append((KEY_DEFINITIONS, config.definitions_dir))
    for label, directory in required:
        if not directory.is_dir():
            raise FrameworkConfigError(
                f"{path}: {label} points at {directory}, which is not a "
                "directory - the wiring names a place that does not exist"
            )
    configure(config)
    return config
