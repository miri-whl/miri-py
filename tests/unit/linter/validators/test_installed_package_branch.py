"""An installed package reaches the installed-package validator.

`standard_whl` dispatched on `package_info.package_type ==
"installed_package"`. `PackageType.INSTALLED` is `"installed"` — and the
enum's own docstring records `"installed_package"` as the spelling that
was wrong, found when it made an installed package match zero of sixteen
rules. The enum was corrected; this literal was not, and nothing related
the two.

So the branch could never be taken. `_is_source_directory` is
`package_path.is_dir()`, which matches any directory, so every installed
package fell through to the source-directory validator. The 241-line
installed-package validator has exactly one call site, and it was this
one.

These tests are about dispatch, not about what each branch decides.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.constants.validation import PackageType

pytestmark = pytest.mark.unit


class TestPackageTypeDispatch:
    """Which branch a package type reaches."""

    def test_no_package_type_spells_installed_package(self) -> None:
        """The literal names no member, which is why the branch was dead.

        If a future resync introduces a member with this value the
        comparison would start working by accident, and this test says
        so rather than letting it look intentional.
        """
        assert not [m for m in PackageType if m.value == "installed_package"]

    def test_installed_reaches_the_installed_validator(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An installed package dispatches to its own validator.

        Before the fix this lands in `_validate_source_directory`,
        because a directory satisfies `_is_source_directory`.
        """
        from miri_py.core.models import AppConfig
        from miri_py.linter.models.results import PackageInfo
        from miri_py.linter.validators.standard_whl import StandardWHLValidator

        reached: list[str] = []
        validator = StandardWHLValidator(AppConfig())
        for name in (
            "_validate_installed_package",
            "_validate_source_directory",
            "_validate_wheel_file",
        ):
            monkeypatch.setattr(
                validator,
                name,
                lambda *args, _n=name, **kwargs: reached.append(_n),
            )

        package_dir = tmp_path / "demo_pkg"
        package_dir.mkdir()
        validator.validate(
            package_dir,
            PackageInfo(
                name="demo-pkg",
                version="1.0.0",
                path=package_dir,
                package_type=PackageType.INSTALLED,
                size_bytes=0,
            ),
        )
        assert reached == ["_validate_installed_package"], (
            f"an installed package reached {reached}, not the "
            "installed-package validator"
        )
