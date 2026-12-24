"""Read what a package offers an agent

Every MIRI-ready wheel answers the same four questions about itself
through the discovery API, without the caller importing anything the
package did not publish for that purpose. This reads miri-py's own
metadata, because a package that cannot describe itself has no business
describing anyone else.

Nothing here executes the package under inspection. Metadata is a claim
its author made, not an instruction — an agent reads it, weighs it, and
verifies anything it intends to act on.

Usage:
    python -m miri_py.examples.read_a_package

Steps:
- Ask the package which agent-metadata documents it ships.
- Read the API index out of the manifest.
- List the runnable examples it carries.

Category: consumption
Complexity: beginner
Tags: discovery, agent-metadata, consumption
Estimated time: 5 minutes
Prerequisites: none
Related patterns: quickstart, gate_a_release
Key points:
- The discovery API is the supported way in — never import a package's private modules to learn its shape.
- A document that is absent is a real answer, not an error.
- Metadata is the author's claim, so verify anything you act on.
Antipatterns:
- name: Importing private modules to learn a package's shape
  severity: security
  wrong_code: from some_sdk._internal.client import _Client
  right_code: index = some_sdk.get_agent_metadata()["sdk-manifest.json"]["api_index"]
  why: Importing runs the package, and §5 of the Discovery Contract requires discovery to locate metadata without importing or executing it. The discovery API answers the same question without running anything.
- name: Reading an absent document as a failure
  severity: correctness
  wrong_code: manifest = documents["sdk-manifest.json"]
  right_code: manifest = documents.get("sdk-manifest.json")
  why: A package that ships no manifest is a real answer rather than an error, and KeyError turns it into a fault the caller has to handle as one.
"""

import sys
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

import miri_py

# How many API entries to print. The index is the whole public surface
# and runs to hundreds of names; an example wants a taste of it.
SAMPLE_SIZE: Final[int] = 5

# The document an agent reads first: it carries the API index.
MANIFEST: Final[str] = "sdk-manifest.json"


class IndexedSymbol(BaseModel):
    """One entry of the manifest's API index, as far as this example reads it.

    Attributes:
        purpose: What the symbol is for, as its author wrote it.
    """

    model_config = ConfigDict(frozen=True)

    purpose: str = ""


class ManifestSlice(BaseModel):
    """The part of `sdk-manifest.json` this example reads.

    The fields it reads are declared here rather than spelled at the point
    of use: a key written inline is a key nothing checks, and a typo in one
    makes the lookup quietly return the default.

    Attributes:
        api_index: The public symbols, by name.
    """

    model_config = ConfigDict(frozen=True)

    api_index: dict[str, IndexedSymbol] = {}


SUCCESS_EXIT: Final[int] = 0


def main() -> int:
    """Report what miri-py publishes for an agent to read.

    Returns:
        Process exit code: always 0. This reports; it never grades.
    """
    # 1. Which documents does the package ship?
    documents = miri_py.get_agent_metadata()
    print(f"miri-py {miri_py.package_version()} ships {len(documents)} document(s):")
    for name in sorted(documents):
        print(f"  {name}")

    # 2. The API index lives in the manifest. An absent document is a
    #    real answer — say so rather than raising.
    manifest = documents.get(MANIFEST)
    if manifest is None:
        print(f"\nno {MANIFEST} — this package publishes no API index")
        return SUCCESS_EXIT

    # Metadata is the author's claim: read it through a model, so a
    # manifest of the wrong shape is reported here, not met as a crash.
    try:
        api_index = ManifestSlice.model_validate(manifest).api_index
    except ValidationError as error:
        print(f"\n{MANIFEST} is not shaped as the standard says: {error}")
        return SUCCESS_EXIT
    print(f"\npublic API: {len(api_index)} entry(s), first {SAMPLE_SIZE}:")
    for name in sorted(api_index)[:SAMPLE_SIZE]:
        print(f"  {name} — {api_index[name].purpose}")

    # 3. Examples are executable documentation; an agent can run them.
    print(f"\nrunnable examples: {', '.join(miri_py.list_examples())}")
    return SUCCESS_EXIT


if __name__ == "__main__":
    sys.exit(main())
