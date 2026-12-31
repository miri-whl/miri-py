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
from pydantic import BaseModel, ConfigDict, ValidationError

from .json_types import JsonObject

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


#: How each block of `miri.yaml` is read. YAML writes a digest of nothing but
#: digits as a number, and a path or an argument may be one too.
_WIRING: Final[ConfigDict] = ConfigDict(frozen=True, coerce_numbers_to_str=True)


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

    @classmethod
    def from_wiring(cls, wiring: _Wiring, package: str, root: Path) -> FrameworkConfig:
        """The configuration a product's `miri.yaml` describes.

        Args:
            wiring: The file.
            package: The product package shipping the file.
            root: Its directory.

        Returns:
            The configuration, its paths not yet checked.

        Raises:
            KeyError: When the file has no block for the family it scores.
        """
        scored = _ScoredFamily.model_validate(wiring.families[wiring.family])
        return cls(
            family=wiring.family,
            definitions_dir=scored.definitions_under(root),
            policy_dir=root / scored.policy,
            rules_dir=root / scored.rules,
            schemas_dir=root / scored.schemas,
            expected_active_checks=scored.expected_active,
            expected_total_weight=scored.expected_total_weight,
            assets_package=wiring.engine.assets_package or package,
            logo_filename=wiring.engine.logo or "",
            product_distribution=wiring.engine.product_distribution or package,
            families={
                name: _FamilyWiring.model_validate(block).resolved(name, root)
                for name, block in wiring.families.items()
            },
            standard_pin=wiring.standard,
        )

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


def is_configured() -> bool:
    """Whether a product has installed its wiring in this process.

    Returns:
        True once `configure` has run.
    """
    return _current is not None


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


class _FamilyWiring(BaseModel):
    """One family's block in `miri.yaml`, as every family writes it.

    Attributes:
        rules: Where its rule files are.
        definitions: Where its own check definitions are, when the product
            ships them.
        subject: How to invoke the artifact under test.
        declarations: The subject's declarations file.
    """

    model_config = _WIRING

    rules: str
    definitions: str | None = None
    subject: tuple[str, ...] = ()
    declarations: str | None = None

    def definitions_under(self, root: Path) -> Path:
        """Where the family's check definitions are.

        Args:
            root: The product package's directory.

        Returns:
            The directory, or the sentinel for the standard's own package.
        """
        return (
            root / self.definitions if self.definitions else DEFINITIONS_FROM_STANDARD
        )

    def resolved(self, name: str, root: Path) -> FamilyConfig:
        """This block with its paths resolved.

        Args:
            name: The family.
            root: The product package's directory.

        Returns:
            The family's wiring.
        """
        return FamilyConfig(
            name=name,
            definitions_dir=self.definitions_under(root),
            rules_dir=root / self.rules,
            subject=tuple(
                sys.executable if part == PYTHON_PLACEHOLDER else part
                for part in self.subject
            ),
            declarations=root / self.declarations if self.declarations else None,
        )


class _ScoredFamily(_FamilyWiring):
    """The block of the family this product scores, which needs more.

    Attributes:
        policy: Where the family's policy files are.
        schemas: Where its document schemas are.
        expected_active: How many active checks there must be.
        expected_total_weight: What their weights must sum to.
    """

    policy: str
    schemas: str
    expected_active: int
    expected_total_weight: int


class _EngineWiring(BaseModel):
    """The `engine` block of `miri.yaml`.

    Attributes:
        assets_package: Package holding the report's branding.
        logo: The report logo inside it.
        product_distribution: The distribution whose version a report names.
    """

    model_config = _WIRING

    assets_package: str | None = None
    logo: str | None = None
    product_distribution: str | None = None


class _Wiring(BaseModel):
    """`miri.yaml`, as a product writes it.

    Attributes:
        family: The family it scores.
        families: Each family's block, read by `_FamilyWiring`.
        engine: What the engine needs from the product.
        standard: The checks package it was tested against.
    """

    model_config = _WIRING

    family: str
    families: dict[str, JsonObject]
    engine: _EngineWiring = _EngineWiring()
    standard: StandardPin | None = None


def _refuse_missing(config: FrameworkConfig, path: Path) -> None:
    """Refuse wiring that names a directory that is not there.

    `definitions` is optional and omitting it is the normal case: the
    check definitions belong to the standard and are read from its
    published package, which a product depends on rather than copies.
    A product that ships definitions of its own still names them, and
    then the path must exist like any other.

    Args:
        config: The configuration.
        path: The file it came from, for the message.

    Raises:
        FrameworkConfigError: On the first missing directory.
    """
    required = [
        (KEY_POLICY, config.policy_dir),
        (KEY_RULES, config.rules_dir),
        (KEY_SCHEMAS, config.schemas_dir),
    ]
    if config.definitions_dir != DEFINITIONS_FROM_STANDARD:
        required.append((KEY_DEFINITIONS, config.definitions_dir))
    for label, directory in required:
        if not directory.is_dir():
            raise FrameworkConfigError(
                f"{path}: {label} points at {directory}, which is not a "
                "directory - the wiring names a place that does not exist"
            )


def configure_from_package(package: str) -> FrameworkConfig:
    """Load ``miri.yaml`` from a product package and install it.

    Relative paths in the file resolve against the package directory,
    so the wiring travels with the installed product.

    Args:
        package: The product package shipping miri.yaml (e.g. miri_py).

    Returns:
        The installed configuration.

    Raises:
        FrameworkConfigError: When the file is missing, malformed, or names
            a place that does not exist.
    """
    root = Path(str(resources.files(package)))
    path = root / FILE_CONFIG
    if not path.is_file():
        raise FrameworkConfigError(f"{package} ships no {FILE_CONFIG}")
    try:
        wiring = _Wiring.model_validate(yaml.safe_load(path.read_text()))
        config = FrameworkConfig.from_wiring(wiring, package, root)
    except ValidationError as error:
        raise FrameworkConfigError(f"{path}: {error}") from error
    except KeyError as error:
        raise FrameworkConfigError(f"{path}: missing key {error}") from error
    _refuse_missing(config, path)
    configure(config)
    return config
