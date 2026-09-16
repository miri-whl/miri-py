"""Re-export shim: the consumption brief engine moved to miri_framework (C3).

The engine is family-agnostic; the local default it used to construct
is supplied by the product callers now. Old dotted paths keep working.
"""

from miri_framework.consume import *  # noqa: F401,F403
