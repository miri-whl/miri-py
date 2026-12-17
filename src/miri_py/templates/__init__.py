"""The files this package generates, as templates rather than literals.

Every artifact miri-py writes starts life here: the discovery module, the
import block that exposes it, and the agent-metadata README. They were
string literals inside the code that wrote them, so changing a generated
document meant editing Python and reasoning about escaping.

This is a package, not a bare directory, because the templates are read
with `importlib.resources` so they resolve inside an installed wheel as
well as a source checkout. See `features/generate/engine/generation/templates.py`.
"""
