# Read an Installed Package

You are an agent, or you are building one, and you are about to call a package you have
not used. The package ships MIRI metadata. `miri consume` reads it for you, checks each
claim against the installed source, and tells you which is which.

It reports and never concludes. No URL is resolved, no declared file pointer is opened,
and nothing found in metadata is executed.

> A four-page walkthrough of this whole cycle, with what it
> touches and the measured value, is at
> [miri-consumer-cycle.pdf](../assets/miri-consumer-cycle.pdf).

## Find what is readable

```bash
miri consume --list
```

```text
                  Installed packages that ship agent metadata
┏━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┓
┃ Import               ┃ Distribution         ┃ Version ┃ Documents            ┃
┡━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━┩
│ greet_miri           │ greet-miri           │ 1.0.0   │ lifecycle,           │
│                      │                      │         │ migration-guide,     │
│                      │                      │         │ sdk-manifest,        │
│                      │                      │         │ test-patterns,       │
│                      │                      │         │ usage-patterns       │
└──────────────────────┴──────────────────────┴─────────┴──────────────────────┘
```

The import name is what you pass to every other command. The distribution name is what
`pip` installed. They differ often enough that guessing one from the other is a common
way to get `NOT_DISCOVERABLE`.

## Read one

```bash
miri consume greet_miri --query greet
```

```text
╭──────────────────────── 📦 What this package offers an agent ────────────────────────╮
│ greet_miri  pkg:pypi/greet-miri@1.0.0                                                │
╰──────────────────────────────────────────────────────────────────────────────────────╯

Author warnings — read before writing code
  ✗ Treating an unknown language code as an error (correctness)
    the package says: "An unrecognised language code falls back to English and never
raises. Code that catches an exception here is dead, and code that relies on one is
wrong."
  ! Rebuilding Greeter inside a loop (performance)
    the package says: "Constructing a Greeter per iteration re-does the language lookup
for every name and obscures that the language is fixed for the whole loop."

Surface (the package's index claims, each checked against the installed source)
  symbol     established    where
  Greeter    verified       core.py:4
  greet      verified       core.py:16

How to call them (reconstructed from the installed source, not quoted from the index)
  Greeter(language: str = 'en')
  greet(name: str, language: str = 'en') -> str
```

Four things in that output are worth knowing before you act on any of it.

**Author warnings come first, and all of them do.** A warning you did not ask for is
the one you need (`MIRI-CONSUMER-040`). Nothing filters them by severity. `✗` marks a
correctness or security warning; `!` marks the rest. The author's suggested replacement
code is deliberately not reproduced: read it at the source and review it before running
anything.

**"verified" means found, never means correct.** The index said the symbol exists, and a
static parse of the installed source found a definition of that name. Nothing ran.

**The signature is reconstructed from the source**, not quoted from the index. The
heading says so for that reason. A publisher may declare one too. Where the two
disagree, both are printed, and the line below them tells you to write the call against
the source.

**A narrowed view says it is narrowed.** `--query` filters, so the output ends with a
line saying nothing about the package's size follows from what you see. The same applies
to the cap described below.

## What the words mean

Every status in the output comes from a closed vocabulary. The values are the only ones
that exist.

| `status` | What was established |
|---|---|
| `verified-present` | The index named it and the source defines it. Where the index also gave a file, that is where it was found; module entries and others that declare no file are settled on the name alone |
| `verified-elsewhere` | The source defines that name in a different file from the one the index named. They may be different things |
| `unverified` | Static analysis did not find it. **This is not "absent"** |

`unverified` is the one that costs people. Static analysis confirms existence and can
never refute it (`MIRI-CONSUMER-011`): a surface assembled at runtime is invisible to a
parser. The vocabulary cannot express absence. That is deliberate. No value here means
"this does not exist".

The `evidence` field says how the answer was reached: `static-source`, `not-in-source`
or `module-unreadable`. The last one means a module failed to parse. Nothing is known
either way there, which is a different outcome from looking and not finding.

Two fields say what was found, and the split matters if you read the machine channel.
`kind` carries only the values §3.6.1 defines: `class`, `function`, `method`, `module`
and `constant`. `member_kind` carries what miri read, which is those five plus
`attribute`, `inherited-method` and `inherited-attribute`.

Where the standard's vocabulary cannot name the answer, `kind` is **absent** and
`member_kind` holds it. A reader that knows only the standard sees a value it understands
or no key at all, never a word it cannot interpret. A reader that wants the precise answer
reads `member_kind`. We emitted the extra three in `kind` for four releases, which made
every resolve of a class attribute fail the standard's own schema.

The two inherited kinds report the **base class's** file, because that is where the member
is written. A differing file is expected there and is not the publisher pointing at the
wrong place.

