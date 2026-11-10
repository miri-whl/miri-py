"""We told an agent the source had no such name. It had two.

Reported as C1 by a coding agent that used miri to write a real call.
It asked for `create_tenant_alert`, a method declared on two resource
classes of the SDK it was reading, and was told "the index does not
list it, and the installed source defines no such name". It then left
miri and ran `grep`.

That sentence was false, and its reporter put the cost plainly: it is
the sentence that ends an agent's search. A bare-name lookup searches
module-level names, so the sentence was false for EVERY method in
every package, not just theirs.

Two things had to change and only one of them is code. `owners_of`
answers a question the surface could always have answered, and the
wording stops claiming absence except where absence is what was
established. The evidence value stays `not-in-source`, which is true
of the NAME: §3.6.1 closes that vocabulary, so the owners travel as a
field, which an unknown-field reader ignores safely.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from rich.console import Console

from miri_framework.consume.models import ConsumptionBrief, SymbolFinding
from miri_framework.consume.vocabulary import SymbolStatus
from miri_framework.mcp.source import _SCANS, _scan_source
from miri_py.cli.commands.consume_render import render_brief

#: Two classes in two modules declaring one method name, which is the
#: reporter's own shape: `AlertResource` and `TypedAlertResource`.
MODULES: dict[str, str] = {
    "__init__.py": "",
    "resources/__init__.py": "",
    "resources/alerts.py": '''
class AlertResource:
    def create_tenant_alert(self, alert_data):
        """Create a tenant-scoped alert."""
        return alert_data
''',
    "resources/typed.py": '''
class TypedAlertResource:
    def create_tenant_alert(self, alert_data):
        """Create a tenant-scoped alert, typed."""
        return alert_data

    def only_here(self, one):
        return one
''',
}


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse every time, so a stored scan cannot mask a change.

    Args:
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """A package whose methods share a name across two classes.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "pkgc"
    root.mkdir()
    for name, body in MODULES.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root


def _rendered(brief: ConsumptionBrief) -> str:
    """The terminal rendering of a brief, as plain text.

    Args:
        brief: The brief to render.

    Returns:
        What a reader would see.
    """
    out = io.StringIO()
    render_brief(Console(file=out, width=200, no_color=True), brief)
    return out.getvalue()


@pytest.mark.unit
class TestTheSurfaceSaysWhoDeclaresTheMember:
    """The capability the old sentence stood in for."""

    def test_both_owners_are_named(self, package: Path) -> None:
        """The reporter's case: one name, two declaring classes."""
        scan = _scan_source(package)

        assert scan.owners_of("create_tenant_alert") == (
            "AlertResource.create_tenant_alert",
            "TypedAlertResource.create_tenant_alert",
        )

    def test_one_definition_is_reported_once(self, package: Path) -> None:
        """A definition is filed under several spellings.

        `only_here` is reachable bare, as `TypedAlertResource.only_here`
        and module-qualified. One answer, the shortest that reaches it.
        """
        scan = _scan_source(package)

        assert scan.owners_of("only_here") == ("TypedAlertResource.only_here",)

    def test_an_absent_name_has_no_owners(self, package: Path) -> None:
        """The case the old sentence described correctly."""
        scan = _scan_source(package)

        assert scan.owners_of("definitely_absent") == ()

    def test_a_dotted_query_is_not_a_bare_name(self, package: Path) -> None:
        """Asked with a qualified name, `resolve` answers directly."""
        scan = _scan_source(package)

        assert scan.owners_of("AlertResource.create_tenant_alert") == ()

    def test_the_owners_travel_as_a_field_not_as_evidence(self, package: Path) -> None:
        """§3.6.1 closes the evidence vocabulary.

        A fourth value would make every peer treat the response as
        unprocessable, so the owners are a field and the evidence
        still says what is true of the NAME.
        """
        resolved = _scan_source(package).resolve("create_tenant_alert")

        assert resolved.evidence == "not-in-source"
        assert resolved.found is False
        assert resolved.member_owners == (
            "AlertResource.create_tenant_alert",
            "TypedAlertResource.create_tenant_alert",
        )


@pytest.mark.unit
class TestTheWordingOnlyClaimsWhatWasEstablished:
    """The half of C1 that is not code."""

    def test_a_method_is_not_reported_as_no_such_name(self) -> None:
        """The exact sentence the reporter was shown."""
        brief = ConsumptionBrief(
            package="pkgc",
            symbols=(
                SymbolFinding(
                    name="create_tenant_alert",
                    status=SymbolStatus.UNVERIFIED,
                    evidence="not-in-source",
                    member_owners=(
                        "AlertResource.create_tenant_alert",
                        "TypedAlertResource.create_tenant_alert",
                    ),
                ),
            ),
        )

        shown = _rendered(brief)

        assert "defines no such name" not in shown
        assert "no module-level definition" in shown

    def test_the_owners_are_printed_with_what_to_ask_next(self) -> None:
        """Telling a reader where to look is the point."""
        brief = ConsumptionBrief(
            package="pkgc",
            symbols=(
                SymbolFinding(
                    name="create_tenant_alert",
                    status=SymbolStatus.UNVERIFIED,
                    evidence="not-in-source",
                    member_owners=("AlertResource.create_tenant_alert",),
                ),
            ),
        )

        shown = _rendered(brief)

        assert "AlertResource.create_tenant_alert" in shown
        assert "Ask again" in shown

    def test_a_genuinely_absent_name_still_says_so(self) -> None:
        """The stronger claim survives where it is true.

        Softening it everywhere would trade one wrong sentence for
        another: a name that really is absent should read as absent.
        """
        brief = ConsumptionBrief(
            package="pkgc",
            symbols=(
                SymbolFinding(
                    name="definitely_absent",
                    status=SymbolStatus.UNVERIFIED,
                    evidence="not-in-source",
                ),
            ),
        )

        shown = _rendered(brief)

        assert "no definition of it, at module level or as a member" in shown


@pytest.mark.unit
class TestASearchRanksWhatWasAskedFor:
    """C11: a model's own fields crowded out the method.

    `tenant_alert` returned `TenantAlert.id` and `TenantAlert.age` and
    cut `create_tenant_alert` off the end of a capped list, because
    the sort was by length and a field name is short. Length is the
    last thing that matters, not the first.
    """

    def test_a_member_carrying_the_query_outranks_a_shorter_name(
        self, package: Path
    ) -> None:
        """Both owners make a capped list now."""
        found = _scan_source(package).search("create_tenant_alert")

        assert found[:2] == (
            "AlertResource.create_tenant_alert",
            "TypedAlertResource.create_tenant_alert",
        )

    def test_a_dunder_is_demoted(self, package: Path) -> None:
        """`__init__` took slots a reader cannot use."""
        found = _scan_source(package).search("create_tenant_alert")

        assert not any(name.endswith("__init__") for name in found[:2])

    def test_a_two_word_query_still_matches(self, package: Path) -> None:
        """The query a person types first.

        The scan always handled it. What refused was the symbol
        grammar one layer up, since §3.0 says a symbol is a dotted
        name and "tenant alert" is not one.
        """
        assert _scan_source(package).search("tenant alert") == (
            "AlertResource.create_tenant_alert",
            "TypedAlertResource.create_tenant_alert",
        )
