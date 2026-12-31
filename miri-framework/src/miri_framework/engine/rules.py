"""Rules: how each committee check is verified, loaded from data — loudly.

Phase 0.6 Stage B. A rule file under ``policy/rules/<family>/`` names an
operator and gives it arguments; the operator vocabulary and each
operator's exact argument shape live in ``policy/operators-v1.json``,
and the rule file format in ``policy/rule-v1.json``. This module loads
the rule set and turns each rule into the standard executable contract
``(context, definition) -> CheckOutcome``.

The authority model is enforced structurally: ``rule-v1.json`` closes
its properties, so a rule restating a definition-owned field —
``weight``, ``level``, ``severity`` — is a schema error at load, never a
quiet override. Worth comes from the vendored definitions and nowhere
else.

Loading refuses, never degrades — the lesson this package keeps
re-learning. A rule naming an unknown operator, an argument its operator
does not declare, a check the registry lacks, a schema file the package
does not ship, an unimportable native binding, or a duplicate rule for
one check: each aborts naming the file and the problem. A check with
*no* rule is not an error — the runner reports it skipped with its
weight forfeited, exactly as an unbound check was reported before rules
absorbed ``bindings.yaml``.

This module spells no check id and no document name: those live in the
rule files, which are the sanctioned home.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Final, cast

import jsonschema
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..artifact import ArtifactContext
from ..config import current
from ..json_types import JsonObject
from .findings import CheckOutcome
from .models import CheckDefinition
from .registry import CheckRegistry, get_registry

#: The executable contract every rule compiles to.
CheckImplementation = Callable[[ArtifactContext, CheckDefinition], CheckOutcome]

#: Format documents, resolved inside the policy package.
FILE_RULE_SCHEMA: Final[str] = "rule-v1.json"
FILE_OPERATORS: Final[str] = "operators-v1.json"

#: The operators a rule may name.
OPERATOR_NATIVE: Final[str] = "native"
OPERATOR_DOCUMENT_SCHEMA_VALID: Final[str] = "document.schema_valid"
OPERATOR_CLI_INVOKE: Final[str] = "cli.invoke"
OPERATOR_MCP_INVOKE: Final[str] = "mcp.invoke"


class RuleError(Exception):
    """A rule failed validation; the run must not continue."""


class _OperatorSpec(BaseModel):
    """One operator of the vocabulary.

    Attributes:
        arguments: The JSON Schema a rule naming it must satisfy.
    """

    model_config = ConfigDict(frozen=True)

    arguments: JsonObject


class _Vocabulary(BaseModel):
    """`operators-v1.json`: every operator a rule may name.

    Attributes:
        operators: Each one by name.
    """

    model_config = ConfigDict(frozen=True)

    operators: dict[str, _OperatorSpec]


class _RuleFile(BaseModel):
    """A rule file, once `rule-v1.json` has admitted it.

    Attributes:
        check: The committee check it verifies.
        rule: The operator it names, with that operator's arguments.
    """

    model_config = ConfigDict(frozen=True)

    check: str
    rule: JsonObject


class _RuleHead(BaseModel):
    """The part of a rule every operator shares.

    Attributes:
        operator: The operator it names.
    """

    model_config = ConfigDict(frozen=True)

    operator: str


class _NativeRule(BaseModel):
    """The arguments of a `native` rule.

    Attributes:
        binding: ``module:function``.
    """

    model_config = ConfigDict(frozen=True)

    binding: str


@dataclass(frozen=True)
class Rule:
    """One loaded rule.

    Attributes:
        check_id: The committee check this rule verifies.
        operator: The operator the rule names.
        implementation: The compiled executable for the runner.
        source: The file the rule came from, for error messages.
        binding: The native rule's module:function target; empty for
            declarative rules.
    """

    check_id: str
    operator: str
    implementation: CheckImplementation
    source: str
    binding: str = ""

    def native_function(self) -> str:
        """The name of the function a native rule runs.

        Returns:
            The part of the binding after the colon; "" for a
            declarative rule, which names no function.
        """
        if self.operator != OPERATOR_NATIVE:
            return ""
        return self.binding.rsplit(":", 1)[1]


@dataclass(frozen=True)
class RuleSet:
    """Every loaded rule, indexed for the runner and the audits.

    Attributes:
        rules: One rule per check id.
    """

    rules: dict[str, Rule]

    def implementation_for(self, check_id: str) -> CheckImplementation | None:
        """The executable for one check, or None when no rule exists.

        Args:
            check_id: The check to look up.

        Returns:
            The compiled implementation, or None — the runner reports
            a None as skipped with the weight forfeited.
        """
        rule = self.rules.get(check_id)
        return rule.implementation if rule else None

    def native_bindings(self) -> dict[str, str]:
        """Function name -> check id, for every native rule.

        Returns:
            The mapping the docstring-agreement test pins.
        """
        return {
            function: rule.check_id
            for rule in self.rules.values()
            if (function := rule.native_function())
        }


def _resolve_native(binding: str, source: str) -> CheckImplementation:
    """Import a native rule's callable.

    Args:
        binding: ``module:function``.
        source: The rule file, for errors.

    Returns:
        The callable.

    Raises:
        RuleError: On an unimportable module, a missing attribute, or a
            non-callable target — a stale binding must fail the load,
            not skip the check.
    """
    module_name, _, function_name = binding.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise RuleError(
            f"{source}: binding module {module_name!r} not importable: {exc}"
        )
    try:
        target = getattr(module, function_name)
    except AttributeError:
        raise RuleError(
            f"{source}: binding {binding!r} names no attribute {function_name!r}"
        )
    if not callable(target):
        raise RuleError(f"{source}: binding {binding!r} is not callable")
    # getattr on a module is untyped; the callable check above is the
    # runtime guarantee, and the contract is asserted by every rule
    # executing through the runner's typed signature.
    return cast(CheckImplementation, target)


class _SchemaValidRule(BaseModel):
    """The arguments of a `document.schema_valid` rule.

    Attributes:
        document: The metadata document to judge.
        schema_name: The schema file it must satisfy, `schema` in a rule.
        required: Whether its absence fails the check.
    """

    model_config = ConfigDict(frozen=True)

    document: str
    schema_name: str = Field(alias="schema")
    required: bool

    def compiled(self, source: str) -> CheckImplementation:
        """This rule as an executable.

        The schema path is resolved and checked at compile time so a rule
        naming a schema the family does not ship fails the load, not the
        first score.

        Args:
            source: The rule file, for errors.

        Returns:
            The executable.

        Raises:
            RuleError: When the named schema is not in the configured
                family schemas directory.
        """
        from ..operators.document import schema_valid

        schema_path = current().schemas_dir / self.schema_name
        if not schema_path.is_file():
            raise RuleError(
                f"{source}: schema {self.schema_name!r} is not in the configured "
                f"schemas directory ({current().schemas_dir}) - the rule "
                "could never run"
            )

        def implementation(
            context: ArtifactContext, definition: CheckDefinition
        ) -> CheckOutcome:
            return schema_valid(
                context,
                definition,
                document_name=self.document,
                schema_path=schema_path,
                required=self.required,
            )

        return implementation


class _CliInvokeRule(BaseModel):
    """The arguments of a `cli.invoke` rule.

    Attributes:
        argv: The arguments after the subject.
        expect: What the invocation must do.
        stdin: Text for the subject's stdin.
        command: Which commands of the subject's `--describe` it wants;
            None when it names its own.
        each: Whether it runs once per command admitted.
    """

    model_config = ConfigDict(frozen=True)

    argv: list[str]
    expect: JsonObject
    stdin: str = ""
    command: JsonObject | None = None
    each: bool = False

    def compiled(self) -> CheckImplementation:
        """This rule as an executable.

        A behavioural run hands every rule its subject as the context; a
        rule run on its own, with any other context, judges the family's
        configured subject.

        Returns:
            The executable.
        """
        from ..operators.cli import invoke
        from ..operators.cli_subject import CliSubject, CommandSelector

        selector = (
            None
            if self.command is None
            else CommandSelector.model_validate(self.command)
        )

        def implementation(
            context: ArtifactContext, definition: CheckDefinition
        ) -> CheckOutcome:
            return invoke(
                definition,
                argv=self.argv,
                expect=self.expect,
                stdin=self.stdin,
                subject=context if isinstance(context, CliSubject) else None,
                command=selector,
                each=self.each,
            )

        return implementation


class _McpInvokeRule(BaseModel):
    """The arguments of an `mcp.invoke` rule.

    Attributes:
        method: The JSON-RPC method; None for the operator's default.
        tool: The tool name, for tools/call.
        arguments: The tool's arguments.
        expect: What the answer must hold.
    """

    model_config = ConfigDict(frozen=True)

    method: str | None = None
    tool: str | None = None
    arguments: JsonObject = Field(default_factory=dict)
    expect: JsonObject

    def compiled(self) -> CheckImplementation:
        """This rule as an executable.

        Returns:
            The executable.
        """
        from ..operators.mcp import METHOD_TOOLS_CALL, invoke

        def implementation(
            context: ArtifactContext, definition: CheckDefinition
        ) -> CheckOutcome:
            return invoke(
                definition,
                method=self.method or METHOD_TOOLS_CALL,
                tool=self.tool,
                arguments=self.arguments,
                expect=self.expect,
            )

        return implementation


@lru_cache(maxsize=4)
def _format_documents(directory: str) -> tuple[JsonObject, _Vocabulary]:
    """The rule schema and operator vocabulary, parsed once.

    Args:
        directory: Where the two format documents live.

    Returns:
        The schema every rule file satisfies, and the vocabulary.
    """
    base = Path(directory)
    rule_schema = json.loads((base / FILE_RULE_SCHEMA).read_text())
    vocabulary = _Vocabulary.model_validate_json((base / FILE_OPERATORS).read_text())
    return rule_schema, vocabulary


def load_rules(
    registry: CheckRegistry | None = None,
    rules_dir: Path | None = None,
    policy_dir: Path | None = None,
    active_ids: frozenset[str] | None = None,
) -> RuleSet:
    """Load and validate every rule file for the python-wheel family.

    Args:
        registry: The registry every check id must resolve against.
        rules_dir: Where the rule files live; the installed package's
            own rules directory when None. Tests point this at fixtures.
        policy_dir: Where rule-v1.json and operators-v1.json live; the
            installed policy package when None.

    Returns:
        The validated rule set.

    Raises:
        RuleError: On any invalid rule — see the module docstring for
            the refusals.
    """
    if policy_dir is None:
        # The format contracts (rule-v1, operators-v1) ship with the
        # framework itself; family data arrives via configuration.
        policy_dir = Path(str(resources.files(__package__)))
    if rules_dir is None:
        rules_dir = current().rules_dir

    rule_schema, vocabulary = _format_documents(str(policy_dir))
    rule_validator = jsonschema.Draft7Validator(rule_schema)

    if active_ids is not None:
        active = active_ids
    elif registry is not None:
        active = frozenset(definition.id for definition in registry.active())
    else:
        raise RuleError("load_rules needs a registry or an explicit id set")
    rules: dict[str, Rule] = {}

    for path in sorted(rules_dir.glob("*.yaml")):
        rule_file = _read_rule_file(path, rule_validator)
        _refuse_misfiled(rule_file.check, path, active)
        if rule_file.check in rules:
            raise RuleError(f"{path.name}: duplicate rule for {rule_file.check}")
        _refuse_bad_arguments(rule_file.rule, path.name, vocabulary)
        rules[rule_file.check] = _compiled_rule(rule_file, path.name)

    return RuleSet(rules=rules)


def _read_rule_file(path: Path, validator: jsonschema.Draft7Validator) -> _RuleFile:
    """One rule file, held to the rule format.

    Args:
        path: The file.
        validator: The rule format's validator.

    Returns:
        The rule file.

    Raises:
        RuleError: When the file breaks the format.
    """
    document = yaml.safe_load(path.read_text())
    errors = sorted(validator.iter_errors(document), key=str)
    if errors:
        raise RuleError(f"{path.name}: {errors[0].message}")
    try:
        return _RuleFile.model_validate(document)
    except ValidationError as error:
        # The schemas admit any value to compare with, and YAML writes
        # some that JSON can't, such as a date: nothing a subject prints
        # could ever equal one.
        raise RuleError(f"{path.name}: {error}") from error


def _refuse_misfiled(check_id: str, path: Path, active: frozenset[str]) -> None:
    """Refuse a rule filed under another name, or for no active check.

    Args:
        check_id: The check the rule declares.
        path: The file it came from.
        active: The checks a rule may verify.

    Raises:
        RuleError: On either.
    """
    if check_id != path.stem:
        raise RuleError(
            f"{path.name}: file is named {path.stem} but declares "
            f"{check_id} - one of them is lying"
        )
    if check_id not in active:
        raise RuleError(
            f"{path.name}: {check_id} is not an active check in the "
            "vendored registry - the rule would verify nothing"
        )


def _refuse_bad_arguments(
    rule: JsonObject, source: str, vocabulary: _Vocabulary
) -> None:
    """Refuse an unknown operator, or arguments it does not declare.

    Args:
        rule: The operator and its arguments.
        source: The rule file, for errors.
        vocabulary: The operators a rule may name.

    Raises:
        RuleError: On either.
    """
    operator = _RuleHead.model_validate(rule).operator
    declared = vocabulary.operators.get(operator)
    if declared is None:
        raise RuleError(
            f"{source}: operator {operator!r} is not in the "
            f"vocabulary ({sorted(vocabulary.operators)}) - an unknown operator "
            "must abort the run, never skip the check"
        )
    errors = sorted(
        jsonschema.Draft7Validator(declared.arguments).iter_errors(rule), key=str
    )
    if errors:
        raise RuleError(f"{source}: {errors[0].message}")


def _compiled_rule(rule_file: _RuleFile, source: str) -> Rule:
    """One checked rule file as the rule the runner executes.

    Args:
        rule_file: The rule file.
        source: Its name, for errors.

    Returns:
        The rule.

    Raises:
        RuleError: When a native rule's binding does not resolve.
    """
    operator = _RuleHead.model_validate(rule_file.rule).operator
    binding = ""
    if operator == OPERATOR_NATIVE:
        binding = _NativeRule.model_validate(rule_file.rule).binding
        implementation = _resolve_native(binding, source)
    elif operator == OPERATOR_CLI_INVOKE:
        implementation = _CliInvokeRule.model_validate(rule_file.rule).compiled()
    elif operator == OPERATOR_MCP_INVOKE:
        implementation = _McpInvokeRule.model_validate(rule_file.rule).compiled()
    else:
        implementation = _SchemaValidRule.model_validate(rule_file.rule).compiled(
            source
        )
    return Rule(
        check_id=rule_file.check,
        operator=operator,
        implementation=implementation,
        source=source,
        binding=binding,
    )


@lru_cache(maxsize=1)
def get_rules() -> RuleSet:
    """The validated rule set for the vendored registry, loaded once.

    Returns:
        The rule set.
    """
    return load_rules(get_registry())


@lru_cache(maxsize=8)
def get_family_rules(family: str) -> RuleSet:
    """The validated rule set for one non-primary family.

    Definitions come from the vendored family mirror, rule files from
    the family's configured rules directory. A family with no rules
    yet loads as an empty set — every check then reports skipped with
    its weight forfeited, exactly as unimplemented checks always have.

    Args:
        family: The family name as configuration declares it.

    Returns:
        The rule set.
    """
    from ..config import current
    from .families import CheckTarget, checks_for

    target = CheckTarget(family)
    ids = frozenset(checks_for(target).ids())
    rules_dir = current().family_config(family).rules_dir
    return load_rules(rules_dir=rules_dir, active_ids=ids)
