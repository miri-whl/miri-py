"""What radon reports, as `analyze-code` reads it.

`radon cc -j` prints one object: each source file's path, and under it the
file's blocks (its functions, methods and classes), or an error object when
radon could not parse the file.
"""

from __future__ import annotations

from pydantic import Field, JsonValue, StrictFloat, StrictInt

from miri_framework.foreign import Foreign


class RadonBlock(Foreign):
    """One function, method or class radon measured.

    Attributes:
        complexity: Its cyclomatic complexity; None when radon gave no
            number.
    """

    complexity: StrictInt | StrictFloat | None = None


class RadonFile(Foreign):
    """What radon said about one source file.

    Attributes:
        blocks: The blocks it measured; empty for a file it could not parse.
    """

    blocks: tuple[RadonBlock, ...] = Field(default=())

    @classmethod
    def of(cls, answer: JsonValue) -> RadonFile:
        """The blocks under one file's path.

        Args:
            answer: The value radon gave the path: a list of blocks, or an
                error object.

        Returns:
            The file, holding every block that reads.
        """
        return cls.model_validate({"blocks": answer})


class RadonOutput(Foreign):
    """radon's JSON report, whose keys are the paths it was given.

    The whole report stays available as written, because `analyze-code`
    republishes it untouched.
    """

    @classmethod
    def of(cls, stdout: str) -> RadonOutput:
        """The report radon printed.

        Args:
            stdout: What it wrote.

        Returns:
            The report; an empty one when radon wrote nothing, or
            something that is not a JSON object.
        """
        return cls.parse(stdout) or cls()

    def complexities(self) -> list[int | float]:
        """The complexity of every block, in every file.

        Returns:
            The numbers, in the report's order.
        """
        return [
            block.complexity
            for answer in self.as_written().values()
            for block in RadonFile.of(answer).blocks
            if block.complexity is not None
        ]
