"""Warning a person when the "previous" release is not actually earlier.

Finding the prior wheel and wording the warning live in
`miri_py.service.previous_release`; this prints it for `miri build`.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from ..service.previous_release import previous_release_warning


def warn_unless_older(wheel: Path, prior: Path, console: Console) -> None:
    """Say so when the "previous" release is not actually earlier.

    `--previous-release` was taken at its word. A reporter passed the
    published 0.11.8 wheel as the previous release of a 0.11.8 build,
    and the run printed "Comparing against ..." and went ahead without
    a word (miri-py #51). A delta measured against itself is empty, so
    MIRI-PY-030 and 043 report that nothing changed — which is true of
    the comparison and says nothing about the release.

    A warning rather than a refusal. The caller may be re-scoring a
    published artifact deliberately, and a build that stops because two
    version strings match would be worse than one that says what it is
    doing. The checks' own verdicts are unaffected.

    Args:
        wheel: The wheel being built.
        prior: What was handed in as its predecessor.
        console: Where to warn.
    """
    message = previous_release_warning(wheel, prior)
    if message:
        console.print(f"[yellow]⚠️ {message}[/yellow]")
