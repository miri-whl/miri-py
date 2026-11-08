"""Static analysis of an installed package: parse, never import (§5, §3.6.1).

`resolve` answers "does this symbol exist here, and where" by reading and
parsing the source. Nothing in this module imports the package under
examination, so a hostile or broken one is read and never run — which is
why the whole capability lives in its own file rather than as helpers
beside the operations that call it.

The answer is deliberately asymmetric: found means defined at this line;
not-found means only "no static definition", since a surface built at
runtime is invisible to a parser. `_SourceScan` owns that distinction so
no caller can flatten it into a bare boolean.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .envelope import Resolution, ResolutionEvidence

#: The module whose name is its package, not itself.
PACKAGE_INITIALISER: Final[str] = "__init__"
#: The method that gives a class its construction signature.
CONSTRUCTOR: Final[str] = "__init__"
#: The bound parameter a constructor's signature does not show.
BOUND_PARAM: Final[str] = "self"


class DefinitionKind(StrEnum):
    """What a statically-located definition is.

    A closed set, so an enum: `kind` reaches the caller inside a
    `resolve` envelope, and a typo in a bare string would ship.
    """

    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    #: A module. The index files these under their dotted path, and
    #: nothing registered them, so every `type: module` entry a
    #: publisher declared came back "the installed source defines no
    #: such name" — while the same tool cited files from those very
    #: modules in other answers. Worse, they landed in the same
    #: `unverified` bucket as a genuine phantom symbol, so the signal
    #: meant to catch a lying publisher was diluted by false positives
    #: on this project's own package (reported against 0.8.6).
    MODULE = "module"
    #: A module-level binding: a constant, a sentinel, a configured
    #: default. Distinguished from ATTRIBUTE so a consumer can tell a
    #: name it imports from one it reads off an instance.
    CONSTANT = "constant"
    #: An annotated or assigned class attribute. Added because a field
    #: that EXISTS answered `not-in-source`, the same answer a name that
    #: does not exist gets, so a consumer could not tell "absent" from
    #: "not supported". For a package of Pydantic models the fields are
    #: the thing you came for (reported against 0.8.6).
    ATTRIBUTE = "attribute"


class _Definition(BaseModel):
    """One statically-located definition.

    Constructed by keyword through the two classmethods below rather
    than positionally: `kind` and `file` are both strings sitting next
    to each other, and a NamedTuple built at three separate call sites
    accepts them in either order without complaint.

    Attributes:
        kind: What was defined.
        file: Package-relative module path.
        line: 1-indexed definition line.
        signature: Reconstructed call signature, or None for a class —
            a class has no single call signature to report.
    """

    model_config = ConfigDict(frozen=True)

    kind: DefinitionKind = Field(default=DefinitionKind.FUNCTION)
    file: str = Field(default="")
    line: int = Field(default=0)
    signature: str | None = Field(default=None)

    @classmethod
    def of_class(cls, node: ast.ClassDef, file: str) -> _Definition:
        """The definition record for a class.

        Args:
            node: The class definition.
            file: Package-relative module path.

        Returns:
            The record.
        """
        # A class's signature is how you CONSTRUCT it, which is the
        # question an agent has when it asks about a class at all. This
        # returned none, so every class in a brief read `-` under
        # "declared as". Taken from `__init__` where the source writes
        # one; left empty otherwise rather than inventing `Name()`,
        # which is the producer-side claim that raises ValidationError
        # on every Pydantic model that has required fields.
        initialiser = next(
            (
                member
                for member in node.body
                if isinstance(member, ast.FunctionDef)
                and member.name == CONSTRUCTOR
            ),
            None,
        )
        signature = ""
        if initialiser is not None:
            rendered = (
                _Definition.of_callable(
                    initialiser, file, DefinitionKind.METHOD
                ).signature
                or ""
            )
            # `of_callable` names the function; a constructor is named
            # for its class and drops the bound parameter.
            inner = rendered.partition("(")[2]
            parameters = inner.rsplit(")", 1)[0].split(", ")
            kept = [part for part in parameters if part.split(":")[0] != BOUND_PARAM]
            signature = f"{node.name}({', '.join(kept)})"
        return cls(
            kind=DefinitionKind.CLASS,
            file=file,
            line=node.lineno,
            signature=signature,
        )

    @classmethod
    def of_callable(
        cls,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file: str,
        kind: DefinitionKind,
    ) -> _Definition:
        """The definition record for a function or method.

        Args:
            node: The definition.
            file: Package-relative module path.
            kind: FUNCTION at module level, METHOD inside a class.

        Returns:
            The record, signature included.
        """
        return cls(
            kind=kind, file=file, line=node.lineno, signature=_signature_of(node)
        )


def _signature_of(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Reconstruct a readable call signature from the AST.

    Args:
        node: The function or method definition.

    Returns:
        ``name(arg: ann = default, ...) -> ret``, annotations included
        where the source carries them.
    """
    arguments = node.args
    rendered: list[str] = []
    positional = list(arguments.posonlyargs) + list(arguments.args)
    defaults = list(arguments.defaults)
    offset = len(positional) - len(defaults)
    for index, argument in enumerate(positional):
        if argument.arg in {"self", "cls"} and index == 0:
            continue
        text = argument.arg
        if argument.annotation is not None:
            text += f": {ast.unparse(argument.annotation)}"
        if index >= offset:
            text += f" = {ast.unparse(defaults[index - offset])}"
        rendered.append(text)
    if arguments.vararg is not None:
        rendered.append(f"*{arguments.vararg.arg}")
    if arguments.kwarg is not None:
        rendered.append(f"**{arguments.kwarg.arg}")
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{node.name}({', '.join(rendered)}){returns}"


