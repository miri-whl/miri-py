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
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .....core.models import PackageInfo
from .....core.pyproject import ProjectTable, PyprojectDocument

PYPROJECT_FILENAME: Final[str] = "pyproject.toml"

# What a project is called and claims to be when it declares nothing.
PACKAGE_NAME_UNKNOWN: Final[str] = "unknown"
DEFAULT_VERSION: Final[str] = "0.1.0"

# What a URL has to start with for lifecycle.json to carry it. The
# standard's schema accepts only https for the security policy.
REPOSITORY_SCHEMES: Final[tuple[str, ...]] = ("https://", "http://")
SECURITY_POLICY_SCHEMES: Final[tuple[str, ...]] = ("https://",)


def _usable(url: str | None, schemes: tuple[str, ...]) -> str | None:
    """A declared URL, if a document can carry it.

    Args:
        url: The URL as declared, or None.
        schemes: What it has to start with.

    Returns:
        The URL, or None when it is undeclared or starts otherwise.
    """
    return url if url and url.startswith(schemes) else None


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

        Author, license, homepage and the Python version stay None: no
        document the standard defines has a field for them, and the
        wheel's METADATA already states them. A URL that no document can
        carry is left out, and `unusable_urls` names it.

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
            repository=_usable(self.repository, REPOSITORY_SCHEMES),
            security_policy=_usable(self.security_policy, SECURITY_POLICY_SCHEMES),
            python_requires=None,
        )

    def unusable_urls(self) -> tuple[str, ...]:
        """The declared URLs that `as_package_info` leaves out.

        Returns:
            One message per URL, empty when every declared URL is usable.
        """
        return tuple(
            f"{label} {url!r} in pyproject.toml is left out of lifecycle.json: "
            f"it has to start with {' or '.join(schemes)}"
            for label, url, schemes in (
                ("repository URL", self.repository, REPOSITORY_SCHEMES),
                ("security policy", self.security_policy, SECURITY_POLICY_SCHEMES),
            )
            if url and _usable(url, schemes) is None
        )


def _declaration_tables(pyproject_path: Path) -> tuple[ProjectTable, ...]:
    """The identity tables a pyproject declares, in precedence order.

    PEP 621 `[project]` first, then Poetry's `[tool.poetry]`. Reading
    only `[project]` silently left every Poetry project on the
    placeholder version, which then failed MIRI-PY-012 and 019 as a
    version mismatch the author never made — the generator invented it.

    The parsing and the per-table tolerance moved to
    `PyprojectDocument`, which is where every other reader of this file
    now goes; the warnings stay here, because this is the caller that
    wants them on stderr.

    Args:
        pyproject_path: Path to the file.

    Returns:
        The tables present, or empty when the file cannot be read.
    """
    try:
        content = pyproject_path.read_text(encoding="utf-8")
    except OSError as error:
        print(f"Warning: Could not parse pyproject.toml: {error}", file=sys.stderr)
        return ()

    document = PyprojectDocument.parse(content)
    if document is None:
        print("Warning: Could not parse pyproject.toml", file=sys.stderr)
        return ()

    for message in document.malformed:
        # A malformed table (a non-string URL, say) must not cost the
        # whole file — the other table may still name the package.
        print(
            f"Warning: ignoring malformed pyproject table: {message}", file=sys.stderr
        )

    return document.identity_tables()


def read_identity(package_dir: Path, project_path: Path) -> DeclaredIdentity:
    """What a project declares about itself, as it declares it.

    Args:
        package_dir: The package directory, used for the fallback name.
        project_path: The project root, which holds pyproject.toml.

    Returns:
        The declared identity. Undeclared fields keep their defaults rather
        than failing — a project with no pyproject is a valid input.
    """
    identity = DeclaredIdentity(name=package_dir.name or PACKAGE_NAME_UNKNOWN)

    pyproject_path = project_path / PYPROJECT_FILENAME
    if not pyproject_path.exists():
        return identity

    for table in _declaration_tables(pyproject_path):
        identity = identity.updated_from(table)
        if table.declares_identity():
            break

    return identity


def read_package_info(package_dir: Path, project_path: Path) -> PackageInfo:
    """What a project declares about itself, as the documents use it.

    Args:
        package_dir: The package directory, used for the fallback name.
        project_path: The project root, which holds pyproject.toml.

    Returns:
        The package record.
    """
    return read_identity(package_dir, project_path).as_package_info()
