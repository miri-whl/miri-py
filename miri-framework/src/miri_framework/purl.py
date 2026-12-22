"""A package URL, split into the parts a check reads.

Checks compared a purl by regular expression, `^pkg:(type)/(path)@(version)$`,
which reads everything after the `@` as the version. That held while every
purl a check met was `pkg:pypi/name@1.0`. Standard 0.10.0 admits a wheel
no index distributes, whose purl is
`pkg:generic/name@1.0?repository_url=https://...`, and the expression
read that version as `1.0?repository_url=https://...`, so a wheel declaring
its channel correctly failed MIRI-PY-019's version clause. The qualifiers
and the subpath are their own parts here, as the purl specification says.

Only the parts a check reads are parsed: type, namespace, name, version,
qualifiers and subpath. Percent-encoding in qualifier values is decoded;
nothing else is normalized, because the checks compare names with PEP 503
themselves.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field

#: The scheme every purl starts with.
SCHEME: Final[str] = "pkg:"
#: The qualifier that names where a `pkg:generic` artifact comes from.
QUALIFIER_REPOSITORY_URL: Final[str] = "repository_url"
#: The type for an artifact no package ecosystem serves.
TYPE_GENERIC: Final[str] = "generic"
#: The type a Python index serves.
TYPE_PYPI: Final[str] = "pypi"

#: `pkg:<type>/<path>@<version>`, before the qualifiers and the subpath.
_CORE: Final[re.Pattern[str]] = re.compile(r"^pkg:([a-z][a-z0-9.+-]*)/(.+)@(.+)$")


class Purl(BaseModel):
    """One package URL.

    Attributes:
        type: The package type, such as `pypi` or `generic`.
        namespace: The path before the name, empty when there is none.
        name: The last path component.
        version: The version, without qualifiers or subpath.
        qualifiers: The `?key=value` pairs, decoded.
        subpath: What follows `#`, empty when there is none.
    """

    model_config = ConfigDict(frozen=True)

    type: str
    namespace: str = ""
    name: str
    version: str
    qualifiers: dict[str, str] = Field(default_factory=dict)
    subpath: str = ""

    @classmethod
    def parse(cls, text: str) -> Purl | None:
        """Split a purl into its parts.

        Args:
            text: The purl as declared.

        Returns:
            The parts, or None when the text is not a versioned purl:
            no `pkg:` scheme, no type, no name or no `@version`.
        """
        remainder, _, subpath = text.partition("#")
        remainder, _, query = remainder.partition("?")
        found = _CORE.match(remainder)
        if found is None:
            return None
        purl_type, path, version = found.groups()
        namespace, _, name = path.rpartition("/")
        if not name or not version:
            return None
        qualifiers: dict[str, str] = {}
        for pair in query.split("&") if query else []:
            key, _, value = pair.partition("=")
            if key:
                qualifiers[key.lower()] = unquote(value)
        return cls(
            type=purl_type,
            namespace=namespace,
            name=name,
            version=version,
            qualifiers=qualifiers,
            subpath=subpath,
        )

    @property
    def repository_url(self) -> str:
        """The `repository_url` qualifier, or an empty string.

        Returns:
            Where the artifact comes from, as the purl declares it.
        """
        return self.qualifiers.get(QUALIFIER_REPOSITORY_URL, "")

    @property
    def is_generic(self) -> bool:
        """Whether no package ecosystem serves this artifact.

        Returns:
            True for `pkg:generic`.
        """
        return self.type == TYPE_GENERIC

    @property
    def is_direct(self) -> bool:
        """Whether the purl names a repository as its channel.

        MIRI-CLI-024 and MIRI-PY-019 both read this: `pkg:generic` with a
        `repository_url` is an artifact distributed from its repository
        rather than through an index.

        Returns:
            True for `pkg:generic` carrying a `repository_url`.
        """
        return self.is_generic and bool(self.repository_url)
