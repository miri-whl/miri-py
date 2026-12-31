"""`miri.yaml` is read into a model, and a bad one is refused by name.

The file is the one thing the engine reads unprompted, so a mistake in it
has to stop the run with the file and the key, before any check does.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from miri_framework import config
from miri_framework.config import FrameworkConfigError, configure_from_package

#: Wiring that loads, which each case below breaks in one place.
GOOD = """\
family: demo
families:
  demo:
    policy: policy
    rules: rules
    schemas: schemas
    expected_active: 2
    expected_total_weight: 100
  tool:
    rules: rules
    subject: ["{python}", "-m", "demo", 5]
standard:
  checks_commit_sha: 1234567
  content_sha256: abc
"""


@pytest.fixture
def product(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """An importable package with the directories `GOOD` names.

    Args:
        tmp_path: Where it is written.
        monkeypatch: Puts it on the path, and the wiring back afterwards.

    Yields:
        The package directory.
    """
    package = tmp_path / "wired_product"
    for name in ("policy", "rules", "schemas"):
        (package / name).mkdir(parents=True)
    (package / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(config, "_current", config.current())
    yield package
    sys.modules.pop("wired_product", None)


@pytest.mark.unit
class TestWiring:
    """What the loader accepts, and how it refuses the rest."""

    def test_defaults_and_numbers(self, product: Path) -> None:
        """An all-digit digest is text, and the product names itself.

        Args:
            product: The package.
        """
        (product / "miri.yaml").write_text(GOOD)

        loaded = configure_from_package("wired_product")

        assert loaded.standard_pin is not None
        assert loaded.standard_pin.checks_commit_sha == "1234567"
        assert loaded.product_distribution == "wired_product"
        assert loaded.logo_filename == ""
        assert loaded.family_config("tool").subject == (
            sys.executable,
            "-m",
            "demo",
            "5",
        )

    def test_a_blank_engine_key_is_an_absent_one(self, product: Path) -> None:
        """A key left blank loads as if the line were not there.

        Args:
            product: The package.
        """
        blank = "engine:\n  logo:\n  assets_package:\n  product_distribution:\n"
        (product / "miri.yaml").write_text(GOOD + blank)

        loaded = configure_from_package("wired_product")

        assert loaded.logo_filename == ""
        assert loaded.assets_package == "wired_product"
        assert loaded.product_distribution == "wired_product"

    @pytest.mark.parametrize(
        ("old", "new", "named"),
        [
            ("    policy: policy\n", "", "policy"),
            ("family: demo", "family: other", "missing key 'other'"),
            ("    rules: rules\n    subject", "    subject", "rules"),
            ("schemas: schemas", "schemas: nowhere", "schemas points at"),
            (GOOD, "- a list\n", "_Wiring"),
        ],
    )
    def test_a_mistake_is_named(
        self, product: Path, old: str, new: str, named: str
    ) -> None:
        """The error says which file and which key.

        Args:
            product: The package.
            old: What the good file says.
            new: What this one says.
            named: What the message must hold.
        """
        (product / "miri.yaml").write_text(GOOD.replace(old, new))

        with pytest.raises(FrameworkConfigError, match="miri.yaml") as refused:
            configure_from_package("wired_product")

        assert named in str(refused.value)
