"""The resources a client reads: the last score report and the agent metadata (M7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.app.mcp import Workspace
from miri_py.app.mcp.resources import (
    RESOURCES,
    URI_METADATA,
    ResourceMissing,
    ResourceSpec,
    last_score_report,
    metadata_index,
    metadata_json,
    metadata_markdown,
)
from miri_py.core.service import ServiceError

PACKAGE = "sample_pkg"
LIFECYCLE = '{"miri_lifecycle_version": "1.0"}'
README = "# sample_pkg agent metadata\n"


def _project(tmp_path: Path, *, metadata: bool = True) -> Workspace:
    """A src-layout project, with agent-metadata documents when asked.

    Args:
        tmp_path: pytest's per-test folder.
        metadata: Whether to write the agent-metadata folder.

    Returns:
        The workspace serving it.
    """
    project = tmp_path / "proj"
    package = project / "src" / PACKAGE
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    if metadata:
        folder = package / "agent-metadata"
        folder.mkdir()
        (folder / "lifecycle.json").write_text(LIFECYCLE)
        (folder / "README.md").write_text(README)
        (folder / "notes.txt").write_text("not a served document")
    return Workspace(project.resolve())


def _answer(*_: object) -> str:
    """A stand-in body for a row the test only builds.

    Returns:
        Nothing of interest.
    """
    return ""


@pytest.mark.unit
class TestTheTable:
    """Each row is one the server can bind."""

    def test_names_and_uris_are_unique(self) -> None:
        """A client tells resources apart by both."""
        assert len({spec.name for spec in RESOURCES}) == len(RESOURCES)
        assert len({spec.uri for spec in RESOURCES}) == len(RESOURCES)

    @pytest.mark.parametrize(
        "uri",
        ["miri://project/{document}.json", "miri://project/{name}/{name}.json"],
    )
    def test_a_template_holds_only_its_one_variable(self, uri: str) -> None:
        """The server binds `{name}` and nothing else."""
        with pytest.raises(ValueError, match="exactly one variable"):
            ResourceSpec(uri, "bad", "Bad", "", "application/json", _answer)

    def test_a_template_is_told_from_a_fixed_uri(self) -> None:
        """The SDK registers the two kinds differently."""
        templated = {spec.uri: spec.templated for spec in RESOURCES}
        assert templated[URI_METADATA] is False
        assert templated[f"{URI_METADATA}/{{name}}.json"] is True


@pytest.mark.unit
class TestTheLastReport:
    """What score produced last, read again without a path."""

    def test_nothing_scored_is_not_found(self, tmp_path: Path) -> None:
        """A new server has no report to give."""
        with pytest.raises(ResourceMissing, match="call score"):
            last_score_report(Workspace(tmp_path))

    def test_the_newest_report_is_served(self, tmp_path: Path) -> None:
        """Each score replaces the one before it."""
        workspace = Workspace(tmp_path)
        workspace.reports.keep({"target": "first"})
        workspace.reports.keep({"target": "second"})
        assert json.loads(last_score_report(workspace)) == {"target": "second"}

    def test_each_workspace_keeps_its_own(self, tmp_path: Path) -> None:
        """Two servers in one process do not share a report."""
        scored, fresh = Workspace(tmp_path), Workspace(tmp_path)
        scored.reports.keep({"target": "scored"})
        assert fresh.reports.latest() is None


@pytest.mark.unit
class TestTheIndex:
    """Where the metadata is and what is in it."""

    def test_documents_are_listed_with_their_uris(self, tmp_path: Path) -> None:
        """JSON and Markdown documents are served; nothing else is listed."""
        index = json.loads(metadata_index(_project(tmp_path)))
        assert index["package"] == f"src/{PACKAGE}"
        assert index["folder"] == f"src/{PACKAGE}/agent-metadata"
        assert index["exists"] is True
        assert [(doc["name"], doc["mime_type"]) for doc in index["documents"]] == [
            ("README.md", "text/markdown"),
            ("lifecycle.json", "application/json"),
        ]
        assert index["documents"][1]["uri"] == f"{URI_METADATA}/lifecycle.json"
        assert index["documents"][1]["size"] == len(LIFECYCLE)

    def test_a_folder_not_generated_yet_is_empty(self, tmp_path: Path) -> None:
        """The index says where it would be, before generate writes it."""
        index = json.loads(metadata_index(_project(tmp_path, metadata=False)))
        assert index["exists"] is False
        assert index["documents"] == []

    def test_a_project_without_a_package_is_not_found(self, tmp_path: Path) -> None:
        """There is no folder to name, and plan_init is where to start."""
        with pytest.raises(ResourceMissing, match="plan_init"):
            metadata_index(Workspace(tmp_path.resolve()))

    def test_a_document_linked_out_is_not_listed(self, tmp_path: Path) -> None:
        """Reading it would be refused, so the index does not offer it."""
        workspace = _project(tmp_path)
        secret = tmp_path / "secret.json"
        secret.write_text("{}")
        folder = workspace.root / "src" / PACKAGE / "agent-metadata"
        (folder / "leak.json").symlink_to(secret)
        index = json.loads(metadata_index(workspace))
        assert "leak.json" not in {doc["name"] for doc in index["documents"]}

    def test_a_folder_linked_out_is_refused(self, tmp_path: Path) -> None:
        """The folder itself leads out of the project."""
        workspace = _project(tmp_path, metadata=False)
        outside = tmp_path / "elsewhere"
        outside.mkdir()
        (workspace.root / "src" / PACKAGE / "agent-metadata").symlink_to(outside)
        with pytest.raises(ServiceError) as raised:
            metadata_index(workspace)
        assert raised.value.code is ErrorCode.USAGE_ERROR


@pytest.mark.unit
class TestADocument:
    """One document, read by name."""

    def test_json_and_markdown_are_read(self, tmp_path: Path) -> None:
        """Each template serves its own suffix."""
        workspace = _project(tmp_path)
        assert metadata_json(workspace, "lifecycle") == LIFECYCLE
        assert metadata_markdown(workspace, "README") == README

    def test_a_missing_document_is_not_found(self, tmp_path: Path) -> None:
        """The error names the folder, and generate as the way to fill it."""
        with pytest.raises(ResourceMissing, match="plan_generate"):
            metadata_json(_project(tmp_path), "sdk-manifest")

    def test_a_document_linked_out_is_refused(self, tmp_path: Path) -> None:
        """The link is followed before the containment check."""
        workspace = _project(tmp_path)
        secret = tmp_path / "secret.json"
        secret.write_text("{}")
        folder = workspace.root / "src" / PACKAGE / "agent-metadata"
        (folder / "leak.json").symlink_to(secret)
        with pytest.raises(ServiceError) as raised:
            metadata_json(workspace, "leak")
        assert raised.value.code is ErrorCode.USAGE_ERROR

    def test_a_name_that_climbs_out_is_refused(self, tmp_path: Path) -> None:
        """The SDK refuses `..` first; the workspace refuses it as well."""
        workspace = _project(tmp_path)
        (tmp_path / "secret.json").write_text("{}")
        with pytest.raises(ServiceError):
            metadata_json(workspace, "../../../../secret")
