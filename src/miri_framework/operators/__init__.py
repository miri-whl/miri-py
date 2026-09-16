"""Operator implementations, written against ArtifactContext only.

One module per operator group; ``operators-v1.json`` declares the
argument shapes, the rules kernel validates against them, and these
modules provide the semantics. Nothing here may import a family
package.
"""

from __future__ import annotations
