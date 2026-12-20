"""Every signature our index publishes, against the live object.

`sdk-manifest-v1.json` describes `api_index[*].signature` as "the
component's call signature as it appears in source. **An AST fact.**"
Nothing in the standard verifies it. MIRI-PY-036 is the one check that
compares the index to the installed surface, and its `fires_when` names
"a listed `key_methods` / `init_params` entry" disagreeing with
`inspect.signature`; the top-level `signature` field is absent from
that list and from every other check. MIRI-PY-007's own rationale says
agents read "api_index for signatures" and "do not read it
skeptically", which is the argument for a check that does not exist.

So a wheel can ship a thousand class entries whose `signature` is a
`Name()` that raises `TypeError`, pass every check, and score 100%.
One did: a consumer measured 1,256 of 1,259 class entries carrying a
signature on our 0.8.5 build, "mostly a false `Name()`".

The gap is filed upstream. This is the check for our own artifact in
the meantime, and it is their method rather than ours: the live object
decides, and nothing here asserts a signature we chose.

One tolerance, in one direction: a `**extra_data` the object accepts
and the index omits. `extra="allow"` can be inherited from a base, and
the index is rendered from the class's own body, so the index
under-claims there. A caller is never wrong because of it. The
opposite, publishing a parameter the object refuses, is what this
exists to catch and is never tolerated.

Parameters are compared by name, kind and whether they are required.
Annotations and default VALUES are not compared, because the published
form renders them from source while `inspect` renders them from the
imported object, and the two spell `PACKAGE_DIR_UNKNOWN` differently
without disagreeing about the call.
"""

from __future__ import annotations

import importlib
import inspect
import json
from pathlib import Path
from typing import Final

import pytest

#: How a parameter's kind is reported, so a mismatch names something a
#: caller would notice rather than a Python enum.
KIND_NAMES: Final[dict[inspect._ParameterKind, str]] = {
    inspect.Parameter.POSITIONAL_ONLY: "positional-only",
    inspect.Parameter.POSITIONAL_OR_KEYWORD: "positional",
    inspect.Parameter.VAR_POSITIONAL: "*args",
    inspect.Parameter.KEYWORD_ONLY: "keyword-only",
    inspect.Parameter.VAR_KEYWORD: "**kwargs",
}

#: The entry type whose `signature` is a constructor.
CLASS_TYPE: Final[str] = "class"

#: The binding parameter a constructor declares and a caller omits.
BOUND: Final[str] = "self"

#: What PEP 702's `@deprecated` sets on the object it marks.
DEPRECATED_ATTRIBUTE: Final[str] = "__deprecated__"

#: The constructor a deprecated class's signature is read from.
INIT: Final[str] = "__init__"

#: Keys read off an index entry.
TYPE_KEY: Final[str] = "type"
SIGNATURE_KEY: Final[str] = "signature"
FILE_KEY: Final[str] = "file"


def _constructor_signature(target: type) -> inspect.Signature:
    """The signature of the `__init__` a call to the class reaches.

    Args:
        target: The class.

    Returns:
        The signature of the nearest `__init__` along the class's MRO.
    """
    init = next(vars(base)[INIT] for base in target.__mro__ if INIT in vars(base))
    return inspect.signature(init)


