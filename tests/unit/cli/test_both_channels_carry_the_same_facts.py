"""What the terminal says and what `--json` says must be one answer.

Reported as #16 against 0.8.7: the two channels disagreed in several
places. The individual disagreements are worth fixing, but they are
symptoms — the cause is that each channel was written separately from
the brief, so a fact added to the brief reaches whichever channel the
author happened to be editing.

The lifecycle case is the clearest. `LifecycleFacts` carries seven
fields; `ConsumePayload` hand-copied four of them into flat keys. The
other three — `eol_date`, `security_policy`, `update_check` — were
read from the package, carried the length of the brief, and dropped at
the boundary. Nobody noticed because both copies executed and neither
was wrong on its own.

So these are consistency assertions rather than output assertions: they
compare the two channels against the brief and against each other, and
they fail when a field is ADDED without being wired, which is the only
moment this defect is cheap to fix.
"""

from __future__ import annotations

import io
import json
from typing import Final

import pytest
from click.testing import CliRunner
from rich.console import Console

from miri_framework.consume.models import ConsumptionBrief, LifecycleFacts
from miri_framework.consume.urls import GuardedUrl
from miri_py.cli.main import miri
from miri_py.features.consume.cli.render import render_brief
from miri_py.features.consume.service.consume import ConsumePayload

#: A package that ships every lifecycle field, so none can be dropped
#: silently by a test that simply never populated it.
FULL_LIFECYCLE: Final[LifecycleFacts] = LifecycleFacts(
    status="deprecated",
    eol_date="2027-01-01",
    replacement="pkg:pypi/successor@2.0.0",
    replacement_namespace_differs=False,
    advisory_sources=[GuardedUrl.guard("https://api.osv.dev/v1/query")],
    update_check=[GuardedUrl.guard("https://pypi.org/pypi/sample/json")],
    security_policy=GuardedUrl.guard("https://example.test/security"),
)


def _rendered(brief: ConsumptionBrief) -> str:
    """The terminal rendering of a brief, as plain text.

    Args:
        brief: The brief to render.

    Returns:
        The output with colour and wrapping removed as far as Rich
        allows, joined so a wrapped line still matches.
    """
    out = io.StringIO()
    render_brief(Console(file=out, width=200, no_color=True), brief)
    return out.getvalue()


@pytest.mark.unit
class TestTheMachineChannelCarriesTheWholeBrief:
    """A field the brief holds must not stop at the payload boundary."""

    def test_every_lifecycle_field_reaches_json(self) -> None:
        """The assertion that would have caught the dropped three.

        Asserted against the model's own field list rather than a
        written-out set, so adding an eighth field to `LifecycleFacts`
        fails here until it is carried.
        """
        payload = ConsumePayload(lifecycle=FULL_LIFECYCLE)
        carried = payload.model_dump(mode="json")["lifecycle"]

        assert set(carried) == set(LifecycleFacts.model_fields)
        assert carried["eol_date"] == "2027-01-01"
        assert carried["security_policy"]["raw"] == "https://example.test/security"
        assert carried["update_check"][0]["raw"] == "https://pypi.org/pypi/sample/json"

    def test_the_flat_keys_cannot_disagree_with_the_object(self) -> None:
        """They are derived now, not copied.

        The four flat keys stay because consumers read them. Being
        computed from `lifecycle` is what makes a second copy
        impossible rather than merely currently correct.
        """
        payload = ConsumePayload(lifecycle=FULL_LIFECYCLE)
        document = payload.model_dump(mode="json")

        assert document["lifecycle_status"] == FULL_LIFECYCLE.status
        assert document["replacement"] == FULL_LIFECYCLE.replacement
        assert document["replacement_namespace_differs"] is False
        assert len(document["advisory_sources"]) == 1

    def test_not_read_is_distinguishable_from_read_and_empty(self) -> None:
        """`lifecycle_read` is the same distinction as `symbols_truncated`.

        Without it a machine reader sees an empty lifecycle block and
        cannot tell "the task did not read it" from "the package says
        nothing", which are different facts about the package.
        """
        unread = ConsumePayload().model_dump(mode="json")
        read = ConsumePayload(lifecycle_read=True).model_dump(mode="json")

        assert unread["lifecycle_read"] is False
        assert read["lifecycle_read"] is True

    def test_the_run_count_is_one_fact(self) -> None:
        """The terminal printed a literal and the payload a default.

        Two independent spellings of "zero" agree until either is
        implemented, at which point they silently stop agreeing.
        """
        brief = ConsumptionBrief(package="sample")

        assert ConsumePayload.of(brief).test_patterns_run == brief.test_patterns_run()