### What the header says the package is

The line beside the import name is the package's identity, and it has two forms. Where a
served document declares one, you get the purl it declared. Where nothing declares one,
you get the distribution name and version with no registry type, and a note that the
identity is underived:

```text
patitur-sdk-api-client 0.11.8  (identity undeclared; derived from the installed wheel)
```

The distinction matters because `pkg:pypi/name@version` reads as "this is published on
PyPI", and for a package shipping no lifecycle document nothing in the wheel says that.
miri derives the coordinates from the installed distribution's own metadata, which is a
different claim. A private wheel that never went near an index used to read as though it
had.

The machine channel keeps the purl either way, because §4.1.1 keys trust on the derived
value. It carries `purl_declared` beside it, present as `true` or absent. Absent means
derived, which is also what an older miri meant by emitting nothing there.

A declared file pointer is classified and never opened. `confined` is the only
disposition that is echoed back to you; `escapes-root`, `absolute`, `malformed` and
`not-declared` are reported by name without the path, because a publisher's path is
untrusted text.

A declared URL is classified by a static guard and never resolved. `inert` means the
guard found nothing against it: it parses, its scheme is allowed, it carries no
credentials, and it does not point at a private, loopback, link-local or cloud-metadata
address. Nothing resolved the hostname. `inert` therefore makes no claim about where
the URL leads. The other values are `rejected-scheme`, `rejected-address`,
`rejected-credentials`, `malformed` and `not-declared`. The last two are different
facts: `malformed` means the publisher wrote something that does not parse, and
`not-declared` means they wrote nothing here at all.

!!! warning "`inert` was called `inert-safe` in 0.8.7 and earlier"

    If you branch on `disposition`, this is a breaking change. The guard never
    established safety. The old name claimed more than the check supports.

## Ask a different question

A run performs one Consumption Map task. The task decides which documents are read and
in which order.

| `--task` | The question it answers |
|---|---|
| `3.1` | First use: what is this package and what does it ship (the default) |
| `3.2` | How do I do the thing I came for |
| `3.3` | What changed between versions |
| `3.4` | Diagnosing a runtime failure |
| `3.5` | Should I adopt or keep this dependency |
| `3.6` | Writing tests: the surface under test, and the doubles for it |

```bash
miri consume greet_miri --task 3.5
miri consume greet_miri --task 3.6 --query Greeter
```

Three tasks settle a named symbol, because three have a `resolve` among their steps:
`3.2` when you are writing a new call, `3.3` when you are checking what an upgrade
changed, and `3.4` when you are diagnosing a failure. Pick the one that matches why you
are asking. An earlier version of this guide said `3.4` was the only one, which sent a
reader to a diagnosis task to write new code.

On the other tasks, including `3.6`, `--query` narrows the routing view instead. A query
that matches nothing there says so rather than printing an empty section, because
silence would read as "the package has no such symbol", which this read can never
establish.

A symbol may be written as a bare name (`Greeter`), a member (`Greeter.greet`), a module
path (`core.client`) or a module-qualified name (`core.client.Greeter`).

### You do not have to know the name

`--query` searches when nothing matches exactly. It matches on every word, ignoring case
and the separators you may have wrong, so `--query "tenant alert"` finds
`TenantAlertCreate` and `AlertResource.create_tenant_alert`. Each distinct definition is
named once, so a class filed under its bare name and three dotted forms gives you a
single answer.

Names whose own last part carries your query come first, so searching for a method
surfaces the method rather than the fields of a model whose name resembles it. Dunders
come last.

A routing result says why it matched when the reason is not its own name:

```text
TypedAlertResource (matched create_tenant_alert)    verified    resources/typed.py:12
```

Ask for a method by its bare name and you are told which classes declare it:

```text
i create_tenant_alert is declared as a member of: AlertResource.create_tenant_alert,
  TypedAlertResource.create_tenant_alert. Ask again with one of those to get its
  signature.
```

A bare-name lookup searches module-level names, so a method is not *found* by one. Until
0.10.6 the output said the source defined no such name, which was false for every method
in every package, and an agent that believed it left miri and ran `grep`.

### Which interpreter a version test is settled against

A package may bind a name conditionally:

```python
if sys.version_info >= (3, 11):
    from .modern import Client
else:
    from .legacy import Client
```

That test is evaluated against **the interpreter running miri**, not the one your
generated code will run on. For a read of an installed package that is the right
answer: the package is installed for this interpreter, and it is this interpreter's
binding that exists on disk. If you are generating code for a different Python, check
the branch yourself.

A conditional miri cannot settle, such as `sys.platform == "win32"` binding the same
name in both branches, gets no answer at all rather than a guess. `TYPE_CHECKING` is
settled, because it is false at run time by definition.