def _live_parameters(target: type) -> list[tuple[str, str, bool]]:
    """What the imported object says its call takes.

    Args:
        target: The class, imported from the installed package.

    Returns:
        (name, kind, required) per parameter, binding parameter
        dropped. Empty where the object has no inspectable signature,
        which is not a disagreement.
    """
    fields = getattr(target, "model_fields", None)
    if isinstance(fields, dict):
        # A Pydantic model's own field table, not `inspect`.
        # `inspect.signature` reports `()` for some model hierarchies
        # that construct perfectly well from fourteen fields, and
        # reported one of ours as taking nothing while
        # `AnnotationMetrics(annotation_coverage=0.5)` succeeds. The
        # oracle for "what does this call take" is what the call
        # accepts, and for a model that is `model_fields`.
        taken = [
            (name, "keyword-only", info.is_required()) for name, info in fields.items()
        ]
        # `model_fields` lists FIELDS, and `extra="allow"` is not one:
        # the model accepts arbitrary keywords beside them, which the
        # index publishes as `**extra_data`. Each oracle under-reports
        # something, so both are consulted.
        if getattr(target, "model_config", {}).get("extra") == "allow":
            taken.append(("extra_data", "**kwargs", False))
        return taken
    # A PEP 702 `@deprecated` class: before 3.13 the decorator is
    # typing_extensions', which replaces `__new__` with a `(*args,
    # **kwargs)` pass-through, and `inspect.signature` reports that
    # instead of the constructor the call reaches. The call still takes
    # what `__init__` declares, so `__init__` is the oracle.
    deprecated = getattr(target, DEPRECATED_ATTRIBUTE, None) is not None
    try:
        signature = (
            _constructor_signature(target) if deprecated else inspect.signature(target)
        )
    except (TypeError, ValueError):
        return []
    return [
        (
            parameter.name,
            KIND_NAMES[parameter.kind],
            parameter.default is inspect.Parameter.empty
            and parameter.kind
            not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD),
        )
        for parameter in signature.parameters.values()
        if parameter.name != BOUND
    ]


def _published_parameters(signature: str) -> list[tuple[str, str, bool]]:
    """What the index's signature string says the call takes.

    Parsed rather than compared as text: the two renderings differ in
    whitespace, quoting and how a default is spelled, and none of that
    is a disagreement about the call.

    Args:
        signature: The published `Name(...)` string.

    Returns:
        (name, kind, required) per parameter, in declaration order.
    """
    inner = signature.partition("(")[2].rpartition(")")[0]
    if not inner.strip():
        return []
    keyword_only = False
    found: list[tuple[str, str, bool]] = []
    for part in _split_top_level(inner):
        text = part.strip()
        if text == "*":
            keyword_only = True
            continue
        if text == "/":
            continue
        if text.startswith("**"):
            found.append(
                (text.removeprefix("**").split(":")[0].strip(), "**kwargs", False)
            )
            continue
        if text.startswith("*"):
            keyword_only = True
            found.append((text.removeprefix("*").split(":")[0].strip(), "*args", False))
            continue
        name = text.split(":")[0].split("=")[0].strip()
        # A default is an `=` at the TOP level. `Annotated[float,
        # Ge(ge=0)]` carries one inside its brackets, and reading the
        # whole string reported every constrained field as optional.
        required = not any(
            character == "=" and depth == 0 for character, depth in _with_depth(text)
        )
        kind = "keyword-only" if keyword_only else "positional"
        found.append((name, kind, required))
    return found


def _with_depth(text: str) -> list[tuple[str, int]]:
    """Each character with its bracket depth.

    Args:
        text: One parameter's declaration.

    Returns:
        (character, depth) pairs, depth zero outside every bracket.
    """
    paired: list[tuple[str, int]] = []
    depth = 0
    for character in text:
        if character in "[({":
            depth += 1
        elif character in "])}":
            depth -= 1
        paired.append((character, depth))
    return paired


def _split_top_level(inner: str) -> list[str]:
    """Split a parameter list on commas outside brackets.

    `Annotated[int, Ge(ge=1)]` holds a comma that does not separate
    parameters, and a naive split turned one parameter into two.

    Args:
        inner: The text between the outer parentheses.

    Returns:
        One string per parameter.
    """
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for character in inner:
        if character in "[({":
            depth += 1
        elif character in "])}":
            depth -= 1
        if character == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(character)
    if current:
        parts.append("".join(current))
    return parts


