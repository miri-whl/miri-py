"""miri conformance — run a behavioural check family against a CLI.

The run lives in the meta feature's `service/conformance.py`; this command renders the
report and exits 1 when a check failed, or, with `--fail-on-undetermined`,
when a MUST went unjudged. Without `--subject` it judges miri itself; with
one, any program.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Final

import click
from rich.markup import escape

from miri_framework.cli.conformance import ConformanceProfile
from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option

from ....constants.errors import ExitCode
from ....core.service import ServiceError
from ....core.service_bridge import report_service_error
from ..service.conformance import DrivableFamily, run_conformance

COMMAND_NAME: Final[str] = "conformance"


@click.command(COMMAND_NAME)
@click.option(
    "--family",
    type=click.Choice([member.value for member in DrivableFamily]),
    default=DrivableFamily.CLI.value,
    show_default=True,
    help="Which behavioural check family to run.",
)
@click.option(
    "--subject",
    default="",
    help="The command that starts the CLI to judge, as one string with shell "
    "quoting, such as 'arghos' or 'python -m mytool'. This CLI when left "
    "out. The rules read its --help, --version and --describe, call its "
    "read-only commands with an option no CLI has, and call the surfaces its "
    "miri-cli.json lists as removed. A command --describe marks as writing "
    "runs only with --help.",
)
@click.option(
    "--declarations",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="The subject's miri-cli.json: its own error codes and the surfaces "
    "it removed. Default: miri-cli.json in the current folder, if any.",
)
@click.option(
    "--previous",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="The previous release's --describe, saved as JSON. The checks that "
    "compare releases (changelog coverage, the grace period, no silent "
    "removals) are forfeited without it.",
)
@click.option(
    "--network",
    is_flag=True,
    default=False,
    help="Let the judge reach the network itself, to fetch the SBOM and "
    "query the advisory sources the subject's --describe names. Without "
    "it those checks are forfeited. The subject's own network use, such as "
    "its check-update, happens either way.",
)
@click.option(
    "--profile",
    type=click.Choice([member.value for member in ConformanceProfile]),
    default=ConformanceProfile.FULL.value,
    show_default=True,
    help="Which checks to run and count. core is the cli checks the "
    "standard names Miri Core (001 to 024 and 039 to 043), and its grade is "
    "conforming, non-conforming or undetermined, with no band.",
)
@click.option(
    "--fail-on-undetermined",
    is_flag=True,
    default=False,
    help="Exit 1 when the grade is undetermined too: a MUST check had no "
    "rule, lacked --previous or --network, or its rule could not run on "
    "the subject. Without it, only a failed check exits 1.",
)
@json_output_option
@click.pass_context
def conformance(
    ctx: click.Context,
    family: str,
    subject: str,
    declarations: Path | None,
    previous: Path | None,
    network: bool,
    profile: str,
    fail_on_undetermined: bool,
) -> None:
    """🧪 Run a standard check family against this CLI, or another with --subject.

    \b
    Examples:
        miri conformance --json
        miri conformance --subject arghos --json
        miri conformance --previous describe-0.12.0.json --network --json
        miri conformance --profile core --fail-on-undetermined --json
    """
    miri_ctx = MIRIContext.of(ctx)
    try:
        report = run_conformance(
            DrivableFamily(family),
            shlex.split(subject),
            declarations,
            previous=previous,
            network=network,
            profile=ConformanceProfile(profile),
        )
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if miri_ctx.json_output:
        emit_success(report)
    else:
        console = miri_ctx.console
        forfeited = (
            f" ({report.must_forfeited} MUSTs forfeited)"
            if report.must_forfeited
            else ""
        )
        judged = escape(f" [{subject}]") if subject else ""
        not_applicable = (
            f"{report.not_applicable()} not applicable / "
            if report.not_applicable()
            else ""
        )
        errors = (
            f"{report.could_not_run()} could not run / "
            if report.could_not_run()
            else ""
        )
        lines = [
            f"{family} ({report.profile.value}){judged}: {report.passed} pass / "
            f"{report.failed} fail / {errors}{not_applicable}"
            f"{report.uncovered() - report.could_not_run()} not yet covered "
            f"(of {report.checks}) — grade: {report.grade}{forfeited}"
        ]
        lines.extend(
            f"  ✗ {row.check_id}: {row.first_violation()}" for row in report.failures()
        )
        lines.extend(
            f"  ! {row.check_id}: {row.first_violation()}"
            for row in report.outcomes
            if row.errored()
        )
        console.print("\n".join(lines))

    if report.gate_fails(fail_on_undetermined):
        raise SystemExit(ExitCode.GENERAL_ERROR)