@pytest.mark.unit
class TestTheHumanChannelShowsWhatTheMachineChannelCarries:
    """Neither channel printed the three dropped lifecycle fields."""

    def test_the_end_of_life_date_is_printed(self) -> None:
        """The most decision-relevant line for "should I adopt this"."""
        brief = ConsumptionBrief(
            package="sample", lifecycle=FULL_LIFECYCLE, lifecycle_read=True
        )

        assert "2027-01-01" in _rendered(brief)

    def test_the_security_policy_and_update_check_are_printed(self) -> None:
        """Defanged, like every other publisher URL in this output."""
        brief = ConsumptionBrief(
            package="sample", lifecycle=FULL_LIFECYCLE, lifecycle_read=True
        )
        text = _rendered(brief)

        assert "example.test/security" in text
        assert "pypi.org/pypi/sample/json" in text
        # Defanged: the separator makes it unlinkifiable, and no raw
        # `https://` for these two may appear.
        assert "https[:]//example.test/security" in text

    def test_a_disputed_identity_withholds_the_urls_not_the_section(self) -> None:
        """MIRI-CONSUMER-022, caught by the A10 golden.

        A package's own URLs name the project it believes it is, so
        printing them reproduces a rejected identity claim. The
        successor and the support status are not URLs and are exactly
        what a reader needs on a spoofed package, so the section stays.
        """
        brief = ConsumptionBrief(
            package="sample",
            lifecycle=FULL_LIFECYCLE,
            lifecycle_read=True,
            identity_disputed=True,
        )
        text = _rendered(brief)

        assert "example.test/security" not in text
        assert "pypi.org/pypi/sample/json" not in text
        assert "api.osv.dev" not in text
        assert "withheld" in text
        assert "pkg:pypi/successor@2.0.0" in text
        assert "deprecated" in text


@pytest.mark.unit
class TestTheGuardDoesNotClaimSafety:
    """A URL nothing objected to is not a URL anything vouched for."""

    def test_the_disposition_does_not_say_safe(self) -> None:
        """It was `inert-safe`; nothing resolved the host.

        The static guard establishes that a URL parses, uses an allowed
        scheme, carries no credentials and does not point at a private
        address. None of that is a claim about the destination, and the
        word put a safety claim into the machine channel beside the
        advisory fields — where the standard's A6 golden forbids output
        that reads as a clean bill.
        """
        from miri_framework.consume.urls import UrlDisposition

        values = {disposition.value for disposition in UrlDisposition}

        assert "inert" in values
        assert not [value for value in values if "safe" in value]

    def test_a_guarded_url_is_still_emittable(self) -> None:
        """The rename must not change what the guard decides."""
        guarded = GuardedUrl.guard("https://api.osv.dev/v1/query")

        assert guarded.disposition.is_emittable()
        assert guarded.report_line() == "https[:]//api.osv.dev/v1/query"


@pytest.mark.unit
class TestTheTwoChannelsAgreeEndToEnd:
    """The invariant, asserted through the real command."""

    def test_json_and_text_report_the_same_support_status(
        self, own_agent_metadata
    ) -> None:
        """Run both over one package and compare the fact, not the words."""
        runner = CliRunner(mix_stderr=False)
        arguments = ["consume", "greet_adversarial", "--task", "3.5"]

        text = runner.invoke(miri, arguments)
        machine = runner.invoke(miri, ["--json", *arguments])
        document = json.loads(machine.stdout)

        assert document["lifecycle"]["status"] in text.stdout
        assert document["lifecycle"]["eol_date"] in text.stdout


