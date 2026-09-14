"""How a run should go about finding a wheel — decided once, not per site.

Three parameters travelled together everywhere — `wheel_mode`,
`download_wheel`, `wheel_cache_dir` — and were never used apart. From
them, `MIRILinter.validate` assembled four separate decisions inline:

    if package_info.is_installed and not wheel_mode.skips_discovery:
        download_enabled = download_wheel or wheel_mode.allows_download
        ...
        if wheel_mode.requires_wheel and (
            not result or not result.wheel_path
        ):

Each of those is a policy question with an answer, and each was spelled
at the call site. Typing `wheel_mode` as an enum fixed the vocabulary but
left the *decisions* outside — a caller still had to know that download
can be enabled two ways, and that "required but missing" means a null
result OR a result with no path.

`download_wheel or wheel_mode.allows_download` is worth noticing on its
own: two independent ways to say one thing, which is a divergence
waiting for a caller that sets only one.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from .constants.validation import WheelDiscoveryMode

if TYPE_CHECKING:
    from .models.results import PackageInfo
    from .wheel_discovery import WheelDiscoveryResult


# The two records that reach a discovery policy: what the engine
# found, and the stand-in built when the caller supplied the wheel.
# Both answer `wheel_path`, which is all the policy asks — it was
# reaching for it with `getattr` because the parameter said `object`.
DiscoveredWheel: TypeAlias = "WheelDiscoveryResult | ProvidedWheel"


class WheelDiscoveryPolicy(BaseModel):
    """What a run is allowed and required to do when finding a wheel.

    Attributes:
        mode: How hard to try.
        download_requested: A separate caller flag that also enables
            downloading. Kept because callers set it independently of
            `mode`; `allows_download` is the one place the two meet.
        cache_dir: Where a downloaded wheel may be kept.
    """

    model_config = ConfigDict(frozen=True)

    mode: WheelDiscoveryMode = Field(default=WheelDiscoveryMode.AUTO)
    download_requested: bool = Field(default=False)
    cache_dir: Path | None = Field(default=None)

    def applies_to(self, package: PackageInfo) -> bool:
        """Whether this run should look for a wheel for this package.

        Discovery is for installed distributions: a wheel on disk is
        already the artifact, and a source tree has none to find.

        Args:
            package: What is being linted.

        Returns:
            True when discovery should run.
        """
        return package.is_installed and not self.mode.skips_discovery

    @property
    def allows_download(self) -> bool:
        """Whether fetching a missing wheel is permitted.

        Returns:
            True when either the mode or the caller's flag says so. The
            two are combined here rather than at the call site so a
            caller cannot check one and miss the other.
        """
        return self.download_requested or self.mode.allows_download

    def is_unsatisfied_by(self, result: DiscoveredWheel | None) -> bool:
        """Whether the outcome fails what this policy demanded.

        Only REQUIRED can be unsatisfied — every other mode treats a
        missing wheel as a degraded result rather than a failure.

        Args:
            result: What discovery returned, possibly None.

        Returns:
            True when a wheel was required and none was found. A null
            result and a result carrying no path are the same answer to
            the caller, which is why both are folded in here.
        """
        if not self.mode.requires_wheel:
            return False
        # Direct access, not `getattr(..., None)`. Both members of
        # `DiscoveredWheel` declare `wheel_path`, so the default could
        # never fire — and a default on a typed object hides exactly
        # the mistake it looks like it is guarding against: a renamed
        # field reads as a missing one and answers None.
        return result is None or not result.wheel_path

    @staticmethod
    def failure_reason(result: DiscoveredWheel | None) -> str:
        """Why discovery did not produce a wheel.

        Args:
            result: What discovery returned, possibly None.

        Returns:
            The reported error, or a stand-in when discovery returned
            nothing at all to explain itself.
        """
        if result is None:
            return "Wheel discovery failed"
        # Both members declare `error`; see `is_unsatisfied_by`.
        return str(result.error or "Wheel discovery failed")


class WheelDiscoverySummary(BaseModel):
    """What the standard result records about how a wheel was found.

    Five fields, built by hand into a dict and carried as
    `dict[str, Any] | None` on the result — so the producer and the
    consumer agreed on the keys only by convention.

    Attributes:
        wheel_path: Where the wheel is.
        source: How it was obtained.
        package_name: The distribution it holds.
        package_version: That distribution's version.
        dist_info_missing: Whether its `.dist-info` was absent.
        dist_info_path: Where that directory is, when present. The
            console renders a "Dist-Info" line from this and the
            summary did not carry it, so the line could never
            display — the field exists on `ProvidedWheel` and was
            dropped on the way into the summary.
    """

    model_config = ConfigDict(frozen=True)

    wheel_path: str = Field(default="")
    source: str = Field(default="")
    package_name: str = Field(default="")
    package_version: str = Field(default="")
    dist_info_missing: bool = Field(default=False)
    dist_info_path: str = Field(default="")

    def has_red_flag(self) -> bool:
        """Whether this discovery found something that blocks agents.

        `dist_info_missing` was tested at four call sites; a wheel
        without a dist-info directory cannot be introspected at all.

        Returns:
            True when the wheel is missing its dist-info.
        """
        return self.dist_info_missing


class ProvidedWheel(BaseModel):
    """The wheel a caller handed us directly, as a discovery result.

    When the artifact under test IS a wheel, nothing is discovered — but
    the report still wants a discovery result so it can show the path.
    That was built with `type("WheelDiscoveryResult", (), {...})()`: a
    class fabricated at runtime, with eight attributes, sharing a name
    with a real dataclass that has entirely different fields
    (`status`, `strategy_used`, `error_message`).

    Five of those eight were then written out AGAIN as a dict assigned to
    `standard_whl_result.wheel_discovery_result` — the same facts spelled
    three ways in twenty lines, with nothing keeping them in step.

    Attributes:
        wheel_path: Where the wheel is.
        package_name: The distribution's name.
        package_version: Its version.
    """

    model_config = ConfigDict(frozen=True)

    wheel_path: str = Field(default="")
    package_name: str = Field(default="")
    package_version: str = Field(default="")

    # Fixed for this case, and named rather than repeated: a wheel we
    # were handed was not discovered, cannot need cleanup, and has no
    # discovery error to report.
    source: str = Field(default="provided")
    error: str | None = Field(default=None)
    cleanup_needed: bool = Field(default=False)
    dist_info_missing: bool = Field(default=False)
    dist_info_path: str | None = Field(default=None)

    @classmethod
    def at(cls, path: Path, package: PackageInfo) -> ProvidedWheel:
        """The result for a wheel the caller supplied.

        Args:
            path: Where the wheel is.
            package: What was detected about it.

        Returns:
            The result.
        """
        return cls(
            wheel_path=str(path),
            package_name=package.name,
            package_version=package.version,
        )

    def summary(self) -> WheelDiscoverySummary:
        """The subset the standard result carries for reporting.

        Derived from the fields above rather than restated, which is what
        the duplicated dict was doing.

        Returns:
            The reporting summary.
        """
        return WheelDiscoverySummary(
            wheel_path=self.wheel_path,
            source=self.source,
            package_name=self.package_name,
            package_version=self.package_version,
            dist_info_missing=self.dist_info_missing,
            dist_info_path=str(self.dist_info_path or ""),
        )
