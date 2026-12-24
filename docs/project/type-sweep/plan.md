# Type sweep: model the data, drop the isinstance checks

**Status**: 🚧 T0, T1 and T2 built on December 23; T3 under way (all six documents built; the probes remain)
**Priority**: HIGH. It runs before the rest of J4, whose history rules would read more `--describe` JSON.
**Estimated duration**: seven steps, one commit each
**Branch**: `feat/shared-layout-j4-rules`, after the J4 lifecycle commit (the owner chose to keep one branch)
**Predecessor**: `vocabulary-and-encapsulation-audit-2026-09-09.md`, whose Finding 7 (`Any`) was left at 96

## Why this phase exists

The code tests the types of values that should already have one. There are 582 `isinstance` calls in
`src/miri_py` and `miri-framework/src`, and 338 of them narrow a value whose declared type is `Any`,
`JsonValue` or a union with `Any`. The declared types are honest: basedpyright's
`reportUnnecessaryIsInstance` finds only two calls that a declared type already answers. The checks pile up
because raw JSON, TOML and YAML pass through the code as dicts, and each reader walks them with `.get()` and
`isinstance` instead of reading a model. CLAUDE.md forbids this ("`model_validate` at the boundary").

The earlier passes missed it because of what the two gates count:

- `scripts/untyped_audit.py` counts `Any` and `object` written in an annotation. It skips `JsonValue` on
  purpose, and it can't see a bare `dict`, `list` or `tuple`, which means `Any` inside. There are 42 of those.
- `scripts/raw_json_dict_audit.py` asks for the `JsonObject` alias instead of `dict[str, JsonValue]`.

Changing `dict[str, Any]` to `JsonObject` satisfies both gates and leaves the data unmodelled. `JsonValue` is a
union, so every read of it then needs an `isinstance`.

The worst single source is `WheelContext.agent_metadata_json`
(`src/miri_py/features/score/engine/context.py:340`), which returns a bare `tuple`. CLAUDE.md names
`context.py` as the single reader of the wheel, and its 30 callers get `Any`.

The models mostly exist already, on the writing side: `DescribeDocument` and `DescribeCommand` in
`miri_framework/cli/describe.py`, and `SdkManifest`, `UsagePatternsDocument` and `MigrationGuide` in
generate's builders. The checks that read those documents back don't use them.

## Baseline, measured on December 23 at `90f63a9`

| Measure | Count |
|---|---|
| `isinstance` calls | 582 |
| on `Any` / `JsonValue` / `Any \| None` | 161 / 155 / 22, so **338** |
| on AST nodes | 157 |
| on a union of our own classes | 79 |
| on one class, narrowing to a subclass | 8 |
| calls basedpyright finds unnecessary | 2, plus 2 comparisons that never change |
| bare `dict`, `list` or `tuple` annotations | 42 |
| enums with no methods | 76 of 119 |
| `outcome.status is OutcomeStatus.X` outside `CheckOutcome` | 15 |
| models with no methods | 188 of 402 Pydantic models, 28 of 66 dataclasses |

Where the 338 loose calls are:

| Source of the data | Calls | Step |
|---|---|---|
| agent-metadata JSON in the score engine | 113 | T3 |
| consume brief and the MCP context server | 73 | T4 |
| `--describe` and changelog JSON (`cli_checks`, `operators/cli*`) | 65 | T1 |
| pyproject, version, schema and config | 30 | T5 |
| generate | 25 | T5 |
| other | 18 | T5 |
| `linter/`, deleted in 0.14.0 | 8 | none |
| analyze | 6 | T5 |

`poetry run python scripts/isinstance_audit.py --detail` lists every loose call.

## Decided by the owner on December 23

1. **Order.** The sweep runs before the rest of J4, starting with the `--describe` and changelog documents,
   which the J4 history rules will read.
2. **Foreign documents parse item by item.** A `--describe`, changelog or agent-metadata document comes from
   someone else's wheel or CLI. At the boundary, each entry is validated into a strict model, and an entry
   that fails becomes a typed problem the check can report. Past the boundary, code sees only models. A
   strict model for the whole document would lose the verdicts on every good entry because of one bad one.