def _definitions_in(tree: ast.Module, file: str) -> Iterator[tuple[str, _Definition]]:
    """Every qualified name one module declares at its top level.

    Split out so the scan below is two loops — modules, then the names
    in one module — instead of three nested ones with `setdefault`
    written out at each depth. Nesting is what the *source* does; it is
    not what the scan does, and flattening it here means the scan can
    say "first definition of a name wins" exactly once.

    Args:
        tree: The parsed module.
        file: Package-relative module path.

    Yields:
        (qualified name, definition) pairs, in source order.
    """
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield (
                node.name,
                _Definition.of_callable(node, file, DefinitionKind.FUNCTION),
            )
            continue
        if not isinstance(node, ast.ClassDef):
            # A module-level binding is a name a consumer can ask for,
            # and these were left out when class attributes were added:
            # the identical collapse, one scope up. `DEFAULT_APP_NAME`
            # and `EXPECTED_ACTIVE_CHECKS` are plain top-level
            # AnnAssign nodes and both answered `not-in-source`, which
            # is the answer a name that does not exist gets. This
            # project's own convention puts every constant in
            # `constants/`, so nearly all of its named values were
            # unlookupable and reported absent (reported against
            # 0.8.6, by the reviewer who read the comment above).
            for binding in _attribute_names(node):
                yield (
                    binding,
                    _Definition(
                        kind=DefinitionKind.CONSTANT,
                        file=file,
                        line=node.lineno,
                        signature=_attribute_signature(binding, node),
                    ),
                )
            continue

        yield node.name, _Definition.of_class(node, file)
        yield from _methods_of(node, file)


class _SourceScan(BaseModel):
    """What a static parse of a package found, and whether it saw it all.

    The scan used to return a bare ``(definitions, any_unreadable)``
    pair, with a docstring warning that the caller "must not collapse"
    the two. That warning was doing a type's job: every caller had to
    remember to branch on a flag that is easy to unpack and ignore. The
    branch lives here now, so there is nowhere left to collapse it.

    Attributes:
        definitions: Qualified name to definition, first occurrence
            winning.
        unreadable: Whether any module failed to read or parse.
    """

    model_config = ConfigDict(frozen=True)

    definitions: dict[str, _Definition] = Field(default_factory=dict)
    unreadable: bool = Field(default=False)

    def resolve(self, symbol: str) -> Resolution:
        """What this scan can honestly say about one symbol.

        Three outcomes, and the middle one is the reason this is a
        method: when a module could not be parsed, nothing is known
        either way, and reporting "not found" would be a claim the scan
        cannot support.

        Args:
            symbol: The dotted qualified name.

        Returns:
            The resolution.
        """
        hit = self.definitions.get(symbol)
        if hit is not None:
            return Resolution(
                found=True,
                evidence=ResolutionEvidence.STATIC_SOURCE,
                kind=hit.kind,
                file=hit.file,
                line=hit.line,
                signature=hit.signature,
            )
        if self.unreadable:
            return Resolution(
                found=False, evidence=ResolutionEvidence.MODULE_UNREADABLE
            )
        return Resolution(found=False, evidence=ResolutionEvidence.NOT_IN_SOURCE)