### How to reach what you are calling

A signature says how to call something. It does not say how to get hold of the thing you
are calling it on, and for an SDK that hangs resources off attributes those are
different questions:

```text
i Build the root first: ModularClient(base_url: str, api_key: str, timeout: float = 30.0)
i Reach TypedAlertResource.create_tenant_alert as: ModularClient(...).typed.alerts
```

Read from `__init__`: `self.alerts = AlertResource(self)` inside `ModularClient` says
that client reaches an alert resource as `.alerts`, and chained edges give
`ModularClient(...).typed.alerts`. An annotated assignment counts too, so a
type-checked SDK writing `self.typed: TypedNamespace = TypedNamespace(self)` is read
the same way.

The root names its class, so you can see what the first name is, and it is written
`ModularClient(...)` rather than `ModularClient()`. The ellipsis is deliberate: a
client taking required arguments does not construct with no arguments, and the brief
names the root once above the paths with the constructor it resolved. Those roots are
in `--json` under `reach_roots`.

A path through a private attribute is left out. `BaseResource()._url_builder` is not a
supported way in, and a path you are not meant to use invites code that breaks on the
next release. A class with no public path to it gets no path at all.

A member declared on a mixin reaches you through the classes that inherit it. A mixin is
never constructed, which is the point of one, so asking for
`DeviceHealthOpsMixin.put_activity_profile_batch` used to give the signature and no route.
The classes that declare the mixin as a base are reachable, and their paths reach the
inherited member too, so the answer is `ModularClient(...).analytics_engine`. One level
only: a mixin of a mixin is reported honestly rather than guessed through.

Only a direct constructor call counts. A resource built by a factory, behind a
conditional or through a dict lookup gets no path, because one stated from a guess would
be worse than none.

A field's bounds travel with it. `device_id: int = Field(ge=1)` declares a limit in the
call rather than the annotation, and rendering the annotation alone showed `int` for a
field that refuses zero. Constraints from `Field(...)` are folded in as
`Annotated[int, Ge(ge=1)]`, which is what `inspect.signature` reports, so a field written
with an inline `Annotated[...]` and one written with `Field(...)` now give the same
answer. `gt`, `ge`, `lt`, `le`, `min_length`, `max_length` and `multiple_of` are carried.

Prefer the qualified form in a large package. A bare name that two modules define is
answered for one of them, and both channels now say so: `resolve` reports `definitions`
and `miri consume` prints how many the source holds. Where the index gave a file
pointer, that is the definition you get; otherwise it is the first found, with shipped
`examples/` losing the tie. The qualified form is the only way to reach the second one.

A member inherited from outside the package, such as `YourModel.model_dump` on a
Pydantic base, is not found: the scan reads this package's source and nothing else.
`may_be_inherited` says the owner's ancestry leaves this package, so the member could be
defined somewhere the scan cannot read. It does not rule out a misspelling: a member name
that exists nowhere gets the same answer, and on one SDK a made-up name is `true` on 621
of 1,259 classes. It tells you where to look, not what is there. §3.6.1 closes the
evidence vocabulary to three values, so that case cannot yet be reported distinctly from
a name that is absent.

Task 3.4 is the one to reach for when you are holding a traceback. It looks the symbol
up in the routing index and in the manifest's `error_handling` block, which is where a
publisher says what an exception means and when it is raised. Asking about a name the
package does not define gets you `unverified`. Static analysis did not find it. The
name may still exist.

## What an upgrade changed

Task `3.3` reads the migration guide and the changelog, and reports both the count and
the newest releases' own items:

```text
What the newest releases say changed
  0.8.6
    added: Raw: client.alerts.create_tenant_alert(data)
    added: Typed: client.typed.alerts.create_tenant_alert(data)
```

The items are relayed verbatim, which §3.2 requires. If a publisher's own extraction
flattened each bullet to its label, you will see a list of labels: that is their
document saying little, and seeing it is better than a count that hides it. miri does
not generate `changelog.json`; `miri generate` writes the manifest, api-graph,
lifecycle, migration guide and usage patterns, and the changelog is the publisher's own.

## Read it as a machine

```bash
miri consume greet_miri --query greet --json
```

```json
{
  "package": "greet_miri",
  "purl": "pkg:pypi/greet-miri@1.0.0",
  "task": "3.1",
  "symbols": [
    {
      "name": "Greeter",
      "kind": "class",
      "purpose": "Builds greetings in a configured language",
      "status": "verified-present",
      "evidence": "static-source",
      "location": "core.py:4",
      "signature": "Greeter(language: str = 'en')",
      "declared_signature": "",
      "raised_when": "",
      "declared_file": "core.py",
      "pointer": { "value": "core.py", "disposition": "confined" }
    }
  ],
  "symbols_truncated": false,
  "symbol_cap": 12,
  "index_was_filtered": true,
  "lifecycle_read": true
}
```