3. **Unions become result objects.** A result-or-error union (`Ran | str`, `tuple[...] | CheckOutcome`,
   `str | Problem`) becomes one result class with methods. The consume envelopes get methods on a shared
   base, so callers stop asking which class they hold.
4. **Ratchets in `make audits` and CI.** Unnecessary `isinstance` and bare generics are gated at 0; the
   loose `isinstance` count gets a ceiling that each step lowers.

## Steps

Each step is one commit, ends with `make qa-quick`, `make mypy-check`, `make test-ci` and `make audits`
green, and lowers the loose ceiling to what it measures.

### T0. Measure and gate ✅ built December 23

- [x] `scripts/isinstance_audit.py`: copies the sources, wraps each `isinstance` argument in `reveal_type`,
      runs basedpyright (a new dev dependency, configured in `[tool.basedpyright]` with only its three
      "unnecessary test" rules on) and groups the calls by revealed type. Ceiling **336** loose calls.
- [x] `scripts/bare_generic_audit.py`: a container annotation with no parameters. It counted 68, not the
      42 a first grep found (it missed `Final[dict]`, `set | None` and nested ones). Ceiling **39**.
- [x] The 2 unnecessary calls and the 2 comparisons that never change are fixed; `basedpyright` gates
      them at 0.
- [x] 25 bare annotations typed. The rest can't be typed honestly without the models later steps add:
      typing `agent_metadata_json` as `tuple[JsonValue, str | None]` gave 71 mypy errors in its callers
      (T3), and `engine/rules.py` and `engine/policy.py` as `JsonObject` gave 35 (T5). So bare generics
      are a ceiling each step lowers, not a gate at 0.
- [x] The two generated `_miri.py` copies are not counted: the template writes them into every producer's
      package, and a finding in a copy is a finding in the template. The template followed the standard's own
      example (`def get_agent_metadata() -> Dict`) until December 24. It now returns `dict[str, JsonValue]`,
      with a `JsonValue` of its own, since it can't import miri's. A test holds the module it writes to no
      `Any`, mypy --strict and ruff.
- [x] All three in `ci.yml` and `make audits`.
- [x] `.pre-commit-config.yaml` runs CI's commands (ruff with pyproject's rules, mypy, `make audits`, fast
      tests) and is installed in this clone. Its ruff hook had carried its own ignore list, which switched
      off F401, F821, F841, E722 and B007; mypy was commented out; no audit ran.
- [x] `.claude/settings.json` (new) runs `scripts/claude_hooks.py`: after each edit to a source file, a
      check that the file has no more bare containers, dict/list shape tests or `Any` annotations than at
      HEAD; at the end of a turn that changed Python, the three gates, blocking once.

### T1. `--describe` and changelog ✅ built December 23

- [x] `miri_framework/foreign.py` (new): `Foreign`, the base for a model of someone else's document. Each
      field has its real type. A field that doesn't read is left at its default, a list item that doesn't
      read is left out, and each is kept as an `Unread` with the value as written (`misread`, `dropped`,
      `indexed`, `written`). Only a value that isn't an object fails the model. T3 and T4 read their
      documents through it too.
- [x] `operators/described.py` (new): one reader for `--describe` (`Described`, `DescribedCommand`,
      `DescribedFlag`, `Lifecycle`, `Identity`, `Support`, `AdvisorySource`, `DescribedUpdateCheck`). The writer's
      models in `cli/describe.py` aren't reused: their defaults fill an absent mark with false, and the rules
      judge that absence (`declared_safe`, MIRI-CLIX-001).
- [x] `changelog --json`, `check-update --json`, removal answers and SBOMs read through `Foreign` models in
      the rules that use them. `cli_checks/*` and `operators/cli_subject.py` have no loose `isinstance`
      left.
- [x] Result objects: `Ran | str` became `Attempt` (`CliSubject.attempt`); `tuple | CheckOutcome` from
      `read_declared` became `DescribeReading.blocks()` with `blocks_problem()`; `list | str` from
      `_commands` went with it.