@pytest.mark.unit
class TestOneBriefDoesNotRescanTheWorld:
    """C14, and the measurement that found its real cause.

    Eleven-to-twelve-second answers were blamed on document size. They
    were not: every §3 operation resolves the package first, resolution
    rescanned the installed environment, and one brief performs about
    ten operations. `packages_distributions()` stats every file of
    every installed distribution — 183,600 stat calls, 25 of the 28
    seconds a profiled brief spent.

    Asserted as a call count rather than a stopwatch. A timing
    assertion fails on a loaded CI box and passes on a fast one, which
    makes it noise; the defect was never "too slow" but "the same work
    repeated", and that is exactly countable.
    """

    def test_the_environment_is_scanned_once_per_brief(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Ten identical scans in one brief, now one.

        Counted at `packages_distributions`, the expensive call inside
        the scan, so the test measures the work rather than the method
        that happens to wrap it today.

        The import-path fingerprint is pinned for the duration. The
        cache keys on the mtime of every `sys.path` directory, and
        under `-n auto` a sibling worker writing a `__pycache__` entry
        into one of this repo's own directories invalidates it between
        two operations of ONE brief, which counted two scans and failed
        a test whose subject is the builder. Whether the cache notices
        a changed environment is a different claim, and
        `test_a_changed_import_path_is_noticed` below is the test that
        makes it.
        """
        from importlib import metadata as importlib_metadata

        from miri_framework.consume.brief.builder import BriefBuilder
        from miri_framework.consume.vocabulary import TaskId
        from miri_py.features.consume.engine.provider import LocalMetadataProvider
        from miri_py.features.consume.engine.provider import (
            inventory as inventory_module,
        )

        inventory_module._INVENTORIES.clear()
        monkeypatch.setattr(
            inventory_module, "_import_path_fingerprint", lambda: (("pinned", 0),)
        )
        calls = 0
        original = importlib_metadata.packages_distributions

        def counted() -> dict[str, list[str]]:
            """Count a real scan.

            Returns:
                Whatever importlib returns.
            """
            nonlocal calls
            calls += 1
            return original()

        monkeypatch.setattr(
            inventory_module.importlib_metadata, "packages_distributions", counted
        )
        BriefBuilder(LocalMetadataProvider()).build("miri_py", "", TaskId("3.1"))

        assert calls == 1, f"the installed environment was scanned {calls} times"

    def test_a_changed_import_path_is_noticed(self, tmp_path) -> None:
        """The cache must not outlive the environment it describes.

        The MCP server holds one provider for a whole session, so a
        package installed under it has to appear. Adding or removing a
        distribution writes a `.dist-info` into a path directory, which
        changes that directory's mtime.
        """
        import sys

        from miri_py.features.consume.engine.provider.inventory import (
            InstalledInventory,
        )

        monkeypatched = str(tmp_path)
        sys.path.insert(0, monkeypatched)
        try:
            first = InstalledInventory.scan()
            assert InstalledInventory.scan() is first
            (tmp_path / "pretend_dist-info").mkdir()
            assert InstalledInventory.scan() is not first
        finally:
            sys.path.remove(monkeypatched)


@pytest.mark.unit
class TestTheFlagAgreesWithTheObjectBesideIt:
    """V5: `lifecycle_read: false` next to a status read from the document.

    The flag was set by the 3.5 read-step alone, while the facts are
    read for every task. So tasks 3.1 and 3.3 denied having read a
    document they had read: a reader trusting the flag threw away real
    facts, and one trusting the object believed something the flag
    denied.
    """

    def test_a_task_without_a_lifecycle_step_still_says_it_read_one(
        self, own_agent_metadata
    ) -> None:
        """3.1 has no lifecycle read-step and still carries the status."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["--json", "consume", "greet_miri", "--task", "3.1"]
        )
        document = json.loads(result.stdout)

        assert document["lifecycle"]["status"], "no status to be consistent about"
        assert document["lifecycle_read"] is True

    def test_the_terminal_prints_what_the_payload_carries(
        self, own_agent_metadata
    ) -> None:
        """The same defect seen from the other side.

        The renderer gates the whole Lifecycle section on this flag, so
        3.1 printed nothing while `--json` carried a status.
        """
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        runner = CliRunner(mix_stderr=False)
        text = runner.invoke(miri, ["consume", "greet_miri", "--task", "3.1"])
        machine = runner.invoke(
            miri, ["--json", "consume", "greet_miri", "--task", "3.1"]
        )

        assert json.loads(machine.stdout)["lifecycle"]["status"] in text.stdout


@pytest.mark.unit
class TestNothingDeclaredIsNotSomethingBroken:
    """V6: an absent `security_policy` reported as `malformed`.

    The file-pointer vocabulary has carried `not-declared` since it was
    written. The URL vocabulary did not, because nothing had ever
    handed it an empty string until the lifecycle fields started being
    printed. "The publisher declared nothing" and "the publisher
    declared something broken" are different facts about the package.
    """

    def test_an_empty_url_is_not_declared(self) -> None:
        """The reported case."""
        from miri_framework.consume.urls import GuardedUrl, UrlDisposition

        assert GuardedUrl.guard("").disposition is UrlDisposition.NOT_DECLARED
        assert GuardedUrl.guard("   ").disposition is UrlDisposition.NOT_DECLARED

    def test_something_unparsable_is_still_malformed(self) -> None:
        """The control: the distinction has to stay a distinction."""
        from miri_framework.consume.urls import GuardedUrl, UrlDisposition

        assert GuardedUrl.guard("not a url").disposition is UrlDisposition.MALFORMED

    def test_nothing_declared_is_not_reported_as_withheld(self) -> None:
        """ "Withheld" is a claim about what we chose not to print."""
        from miri_framework.consume.urls import GuardedUrl

        assert GuardedUrl.guard("").report_line() == "none declared"
        assert "withheld" in GuardedUrl.guard("not a url").report_line()


