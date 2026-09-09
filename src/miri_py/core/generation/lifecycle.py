"""What the lifecycle document says about supporting a package.

The support block was assembled inline as `dict[str, Any]` with a
conditional key: `{"status": "active"}`, then `security_policy` added
only when the project declared one. Whether a key appears is a rule, so
the rule belongs on a type rather than at the one call site that happens
to apply it today.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field


class SupportStatus(StrEnum):
    """How actively a package is supported."""

    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    DEPRECATED = "deprecated"
    UNSUPPORTED = "unsupported"


# No security policy was declared.
SECURITY_POLICY_UNDECLARED: Final[str] = ""


class SupportBlock(BaseModel):
    """The `support` section of the lifecycle document.

    Attributes:
        status: How actively the package is supported.
        security_policy: Where to report a vulnerability, or
            SECURITY_POLICY_UNDECLARED when the project names nowhere.
    """

    model_config = ConfigDict(frozen=True)

    status: SupportStatus = Field(default=SupportStatus.ACTIVE)
    security_policy: str | None = Field(default=None)

    def declares_security_policy(self) -> bool:
        """Whether the project names somewhere to report a vulnerability.

        Returns:
            True when a usable policy URL is present.
        """
        return bool(self.security_policy)

    def to_wire(self) -> dict[str, str]:
        """This block as the lifecycle document carries it.

        A declared security policy is where an agent — or a human — is
        told to report a vulnerability. Omitting the key entirely is
        better than pointing at a dead URL, so it appears only when the
        project actually names one (MIRI-PY-027).

        Returns:
            The keys the document should contain.
        """
        wire = {"status": str(self.status)}
        if self.declares_security_policy():
            wire["security_policy"] = str(self.security_policy)
        return wire