def _scan_source(root: Path) -> _SourceScan:
    """Every qualified name the package defines, by static parse.

    Reads and parses; never imports (§5). Keys are the qualified names
    `api_index` and api-graph nodes use — ``Greeter``, ``Greeter.greet``.

    Args:
        root: The installed package directory.

    Returns:
        The scan.
    """
    definitions: dict[str, _Definition] = {}
    unreadable = False
    for module in sorted(root.rglob("*.py")):
        if "__pycache__" in module.parts:
            continue
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            unreadable = True
            continue
        relative = str(module.relative_to(root))
        for dotted in _module_names(root.name, module.relative_to(root)):
            definitions.setdefault(
                dotted,
                _Definition(kind=DefinitionKind.MODULE, file=relative, line=1),
            )
        for name, definition in _definitions_in(tree, relative):
            definitions.setdefault(name, definition)
    return _SourceScan(definitions=definitions, unreadable=unreadable)


def _module_names(package: str, relative: Path) -> tuple[str, ...]:
    """The dotted names one module file answers to.

    The index files a module under its fully-qualified path, so that is
    the name a consumer asks for. The path without the package prefix
    is registered too, because a publisher may file it either way and
    both describe the same file.

    `__init__.py` names the package directory containing it rather than
    a module called `__init__`.

    Args:
        package: The installed package's import name.
        relative: The module's path relative to the package root.

    Returns:
        The dotted names, longest first, without duplicates.
    """
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == PACKAGE_INITIALISER:
        parts.pop()
    inner = ".".join(parts)
    qualified = f"{package}.{inner}" if inner else package
    return (qualified,) if not inner else (qualified, inner)


def _methods_of(node: ast.ClassDef, file: str) -> Iterator[tuple[str, _Definition]]:
    """Every method one class declares directly.

    Args:
        node: The class.
        file: Package-relative module path.

    Yields:
        (qualified name, definition) pairs, in source order.
    """
    for member in node.body:
        if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
            yield (
                f"{node.name}.{member.name}",
                _Definition.of_callable(member, file, DefinitionKind.METHOD),
            )
            continue
        for attribute in _attribute_names(member):
            yield (
                f"{node.name}.{attribute}",
                _Definition(
                    kind=DefinitionKind.ATTRIBUTE,
                    file=file,
                    line=member.lineno,
                    signature=_attribute_signature(attribute, member),
                ),
            )


def _attribute_names(member: ast.stmt) -> list[str]:
    """The attribute names one class-body statement binds.

    `x: int = 3` and `x = 3` both declare an attribute; a tuple target
    declares several. Anything else binds nothing a consumer can ask
    for by name.

    Args:
        member: One statement from a class body.

    Returns:
        The bound names, in source order.
    """
    if isinstance(member, ast.AnnAssign):
        return [member.target.id] if isinstance(member.target, ast.Name) else []
    if isinstance(member, ast.Assign):
        return [
            target.id for target in member.targets if isinstance(target, ast.Name)
        ]
    return []


def _attribute_signature(name: str, member: ast.stmt) -> str:
    """How the source declares one attribute.

    The annotation is the answer to "what type is this field", which is
    why the attribute is being asked for at all. Rendered from the AST,
    so it is the declaration rather than a description of it.

    Args:
        name: The attribute's name.
        member: The statement declaring it.

    Returns:
        The declaration, e.g. `coverage_class: str | None`.
    """
    if isinstance(member, ast.AnnAssign) and member.annotation is not None:
        return f"{name}: {ast.unparse(member.annotation)}"
    # A bare `X = Y` alias is worth spelling out: `ApiParameter` alone
    # says nothing, `ApiParameter = AnalyzedParameter` says what it is.
    # Only a name or dotted name is rendered, because an arbitrary
    # expression could be any size and this goes in a one-line column.
    if isinstance(member, ast.Assign) and isinstance(
        member.value, ast.Name | ast.Attribute
    ):
        return f"{name} = {ast.unparse(member.value)}"
    return name
