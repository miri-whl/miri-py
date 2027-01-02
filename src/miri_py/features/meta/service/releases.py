"""The release history from 0.14.0 on, joined to the releases before it."""

from __future__ import annotations

from typing import Final

from miri_framework.cli.distribution import Release, SchemaVersionChange

from .early_releases import EARLY_RELEASES

# The authoritative release history, newest last. Surfaces named here are
# CLI commands/flags; schema bumps and exit-code changes belong here too.
RELEASES: Final[tuple[Release, ...]] = (
    *EARLY_RELEASES,
    Release(
        version="0.14.0",
        added=[
            "conformance --subject runs the cli family against another "
            "program, given as one command line. A rule picks the commands "
            "it calls from that program's --describe: a command marked "
            "mutating runs only with --help, and a read-only one may also "
            "get an option no CLI has, which its parser refuses before doing "
            "any work",
            "conformance --declarations names the subject's miri-cli.json, "
            "and --subject alone reads the one in the current folder: the "
            "error codes the program adds to the standard's five, and the "
            "surfaces it removed. The file's JSON Schema ships as "
            "miri_framework/operators/miri-cli-v1.json, and miri ships its "
            "own miri-cli.json",
            "the conformance report's subject field: the command line "
            "judged, or null when miri judges itself. A check whose "
            "condition does not apply, such as removed surfaces when none "
            "is declared, counts as covered, and the summary shows how many",
            "analyze-code --dry-run lists the tools a run would use, and "
            "which of them run the project's own build code, and runs "
            "nothing",
            "serve's plan_analyze_code tool: analyze_code runs project code "
            "(pyroma builds the source folder), so it now needs that plan "
            "tool's confirm token like the other gated tools",
            "each release attaches a CycloneDX SBOM of what the wheel "
            "installs (miri_py-<version>.cdx.json) and osv-advisories.zip, "
            "an OSV archive of miri's own advisories; SHA256SUMS covers both",
            '[tool.miri.lifecycle] artifact_kind = "tool" marks a wheel '
            "that ships no import API; generate writes it to "
            "lifecycle.json, and score excludes such a wheel from the five "
            "checks the standard says judge a library (the sdk manifest, "
            "usage patterns, the quickstart, runnable examples and the "
            "discovery API), naming the reason. A wheel that declares "
            "nothing is a "
            "library",
            "a declared purl may carry {version}, which generate replaces "
            "with the release version, so the purl is written once",
            "conformance judges the cli family's first extension check "
            "(SHOULD): every command in a describe-v2 document says whether "
            "it calls a model. A describe-v1 document is excluded from it",
            "conformance --previous FILE takes the previous release's saved "
            "--describe, and the checks that compare releases run only with "
            "it; without it they are forfeited as "
            "previous_release_unavailable",
            "conformance --network lets the judge reach the network itself; "
            "without it the checks that need it are forfeited as "
            "network_unavailable. serve's conformance tool takes both, and "
            "is marked open-world",
            "each outcome in the conformance report carries skip_reason, so "
            "a skipped check says whether it has no rule yet, needs "
            "--previous or --network, or does not apply",
            "--describe is describe-v2 (schema_version 2). Each command says "
            "whether it reaches off the machine (open_world: check-update, "
            "build, analyze-code, serve and conformance do), whether it "
            "calls a language model (uses_model, false on every command), "
            "and which error codes it can raise; the --network flag is "
            "marked open_world",
            "conformance judges three more identity checks: a deprecated or "
            "end-of-life CLI names its successor, a private CLI declares an "
            "advisory source besides public OSV, and a CLI distributed from "
            "its repository (pkg:generic with repository_url) carries its "
            "module list or names an SBOM for the release. With --network "
            "the judge fetches that SBOM and checks that it is CycloneDX or "
            "SPDX for the release; a token from GH_TOKEN or GITHUB_TOKEN "
            "goes to api.github.com only. A 404 the judge can't trust, such "
            "as GitHub's to a request without a token, forfeits the check",
            "conformance judges three more update checks. Behind the network "
            "trap, check-update --json must exit 0 with update_available "
            "null; a definite answer the trap saw no request for is a "
            "forfeit, since the client may have bypassed the proxy. No "
            "command declared safe may reach the update host or print update "
            "text when run bare. With --network, the judge asks the "
            "authoritative advisory sources itself, and a record covering the "
            "running version must make urgency security and be listed",
            "conformance judges the four lifecycle checks, which had no rule. "
            "Each surface changelog --json deprecates, and --describe still "
            "declares, must carry a lifecycle block saying deprecated. Each "
            "such block needs deprecated_since, and removed_in or a "
            "replacement. Each replacement, and each command a removal error "
            "suggests in backticks, must name a live surface in --describe. "
            "Each deprecated surface, run with --json bare or with its "
            "--dry-run, must warn on stderr and keep stdout to one JSON "
            "document; a run that exits non-zero without a warning is not "
            "judged, since it may not have reached the surface",
            "serve --sandbox srt|docker, given with --print-config, prints "
            "the profile the producer server runs under (read the project and "
            "miri's install, write only the project and the temporary "
            "folder, the judge and the install read-only, and the network by "
            "command) in that runtime's form, with the client config that "
            "starts the server inside it",
            "conformance --profile core runs and counts only the cli checks "
            "the standard names Miri Core (001 to 024 and 039 to 043), and "
            "grades conforming, non-conforming or undetermined, with no "
            "band. The report states its profile",
            "conformance --fail-on-undetermined exits 1 when the grade is "
            "undetermined, so the exit code alone can carry a gate",
            "the conformance report's accepted_codes: the subject's own error "
            "codes the run accepted, read from a describe-v2 document or "
            "from miri-cli.json, with that file's path",
            "conformance judges the history checks with --previous: "
            "changelog --since the previous release names each surface added, "
            "removed or deprecated since and any schema_version bump; a "
            "removed surface was deprecated in the previous release, at "
            "least one minor release before, and in an earlier changelog "
            "entry; and each deprecated surface is in the deprecated list of "
            "the release its deprecated_since names. It also judges that no "
            "command waits for input with stdin closed, running each command "
            "--describe declares safe bare and each that declares --dry-run "
            "with it. A command --describe says calls a model never runs, "
            "not even with --dry-run",
            "changelog --json gives each release schema_version_change "
            "(from and to, or null) and exit_code_changes, the two categories "
            "of the standard's five it lacked",
            "[tool.miri.changelog] source names the changelog a project keeps "
            "in its repository, in the changelog-v1 shape. generate and build "
            "check it, add the build's generated_at and write it to the "
            "wheel's agent-metadata/changelog.json. Releases newer than the "
            "version being built are left out, and a version with no entry "
            "stops the run before anything is written",
            "miri's own wheel ships changelog.json",
        ],
        schema_version_change=SchemaVersionChange(before="1", after="2"),
        changed=[
            "errors use the standard's code where one of its five covers "
            "the failure: USAGE_ERROR and INVALID_PACKAGE_PATH are published "
            "as VALIDATION, EXECUTE_NOT_CONFIRMED as CONFIRMATION_REQUIRED, "
            "SURFACE_REMOVED as FLAG_REMOVED, and BUSY and "
            "UPDATE_CHECK_UNAVAILABLE as TRANSIENT. Each envelope carries "
            "the old name as legacy_code, which the next minor release "
            "drops",
            "a malformed trigger event fails with VALIDATION; "
            "VALIDATION_ERROR now means only that a project failed its gate "
            "or the validator failed",
            "changelog --since refuses a value that is not a version with "
            "VALIDATION; it compared the value as text and answered ok: true",
            "a usage error under --json leaves only the error envelope on stdout",
            "score reads the components inside an SBOM's components, so a "
            "bundled library listed only there counts as covered; the "
            "check that a wheel with binaries ships an SBOM failed it",
            "score skips a TEMPLATES.json entry whose file isn't a string; "
            "one such entry made the templates check ignore the whole index "
            "and report every shipped template as missing from it",
            "score reads a TEMPLATES.json whose templates are keyed by id, "
            "the form the standard gives; it read only a list, and reported "
            "every template of a conforming index as missing from it",
            "consume passes over an advisory source whose url isn't text; it "
            "stopped with a validation error",
            "score reports a lifecycle.json that is valid JSON but not an "
            "object as invalid; it stopped with an error",
            "a [tool.miri] value of the wrong type is refused with the "
            "table, the key and the type it must have. The message was the "
            "validation library's own report, and init stopped with an error",
            "validate prints the table's name in a message such as Missing "
            "required field in [tool.miri]; the terminal dropped it",
            "init refuses a project whose only MIRI table is one such as "
            "[tool.miri.lifecycle], as it does [tool.miri], unless given "
            "--force; it deleted that table. With --force it also replaces "
            "[[tool.miri...]] arrays, and keeps a table such as "
            "[tool.miriam]. validate reads such a project; it said it had "
            "no MIRI configuration",
            "MiriValidator.validate_schemas, and "
            "validate_command(schemas_only=True), pass a project whose "
            "documents match their schemas; they listed the result's own "
            "fields as errors, so every project failed",
            "consume reports metadata that isn't UTF-8 as "
            "METADATA_UNREADABLE; it stopped with an error",
            "consume, given the name a package is installed under, such as "
            "miri-py, suggests the import name, miri_py; it said to confirm "
            "that the package is installed",
            "conformance reports an MCP answer that isn't an object, or tool "
            "text that isn't a string, as a violation; it stopped with an "
            "error",
            "score and build warn that a change is between two builds of one "
            "version, or runs backwards, when the previous release is not an "
            "older one; the warning said the checks would report no change",
            "a gated serve tool called without a confirm token is refused "
            "with CONFIRMATION_REQUIRED, naming its plan tool; the call "
            "failed MCP's argument validation",
            "serve refuses a plan that would write into an installed "
            "package, a virtual environment, or miri's own rules, scoring "
            "code, schemas or miri.yaml, even when the project served is "
            "miri itself",
            "--describe marks analyze-code destructive, since it runs the "
            "project's build code, and conformance's --subject flag, since "
            "it starts another program; conformance still writes nothing",
            "miri.yaml pins the standard's checks package by commit and "
            "content digest, and the engine refuses any other package; the "
            "package's own digest does not cover its manifest",
            "--describe names the channel miri is on: identity.purl is "
            "pkg:generic with the repository's URL, distribution is private, "
            "identity.sbom names the release's SBOM, and the authoritative "
            "advisory source is the release's osv-advisories.zip. OSV's PyPI "
            "feed stays, for miri's dependencies only. It said pkg:pypi and "
            "open-source, where miri has never been",
            "check-update reads the latest release from GitHub's API with a "
            "token from GH_TOKEN or GITHUB_TOKEN, sent to api.github.com "
            "only, and the advisories from that release's archive. It read "
            "PyPI, which answered 404, so update_available was always null",
            "the cli family's rules no longer call commands only miri has, "
            "so another CLI can pass them. The check that --describe marks "
            "commands mutating read the destructive marks before, and now "
            "reads the mutating ones",
            "miri judges against standard 0.10.0 (checks package "
            "miri_standard_checks-0.10.0, commit 8dadecc), and "
            "upgrade-metadata targets 0.10.0",
            "the purl check accepts pkg:generic with a repository_url "
            "qualifier and fails pkg:generic without one; the registry "
            "check asks no project page of a pkg:generic package; the "
            "update-check check accepts a vcs-tags update check, and fails "
            "one that names a different channel from the purl",
            "miri's own lifecycle.json names the channel --describe already "
            "did: pkg:generic with the repository's URL, private "
            "distribution, and a vcs-tags update check on GitHub's releases",
            "a purl with qualifiers is read as a purl: generate and the "
            "purl check matched it with a regular expression that took "
            "?repository_url=... as part of the version",
            "an osv-local advisory source is written without an empty "
            "ecosystem field",
            "the teaching-error check for removed surfaces follows the "
            "standard: it finds them by diffing the previous release's "
            "--describe against the current one, adds the ones miri-cli.json "
            "lists, and is forfeited without --previous. It ran from "
            "miri-cli.json alone",
            "a cli check with no rule yet is reported as not_implemented; it "
            "said execution_disabled, which no flag recovers",
            "miri's miri-cli.json lists only the surfaces miri removed; the "
            "error codes moved to --describe, where the judge reads a "
            "describe-v2 subject's codes",
            "serve's open-world hint comes from the sets --describe "
            "publishes, so the build and analyze_code tools, whose commands "
            "reach the package index, are marked open-world",
            "the support check validates the block against the standard's "
            "support shape, describe-v2's for a v2 document and "
            "lifecycle-v1's for v1; it checked the status alone",
            "the advisory-sources check judges each entry's type, url and "
            "ecosystem; that one source covers the tool itself, or that "
            "advisory_coverage is none and a security policy is named; and "
            "that an authoritative source names the ecosystem the purl is "
            "distributed in. It checked only that the array was not empty",
            "the guarded fetch moved from miri_py.core.http to "
            "miri_framework.http, beside github_token, which replaces "
            "miri_py's release_token, so the cli family's rules fetch through "
            "the same guard as check-update",
            "check-update --json says latest: null when the release manifest "
            "can't be read, as the standard's shape gives it; it said \"\"",
            "the check-update check runs check-update --json and judges its "
            "shape: the five keys, an urgency from the four, and current as "
            "--version says. The changelog check asks changelog --since for "
            "the --previous release, or for the newest release before the "
            "current one, and fails a release outside the bounds or one left "
            "out. Both read --help before",
            "build's help no longer prints colour into a pipe when "
            "GITHUB_ACTIONS, FORCE_COLOR or PY_COLORS is set. build was the "
            "one command on rich-click, which forces a terminal under those "
            "variables, and miri no longer depends on rich-click",
            "each outcome in the conformance report carries its check's "
            "level, and a rule that could not run on the subject (it would "
            "not start, --describe lists no command the rule can use, or it "
            "refused the probe as a usage error) reports error, apart from "
            "failed and skipped. A MUST that errored leaves the grade "
            "undetermined; the report's failed count leaves errors out",
            "the conformance report's format is conformance-preview-3, since "
            "its counts mean something new: failed counts only rules that ran "
            "and did not hold, a rule that could not run counts in neither "
            "covered, passed nor failed, and must_forfeited counts a MUST "
            "that errored as well as one no rule judged. grade, "
            "must_forfeited, failed and profile keep their names through "
            "0.14.0",
            "score's layout findings name the folder a misplaced file is "
            "in. A file directly inside a folder, such as docs/a.md, was "
            "reported as a folder of its own, so a wheel with thirty such "
            "files got thirty lines where it now gets one",
            "load_policy refuses a check policy file that is not valid "
            "YAML, or that holds a value of the wrong shape, with "
            "CheckPolicyError naming the file and the key. It let the "
            "YAML, type or validation error through",
            "miri_py no longer has these names, which nothing in it used. "
            "In core.validation_models, ValidationResult loses add_error, "
            "add_warning, add_suggestion, is_perfect and "
            "validate_compliance_level; append to errors, warnings or "
            "suggestions. In core.version_manager, get_version and "
            "validate_version_consistency go, and VersionManager keeps "
            "the methods of the same names; "
            "VersionManager.update_metadata_files and VersionStamp go "
            "with no replacement",
            "miri_py also loses, unused: constants.validation.FileRule, "
            "ProjectDirectory.holds_no_source, FIELD_GENERATED_AT and "
            "FIELD_MIRI_VERSION in constants.metadata, "
            "deprecation_on_flag and command_deprecations in "
            "core.deprecations, AdvisorySource.location, "
            "SupportBlock.declares_security_policy, "
            "WheelFilename.rendered, FailedAnalysis.location, "
            "ImportsByCategory.all_records, "
            "ParsedDocstring.documents_anything, "
            "PackageVersion.is_parsable, and JsonSchemaDocument's "
            "declared_version, property_named and pattern_of",
            "miri_framework loses, unused: "
            "ConsumptionBrief.skipped_steps, "
            "PointerDisposition.is_confined, RetrievalMode.is_scoped, "
            "Vehicle.is_served, CheckTarget.package_dir, "
            "EventKind.is_required, "
            "DocumentEnvelope.identity_is_disputed, Site.unplaced, "
            "SubstanceMetrics.headline and ScoringMethodInfo.as_document",
            "miri_py also loses names its own code no longer needs: "
            "DIR_EXAMPLES and DIR_TEMPLATES in constants.files (use "
            "ProjectDirectory.EXAMPLES and ProjectDirectory.TEMPLATES), "
            "EXAMPLES_DIR_NAME in features.build.engine, the DETAIL_ "
            "constants of features.build.service (FailureDetails reads and "
            "writes those keys), report_for in "
            "features.analyze.service.report (use ToolReport.from_outcome), "
            "FIELD_COMPLEXITY in features.analyze.service.code_quality, "
            "with_derived_deprecations in the migration builder (use "
            "GuideOnDisk.with_deprecations), the FIELD_ constants of "
            "core.mcp.confirm, and VERSIONS_FIELD and NESTED_SHAPE_FIELDS in "
            "the score checks",
            "an outcome or a violation may carry the id of any check "
            "family, as a check's definition may; the MCP and GEN families "
            "were refused. miri_framework.engine loses CHECK_ID_FIELD, "
            "SCHEMA_KEY_PATTERN and SCHEMA_KEY_PROPERTIES, which read a "
            "schema it no longer ships, and the unused KEY_ARGUMENTS, "
            "KEY_BINDING, KEY_CHECK, KEY_DOCUMENT, KEY_OPERATOR, "
            "KEY_OPERATORS, KEY_REQUIRED, KEY_RULE and KEY_SCHEMA. "
            "miri_framework.constants loses DATA_DIR_NAME and "
            "SCHEMA_FILENAME, which only that schema's reader used",
            "miri_framework also loses names its own code no longer needs: "
            "the KEY_ constants of operators.cli and operators.mcp, seven "
            "KEY_ constants of engine.rules (method, tool, argv, stdin, "
            "expect, command and each), PRIMARY_CLASSES_KEY in mcp.documents, "
            "and in consume.brief the _KEY constants, GUIDE_SECTIONS, "
            "ITEM_TEXT_KEYS, TestDoublesDocument and declared_test_doubles "
            "(use PublishedTestDocument.doubles). In consume.brief, "
            "PATTERN_LEVELS and WARNING_MARKERS move from readers to "
            "published, and CHANGE_SECTIONS and BREAKING_SECTIONS to upgrades",
            "analyze-code reports only the external tools. The row named "
            "miri, from the old linter, is gone from its table, its JSON "
            "and its average, so the average can differ from 0.12.0's for "
            "the same project. The plan --dry-run prints and serve's "
            "plan_analyze_code and analyze_code tools lose include_miri",
            "a flag an earlier release had fails with FLAG_REMOVED, naming "
            "the release and what replaced it, as a removed command does. "
            "An argument with the name of a removed command no longer does: "
            "validate lint, for a folder that isn't there, said the lint "
            "command was removed",
            "removed: miri_py.linter, the old layered linter, with "
            "MIRILinter (deprecated in 0.12.0) and everything else in the "
            "package. Use score_wheel, or miri score, which runs the "
            "standard's checks",
            "removed: the import paths 0.12.0 kept for modules that had moved: "
            "miri_py.cli, miri_py.service, miri_py.mcp, miri_py.parsers, "
            "miri_py.builders, miri_py.linter.checks, "
            "miri_py.linter.integrations and the moved modules of "
            "miri_py.core. Each feature is now in miri_py.features, and what "
            "they share is in miri_py.core and miri_py.app. Run the CLI with "
            "miri or python -m miri_py; python -m miri_py.cli.main no longer "
            "works",
            "removed: the constants only the old linter used: INFO_SUFFIXES, "
            "VERSION_SEPARATOR, MIN_DISTRIBUTION_PARTS, FIELD_API_SURFACE, "
            "FIELD_CLASSES, FIELD_FUNCTIONS and FIELD_CODE in "
            "constants.metadata, MISSING_README, MISSING_LICENSE, "
            "MISSING_PACKAGE_INIT and CRITICAL_ERROR_PHRASES in "
            "constants.validation, EGG_INFO_SUFFIX in constants.files, and "
            "ToolPresence in constants.mappings",
        ],
        removed=[
            "upgrade-metadata (deprecated in 0.12.0) was never implemented; "
            "use generate, which rewrites every metadata document",
            "doctor --fix (deprecated in 0.12.0) never repaired anything; "
            "the doctor report lists each problem with what to do about it",
            "validate --fix-auto (deprecated in 0.12.0) fixed nothing; use "
            "init, which creates the missing scaffold files",
            "analyze-code --include-miri (deprecated in 0.12.0), and "
            "--no-include-miri with it: the old linter's row is gone. Use "
            "score, which runs the standard's checks",
        ],
    ),
    Release(
        version="0.14.1",
        added=[
            "scores.core_undetermined in the score report: how many Core "
            "MUSTs the run could not assess. core_conforming still says that "
            "no Core MUST failed, and a package is Core-conforming when that "
            "is true and this is 0. The conformance receipt carries the count "
            "as unassessed_core_musts; a receipt from an earlier release "
            "reads as null there",
        ],
        changed=[
            "generate accepts a description that mentions the package's name. "
            "It refused one such as 'Requests is a simple, yet elegant, HTTP "
            "library.' and wrote no sdk-manifest.json and no lifecycle.json. "
            "It now refuses only a description that is the name and nothing "
            "more",
            "generate tells a project whose examples are outside the import "
            "package to move them, and names the folder they have to be in. "
            "It said to add files under examples/, where they already were",
            "generate keeps the patterns of an example file with an "
            "Antipatterns bullet that has no key, and drops only that bullet. "
            "It left out the whole file, and failed when no other example "
            "gave a pattern",
            "generate keeps an example whose Order is a character such as a "
            "superscript two, and reads the order as undeclared. It left the "
            "example out",
            "build leaves the older wheels in the output folder alone. It "
            "could rewrite one copied there up to two seconds before it "
            "started, adding AGENT_EXAMPLES.json and, with --attest, a "
            "receipt",
            "build warns when a wheel it built carries no agent-metadata/ "
            "folder, and says to declare the folder as package data. It "
            "printed Success and said nothing. It still exits 0; --verify is "
            "what refuses the wheel",
            "build shows the publish steps only when it passed, and names the "
            "wheel it built. Under --verify it told the reader to publish a "
            "wheel that had just failed, and beside 0.9.0 it named that wheel "
            "after building 0.10.0",
            "score no longer crashes with KeyError on a wheel whose docs all "
            "have a Python block but name under 10 percent of its public "
            "symbols",
            "score's coverage targets round up, so the count of symbols it "
            "gives always reaches 30 percent. For 15 symbols one row said 4 "
            "and the bar said 5. No score changes",
            "score lists every docs fix in the work order, and the symbols it "
            "says to document first are ones the docs do not name yet. No "
            "score changes",
            "consume and trigger agree on a support status of Active or "
            "ACTIVE: both read it as active. trigger reported the package as "
            "past active support",
            "analyze-code's table shows a tool that scored zero as 0.0. It "
            "showed the dash of a tool that never ran",
            "a malformed miri.yaml always raises FrameworkConfigError with "
            "the file and the key, where many mistakes raised a bare "
            "TypeError or AttributeError. Some values of the wrong type that "
            "used to load, such as a subject written as one string, are "
            "refused",
            "features.build.service.artifacts is new, and "
            "wheels_this_run_built takes one argument, the record of the "
            "wheels on disk before the build; it took the plan, the output "
            "folder and the start time",
        ],
    ),
    Release(
        version="0.14.2",
        added=[
            "scores.conformance_detail.gold_withheld_by in the score report: "
            "the checks that keep a score of 90 or more from Gold. The "
            "console, the PDF and build's output give the reason in words",
            "an optional skip_detail on a skipped check in the score report, "
            "for when the skip reason alone does not say what to do. "
            "The deprecation grace period check uses it to ask for a second "
            "earlier release",
        ],
        changed=[
            "score grades a public wheel Gold only when the provenance "
            "check passes, as the standard requires. A public wheel "
            "with no attestations, or one scored without --network, now "
            "grades Silver where 0.14.1 said Gold. A wheel that declares "
            "itself private is exempt. No score, conformance verdict or exit "
            "code changes",
            "generate publishes the type parameters a class or function "
            "declares: Box[T: int](item: T), where it said Box(item: T). A "
            "package that uses the Python 3.12 syntax and regenerates will "
            "see score count each generic class and function as changed, "
            "once, and its changelog has to name them. consume does "
            "not dispute an older index that leaves them out",
            "validate, generate and the MCP server read and write an "
            "installed package's metadata in its own agent-metadata/ folder. "
            "They used its .dist-info folder, which holds none of the "
            "documents",
            "get_agent_metadata(), as init scaffolds it, returns the manifest "
            "once the package is installed. It returned only a list of the "
            "examples. A project scaffolded earlier keeps the old code in "
            "its __init__.py until you replace it",
            "generate accepts a description of any length. One over 500 "
            "characters stopped sdk-manifest.json and lifecycle.json",
            "generate leaves a repository URL that is not http or https, "
            "such as git@host:team/repo.git, and a security policy URL that "
            "is not https, out of lifecycle.json and warns, quoting the URL. "
            "Either one stopped the document",
            "generate reads the repository key Poetry keeps outside its urls "
            "table, and prefers it to an entry in urls",
            "the deprecation grace period check reads the earlier release "
            "it is given. With one "
            "release it reported previous_release_unavailable and asked for "
            "the flag that was already there. It now does not apply when "
            "nothing was removed, and asks for a second release when "
            "something was. No score changes",
        ],
    ),
)
