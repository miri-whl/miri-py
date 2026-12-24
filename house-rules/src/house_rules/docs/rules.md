# The shipped rules

house-rules 0.1.0 ships six rules for Python. Each is one ast-grep file in the wheel's `rules/` folder, and
`manifest.json` gives its revision and severity. `house-rules rules` lists them with their counts in your repo.

| Rule | Severity | Finds |
|---|---|---|
| `bare-container-annotation` | error | A container in an annotation with no parameters, such as `-> dict` |
| `any-in-annotation` | error | An annotation that names `Any` or `object` |
| `raw-json-dict` | error | A `dict[str, Any]`, `dict[str, JsonValue]` or str-keyed dict of scalar unions written out |
| `isinstance-shape-test` | error | `isinstance(x, dict)` or `isinstance(x, list)` |
| `enum-no-str-alias` | error | A `str` constant set to an enum member |
| `nested-if-in-loop` | warning | An `if` three deep inside a loop |

Severity is what ast-grep prints beside a finding. The ceiling in `house-rules.toml` decides whether `check` fails,
whatever the severity.

An annotation, on this page, is a parameter's, a return's, or an annotated assignment's, such as `x: int = 0` or
`self.items: list[str] = []`. ast-grep reads a quoted annotation such as `"dict"` as a string. A rule sees inside one
only where its section says so.

## bare-container-annotation

It finds a container named without its parameters: `dict`, `list`, `tuple`, `set`, `frozenset`, `type`, their
`typing` capitals (`Dict`, `List` and so on), and `Mapping`, `MutableMapping`, `Sequence`, `MutableSequence`,
`Iterable`, `Iterator`, `Collection` and `Callable`. A written module counts too, as in `typing.Dict` or
`collections.abc.Iterable`. It looks inside the annotation, so `dict[str, list]` is a finding for `list`, and it
reads a quoted annotation as text, so `"Mapping[str, list]"` is one too.

```python
def load(path: Path) -> dict:            # finding: dict
def load(path: Path) -> dict[str, int]:  # fine
```

Each bare name is one finding. To fix one, give the container its parameters, or annotate a model.

## any-in-annotation

It finds an annotation that names `Any` or `object` anywhere inside it, as in `Any`, `dict[str, Any]`,
`Callable[..., object]` or `typing.Any`. Each annotation is one finding, however many times it names either, so
`dict[Any, Any]` counts once.

typeshed requires `__eq__(self, other: object)` and `__ne__(self, other: object)`, so the rule leaves `other:
object` alone in those two methods. A quoted annotation such as `"Any"` isn't read.

To fix a finding, name the type the value has: a model, a protocol, or a union of the types it can be. A JSON
document that really is untyped takes the repo's named JSON alias.

## raw-json-dict

It finds a str-keyed dict written out where a model or a named alias belongs:

- `dict[str, Any]` and `dict[str, JsonValue]`, as `dict`, `Dict` or `typing.Dict`, at any depth: `list[dict[str,
  Any]]` is a finding;
- a str-keyed dict whose values are a union of two or more scalars (`str`, `int`, `float`, `bool`, `bytes`,
  `complex`, `None`), written with `|`, with `Union[...]`, or both. `dict[str, str | int]` is a record with its field
  names written as strings.

It reads annotations, the value of `X: TypeAlias = ...`, and the value of a plain `X = ...` assignment. An alias
hides in those two assignments. The rule also reads a quoted annotation or alias value for the first two forms.

A method decorated `@model_serializer` or `@field_serializer` may return a dict of scalars, because that is what
serialised output is. The first two forms are still findings there. `OrderedDict` and `defaultdict` are not `dict`
to this rule.

To fix a finding, read the data into a model where it enters. Where a mapping is the honest answer, as for
serialised output, a foreign document or a protocol payload, declare a named alias in one module and import it
everywhere else. Exempt the declaring module in `house-rules.toml`:

```toml
[exempt]
raw-json-dict = ["src/app/json_types.py"]
```

## isinstance-shape-test

It finds `isinstance(value, dict)` and `isinstance(value, list)`, and a second argument that names either, such as
`(str, list)` or `dict | None`. Such a test walks raw data by hand. It counts only a call to `isinstance` by that
name.

To fix a finding, validate the data into a model where it enters the program, for example with Pydantic's
`model_validate`, and read the model's fields after that. Testing a raw value's shape is the job of the modules
where foreign data enters, so exempt those:

```toml
[exempt]
isinstance-shape-test = ["src/app/foreign.py", "src/app/documents/**"]
```

## enum-no-str-alias

It finds a constant typed `str` or `Final[str]` whose value is an enum member:

```python
DIR_DOCS: Final[str] = ProjectDirectory.DOCS   # finding
```

ast-grep has no types. The rule therefore knows an enum only by its name: CamelCase, with at least one lowercase
letter.
`ALARM_STATUS.OPEN` is therefore left alone, and so is `Color.RED.value`.

To fix a finding, import the enum and use the member where the constant was used. Where a plain string is needed at
a boundary, convert it there.

## nested-if-in-loop

It finds an `if` in the body of an `if` in the body of an `if`, inside a `for` or `while` loop. A flat `elif` chain
doesn't count, and neither does an `if` under an `else`. A function or class defined inside the loop starts again
from zero.

```python
for item in items:
    if item.ready:
        if item.valid:
            if item.approved:   # finding
                handle(item)
```

To fix a finding, turn the outer conditions into guard clauses: `if not item.ready: continue`, then the next check
at the same depth. The rule can't tell a guard from real branching. It is therefore a warning, held at
today's count by its ceiling.

## When a rule changes

A release that makes a rule find more raises its revision, and `check` then asks for a new baseline. See
[Upgrading](upgrading.md). To change what a shipped rule finds in your repo alone, turn it off and write a local
rule under a new id. See [Local rules](local-rules.md).