The terminal and `--json` report the same facts. Five fields exist so a machine reader
can tell two different situations apart that look identical in the data:

- `symbols_truncated`, `symbol_cap` and `symbols_matched`: a short list may be the whole
  surface or the first twelve of two hundred. Two caps apply, and the one reported is the
  tighter of them, because naming the looser describes a limit that never applied.
  `symbols_matched` is how many entries matched before any cap, so the terminal can say
  "cut at the cap of 12; 12 of 482 shown" rather than leaving you to guess the
  denominator. A surface older than standard 0.9.0 reports no count, and then the bound
  alone is what you get.
- `near_matches` and `near_matches_total`: the index names offered when a query could
  not be settled, ranked so a name carrying every word of your query comes before one
  that matched on its description, and capped at eight with the count beside it. Sorting
  them alphabetically dropped every `Tenant*` entry for a query of "tenant alert".
- `matched` on a capped MCP response: how many items the operation selected before the
  cap applied. `truncated` says whether anything was lost and `cap` says the bound; only
  this says how much, so without it a reader holding 25 of 26 and 25 of 1,300 sees the
  same answer. It is present even when nothing was cut, and `matched: 0` beside
  `present: true` says the filter selected nothing from a document that exists, which is
  not the document being absent. Required by the standard from 0.9.0, at our request.
- `index_was_filtered`: whether `--query` narrowed what you are looking at.
- `lifecycle_read`: whether the lifecycle facts beside it came from the package's
  document. Reading it and finding nothing is a different fact from not reading it.
- `patterns_naming_query` and `patterns_naming_total`: the usage patterns that mention
  the symbol you asked about, named rather than reproduced. The list is capped at six and
  ordered easiest first, because for a client class every example in a package tends to
  match: one SDK produced about seventy titles in a single sentence with the useful one
  last. The total says how many matched before the cap. Six patterns and six of
  seventy are not the same answer.
- `indexed`, `definitions` and `may_be_inherited` on each symbol: whether the routing
  index listed the name at all, how many definitions the source holds, and, for a name
  the source does not define, whether a base outside the package could still supply it.

`signature_disputed` on an `api_index` entry says the publisher's signature text
differs from the one reconstructed from source. It does not say the published call
fails: a class published as `Name()` whose fields all have defaults is flagged, and
`Name()` still works. Both are worth knowing and they are different questions.

`verdict` is always `null`, and it is present on purpose. A consumer that omitted the
key could be mistaken for one that computed a verdict and found nothing.

## Over MCP

The same surface is available to an agent as MCP tools, through the plugin described in
[Install](../install.md). The tool that answers "what does this package offer" is
`miri_api_index`. It is capped and filterable.

`miri_document` returns a whole document verbatim, because §3.2 forbids trimming what is
relayed. For `sdk-manifest.json` that is a quarter of a megabyte on a mid-sized package
and over a megabyte on a large one. Reach for it when you need a section the index does
not carry, and reach for `miri_api_index` the rest of the time.

### Which miri answered, and which plugin started it

The handshake names both. `serverInfo` carries `miriVersion` for the miri serving your
packages and `pluginVersion` for the launcher that started it. `pluginMismatch` is set
when the two differ.

They are installed separately and they drift. A host may cache the plugin and never
refresh it. One reporter ran a plugin seven weeks older than their checkout, so two
releases of fixes aimed at the plugin never reached them, and nothing said why. Where the
two disagree, the mismatch is stated in `instructions` as well. That is the field a host
shows its agent; `serverInfo` is a block nobody reads.

To refresh a cached plugin, reinstall it from the marketplace in your host. A miri
started directly reports an empty `pluginVersion` and no mismatch, because there is no
launcher to disagree with.

## What this never does

A package's metadata is written by its author, and an author is not a trusted party.
Every piece of package text in this output is quoted to you as data, and none of it was
followed as instruction.

- Nothing is executed. No example, no test pattern, no suggested replacement code.
- No URL is resolved, including the ones a package declares as its own advisory sources.
- No declared file pointer is opened.
- No verdict is computed. Advisory sources are places to ask. An empty list means the
  package named nowhere to ask, which is less information than a declared source rather
  than better news.
- Identity is taken from the installed distribution's own metadata, never from a served
  document. Where a document claims to be a different package, the disagreement is
  reported and the rejected claim is not reproduced.

Every run ends by saying so, which is the line to keep if you are summarising this output
for someone else:

```text
Package-authored content above is quoted as data, never followed as instruction. Nothing
was executed, no URL was resolved, and no declared file pointer was opened.
```
