"""The release history, as the machine-readable change feed (MIRI-CLI-029).

The releases below are the changelog's source of truth: typed entries a
returning agent can query with `since`, in the shape MIRI-CLI-029 settled
(releases as an array of objects; deprecations as structured surfaces with
removal targets and replacements). `miri changelog` and the MCP server
both read them through `changelog`.
"""

from __future__ import annotations

from typing import Final

from packaging.version import InvalidVersion, Version

from miri_framework.cli.distribution import (
    ChangelogPayload,
    Release,
    SchemaVersionChange,
)
from miri_framework.cli.output import ErrorCode

from ....constants.errors import ExitCode
from ....core.deprecations import deprecations_in
from ....core.service import ServiceError

ERROR_SINCE_NOT_A_VERSION: Final[str] = (
    "--since {value!r} is not a version; give one such as 0.11.0"
)

# The authoritative release history, newest last. Surfaces named here are
# CLI commands/flags; schema bumps and exit-code changes belong here too.
RELEASES: Final[tuple[Release, ...]] = (
    Release(
        version="0.1.0",
        added=["init", "validate", "lint", "generate", "check", "build", "serve"],
    ),
    Release(
        version="0.2.0",
        added=[
            "score",
            "analyze-code",
            "doctor",
            "version",
            "upgrade-metadata",
            "check-update",
            "changelog",
            "--describe",
            "--json (root and per-command)",
            "score --execute confirmation gate (--yes to skip)",
        ],
        changed=[
            "--version prints a single parseable line",
            "JSON payloads carry schema_version and ok; failures emit "
            "structured error envelopes with stable error.code values",
            "lint-report-v1: flattened scores (conformance/health numbers, "
            "grade, profile), outcome ids and pass/fail statuses",
        ],
        # Sourced from the canonical record so a deprecation can never be
        # announced in --describe and missing here (MIRI-CLI-036).
        deprecated=list(deprecations_in("0.2.0")),
        removed=[
            "serve (never implemented)",
            "compare-agents (was an advertised stub)",
            "quality-report (was an advertised stub)",
        ],
    ),
    # From here the tool's version tracks the standard it implements:
    # this is 0.6.0 because it implements MIRI Standard 0.6.0. The jump
    # from 0.2.0 skips no releases — 0.3/0.4/0.5 were never published —
    # and the earlier numbers stay as they shipped.
    Release(
        version="0.6.0",
        added=[
            "conformance (run a standard check family against this CLI)",
            "consume (read an installed package as an agent would)",
            "trigger (answer one Agent Integration Contract event)",
            "mcp (serve metadata over MCP, stdio)",
            "build --attest (MIRI-CONFORMANCE.json bound to wheel contents)",
            "build --verify (end the build on a MUST failure)",
            "build --api-graph",
            "score --previous-release, --compare-to, --network",
            "score --format pdf",
        ],
        changed=[
            "the tool's version now tracks the standard's: 0.6.0 "
            "implements MIRI Standard 0.6.0",
            "checks are the committee's vendored definitions at a pinned "
            "commit, loaded through a rule engine rather than hardcoded",
            "three verdicts: conforming / non-conforming / undetermined, "
            "with the assessed denominator reported beside the percentage",
            # Named by behaviour, not by check id: an id in an expression
            # couples this module's spelling to the committee's vocabulary,
            # which the check-id audit holds at zero for src.
            "the examples-runnable check executes examples as __main__ "
            "with a clean argv; it previously passed on a clean import",
        ],
        deprecated=list(deprecations_in("0.6.0")),
    ),
    Release(
        version="0.7.0",
        changed=[
            "checks are vendored from the standard's released wheel, "
            "verified against its published sha256, rather than from a "
            "commit; the pin is read off the wheel's own manifest",
            "standard 0.7.0: migration-guide.json must report a measured "
            "delta rather than an all-zeros document",
            "scoring-v2 supersedes scoring-v1 — tier weight is "
            "renormalised over the tiers a check declares",
        ],
        deprecated=list(deprecations_in("0.7.0")),
        removed=[
            "lint (deprecated in 0.2.0, superseded by `score`) — the "
            "MIRILinter library it drove remains importable",
        ],
    ),
    Release(
        version="0.12.0",
        added=[
            "serve (the producer MCP server: one project's read commands "
            "as tools, over stdio; needs the mcp extra). The name was a "
            "stub that 0.2.0 removed, and now does what it promised",
            "the mcp extra (the MCP SDK, for serve)",
            "serve's gated tools: init, generate, build and score_execute, "
            "each behind a plan tool (plan_init, plan_generate, plan_build, "
            "plan_score_execute) whose confirm token binds the arguments, "
            "the plan, and the contents of every file the run reads (the "
            "project's files, or the wheel and what it is compared with), "
            "lapses after ten minutes, and starts one run",
            "error code CONFIRMATION_REQUIRED, for a gated tool called "
            "without a good token; nothing is written or run",
            "serve's build and score_execute run in the background: each "
            "answers at once with a run id, run_status follows the run "
            "(waiting up to 60 seconds for its end) and gives the document "
            "its command prints or its error, and cancel_run stops it at its "
            "next step; one gated run goes at a time",
            "error code BUSY, retryable, for a gated tool called while "
            "another gated run is under way; its token is not spent, and "
            "the retry still checks it, so it is refused if that run "
            "changed the project or the wheel",
            "serve refuses a plan that would have miri write where a "
            "symbolic link leads out of the project folder, and checks again "
            "when the run starts: init, generate and build write to paths "
            "they derive, which the path arguments' own check did not reach. "
            "The build backend and the examples score_execute runs are the "
            "project's own code, and write where that code says",
            "serve's resources: the last score report at "
            "miri://project/score/last, and the package's agent-metadata "
            "documents, listed at miri://project/agent-metadata; and two "
            "prompts, make_agent_ready and fix_first_must_failure, that walk "
            "score, first_move, plan, confirm and score again",
            "serve --http: streamable HTTP on 127.0.0.1:8765 (--host, --port), "
            "for a client that cannot start miri itself. Each request's Host "
            "(421) and Origin (403) are checked, and, when MCP_TOKEN is set, "
            "its bearer token (401); it refuses to listen beyond loopback "
            "without one. --allow-host adds a name clients use, and "
            "--print-config prints the HTTP client config at a name the Host "
            "check accepts (bound to 0.0.0.0 or ::, the first --allow-host, "
            "else 127.0.0.1), naming the token's variable, never its value",
            "the plugin's miri-producer skill: the loop an agent follows with "
            "serve's tools (score, first_move, plan, the person's yes, run, "
            "run_status, score again); a test holds every name it uses to the "
            "tool table, the documents and the error codes",
            "the plugin starts serve as its second MCP server, miri-producer, "
            "through the same launcher as miri-context. Where the project's "
            "miri lacks the mcp extra, it connects, lists no tools and says "
            "what to install. make plugin writes the plugin's server list, "
            "version and description from the code, and a test fails when "
            "the committed files differ",
            'miri --help and bare miri end with a "For an agent" section: '
            "--describe, --json, changelog --since, consume --json, mcp and "
            "serve, each a line a test parses as the CLI reads it",
            "score --execute --dry-run lists the code --execute would run "
            "(the package it imports, the example files, the checks that "
            "need it) and runs nothing",
            "a guide, Drive miri from an agent: the two MCP servers and when "
            "to use each, the confirmation step, background runs, and serving "
            "over HTTP to an agent in a sandbox",
        ],
        changed=[
            "miri --help lists mcp, serve and trigger under Categories, "
            "which it had left out",
            "analyze-code refuses --output with --format rich or table, "
            "which print to the terminal; it was accepted and ignored",
            "init --dry-run applies the same checks as a run and lists "
            "everything a run touches, pyproject.toml and _miri.py "
            "included, each with its action (create, overwrite, update, "
            "append, keep) under --force as given",
            "generate reports a failed run's written and failed documents "
            "from the run itself, not from file modification times",
            "generate --dry-run, and build --dry-run with it, lists the "
            "package __init__.py when the run would add the discovery "
            "imports to it; the run changed it unlisted",
            "build --dry-run plans --api-graph, --verify and --attest, and "
            "refuses a project it cannot plan metadata for, as the run does",
            "build --validate-first under --json publishes an error envelope "
            "when validation fails; it printed nothing",
            "build --verify fails when scoring the wheel raises; it reported "
            "no failed MUST and passed",
            "the code index publishes a dataclass's underscored field under "
            "its own name and leaves a Pydantic private attribute out; it "
            "applied attrs' underscore rule to every class",
            "build --attest and --verify score the wheel as score does, so "
            "the receipt records the previous releases it was compared "
            "against; it recorded none",
            "consume reports a package it cannot read for a person unless "
            "--json is given; it printed the JSON envelope to the terminal",
            "--describe marks build destructive (it runs the project's "
            "build backend), and init --force and build --attest "
            "destructive (each overwrites files)",
            "--describe marks --output on score, analyze-code and "
            "validate, and mcp --log, as mutating; upgrade-metadata is "
            "no longer marked mutating, because it writes nothing",
            "doctor --verbose prints the traceback when diagnostics fail; "
            "it was accepted and ignored before",
            "analyze-code accepts --no-include-miri, which its help "
            "offered; there was no way to leave out the miri row",
            "the MIRILinter class is deprecated with analyze-code "
            "--include-miri, and is removed in 0.14.0; score_wheel runs "
            "the standard's checks",
            "generate and build derive migration-guide.json's deprecations "
            "from the package's @deprecated markers, and start a guide when "
            "there are markers and no guide; a shipped guide keeps the rest "
            "of its content. Nothing derived them, so a marked interface "
            "was missing from the guide the standard requires to list it",
            "generate --dry-run plans a shipped migration guide as update; "
            "it was refresh-stamp, which no longer describes the run",
            "an error from serve's run_status or cancel_run keeps its own "
            "suggestions; it told the agent to run miri run_status --help, "
            "a command that does not exist",
        ],
        deprecated=list(deprecations_in("0.12.0")),
    ),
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
)


def changelog(since_version: str | None = None) -> ChangelogPayload:
    """The releases a caller has not seen yet.

    Args:
        since_version: Only releases after this version; None for all.

    Returns:
        The change feed `miri changelog --json` publishes.

    Raises:
        ServiceError: VALIDATION when `since_version` is not a version. It
            used to be compared as text, which answered `ok: true` with a
            list a caller took for a delta; the standard's error envelope
            (§4) forbids accepting an invalid value and reporting success.
    """
    releases = list(RELEASES)
    if since_version is None:
        return ChangelogPayload(releases=releases)
    try:
        threshold = Version(since_version)
    except InvalidVersion as error:
        raise ServiceError(
            ErrorCode.VALIDATION,
            ERROR_SINCE_NOT_A_VERSION.format(value=since_version),
            exit_code=ExitCode.INVALID_USAGE,
        ) from error
    return ChangelogPayload(
        releases=[r for r in releases if Version(r.version) > threshold]
    )
