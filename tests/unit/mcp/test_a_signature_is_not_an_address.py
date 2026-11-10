"""Knowing how to call something is not knowing how to reach it.

Reported as C3 by a coding agent writing a real call. It had the
signature for `TypedAlertResource.create_tenant_alert` and still did
not know whether to write `client.typed.alerts`,
`TypedAlertResource(client)`, or something else. It found the answer in
the package's markdown changelog, which is two of the three steps it
had to take outside miri.

An SDK hangs its resources off attributes, so the path is in the
source: `self.alerts = AlertResource(self)` inside `Client` says a
`Client` reaches an `AlertResource` as `.alerts`, and chaining those
gives `client.typed.alerts`. That is read now rather than left for the
reader to work out.

Only a direct call of a NAME counts. A factory, a conditional or a
dict lookup is not a path this can state, and a path stated from a
guess would be worse than none.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.mcp.reachability import reach_paths
from miri_framework.mcp.source import _SCANS, _scan_source

#: The reporter's own shape: a client, a namespace, and resources
#: hanging off both.
MODULES: dict[str, str] = {
    "__init__.py": "from .client import Client\n",
    "resources.py": """
class AlertResource:
    def __init__(self, client):
        self._client = client

    def create_tenant_alert(self, alert_data):
        return alert_data


class TypedAlertResource:
    def __init__(self, client):
        self._client = client

    def create_tenant_alert(self, alert_data):
        return alert_data


class Unreachable:
    def __init__(self, client):
        self._client = client
""",
    "namespaces.py": """
from .resources import TypedAlertResource


class TypedNamespace:
    def __init__(self, client):
        self.alerts = TypedAlertResource(client)
""",
    "client.py": """
from .namespaces import TypedNamespace
from .resources import AlertResource


def build_unreachable(client):
    from .resources import Unreachable

    return Unreachable(client)


class Client:
    def __init__(self, base_url, *, token=None):
        self.alerts = AlertResource(self)
        self.typed = TypedNamespace(self)
        self.made = build_unreachable(self)
""",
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
    """An SDK whose resources hang off client attributes.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "sdk"
    root.mkdir()
    for name, body in MODULES.items():
        (root / name).write_text(body, encoding="utf-8")
    return root


@pytest.mark.unit
class TestTheReachPathIsRead:
    """The question a signature does not answer."""

    def test_a_resource_on_the_client(self, package: Path) -> None:
        """One hop, with the root named rather than lowercased.

        `modularclient.typed.alerts` left a reader guessing what the
        first name was (reported as C9). `Client()` then read as a
        complete call and raised `TypeError` on a client with required
        arguments, so the root is written `Client(...)`: an instance,
        not a call (reported as C16).
        """
        assert _scan_source(package).resolve("AlertResource").reached_by == (
            "Client(...).alerts",
        )

    def test_a_resource_behind_a_namespace(self, package: Path) -> None:
        """Two hops, which is the reporter's own case."""
        assert _scan_source(package).resolve("TypedAlertResource").reached_by == (
            "Client(...).typed.alerts",
        )

    def test_a_member_carries_its_owner_s_path(self, package: Path) -> None:
        """Asking about the method is asking how to call it.

        This is the query the reporter actually ran, so the path has
        to come back for the member and not only for the class.
        """
        resolved = _scan_source(package).resolve(
            "TypedAlertResource.create_tenant_alert"
        )

        assert resolved.reached_by == ("Client(...).typed.alerts",)
        assert resolved.signature == "create_tenant_alert(alert_data)"

    def test_the_root_itself_has_no_path(self, package: Path) -> None:
        """Nothing constructs the client, so there is nothing to say."""
        assert _scan_source(package).resolve("Client").reached_by is None

    def test_a_factory_built_resource_claims_no_path(self, package: Path) -> None:
        """`self.made = build_unreachable(self)` is not a reach path.

        The attribute exists and the class it holds is real, but the
        call is a function rather than a constructor, so the chain
        cannot be stated. Saying nothing beats guessing.
        """
        assert _scan_source(package).resolve("Unreachable").reached_by is None


@pytest.mark.unit
class TestTheWalkTerminates:
    """Two classes constructing each other is still an answer."""

    def test_a_construction_cycle_does_not_recurse_forever(self) -> None:
        """The first version did, one thousand frames deep."""
        cycle = {"A": (("b", "B"),), "B": (("a", "A"),)}

        assert reach_paths("A", cycle) == ()

    def test_a_long_chain_stops_at_the_cap(self) -> None:
        """Beyond the cap it is a design nobody writes."""
        chain = {f"C{index}": ((f"a{index}", f"C{index + 1}"),) for index in range(20)}

        assert reach_paths("C19", chain) == ()
