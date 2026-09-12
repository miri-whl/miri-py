"""The PEPs this linter names, and what it knows about each.

Two tables carried the same eight keys: one mapping a PEP label to its
description, for the console's PEP table, and one mapping the same label
to the code fragments that classify a violation under it. Nothing tied
them together, so adding a ninth PEP to the classifier would have given
it a blank description in the report, and adding one to the descriptions
would have described a PEP nothing could ever be classified under.
"""

from __future__ import annotations

from enum import Enum


class PepStandard(Enum):
    """One PEP the linter reports violations against.

    Attributes:
        label: How the PEP is named in reports, e.g. "PEP 427".
        description: Its title, as the console's PEP table prints it.
        code_fragments: What a violation code contains when it belongs
            to this PEP.
    """

    WHEEL_FORMAT = (
        "PEP 427",
        "Wheel Binary Package Format",
        ("PEP427", "WHEEL"),
    )
    VERSIONING = (
        "PEP 440",
        "Version Identification and Dependency Specification",
        ("PEP440",),
    )
    DEPENDENCY_SPECIFICATION = (
        "PEP 508",
        "Dependency Specification for Python Software Packages",
        ("PEP508",),
    )
    BUILD_SYSTEM = (
        "PEP 517",
        "A build-system independent format for source trees",
        ("PEP517",),
    )
    BUILD_REQUIREMENTS = (
        "PEP 518",
        "Specifying Minimum Build System Requirements",
        ("PEP518",),
    )
    CORE_METADATA = (
        "PEP 566",
        "Metadata for Python Software Packages 2.1",
        ("PEP566",),
    )
    PROJECT_METADATA = (
        "PEP 621",
        "Storing project metadata in pyproject.toml",
        ("PEP621",),
    )
    LICENSE_CLARITY = (
        "PEP 639",
        "Improving License Clarity with Better Package Metadata",
        ("PEP639",),
    )

    def __init__(
        self, label: str, description: str, code_fragments: tuple[str, ...]
    ) -> None:
        """Attach this PEP's report label, title and code fragments.

        Args:
            label: How the PEP is named in reports.
            description: Its title.
            code_fragments: What a violation code contains when it
                belongs to this PEP.
        """
        self.label = label
        self.description = description
        self.code_fragments = code_fragments

    def claims(self, code: str) -> bool:
        """Whether a violation code belongs to this PEP.

        Args:
            code: The violation code, as the validator recorded it.

        Returns:
            True when the code carries one of this PEP's fragments.
        """
        return any(fragment in code for fragment in self.code_fragments)

    @classmethod
    def for_code(cls, code: str) -> PepStandard | None:
        """The PEP a violation code belongs to.

        Args:
            code: The violation code.

        Returns:
            The PEP, or None when no PEP claims the code. Declaration
            order decides ties, which is what iterating the dict did.
        """
        return next((pep for pep in cls if pep.claims(code)), None)

    @classmethod
    def description_of(cls, label: str) -> str:
        """The title of a PEP named in a report.

        Args:
            label: The report label, e.g. "PEP 427".

        Returns:
            Its title, or "" for a PEP this does not know — the
            classifier also recognises a PEP number written in a
            violation's message, and those need not be listed here.
        """
        return next((pep.description for pep in cls if pep.label == label), "")