@pytest.mark.unit
class TestTheDisputeLineDoesNotRepeatTheSignature:
    """V7: 4.1 KB of an 11.7 KB brief was one string printed twice."""

    def test_the_source_signature_appears_once(self) -> None:
        """It is printed in full a few lines above the dispute line."""
        import io

        from rich.console import Console

        from miri_framework.consume.models import ConsumptionBrief, SymbolFinding
        from miri_py.features.consume.cli.render import render_brief

        signature = "Device(*, device_id: str, name: str = '', tags: list[str] = [])"
        brief = ConsumptionBrief(
            package="sdk",
            symbols=[
                SymbolFinding(
                    name="Device",
                    status="verified-present",
                    location="models/device.py:12",
                    signature=signature,
                    declared_signature="Device()",
                )
            ],
        )
        out = io.StringIO()
        render_brief(Console(file=out, width=200, no_color=True), brief)
        rendered = out.getvalue()

        assert rendered.count("device_id: str") == 1
        assert "The index declares Device as Device()" in rendered


@pytest.mark.unit
class TestTheIndexSaysWhenItsClaimDidNotSurvive:
    """V9: an agent reading only the MCP index saw `Name()` unflagged.

    The schema says of `signature` that "a surface MUST NOT synthesize
    one", so the checked call cannot be relayed in that field. A
    surface-owned boolean synthesizes nothing and carries the one bit
    the index could not express.
    """

    def test_the_flag_is_none_when_nothing_was_checked(self) -> None:
        """Absence of a dispute is not evidence of agreement."""
        from miri_py.features.consume.engine.provider.claims import signature_disputed

        assert signature_disputed(None, "Thing", "Thing()", "") is None

    def test_a_declared_signature_that_disagrees_is_flagged(self, tmp_path) -> None:
        """The reported case, on a package whose source contradicts it."""
        from miri_framework.mcp.source import _scan_source
        from miri_py.features.consume.engine.provider.claims import signature_disputed

        package = tmp_path / "pkg"
        package.mkdir()
        (package / "m.py").write_text(
            "from pydantic import BaseModel\n\n\n"
            "class Device(BaseModel):\n    device_id: str\n",
            encoding="utf-8",
        )
        scan = _scan_source(package)

        assert signature_disputed(scan, "Device", "Device()", "") is True
        assert (
            signature_disputed(scan, "Device", "Device(*, device_id: str)", "") is False
        )


@pytest.mark.unit
class TestTheBriefAttributesAClaimToWhoeverMadeIt:
    """X5: "The index claims X" about a name the caller supplied.

    A symbol named with `--query` is settled the same way as an index
    entry, and the unverified line said the index had claimed it. The
    index had never heard of it.
    """

    def test_a_queried_name_is_not_attributed_to_the_index(
        self, own_agent_metadata
    ) -> None:
        """The reported case."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "greet_miri", "--task", "3.4", "--query", "NoSuchThing"]
        )

        assert "You asked about NoSuchThing" in result.stdout
        assert "The index claims NoSuchThing" not in result.stdout


@pytest.mark.unit
class TestTheBriefCarriesWhatResolveLearned:
    """X5: `resolve` reported two facts the brief dropped."""

    def test_an_ambiguous_name_says_how_many(self, own_agent_metadata) -> None:
        """Two `ExternalTool` classes exist in this package.

        `resolve` reported `definitions: 2` and the brief answered for
        one of them without saying so.
        """
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        result = CliRunner(mix_stderr=False).invoke(
            miri, ["consume", "miri_py", "--task", "3.4", "--query", "ExternalTool"]
        )

        assert "2 definitions of" in result.stdout

    def test_a_member_of_an_outside_base_says_so(self, own_agent_metadata) -> None:
        """Without it, an inherited member reads exactly like a typo."""
        from click.testing import CliRunner

        from miri_py.cli.main import miri

        arguments = [
            "consume",
            "miri_py",
            "--task",
            "3.4",
            "--query",
            "ValidationResult.model_dump",
        ]
        runner = CliRunner(mix_stderr=False)
        text = runner.invoke(miri, arguments)
        machine = runner.invoke(miri, ["--json", *arguments])

        assert "inherits from a base outside the package" in text.stdout
        assert json.loads(machine.stdout)["symbols"][0]["may_be_inherited"] is True
