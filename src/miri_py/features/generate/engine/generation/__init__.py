"""The parts of metadata generation that are not orchestration.

`generator.py` had grown to 1167 lines around a single 915-line
class doing four separable jobs: planning what to write, writing the five
documents, translating one AST analysis into one API index entry, and
writing files atomically. Only the first is orchestration; the rest moved
here.

`ApiEntryBuilder` is a real collaborator — it holds nothing but the
package directory. `DocumentGeneration` is a mixin, because every method
in it reads state MetadataGenerator owns; it states that dependency in
its class docstring rather than leaving it implicit.
"""

from .....core.lifecycle import SupportBlock, SupportStatus
from .atomic import atomic_write_json, atomic_write_text
from .documents import DocumentGeneration
from .entries import PACKAGE_DIR_UNKNOWN, AnalyzedDefinition, ApiEntryBuilder
from .package_facts import read_package_info
from .source_selection import SourceSelection

__all__ = [
    "PACKAGE_DIR_UNKNOWN",
    "AnalyzedDefinition",
    "ApiEntryBuilder",
    "DocumentGeneration",
    "SourceSelection",
    "SupportBlock",
    "SupportStatus",
    "atomic_write_json",
    "atomic_write_text",
    "read_package_info",
]
