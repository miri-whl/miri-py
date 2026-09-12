# Twelve type aliases — archived 2026-09-11

From `src/miri_py/core/types.py`. Moved, not deleted.

## Why

`core/types.py` declared 14 type aliases. **One has a user.**

| alias | referenced by |
|---|---|
| `JSONDict` | `core/schema_loader.py` |
| `APIItem` | `core/types.py` itself, twice |
| the other twelve | nothing, in `src/` or `tests/` |

None of the twelve appears in our `sdk-manifest.json`, so removing them
is not a public-surface change.

## They were already known to be unused

The comment above one of them recorded it:

> `ConfigDict = dict[str, JsonValue]` stood here, one name away from
> pydantic's `ConfigDict`, which this codebase uses in some forty model
> definitions. **Nothing imported the alias**; anything that had would
> have got a plain dict where it meant a model config.

That collision was fixed by **renaming** it to `ConfigMapping` rather
than removing it, so the unused alias survived the fix that was about it
being unused.

## Several said nothing anyway

```python
FilePath = Path
DirectoryPath = Path
OptionalString = str | None
StringList = list[str]
ErrorList = list[str]
WarningList = list[str]
SuggestionList = list[str]
```

`ErrorList`, `WarningList` and `SuggestionList` are three names for
`list[str]`, which is how a reader loses track of which one a function
returns. An alias earns its place by carrying meaning the underlying
type does not; these carry a synonym.

## If one is wanted back

Take it from here rather than re-declaring it, so the name does not come
back with a different definition.
