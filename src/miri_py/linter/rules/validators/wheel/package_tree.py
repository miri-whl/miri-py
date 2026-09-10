"""Which members belong to importable packages, and which are data.

Four `.data` checks derived this identically: walk the members, collect
directories containing `__init__.py`, then walk again testing each member
against every package directory and keeping the non-Python ones. One
derivation, written four times.

The repetition hid a defect. Testing each file against *every* package
directory counts a file once per enclosing package, and packages nest —
`pkg/sub/config.yaml` sits inside both `pkg` and `pkg/sub`, so it was
reported twice and listed twice in the finding's context. Verified, then
fixed here: a file belongs to its nearest enclosing package, once.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .....constants.mappings import ExtensionTally

INIT_MODULE: Final[str] = "__init__.py"

# Extensions that make a member code rather than data. `.so`/`.pyd` are
# compiled extension modules; shipping them is not the package_data
# pattern these checks are about.
CODE_SUFFIXES: Final[tuple[str, ...]] = (".py", ".pyc", ".pyo", ".so", ".pyd")


class PackageFile(BaseModel):
    """One member inside an importable package.

    Attributes:
        name: The full archive member name.
        package: The nearest enclosing package directory. Nearest, not
            every: a file in a nested package belongs to one package, and
            counting it once per ancestor is what over-reported before.
        suffix: The member's extension, lowercased, empty when it has
            none.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    package: str = Field(default="")
    suffix: str = Field(default="")

    @property
    def is_code(self) -> bool:
        """Whether this member is Python rather than data.

        Returns:
            True for source, bytecode and compiled extension modules.
        """
        return self.suffix in CODE_SUFFIXES


class PackageTree(BaseModel):
    """The importable packages a wheel ships, and what is inside them.

    Attributes:
        directories: Package directories, in first-seen order.
        files: Every non-directory member inside one, each exactly once.
    """

    model_config = ConfigDict(frozen=True)

    directories: tuple[str, ...] = Field(default=())
    files: tuple[PackageFile, ...] = Field(default=())

    @classmethod
    def of(cls, names: tuple[str, ...]) -> PackageTree:
        """Find the packages and their contents from member names.

        Args:
            names: Every archive member.

        Returns:
            The tree.
        """
        packages: dict[str, None] = {}
        for name in names:
            if not name.endswith(INIT_MODULE):
                continue
            directory = name.rsplit("/", 1)[0] if "/" in name else ""
            if directory:
                packages.setdefault(directory, None)

        files: list[PackageFile] = []
        for name in names:
            if name.endswith("/"):
                continue
            # Nearest enclosing package: the longest prefix that matches.
            # `max` over the matches is what makes a nested file belong to
            # one package instead of to each of its ancestors.
            enclosing = [
                directory for directory in packages if name.startswith(directory + "/")
            ]
            if not enclosing:
                continue
            package = max(enclosing, key=len)
            _, _, tail = name.rpartition("/")
            suffix = ("." + tail.rsplit(".", 1)[1].lower()) if "." in tail else ""
            files.append(PackageFile(name=name, package=package, suffix=suffix))

        return cls(directories=tuple(packages), files=tuple(files))

    def data_files(self) -> tuple[PackageFile, ...]:
        """Non-Python members shipped inside packages.

        This is the setuptools `package_data` pattern: data that travels
        with the import rather than installing to a scheme path.

        Returns:
            The data members, each once.
        """
        return tuple(member for member in self.files if not member.is_code)

    @property
    def ships_package_data(self) -> bool:
        """Whether the wheel uses the package_data approach at all.

        Returns:
            True when any package holds a non-Python member.
        """
        return bool(self.data_files())

    def data_suffixes(self) -> ExtensionTally:
        """How many data members carry each extension.

        Returns:
            Extension to count, most common first. A member with no
            extension is counted under the empty string.
        """
        counts: dict[str, int] = {}
        for member in self.data_files():
            counts[member.suffix] = counts.get(member.suffix, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))
