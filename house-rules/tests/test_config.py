"""Reading `house-rules.toml`, matching its globs, and rewriting its ceilings."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from house_rules.config import (
    Ceiling,
    ConfigError,
    find_root,
    load_settings,
    matches,
    update_ceilings,
)

FULL = """\
paths = ["src"]
exclude = ["**/_gen.py"]
local-rules = ["local"]
off = ["some-rule"]

[ceilings]  # written by `house-rules baseline`
alpha = { count = 3, revision = 1 }  # why three
beta = { count = 0, revision = 2 }

[exempt]
alpha = ["src/boundary.py"]

[hooks]
stop-also = ["true"]
"""


def test_defaults_without_a_file(tmp_path: Path) -> None:
    """A repo with no file scans everything and records no ceilings.

    Args:
        tmp_path: pytest's temporary folder.
    """
    settings = load_settings(tmp_path)

    assert settings.paths == (".",)
    assert settings.ceilings == {}
    assert settings.is_scanned("any/where.py")


def test_reads_every_key(tmp_path: Path) -> None:
    """Every documented key reads into the settings.

    Args:
        tmp_path: pytest's temporary folder.
    """
    (tmp_path / "src").mkdir()
    (tmp_path / "house-rules.toml").write_text(FULL, encoding="utf-8")

    settings = load_settings(tmp_path)

    assert settings.paths == ("src",)
    assert settings.off == frozenset({"some-rule"})
    assert settings.ceiling("alpha") == Ceiling(count=3, revision=1)
    assert settings.is_exempt("alpha", "src/boundary.py")
    assert not settings.is_exempt("beta", "src/boundary.py")
    assert settings.stop_also == ("true",)
    assert not settings.is_scanned("src/pkg/_gen.py")
    assert not settings.is_scanned("tests/test_x.py")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("pathz = []\n", "unknown key"),
        ("paths = [1]\n", "list of strings"),
        ("paths = ['missing']\n", "does not exist"),
        ("[ceilings]\na = 3\n", "ceilings.a must be"),
        ("[ceilings]\na = { count = -1, revision = 1 }\n", "whole numbers"),
        ("[ceilings]\na = { count = true, revision = 1 }\n", "whole numbers"),
        ("ceilings = 3\n", "must be a table"),
        ("paths = [\n", "house-rules.toml"),
    ],
)
def test_rejects_a_malformed_file(tmp_path: Path, text: str, message: str) -> None:
    """A malformed file fails with a message that names the problem.

    Args:
        tmp_path: pytest's temporary folder.
        text: The file.
        message: Part of the expected message.
    """
    (tmp_path / "house-rules.toml").write_text(text, encoding="utf-8")

    with pytest.raises(ConfigError, match=message):
        load_settings(tmp_path)


@pytest.mark.parametrize(
    ("path", "pattern", "expected"),
    [
        ("src/pkg/_gen.py", "**/_gen.py", True),
        ("_gen.py", "**/_gen.py", True),
        ("src/pkg/_gen.py", "_gen.py", True),
        ("src/pkg/gen.py", "_gen.py", False),
        ("src/pkg/a.py", "src/*.py", False),
        ("src/a.py", "src/*.py", True),
        ("src/build/x/y.py", "src/build", True),
        ("src/boundary.py", "src/boundary.py", True),
        ("other/src/boundary.py", "src/boundary.py", False),
    ],
)
def test_globs_match_like_gitignore(path: str, pattern: str, expected: bool) -> None:
    """Globs match as ast-grep's `--globs` and `.gitignore` do.

    Args:
        path: A relative path.
        pattern: A glob.
        expected: Whether it matches.
    """
    assert matches(path, pattern) is expected


def test_find_root_prefers_the_settings_file(tmp_path: Path) -> None:
    """The root is the nearest folder with the settings file, then with `.git`.

    Args:
        tmp_path: pytest's temporary folder.
    """
    (tmp_path / ".git").mkdir()
    inner = tmp_path / "sub" / "deeper"
    inner.mkdir(parents=True)
    assert find_root(inner) == tmp_path.resolve()

    (tmp_path / "sub" / "house-rules.toml").write_text("", encoding="utf-8")
    assert find_root(inner) == (tmp_path / "sub").resolve()


def test_rewrite_keeps_the_rest_of_the_file(tmp_path: Path) -> None:
    """Rewriting a ceiling changes its line only, and adds new ones in the table.

    Args:
        tmp_path: pytest's temporary folder.
    """
    (tmp_path / "src").mkdir()
    path = tmp_path / "house-rules.toml"
    path.write_text(FULL, encoding="utf-8")

    update_ceilings(
        path, {"alpha": Ceiling(count=2, revision=1), "gamma": Ceiling(5, 1)}
    )

    text = path.read_text(encoding="utf-8")
    assert "alpha = { count = 2, revision = 1 }  # why three" in text
    assert "[ceilings]  # written by `house-rules baseline`" in text
    assert text.index("gamma =") < text.index("[exempt]")
    assert (
        text.replace("count = 2", "count = 3").replace(
            "gamma = { count = 5, revision = 1 }\n", ""
        )
        == FULL
    )
    assert tomllib.loads(text)["ceilings"]["gamma"] == {"count": 5, "revision": 1}


def test_rewrite_adds_a_table_or_a_file(tmp_path: Path) -> None:
    """A file with no table gets one at its end; a missing file is created.

    Args:
        tmp_path: pytest's temporary folder.
    """
    path = tmp_path / "house-rules.toml"
    update_ceilings(path, {"alpha": Ceiling(count=1, revision=1)})
    assert path.read_text(encoding="utf-8") == (
        "[ceilings]\nalpha = { count = 1, revision = 1 }\n"
    )

    path.write_text('paths = ["."]\n', encoding="utf-8")
    update_ceilings(path, {"alpha": Ceiling(count=1, revision=1)})
    assert path.read_text(encoding="utf-8") == (
        'paths = ["."]\n\n[ceilings]\nalpha = { count = 1, revision = 1 }\n'
    )


def test_rewrite_refuses_a_table_it_cannot_edit(tmp_path: Path) -> None:
    """A ceiling written as a sub-table is not rewritten blindly.

    Args:
        tmp_path: pytest's temporary folder.
    """
    path = tmp_path / "house-rules.toml"
    original = "[ceilings.alpha]\ncount = 1\nrevision = 1\n"
    path.write_text(original, encoding="utf-8")

    with pytest.raises(ConfigError):
        update_ceilings(path, {"alpha": Ceiling(count=0, revision=1)})
    assert path.read_text(encoding="utf-8") == original
