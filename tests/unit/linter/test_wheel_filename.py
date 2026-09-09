"""A wheel's filename, parsed once — PEP 427 §1.1.

Five places took a wheel name apart with `name.split("-")` and disagreed
about what a valid one is: `len(parts) >= 1`, `>= 2`, `< 5` a rejection,
`>= 5`, and `< 5` again. Every one read `parts[0]` as distribution and
`parts[1]` as version. Four rules for one grammar — a two-component name
was a wheel to one caller and not to another, with nothing saying which
was right.

`main._parse_wheel_filename` also carried a dead build-tag branch:
`if len(parts) > 5: version = parts[1]`, assigning the value it already
held. The build tag shifts every tag AFTER the version, not the version,
so the branch was reaching for something that needed positional parsing
to express.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.wheel_filename import WheelFilename


class TestTheGrammar:
    """distribution-version(-build)?-python-abi-platform."""

    @pytest.mark.unit
    def test_a_five_component_name(self) -> None:
        parsed = WheelFilename.parse("pkg-1.0-py3-none-any.whl")

        assert parsed is not None
        assert (parsed.distribution, parsed.version) == ("pkg", "1.0")
        assert parsed.python_tag == "py3"
        assert parsed.platform_tag == "any"
        assert parsed.has_build_tag is False

    @pytest.mark.unit
    def test_the_optional_build_tag_shifts_the_tags_not_the_version(self) -> None:
        """What the dead branch was reaching for.

        With a build tag the name has six components, and it is the
        interpreter/abi/platform tags that move — the version stays at
        index one either way, which is why re-assigning it was a no-op.
        """
        parsed = WheelFilename.parse("pkg-1.0-42-cp311-cp311-linux_x86_64.whl")

        assert parsed is not None
        assert parsed.version == "1.0"
        assert parsed.build == "42"
        assert parsed.python_tag == "cp311"
        assert parsed.platform_tag == "linux_x86_64"
        assert parsed.has_build_tag is True

    @pytest.mark.unit
    def test_the_extension_is_optional(self) -> None:
        """Callers passed `.stem` in some places and `.name` in others."""
        with_extension = WheelFilename.parse("pkg-1.0-py3-none-any.whl")
        without = WheelFilename.parse("pkg-1.0-py3-none-any")

        assert with_extension == without

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "name",
        [
            "broken.whl",
            "a-b.whl",
            "a-b-c.whl",
            "a-b-c-d.whl",
            "a-b-c-d-e-f-g.whl",
        ],
    )
    def test_a_name_that_is_not_a_wheel_name_is_declined(self, name: str) -> None:
        """None, not a partly-filled object.

        Callers that accepted two components were reading `parts[1]` as a
        version when it was an interpreter tag. Declining is the only
        answer that cannot be misread.
        """
        assert WheelFilename.parse(name) is None


class TestDerivedDirectories:
    """The names a conforming wheel must use, derived from the filename."""

    @pytest.mark.unit
    def test_the_dist_info_directory(self) -> None:
        parsed = WheelFilename.parse("my_pkg-2.1.0-py3-none-any.whl")

        assert parsed is not None
        assert parsed.dist_info_directory() == "my_pkg-2.1.0.dist-info/"

    @pytest.mark.unit
    def test_the_data_directory(self) -> None:
        parsed = WheelFilename.parse("my_pkg-2.1.0-py3-none-any.whl")

        assert parsed is not None
        assert parsed.data_directory() == "my_pkg-2.1.0.data/"

    @pytest.mark.unit
    def test_a_build_tag_does_not_appear_in_either(self) -> None:
        """Both are named for distribution and version only.

        A parser that mis-assigned the version because of a build tag
        would produce a wrong expected directory, and the naming checks
        would report every file in a correct wheel.
        """
        parsed = WheelFilename.parse("pkg-1.0-42-py3-none-any.whl")

        assert parsed is not None
        assert parsed.dist_info_directory() == "pkg-1.0.dist-info/"
        assert parsed.data_directory() == "pkg-1.0.data/"

    @pytest.mark.unit
    def test_reading_from_a_path(self) -> None:
        assert WheelFilename.of(
            Path("/tmp/dist/pkg-1.0-py3-none-any.whl")
        ) == WheelFilename.parse("pkg-1.0-py3-none-any.whl")


class TestNoHandWrittenParsers:
    """The guardrail: four rules for one grammar is how they diverged."""

    @pytest.mark.unit
    def test_nothing_splits_a_wheel_name_by_hand(self) -> None:
        import ast

        root = Path(__file__).resolve().parents[3] / "src" / "miri_py"
        offenders: list[str] = []
        for source in root.rglob("*.py"):
            if source.name == "wheel_filename.py" or "agent-metadata" in source.parts:
                continue
            try:
                tree = ast.parse(source.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, ValueError):
                continue
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "split"
                    and len(node.args) == 1
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "-"
                ):
                    continue
                target = ast.unparse(node.func.value)
                if "wheel" in target.lower() or "filename" in target.lower():
                    offenders.append(
                        f"{source.relative_to(root)}:{node.lineno}  {target}"
                    )

        assert offenders == [], (
            "a wheel filename was split by hand instead of parsed by "
            f"WheelFilename: {offenders}"
        )
