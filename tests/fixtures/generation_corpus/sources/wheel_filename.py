"""A wheel's filename, parsed once — PEP 427 §1.1.

Five places took a wheel name apart with `name.split("-")` and then
disagreed about what a valid one looks like: `len(parts) >= 1` in
`standard_whl`, `>= 2` in `main._detect_installed_package_info`, `< 5` a
rejection in `main._parse_wheel_filename`, `>= 5` in the dist-info naming
check, and `< 5` again in the .data naming check. Every one of them read
`parts[0]` as the distribution and `parts[1]` as the version.

Four rules for one grammar. A filename with two components is a wheel to
one caller and not to another, and nothing said which was right.

The grammar itself, from PEP 427:

    {distribution}-{version}(-{build tag})?-{python tag}-{abi tag}-{platform tag}

Distribution and version are escaped before they reach the filename —
runs of non-alphanumerics become a single underscore — so neither can
contain a hyphen, and splitting on hyphens is sound. That is *why* the
naive split works, which is worth writing down: it is a property of the
escaping, not an accident, and a reader without it will eventually
"fix" the parser to be cleverer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# distribution, version, python, abi, platform. The build tag is
# optional, which is the only reason a wheel name may have six.
MINIMUM_COMPONENTS: Final[int] = 5
WITH_BUILD_TAG: Final[int] = 6

SEPARATOR: Final[str] = "-"
DIST_INFO_SUFFIX: Final[str] = ".dist-info"
DATA_SUFFIX: Final[str] = ".data"


class WheelFilename(BaseModel):
    """The components of a wheel's filename.

    Attributes:
        distribution: The escaped distribution name.
        version: The escaped version.
        build: The optional build tag, empty when absent.
        python_tag: The interpreter tag.
        abi_tag: The ABI tag.
        platform_tag: The platform tag.
    """

    model_config = ConfigDict(frozen=True)

    distribution: str = Field(default="")
    version: str = Field(default="")
    build: str = Field(default="")
    python_tag: str = Field(default="")
    abi_tag: str = Field(default="")
    platform_tag: str = Field(default="")

    @classmethod
    def parse(cls, name: str) -> WheelFilename | None:
        """Read a wheel filename, or decline to.

        Args:
            name: The filename, with or without its `.whl` extension.

        Returns:
            The parsed name, or None when it does not have the shape PEP
            427 requires. None rather than a partially-filled object:
            callers that guessed from too few components were reading
            `parts[1]` as a version when it was an interpreter tag.
        """
        stem = name[: -len(".whl")] if name.endswith(".whl") else name
        parts = stem.split(SEPARATOR)

        if len(parts) == MINIMUM_COMPONENTS:
            distribution, version, python_tag, abi_tag, platform_tag = parts
            build = ""
        elif len(parts) == WITH_BUILD_TAG:
            distribution, version, build, python_tag, abi_tag, platform_tag = parts
        else:
            return None

        return cls(
            distribution=distribution,
            version=version,
            build=build,
            python_tag=python_tag,
            abi_tag=abi_tag,
            platform_tag=platform_tag,
        )

    @classmethod
    def of(cls, path: Path) -> WheelFilename | None:
        """Read the wheel filename from a path.

        Args:
            path: The wheel file.

        Returns:
            The parsed name, or None.
        """
        return cls.parse(path.name)

    @property
    def has_build_tag(self) -> bool:
        """Whether this wheel carries the optional build tag.

        Returns:
            True when a build tag is present.
        """
        return bool(self.build)

    def dist_info_directory(self) -> str:
        """The `.dist-info` directory this wheel must contain.

        The name is fixed by the filename, which is what makes a
        mismatch checkable at all.

        Returns:
            The directory name, with its trailing separator.
        """
        return f"{self.distribution}-{self.version}{DIST_INFO_SUFFIX}/"

    def data_directory(self) -> str:
        """The `.data` directory this wheel would use, if it has one.

        Returns:
            The directory name, with its trailing separator.
        """
        return f"{self.distribution}-{self.version}{DATA_SUFFIX}/"

    def rendered(self) -> str:
        """This filename, written back out.

        Returns:
            The `.whl` filename, build tag included only when there is
            one.
        """
        components = [self.distribution, self.version]
        if self.build:
            components.append(self.build)
        components += [self.python_tag, self.abi_tag, self.platform_tag]
        return SEPARATOR.join(components) + ".whl"

    def with_build_tag(self, tag: str) -> WheelFilename:
        """This wheel renamed to carry a build tag.

        PEP 427 puts the build tag between the version and the
        interpreter tag, and `cli/build.py` was assembling that position
        by hand from a split that assumed no tag was already there. Given
        `pkg-1.0-42-cp311-cp311-linux_x86_64.whl` it read the existing
        build tag `42` as the interpreter tag and glued the ABI onto the
        platform, producing a seven-component name that is not a wheel.

        Args:
            tag: The build tag to apply.

        Returns:
            A new filename. An existing tag is kept and the new one
            appended to it — replacing it would silently discard what the
            original build was distinguishing.
        """
        combined = f"{self.build}_{tag}" if self.build else tag
        return self.model_copy(update={"build": combined})
