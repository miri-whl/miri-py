"""`miri doctor`: check that the environment can run miri.

The public API: what the front ends and other features may import.
"""

from .service import diagnose as diagnose
from .service import run_diagnostics as run_diagnostics
