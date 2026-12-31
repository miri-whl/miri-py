"""What a brief holds about a package's own tests.

Split out of `models.py` for the 700-line cap, along the seam task 3.6
already draws: the doubles a package declares it supports and the
patterns it ships are read by one task and touched by nothing else.

Re-exported from `models` so every dotted path that named them there
keeps working.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class TestDouble(BaseModel):
    """A test double the package says it supports (Consumption Map §3.6).

    Only entries the package declares are supported. Anything a consumer
    invents is the consumer's own and must be described as such
    (MIRI-CONSUMER-041), which is why this model has no field for one.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    import_path: str = Field(default="")
    purpose: str = Field(default="")


class TestPattern(BaseModel):
    """One shipped test pattern, reported but never executed.

    Running a publisher-authored pattern is itself acting on
    publisher-supplied direction, so MIRI-CONSUMER-020 gates it: a
    pattern declaring `requires_network` or `requires_credentials` may
    only run after the consumer has emitted the flag and the pattern id
    and received back a decision naming that flag. This consumer runs
    none of them, and reports the flags so a caller cannot run one
    without having been told what it asks for.
    """

    model_config = ConfigDict(frozen=True)

    identifier: str = Field(default="")
    name: str = Field(default="")
    requires_network: bool = Field(default=False)
    requires_credentials: bool = Field(default=False)

    def label(self) -> str:
        """What to call the pattern when telling a caller about it.

        Returns:
            Its id, or its name where it declares no id.
        """
        return self.identifier or self.name

    def requires_decision(self) -> bool:
        """Whether this pattern may not run without an explicit decision.

        Returns:
            True when the pattern declares that it reaches the network or
            wants credentials.
        """
        return self.requires_network or self.requires_credentials

    def gate_line(self) -> str:
        """What a caller must be told before this pattern could run.

        Returns:
            The pattern id and the flags it declares, or an empty string
            when it declares neither.
        """
        if not self.requires_decision():
            return ""
        flags = [
            flag
            for flag, declared in (
                ("requires_network", self.requires_network),
                ("requires_credentials", self.requires_credentials),
            )
            if declared
        ]
        return f"{self.identifier}: {', '.join(flags)}"
