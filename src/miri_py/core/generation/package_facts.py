"""Reading a project's declared identity out of its own files.

What pyproject.toml says the package is called, which version it claims,
and where its source and security policy live.

This was a 75-line method nested five levels deep — `if exists:` around
`try:` around `try:`/`except ImportError:` around another
`try:`/`except ImportError:` around the loop that did the actual work.
Two of those levels imported `tomli` when `tomllib` was missing, which
cannot happen: `tomllib` is standard from 3.11, this project requires
3.11, and every other TOML read in this codebase imports it plainly.

Now it reads as a sequence of guards, each answering one question and
returning, with the accumulating identity held in a typed model instead
of five loose locals that the old loop rebound in place.
"""

from __future__ import annotations

import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..models import PackageInfo

PYPROJECT_FILENAME: Final[str] = "pyproject.toml"

# What a project is called and claims to be when it declares nothing.
PACKAGE_NAME_UNKNOWN: Final[str] = "unknown"
DEFAULT_VERSION: Final[str] = "0.1.0"

# [project.urls] keys that name a repository or a security policy.
REPOSITORY_URL_KEYS: Final[tuple[str, ...]] = ("repository", "source", "code")
SECURITY_URL_KEYS: Final[tuple[str, ...]] = ("security",)


def _url_named(urls: Mapping[str, str], wanted: tuple[str, ...]) -> str | None:
    """The first [project.urls] entry whose key names one of `wanted`.

    Args:
        urls: The project's URL table.
        wanted: Lowercase substrings to look for in the keys.

    Returns:
        The URL, or None when no key matches. Keys are considered in
        sorted order so two runs over the same table agree on which
        entry wins when several match.
    """
    for key in sorted(urls):
        if any(term in key.lower() for term in wanted):
            return urls[key]
    return None


class ProjectTable(BaseModel):
    """One declaration table — `[project]` or `[tool.poetry]`.

    The slice of it that identity is read from. Unknown keys are ignored
    rather than allowed through: nothing downstream reads them, and
    `model_fields_set` is used below to tell "not declared" from
    "declared empty", which only works when the field set is the
    declaration.

    Attributes:
        name: The distribution name.
        version: The declared version.
        description: One-line summary.
        urls: The table's URL entries. A URL table maps a name to a
            URL, so it is typed that way; a pyproject that puts a
            non-string here fails validation at the boundary, which is
            where a malformed file should be caught rather than being
            carried as `object` and re-checked at every read.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str = Field(default="")
    version: str = Field(default="")
    description: str | None = Field(default=None)
    urls: dict[str, str] = Field(default_factory=dict)

    def declares_identity(self) -> bool:
        """Whether this table names both a package and a version.

        Returns:
            True when no later table could add anything to identity —
            the point the original loop broke at.
        """
        return bool(self.name and self.version)

    def repository_url(self) -> str | None:
        """The repository this table points at.

        Returns:
            The URL, or None when the table names none.
        """
        return _url_named(self.urls, REPOSITORY_URL_KEYS)

    def security_url(self) -> str | None:
        """The security policy this table points at.

        Returns:
            The URL, or None when the table names none.
        """
        return _url_named(self.urls, SECURITY_URL_KEYS)


class DeclaredIdentity(BaseModel):
    """What the project says it is, as tables are read in order.

    Attributes:
        name: Package name; falls back to the directory name.
        version: Declared version, or the placeholder.
        description: One-line summary, when declared.
        repository: Source repository URL, when declared.
        security_policy: Security policy URL, when declared.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default=PACKAGE_NAME_UNKNOWN)
    version: str = Field(default=DEFAULT_VERSION)
    description: str | None = Field(default=None)
    repository: str | None = Field(default=None)
    security_policy: str | None = Field(default=None)

    def updated_from(self, table: ProjectTable) -> DeclaredIdentity:
        """This identity with one table's declarations applied.

        Name, version and description are overridden only where the
        table actually declares them — a table that omits a key must
        leave the running value alone, which is why this tests
        `model_fields_set` rather than truthiness. The two URLs are
        first-wins: an earlier table's answer is never replaced.

        Args:
            table: The declaration table to apply.

        Returns:
            A new identity; this one is unchanged.
        """
        declared = table.model_fields_set
        return self.model_copy(
            update={
                "name": table.name if "name" in declared else self.name,
                "version": table.version if "version" in declared else self.version,
                "description": (
                    table.description if "description" in declared else self.description
                ),
                "repository": self.repository or table.repository_url(),
                "security_policy": (self.security_policy or table.security_url()),
            }
        )

    def as_package_info(self) -> PackageInfo:
        """This identity as the generator's package record.

        Four fields are passed as None because nothing reads them from
        pyproject yet, though it declares them — see the findings note.

        Returns:
            The package record.
        """
        return PackageInfo(
            name=self.name,
            version=self.version,
            description=self.description,
            author=None,
            license=None,
            homepage=None,
            repository=self.repository,
            security_policy=self.security_policy,
            python_requires=None,
        )


def _declaration_tables(pyproject_path: Path) -> tuple[ProjectTable, ...]:
    """The identity tables a pyproject declares, in precedence order.

    PEP 621 `[project]` first, then Poetry's `[tool.poetry]`. Reading
    only `[project]` silently left every Poetry project on the
    placeholder version, which then failed MIRI-PY-012 and 019 as a
    version mismatch the author never made — the generator invented it.

    Args:
        pyproject_path: Path to the file.

    Returns:
        The tables present, or empty when the file cannot be read.
    """
    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Warning: Could not parse pyproject.toml: {error}", file=sys.stderr)
        return ()

    raw_tables = (data.get("project"), data.get("tool", {}).get("poetry"))
    tables: list[ProjectTable] = []
    for table in raw_tables:
        if not isinstance(table, dict):
            continue
        try:
            tables.append(ProjectTable.model_validate(table))
        except ValidationError as error:
            # A malformed table (a non-string URL, say) must not cost the
            # whole file — the other table may still name the package.
            print(
                f"Warning: ignoring malformed pyproject table: {error}",
                file=sys.stderr,
            )
    return tuple(tables)


def read_package_info(package_dir: Path, project_path: Path) -> PackageInfo:
    """What a project declares about itself.

    Args:
        package_dir: The package directory, used for the fallback name.
        project_path: The project root, which holds pyproject.toml.

    Returns:
        The package record. Undeclared fields keep their defaults rather
        than failing — a project with no pyproject is a valid input.
    """
    identity = DeclaredIdentity(name=package_dir.name or PACKAGE_NAME_UNKNOWN)

    pyproject_path = project_path / PYPROJECT_FILENAME
    if not pyproject_path.exists():
        return identity.as_package_info()

    for table in _declaration_tables(pyproject_path):
        identity = identity.updated_from(table)
        if table.declares_identity():
            break

    return identity.as_package_info()
