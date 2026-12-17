"""Two distribution names are the same when PEP 503 says they are.

The rule existed twice byte-for-byte, in `lifecycle_builder` and
`checks/context`, and a third and *different* rule was written inline in
`standard_whl`:

    name.replace("-", "_").lower()

That maps to underscore rather than hyphen and leaves dots alone, so it
called `zope.interface` and `zope_interface` different projects. A dotted
distribution installs as `zope_interface-x.y.dist-info`, so the layer
compared the two, found no match, and reported metadata missing for a
package whose metadata was present.
"""

from __future__ import annotations

import pytest

from miri_py.core.naming import normalize_name, same_distribution

# Real distributions whose installed directory is spelled differently
# from the name people write.
DOTTED_DISTRIBUTIONS = [
    ("zope.interface", "zope_interface"),
    ("ruamel.yaml", "ruamel-yaml"),
    ("backports.tarfile", "backports_tarfile"),
]


@pytest.mark.unit
@pytest.mark.parametrize(("written", "installed"), DOTTED_DISTRIBUTIONS)
def test_a_dotted_name_matches_its_installed_directory(
    written: str, installed: str
) -> None:
    """The case the old inline rule got wrong."""
    assert same_distribution(written, installed)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("My-Pkg", "my_pkg"),
        ("My.Pkg", "my-pkg"),
        ("a--b", "a-b"),
        ("A_._B", "a-b"),
        ("UPPER", "upper"),
    ],
)
def test_separators_and_case_do_not_distinguish_a_project(
    left: str, right: str
) -> None:
    """Runs of `-`, `_` and `.` collapse; case is ignored."""
    assert same_distribution(left, right)


@pytest.mark.unit
def test_different_projects_stay_different() -> None:
    """Normalising must not make unrelated names collide."""
    assert not same_distribution("requests", "requests-oauthlib")
    assert not same_distribution("pkg-a", "pkg-b")


@pytest.mark.unit
def test_the_normal_form_is_hyphenated_and_lowercase() -> None:
    """PEP 503 names the canonical form, and it is not underscores."""
    assert normalize_name("Zope.Interface") == "zope-interface"


@pytest.mark.unit
def test_every_module_shares_one_implementation() -> None:
    """Two byte-identical copies is one rule waiting to drift."""
    from miri_py.features.generate.engine.builders.lifecycle_builder import (
        normalize_name as builder_form,
    )
    from miri_py.features.score.engine.implementations import identity

    assert builder_form is normalize_name
    assert identity.normalize_name is normalize_name
