"""Which wheels a build wrote, told by comparing the folder with itself.

The run used to ask whether a wheel had been modified since the build
started, with two seconds of slack for a filesystem that rounds its
timestamps. A wheel copied into the folder just before counted too, and
the steps that write into a wheel rewrote it. Comparing each wheel with
what it was needs no slack: a rebuild leaves other bytes or a later time.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

WHEEL_GLOB: Final[str] = "*.whl"


@dataclass(frozen=True, slots=True)
class WheelStamp:
    """One wheel as it stood at a moment.

    Attributes:
        modified_ns: When it was last written, in nanoseconds.
        digest: The SHA-256 of its bytes, for a filesystem whose times are
            too coarse to tell a rebuild from the wheel it replaced.
    """

    modified_ns: int
    digest: str

    @classmethod
    def of(cls, wheel: Path) -> WheelStamp:
        """Read a wheel's stamp.

        Args:
            wheel: The wheel.

        Returns:
            Its stamp now.
        """
        return cls(
            modified_ns=wheel.stat().st_mtime_ns,
            digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        )


@dataclass(frozen=True, slots=True)
class WheelsOnDisk:
    """The wheels an output folder held at a moment.

    Attributes:
        output_dir: The folder.
        stamps: Each wheel in it, and how it stood.
    """

    output_dir: Path
    stamps: Mapping[Path, WheelStamp]

    @classmethod
    def of(cls, output_dir: Path) -> WheelsOnDisk:
        """Record the wheels a folder holds now.

        Args:
            output_dir: The folder; one that does not exist holds none.

        Returns:
            The record.
        """
        return cls(
            output_dir=output_dir,
            stamps={
                wheel: WheelStamp.of(wheel)
                for wheel in sorted(output_dir.glob(WHEEL_GLOB))
            },
        )

    def written_since(self) -> list[Path]:
        """The wheels that are new or were rewritten since this record.

        Returns:
            Their paths, in name order.
        """
        now = WheelsOnDisk.of(self.output_dir).stamps
        return [
            wheel for wheel, stamp in now.items() if self.stamps.get(wheel) != stamp
        ]
