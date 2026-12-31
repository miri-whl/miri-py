"""What a project declares in pyproject.toml must not cost it a document.

One long description, or one repository URL written for git over SSH, stopped
both `sdk-manifest.json` and `lifecycle.json`. Poetry's own `repository` key
was ignored without a word.
"""

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator

PROJECT: Final[str] = '[project]\nname = "demopkg"\nversion = "1.0.0"\n'
POETRY: Final[str] = '[tool.poetry]\nname = "demopkg"\nversion = "1.0.0"\n'
REPOSITORY: Final[str] = "https://example.org/demopkg"
OTHER_REPOSITORY: Final[str] = "https://example.org/other"
SSH_REPOSITORY: Final[str] = "git@example.org:team/demopkg.git"
LONG_DESCRIPTION: Final[str] = "word " * 150


def _generator(tmp_path: Path, pyproject: str) -> MetadataGenerator:
    """A generator over a one-module project.

    Args:
        tmp_path: The test's own folder.
        pyproject: The text of its pyproject.toml.

    Returns:
        The generator, with nothing written yet.
    """
    package = tmp_path / "src" / "demopkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Demo."""\n')
    (tmp_path / "pyproject.toml").write_text(pyproject)
    return MetadataGenerator(project_path=tmp_path)


def _source_repository(generator: MetadataGenerator) -> str | None:
    """The repository the generated lifecycle.json names.

    Args:
        generator: The generator to run.

    Returns:
        The URL, or None when the document names none.
    """
    generator.generate_lifecycle()
    document = json.loads((generator.output_dir / "lifecycle.json").read_text())
    repository: str | None = document["identity"].get("source_repository")
    return repository


def _security_policy(generator: MetadataGenerator) -> str | None:
    """The security policy the generated lifecycle.json names.

    Args:
        generator: The generator to run.

    Returns:
        The URL, or None when the document names none.
    """
    generator.generate_lifecycle()
    document = json.loads((generator.output_dir / "lifecycle.json").read_text())
    policy: str | None = document["support"].get("security_policy")
    return policy


@pytest.mark.unit
class TestALongDescription:
    """No packaging standard limits a description to 500 characters."""

    def test_both_documents_are_written(self, tmp_path: Path) -> None:
        """Neither document uses the description, so neither may fail on it.

        Args:
            tmp_path: The test's own folder.
        """
        generator = _generator(
            tmp_path, f'{PROJECT}description = "{LONG_DESCRIPTION}"\n'
        )

        generator.generate_lifecycle()
        generator.generate_sdk_manifest()

        assert (generator.output_dir / "lifecycle.json").exists()
        assert (generator.output_dir / "sdk-manifest.json").exists()


@pytest.mark.unit
class TestPoetrysRepositoryKey:
    """Poetry names the repository with a key of its own, outside `urls`."""

    def test_the_key_is_read(self, tmp_path: Path) -> None:
        """The URL reaches lifecycle.json.

        Args:
            tmp_path: The test's own folder.
        """
        generator = _generator(tmp_path, f'{POETRY}repository = "{REPOSITORY}"\n')

        assert _source_repository(generator) == REPOSITORY

    def test_the_key_wins_over_the_url_table(self, tmp_path: Path) -> None:
        """The key says exactly what it is; a URL entry is matched by name.

        Args:
            tmp_path: The test's own folder.
        """
        generator = _generator(
            tmp_path,
            f'{POETRY}repository = "{REPOSITORY}"\n'
            f'[tool.poetry.urls]\nSource = "{OTHER_REPOSITORY}"\n',
        )

        assert _source_repository(generator) == REPOSITORY


@pytest.mark.unit
class TestAUrlTheDocumentCannotCarry:
    """An unusable URL is left out and named; the documents still come out."""

    def test_an_ssh_repository_is_left_out(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Both documents are written, and the warning quotes the URL once.

        Args:
            tmp_path: The test's own folder.
            capsys: Captures the warning.
        """
        generator = _generator(
            tmp_path, f'{PROJECT}[project.urls]\nRepository = "{SSH_REPOSITORY}"\n'
        )

        assert _source_repository(generator) is None
        generator.generate_sdk_manifest()

        assert (generator.output_dir / "sdk-manifest.json").exists()
        assert capsys.readouterr().err.count(SSH_REPOSITORY) == 1

    @pytest.mark.parametrize(
        "policy", ["mailto:security@example.org", "http://example.org/security"]
    )
    def test_a_security_policy_must_be_https(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], policy: str
    ) -> None:
        """The standard's schema accepts only https for the policy.

        Args:
            tmp_path: The test's own folder.
            capsys: Captures the warning.
            policy: A URL the schema refuses.
        """
        generator = _generator(
            tmp_path, f'{PROJECT}[project.urls]\nSecurity = "{policy}"\n'
        )

        assert _security_policy(generator) is None
        assert policy in capsys.readouterr().err

    def test_usable_urls_pass_without_a_warning(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The control: a web URL is written and nothing is said about it.

        Args:
            tmp_path: The test's own folder.
            capsys: Captures any warning.
        """
        generator = _generator(
            tmp_path, f'{PROJECT}[project.urls]\nRepository = "{REPOSITORY}"\n'
        )

        assert _source_repository(generator) == REPOSITORY
        assert REPOSITORY not in capsys.readouterr().err
