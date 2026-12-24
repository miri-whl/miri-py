# The shipped rules

house-rules 0.1.0 ships six rules for Python. Each is one ast-grep file in the wheel's `rules/` folder, and
`manifest.json` gives its revision and severity. `house-rules rules` lists them with their counts in your repo.

Every rule flags code that a type checker passes without a word. Click a rule for what it finds, the bug it stops,
and how to fix a finding.

| Rule | Severity | Finds | Why it's a rule |
|---|---|---|---|
| [`bare-container-annotation`](#bare-container-annotation) | error | A container in an annotation with no parameters, such as `-> dict` | Its contents are typed `Any` while the annotation looks typed |
| [`any-in-annotation`](#any-in-annotation) | error | An annotation that names `Any` or `object` | Type checking is off for that value and everything it reaches, and no error says so |
| [`raw-json-dict`](#raw-json-dict) | error | A `dict[str, Any]`, `dict[str, JsonValue]` or str-keyed dict of scalar unions written out | A record whose field names are strings nobody checks: a misspelled key reads as missing |
| [`isinstance-shape-test`](#isinstance-shape-test) | error | `isinstance(x, dict)` or `isinstance(x, list)` | Raw data walked by hand, so a malformed document fails deep inside or gives a wrong answer |
| [`enum-no-str-alias`](#enum-no-str-alias) | error | A `str` constant set to an enum member | The enum's value spills out as a plain string, and any string is then accepted in its place |
| [`nested-if-in-loop`](#nested-if-in-loop) | warning | An `if` three deep inside a loop | Conditions a reader can't hold at once, where a misplaced line changes the logic silently |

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

Each bare name is one finding.

**Why it's a rule.** A bare `dict` or `list` means its contents are `Any`. With contents typed `Any`, mypy and
basedpyright accept any key, any value and any call on what comes out, and they report success. The mistake they let
through, a misspelled key or a wrong element type, surfaces at run time, often in a caller far from the cause. All the
while the annotation looks typed in review. That is what makes it worse than none.

To fix a finding, give the container its parameters, or annotate a model.

## any-in-annotation

It finds an annotation that names `Any` or `object` anywhere inside it, as in `Any`, `dict[str, Any]`,
`Callable[..., object]` or `typing.Any`. Each annotation is one finding, however many times it names either, so
`dict[Any, Any]` counts once.

typeshed requires `__eq__(self, other: object)` and `__ne__(self, other: object)`, so the rule leaves `other:
object` alone in those two methods. A quoted annotation such as `"Any"` isn't read.

**Why it's a rule.** `Any` turns type checking off for one value and for everything that value flows into. Because it
raises no type error, the type checker's error count never moves while `Any` spreads, and a ceiling on type errors
can't catch it. `object` fails in the opposite direction: as a parameter it accepts anything a caller passes, and as
a return it forces every caller to narrow it with `isinstance` or a cast. Either way the author didn't decide what
the value is.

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

**Why it's a rule.** `dict[str, Any]` is a record whose field names are strings and whose values nobody checks. In
such a record a misspelled key reads as missing (`.get` returns `None`) instead of failing, and a renamed field breaks
every reader with no error from the type checker. Nothing in the code says what the record holds. A model names each
field once, validates the data where it enters, and lets the type checker follow every field from there.

To fix a finding, read the data into a model where it enters. Where a mapping is the honest answer, as for
serialised output, a foreign document or a protocol payload, declare a named alias in one module and import it
everywhere else. Exempt the declaring module in `house-rules.toml`:

```toml
[exempt]
raw-json-dict = ["src/app/json_types.py"]
```

## isinstance-shape-test

It finds `isinstance(value, dict)` and `isinstance(value, list)`, and a second argument that names either, such as
`(str, list)` or `dict | None`. It counts only a call to `isinstance` by that name.

**Why it's a rule.** Such a test is the sign of code that walks raw data by hand, deciding the data's shape again at
each place it reads it. Every such reader handles a malformed document in its own way: one raises a `KeyError` deep
in a call stack, and another takes the `else` branch and returns the wrong answer without a word. Validating once
where the data enters leaves one place that fails with a clear message.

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

**Why it's a rule.** The constant keeps the enum's value and drops its type. To the type checker it is now a string
like any other, and the enum's value has spilled out into plain-string code:

- A function that should take the enum gets widened to `str` so it can take the constant. From then on it accepts
  any string, including a misspelled one, with no error.
- A comparison such as `name == DIR_DOCS` is a string comparison. A wrong literal on the other side compares `False`
  and raises nothing.
- A `match` over the value can't be checked for missing cases, because the checker no longer knows the set of values.
- A search for `ProjectDirectory.DOCS` misses every use of the copy, so a rename or a removal leaves them behind.

To fix a finding, import the enum and use the member where the constant was used. Where a plain string is needed at
a boundary, such as a file name or a JSON field, convert it there.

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

**Why it's a rule.** Three `if` statements deep inside a loop hide which condition guards which line. To know when the
innermost line runs, a reader has to hold every enclosing condition in mind at once. That is where flawed logic gets
in: a later edit that adds a line one indent too far out, or attaches an `else` to the wrong level, changes behaviour
without any error, and the diff still looks right in review.

To fix a finding, turn the outer conditions into guard clauses: `if not item.ready: continue`, then the next check
at the same depth. Each condition is then stated once, the work stays at one depth, and every skipped case is in
view. The rule can't tell a guard from real branching. It is therefore a warning, held at today's count by its
ceiling.

## When a rule changes

A release that makes a rule find more raises its revision, and `check` then asks for a new baseline. See
[Upgrading](upgrading.md). To change what a shipped rule finds in your repo alone, turn it off and write a local
rule under a new id. See [Local rules](local-rules.md).