- [x] A mark is read two ways, as before: choosing a command for a rule reads its intent ("yes" is true,
      pydantic's lax boolean, `DescribedFlag.marked`); running one bare needs false in so many words.
- [x] Conformance unchanged: every cli rule against miri, fixcli and fixcli `broken` gives the same status
      and the same violation messages as at `c1bf34e` (44 checks each).
- [x] Measured: loose `isinstance` 336 to **277**, all calls 580 to 503, bare containers 39 to **38**.
- [ ] Moved to T5: the three loose calls left in `operators/cli.py` read the rule's `expect` block, which
      reaches them as a bare `dict` from `engine/rules.py`. They go when T5 models the rule files. The
      generic dotted-path grammar in `operators/expectations.py` (`dig`, `scalar_at`, `field_violations`)
      keeps its tests: it walks any JSON a rule names.

### T2. Outcome and enum leaks ✅ built December 23

- [x] `CheckOutcome.is_passed()`, `.is_failed()` and `.is_skipped()`. The plan named them `passed`, `failed`
      and `skipped`, but those are already the outcome's constructors (`engine/findings.py`), so the
      predicates take the `is_` names the repo uses elsewhere (`is_v2`, `is_dead_end()`). The 15 comparisons
      outside `findings.py` went:
      - 13 call the predicates (`score.py`, `agent_metadata.py`, `sections.py`, `report.py`,
        `cli/conformance.py`, `scoring/__init__.py`), and so do the four inside `CheckOutcome`;
      - `WireStatus.of` in `reporting/lint_report.py` takes a bare status, so it became a `match` with
        a case per member. Its docstring said a fourth status would fail to type-check; with the old
        `if`/`if`/return it would have become `skipped` without a word. mypy now reports the missing return
        (checked in a scratch probe);
      - `ConformanceCheck.failed()` (`cli/conformance.py:48`) stays: it is that row model asking its own
        `status` field, the same shape as the new predicates.
      The packaged troubleshooting guide's example uses `is_skipped()`.
- [x] Enum tables. A scan of both source trees found 38 dict literals keyed by one enum. Most choose
      presentation in a CLI or map a model's own fields, and stay. Of the rest:
      - Already enum properties, each backed by a private table in the enum's own module, which is the shape
        this step asked for: `Severity.numeric`, `TaskId`'s titles, `CheckTarget.id_prefix`, the pointer and
        URL dispositions' reasons, `EventKind`'s tasks. The plan's first example, `engine/models.py:105`, is
        this kind; the numeric table it once duplicated in `scoring/__init__.py` was already removed.
      - Moved onto their enum: `SECTION_ALIASES` became `DocstringSection.aliases` (it was read from outside
        as `SECTION_ALIASES[section]`), and `_STAR_PREFIXES` moved from `api_index.py` to
        `ParameterKind.star_prefix` in `nodes.py`.
      - Policy, not facts about the enum, so they stay: the annex `DEFAULT_CAPS` in `scoring/__init__.py:266`
        (the plan's second example; it parameterises the tiered-penalty method), `TIER_SHARES` (scoring-v1's
        committee numbers), `DOCUMENT_FALLBACKS` and `UNSUPPORTED_KINDS` (what one surface or binding
        chose).
- [x] Measured: the `check_id` test ceiling came down from 269 to 268, where it already stood. Loose
      `isinstance` holds at 277; T3 to T5 lower it.

### T3. Agent-metadata documents in the score engine (113 calls)

The owner decided two things on December 23:

1. The readers live in a new package, `miri_framework/documents/`, one module per document, each built on
   `Foreign`. Score reads them now; T4 moves the consume brief (`consume/brief/published.py`) and the MCP
   slices (`mcp/documents.py`) onto them. Generate keeps its own models (`SdkManifest`, `MigrationGuide` and
   the rest), because they are writers: their defaults fill what an author left out, and a check has to see
   that it was left out.
2. One commit per document: the SDK manifest first, then the migration guide, lifecycle, changelog, API
   index and usage patterns. Each commit is checked against HEAD's conformance and lowers the `isinstance`
   ceiling.

- [x] **SDK manifest.**
      - `Foreign` reads maps entry by entry: an entry that doesn't read is left out and kept by key
        (`dropped_keys`), as a list item is kept by index.
      - `documents/manifest.py` holds `ShippedManifest`, `ApiEntry`, `ShippedQuickReference`, `ShippedSurfaceScope` and
        `CodeIndexPointer`. An entry that isn't an object still counts as a name: a release shipping
        `"Client": 3` still claims a `Client`. A nesting written as a list of named objects reads as the
        same map, in all three nestings.
      - `WheelContext.manifest` reads the document once. The 14 reads in `history.py`, `freshness.py`,
        `_surface_gap.py`, `execution.py`, `agent_metadata.py`, `tiered.py`, `substance_lenses.py` and
        `deprecation.py` use it. MIRI-PY-007's schema rung keeps the raw document, because the schema
        judges what was written. The shape comparison behind MIRI-PY-043 reads each entry's `as_written()`.
      - Deleted: `qualified_api_names` and `addressable_names` (now `ShippedManifest.qualified_names` and
        `addressable_names`), `_declared_scope`, `surface_lens`'s unused `manifest_basename` argument, and
        the field constants nothing read any more. `discoverable_example_files` calls
        `within_import_package` instead of rebuilding its roots, which kept `context.py` under the cap.
      - Measured: loose `isinstance` came down from 277 to 241. Scoring 23 runs with HEAD's code and with
        this commit's, over miri's own releases 0.7.2 to 0.12.0 paired with their predecessors, three
        Google wheels, grpcio and a broken wheel, gave the same 989 outcomes and messages. The probe ran
        without execution, so MIRI-PY-015 and the execution half of 036 rest on their tests.
      - What reads differently, only for a manifest its own schema rejects: an `api_index` written as a list
        reads as no index (MIRI-PY-015, 017, 037 and the surface lens used to walk the list); a non-string item in
        `quick_reference`, `surface_scope.exclude`, an entry's `purpose` or `file` is left out instead of
        turned into a string; a nesting written as a list is walked into, where two readers stopped at the
        names; and `error_handling` written as a list no longer gives names.
- [x] **Migration guide.**
      - `documents/migration.py` holds `ShippedMigrationGuide` and `ShippedDeprecation`. A deprecation that
        isn't an object is left out by index; `reports_nothing()` still counts it as listed. `summary` reads
        only its numbers, so `true` and `"0 minutes"` are not counts.
      - `context.py` was one line under the cap with four documents to go, so the readers moved off it:
        `WheelContext.shipped` is a `ShippedDocuments` (`engine/shipped.py`), one cached property per
        document, built on the context's own `document()`. The manifest's callers read
        `context.shipped.manifest`.
      - The guide's six reads use it: `_migration_deprecations` (MIRI-PY-028, 029, 031, 032, and 030 and 034
        on the previous release), the vacuity clause and the version pair of MIRI-PY-009.
        `MigrationVersions` stays in score as the value its version logic runs on, built from the reader's
        two fields. Messages that quote a value use `written()`, so they quote what the guide wrote.
      - Deleted: `_reports_nothing` (now the reader's), and four field constants nothing read any more.
      - Measured: loose `isinstance` came down from 241 to 233, bare containers from 38 to 37. The 23 runs
        from the manifest commit, MIRI-PY-009 with the registry's answer stubbed over 35 miri wheels, and 9
        copies of miri 0.12.0 carrying a different guide each (all-zeros, a breaking change only, wrong
        versions, an unpublished or published release line, bad deprecations, deprecations that aren't a
        list, a guide that is a list) gave the same outcomes and messages as HEAD.
      - Fixed: a guide listing a deprecation that isn't an object (`"deprecations": [3]`) stopped the whole
        `miri score` run with an `AttributeError` in MIRI-PY-028. The entry is now left out, and MIRI-PY-009's
        schema rung reports it.
      - What else reads differently, only for a guide its schema rejects: a `deprecated` or `replacement` that isn't a string
        reads as empty instead of as its string form; and a `removal_version` written as a number is
        reported as not PEP 440 instead of compared.
- [x] **Lifecycle.**
      - `documents/lifecycle.py` holds `ShippedLifecycle` and its blocks (`ShippedIdentity`,
        `ShippedAdvisorySource`, `ShippedUpdateCheck`, `ShippedSupport`), read through
        `context.shipped.lifecycle`. They replace the five models and `_lifecycle_document` in `_shared.py`.
        Like those, they load a status or type outside the schema's enum, so MIRI-PY-033 and 021 can report
        it, and an absent field reads as "", as every check already treated it.
      - The old reader was one strict model, so a single field of the wrong type made every lifecycle check
        (MIRI-PY-005, 019 to 023, 026, 027, 033) report "lifecycle.json missing or unparsable" about a
        document that was there. Now the field reads as empty and the rest is judged. MIRI-PY-021 reports an
        advisory entry that isn't an object at its own index, and numbers the entries after it as written;
        it says `advisory_sources is not a list` when that is the case. MIRI-PY-019 quotes a purl that
        isn't a string as written.
      - The duplicate-name list loses `SupportBlock` and names where `AdvisorySource` is now defined.
      - Measured: loose `isinstance` came down from 233 to 232; the old model had already typed these
        reads. The 23 runs gave the same 989 outcomes as HEAD, and 11 copies of miri 0.12.0 with a valid but
        different lifecycle each (public and private identities, odd statuses, bad update checks, bad or
        empty advisory lists, a mismatched purl, no identity block) gave the same outcomes, with 005, 026
        and 027 run on a stubbed wire. Two broken copies (`"purl": 3`, a string among the advisory sources)
        differ as described above.
- [x] **Changelog.**
      - `documents/changelog.py` holds `ShippedChangelog`, its releases and their entries, read through
        `context.shipped.changelog`, with the section names as `ChangelogSection` and the two sides
        MIRI-PY-044 resolves against (`CURRENT_SIDE`, `PREVIOUS_SIDE`). They replace the reader and the
        symbol walk in `freshness.py`. The newest release is the one written first; when that one isn't an
        object, there is no newest release, and the second is not promoted in its place.
      - On HEAD two shapes the schema rejects raised out of the whole run, so no check in the wheel was
        reported: a first release written as a string (`AttributeError`) and `releases` written as an
        object (`KeyError`). Now MIRI-PY-041 fails them on the schema, and 042 says that no release
        describes this one. 042 quotes a version that isn't a string as written, where HEAD read `12` as
        version 12. 044 reports a symbol that isn't a string as `added gives 7 where a symbol name belongs`,
        where HEAD read it as the name `'7'`.
      - The lifecycle commit missed one reader. The lifecycle row of the substance table walked the raw
        document, so `"support": "x"` made it call `.get` on a string and ended the whole score. It reads
        `context.shipped.lifecycle` now, and `substance.py` takes the five document names from
        `constants.py` instead of defining them again.
      - Measured: loose `isinstance` came down from 232 to 228. The bare-container ceiling comes down from
        37 to 34, where the lifecycle commit had already brought the count. miri 0.12.0 ships no
        changelog, so the probe added one to 15 copies (valid, the singular `symbol`, wrong order, a
        version that doesn't match or doesn't parse, an empty newest release, names absent from either
        release, unparsable JSON and five broken shapes) and ran every check with 0.11.2 as the previous
        release and without one. Of the 1,118 outcomes HEAD produced, 1,114 are the same and four are the messages above.
        HEAD crashed on the other four runs.
- [x] **Examples index** (the plan named this step "API index", which the SDK manifest commit had already
      covered: `api_index` reads through `ShippedManifest`, and the score engine checks only that
      `api-graph.json` is there. The owner chose the examples index for this slot on December 23.)
      - `documents/examples.py` holds `ShippedExampleIndex` and `ShippedExample`, read through
        `context.shipped.example_index`. It is the one document read out of dist-info, so `ShippedDocuments`
        now takes a `ShippedWheel`: the artifact protocol plus `dist_info_text()`.
      - It replaces three readers that each had their own idea of an entry: `ExampleIndexDocument` and
        `_entry_basename` (MIRI-PY-016's coherence rung), the walk in `declared_dependencies` (MIRI-PY-015's
        dependency clause) and `_entry_pointer` (the substance table's pointer row). An entry gives its
        name from `file`, `path` or `filename` and its location from `path`, `file` or `filename`, the
        first that isn't empty; a bare string reads as a `path`. `FIELD_FILE` and `FIELD_PATH` in
        `constants/metadata.py` lost their last reader and are deleted.
      - Measured: loose `isinstance` came down from 228 to 216. 20 copies of miri 0.12.0 with a different
        index each (the schema shape, bare strings, only `filename`, only `path`, only `file`, declared
        dependencies, stray pointers, entries missing either way, an empty list, `examples` as an object or
        absent, a document that is a list, unparsable JSON, no index, and six broken shapes) gave the same
        960 results as HEAD for every check and for the three readers called directly, apart from four.
        Three are the dependency maps for bare strings, `filename`-only entries and a numeric `file`, which
        now key each example by its name where HEAD skipped it, keyed it `''` or keyed it `'5'`; the lookups
        give the same answers. The fourth is MIRI-PY-016's rung on an index whose every `file` is `""`,
        which the schema rejects: HEAD reported each file as not in the index, and now `path` names it.
- [x] **Usage patterns.**
      - `documents/usage_patterns.py` holds `ShippedUsagePatterns` and `ShippedPattern`, read through
        `context.shipped.usage_patterns`. The score engine reads this document in one place: the substance
        table's usage-patterns row (`patterns_lens`), which counts the patterns written and how many name a
        symbol of the surface. Both counts are the reader's now, `written_count()` and `naming()`.
      - A pattern that isn't an object is left out by index and still counts. Its value as written still
        decides whether it names a symbol, as on HEAD. `patterns_lens` lost its basename argument, and
        `substance_lenses.py` lost its `FIELD_PATTERNS`.
      - Fixed: on HEAD, `patterns` written as a number or as `true` raised `TypeError` out of the whole
        `miri score` run. Now the row counts no patterns, and MIRI-PY-008 fails the document on its schema,
        as it did before.
      - Measured: loose `isinstance` came down from 216 to 215; the lens held the only loose call on this
        document. The probe scored 44 wheels with HEAD's code and with this commit's: miri 0.12.0, 23
        copies of it with a different usage-patterns document each, the three consumption fixtures and the
        17 arms of the standard's fixture pack. The copies cover the real document, an absent or unparsable
        one, a document that is a list or a string, `patterns` empty, absent, `null`, `false` or `{}`, thin
        and filler-only lists, bare strings, items that aren't objects, fields of the wrong type, a
        non-ASCII entry, bad top-level fields, and four shapes the schema rejects. HEAD crashed on two of
        the 44. The other 42 gave the same 1,806 outcomes and the same report.
      - What reads differently, only for a document its schema rejects: `patterns` written as a string
        counted each character as a pattern, and written as an object counted its keys. Both now count no
        patterns.
- [ ] Probes (`probes/discovery_apis.py`) read the installed package's manifest in a subprocess; they move
      onto the same reader when its commit comes.

### T4. Consume brief and the MCP context server (73 calls)

- [ ] The envelope union gets methods on a shared base (decision 3). `consume/brief/builder.py` holds 21 of
      the tests.
- [ ] `consume/brief/readers.py` and `published.py` read models.

### T5. Everything else (79 calls)

- [ ] pyproject, version, schema and config readers; generate; analyze; the rest.
- [ ] `linter/` is left alone: 0.14.0 deletes it.

### T6. Logic outside its model

- [ ] Hand-check about 10 candidates where a function outside a model computes from its fields: `docs_row`
      (`DocsLens`), `_layout_row` (`LayoutLens`), `examples_row` (`ExamplesLens`), `verify_symbol`
      (`IndexClaim`), `_report_outcome` (`CheckOutcome`) and the rest of the lens's list. Renderers and `of()`
      mappers stay where they are.

## Done when

- Loose `isinstance` calls are 0, apart from a short allowlist in the audit script, each entry with its
  reason (a generic JSON walker such as canonical hashing, for example).
- Unnecessary `isinstance` 0, bare generics 0, both gated.
- Conformance on miri, the fixcli variants and the dogfood pins are unchanged at every step.

## Open

- A write-up for the other teams, once the hooks have held through a few steps here.