@pytest.mark.integration
class TestEveryPublishedSignatureIsCallable:
    """The claim the standard describes as a fact, checked as one."""

    def test_the_index_agrees_with_the_live_object(
        self, own_agent_metadata: Path
    ) -> None:
        """Every class entry with a signature, against `inspect`.

        Args:
            own_agent_metadata: This package's generated metadata.
        """
        manifest = json.loads(
            (own_agent_metadata / "sdk-manifest.json").read_text(encoding="utf-8")
        )
        index = manifest.get("api_index", {})
        checked = 0
        disagreements: list[str] = []

        for name, entry in index.items():
            if not isinstance(entry, dict):
                continue
            if entry.get(TYPE_KEY) != CLASS_TYPE:
                continue
            published = entry.get(SIGNATURE_KEY)
            declared_file = entry.get(FILE_KEY)
            if not isinstance(published, str) or not isinstance(declared_file, str):
                continue
            target = _imported(declared_file, name)
            if target is None:
                continue
            live = _live_parameters(target)
            claimed = _published_parameters(published)
            checked += 1
            if not _same_call(live, claimed, target):
                disagreements.append(
                    f"{name}: published {claimed} but the object takes {live}"
                )

        assert checked, "no class entry carried both a signature and a file"
        assert not disagreements, (
            f"{len(disagreements)} of {checked} published signatures disagree with "
            "the installed object:\n  " + "\n  ".join(sorted(disagreements)[:10])
        )


def _same_call(
    live: list[tuple[str, str, bool]],
    claimed: list[tuple[str, str, bool]],
    target: type,
) -> bool:
    """Whether the two describe calls a caller could make alike.

    Kind and requiredness must agree exactly. A NAME may differ where
    the model accepts both spellings: a Pydantic field with an alias
    and `populate_by_name` is constructible either way, `inspect`
    reports the alias, and the index publishes the field name. Both
    calls work, so neither is wrong.

    Args:
        live: What the imported object takes.
        claimed: What the index publishes.
        target: The class, for its field aliases.

    Returns:
        True when a caller writing the published call would succeed.
    """
    # A missing `**extra_data` is tolerated, and only that direction.
    # `extra="allow"` can be set on a BASE, and the index renders from
    # the class's own body, so a model inheriting it publishes no
    # `**extra_data` while the object accepts one. That under-claims,
    # and a caller is never wrong because of it. Publishing a
    # parameter the object refuses is a call that raises, and is never
    # tolerated here.
    if (
        live
        and live[-1][1] == "**kwargs"
        and not any(kind == "**kwargs" for _, kind, _ in claimed)
    ):
        live = live[:-1]
    if len(live) != len(claimed):
        return False
    interchangeable = _alias_pairs(target)
    for (live_name, live_kind, live_required), (name, kind, required) in zip(
        live, claimed, strict=True
    ):
        if (live_kind, live_required) != (kind, required):
            return False
        if live_name != name and {live_name, name} not in interchangeable:
            return False
    return True


def _alias_pairs(target: type) -> list[set[str]]:
    """Name pairs a model accepts interchangeably.

    Args:
        target: The class.

    Returns:
        One set per aliased field, empty for anything that is not a
        Pydantic model.
    """
    fields = getattr(target, "model_fields", None)
    if not isinstance(fields, dict):
        return []
    # Not gated on `populate_by_name`. The index publishes the ALIAS,
    # and an alias always constructs; the field name constructs as
    # well where the model allows it. So where a field has an alias,
    # the two spellings name one parameter and neither is wrong.
    return [
        {name, info.alias}
        for name, info in fields.items()
        if getattr(info, "alias", None)
    ]


def _imported(declared_file: str, name: str) -> type | None:
    """The class an index entry names, imported from this package.

    Args:
        declared_file: The entry's package-relative module path.
        name: The entry's key, possibly dotted.

    Returns:
        The class, or None where the entry cannot be resolved to one.
        An unresolvable entry is MIRI-PY-036's business, not this
        test's.
    """
    module_path = "miri_py." + declared_file.removesuffix(".py").replace("/", ".")
    try:
        module = importlib.import_module(module_path)
    except Exception:
        return None
    found: object = module
    for part in name.split("."):
        found = getattr(found, part, None)
        if found is None:
            return None
    return found if isinstance(found, type) else None
