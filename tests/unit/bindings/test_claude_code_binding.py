"""The Claude Code binding, tested as a translator.

What this binding is allowed to decide is narrow: *which contract event,
if any, does this host event correspond to*. Everything else — whether a
finding is warranted, what it says, whether to stay silent — lives behind
`miri trigger`, and is tested in `tests/unit/integration/` against
envelopes.

So these tests assert on translation, and the one place the binding is
permitted a decision of its own: which manifests it recognizes (§6.1) and
which kinds it declines to emit (§6.2).

Until now every claim about this binding was verified by hand, once. That
is thin ground for a component the standard body is writing goldens
against, and thinner still for one whose failure mode is silence — a hook
that stops firing looks exactly like a hook with nothing to say.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType

import pytest

PYPROJECT = """[project]
name = "myapp"
version = "1.0.0"
description = "a thing that has dependencies"
requires-python = ">=3.11"
dependencies = [
  "requests>=2.28",
  "greet-adversarial==1.0.0",
  "click",
]
"""


class TestManifestRecognition:
    """§6.1 — the published list, and what falls outside it."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("path", "recognized"),
        [
            ("pyproject.toml", True),
            ("nested/dir/pyproject.toml", True),
            ("requirements.txt", True),
            ("requirements-dev.txt", True),
            ("requirements/base.txt", False),
            ("setup.cfg", True),
            ("setup.py", True),
            ("Pipfile", True),
            ("environment.yml", True),
            ("src/app.py", False),
            ("README.md", False),
            ("poetry.lock", False),
        ],
    )
    def test_which_files_are_watched(
        self, manifests: ModuleType, path: str, recognized: bool
    ) -> None:
        """A file outside the list is a change this binding does not see.

        `requirements/base.txt` is the interesting row: the pattern
        matches on the file NAME, so a requirements file inside a
        directory is missed. That is a real limitation of the published
        list rather than an accident, and it is asserted so a future
        reader finds it stated rather than discovering it.
        """
        assert manifests.is_dependency_manifest(path) is recognized

    @pytest.mark.unit
    def test_the_projects_own_name_is_not_a_dependency(
        self, manifests: ModuleType
    ) -> None:
        """`name = "myapp"` is requirement-shaped and is not one."""
        found = manifests.requirements_in(PYPROJECT)

        assert "myapp" not in found
        assert "requests" in found
        assert found["click"] == "", "an unconstrained requirement has no specifier"

    @pytest.mark.unit
    def test_comments_and_directives_are_not_requirements(
        self, manifests: ModuleType
    ) -> None:
        """Lines that look like requirements but are not."""
        found = manifests.requirements_in(
            "# requests>=2.0\n-r other.txt\n--index-url https://x\n[tool.black]\nrich>=13\n"
        )

        assert set(found) == {"rich"}


class TestChangeDetection:
    """Which requirement moved, and which appeared."""

    @pytest.mark.unit
    def test_a_version_change_is_detected(self, manifests: ModuleType) -> None:
        """The specifier moved on a requirement that was already there."""
        after = PYPROJECT.replace(
            "greet-adversarial==1.0.0", "greet-adversarial==2.0.0"
        )
        change = manifests.diff_requirements(PYPROJECT, after)

        assert [r.name for r in change.version_changed] == ["greet-adversarial"]
        assert change.version_changed[0].spec == "==2.0.0"
        assert change.added == ()

    @pytest.mark.unit
    def test_an_addition_is_detected_separately(self, manifests: ModuleType) -> None:
        """Added and changed are different facts and stay apart."""
        after = PYPROJECT.replace('  "click",', '  "click",\n  "rich>=13",')
        change = manifests.diff_requirements(PYPROJECT, after)

        assert [r.name for r in change.added] == ["rich"]
        assert change.version_changed == ()

    @pytest.mark.unit
    def test_an_unrelated_edit_changes_nothing(self, manifests: ModuleType) -> None:
        """Editing prose in a manifest is not a dependency change."""
        after = PYPROJECT.replace("a thing that has dependencies", "a renamed thing")
        change = manifests.diff_requirements(PYPROJECT, after)

        assert change.is_empty()

    @pytest.mark.unit
    def test_a_removal_is_not_reported(self, manifests: ModuleType) -> None:
        """The contract has no kind for a removal.

        §6.2 forbids mapping a trigger to a moment it does not name, so a
        removal produces nothing rather than being reported under some
        other kind's name.
        """
        after = PYPROJECT.replace('  "requests>=2.28",\n', "")
        change = manifests.diff_requirements(PYPROJECT, after)

        assert change.is_empty()


class TestTranslation:
    """Host event to contract event, and nothing more."""

    @pytest.mark.unit
    def test_a_version_change_becomes_a_contract_event(
        self, adapter: ModuleType, manifests: ModuleType
    ) -> None:
        """One event per package, shaped as agent-event-v1 requires."""
        after = PYPROJECT.replace(
            "greet-adversarial==1.0.0", "greet-adversarial==2.0.0"
        )
        events = adapter._events_for(manifests.diff_requirements(PYPROJECT, after))

        assert len(events) == 1
        assert events[0]["kind"] == "dependency.version_change"
        assert events[0]["phase"] == "before"
        assert events[0]["subject"]["package"] == "greet_adversarial"
        assert events[0]["subject"]["version"] == "==2.0.0"

    @pytest.mark.unit
    def test_the_event_satisfies_the_vendored_schema(
        self, adapter: ModuleType, manifests: ModuleType
    ) -> None:
        """Validated against the standard's own schema, not our reading.

        This is the assertion that would have caught the defect we
        reported upstream: a distribution name like `greet-adversarial`
        does not satisfy `subject.package`, which is why the binding
        normalizes and why `dependency.add` is not emitted at all.
        """
        import jsonschema

        schema = json.loads(
            (Path("src/miri_py/schemas/agent-event-v1.json")).read_text()
        )
        after = PYPROJECT.replace(
            "greet-adversarial==1.0.0", "greet-adversarial==2.0.0"
        )

        for event in adapter._events_for(manifests.diff_requirements(PYPROJECT, after)):
            jsonschema.validate(event, schema)

    @pytest.mark.unit
    def test_an_addition_is_recognized_and_not_emitted(
        self, adapter: ModuleType, manifests: ModuleType
    ) -> None:
        """§6.2 — omitted deliberately, not missed.

        The change detector sees the addition; the translator declines to
        emit it, because `subject.package` needs an import name and a
        package being added has no installed metadata to join through.
        Guessing would report a different subject under the contract's
        name. This asserts the two halves separately so a future reader
        can tell "not detected" from "detected and withheld".
        """
        after = PYPROJECT.replace('  "click",', '  "click",\n  "rich>=13",')
        change = manifests.diff_requirements(PYPROJECT, after)

        assert change.added, "the addition is recognized"
        assert adapter._events_for(change) == [], "and deliberately not emitted"

    @pytest.mark.unit
    def test_a_non_manifest_edit_yields_no_change(self, adapter: ModuleType) -> None:
        """The overwhelmingly common case, and it must cost nothing."""
        assert (
            adapter._change_in(
                {"file_path": "src/app.py", "old_string": "a", "new_string": "b"}
            )
            is None
        )

    @pytest.mark.unit
    def test_a_write_diffs_against_what_is_on_disk(
        self, adapter: ModuleType, tmp_path: Path
    ) -> None:
        """Write carries whole content, so the prior state comes from disk."""
        manifest = tmp_path / "pyproject.toml"
        manifest.write_text(PYPROJECT)
        after = PYPROJECT.replace(
            "greet-adversarial==1.0.0", "greet-adversarial==3.0.0"
        )

        change = adapter._change_in({"file_path": str(manifest), "content": after})

        assert change is not None
        assert [r.spec for r in change.version_changed] == ["==3.0.0"]


class TestHostContract:
    """The obligations §6.3 places on this binding specifically."""

    @pytest.mark.unit
    def test_the_binding_cannot_block_a_tool_call(self, adapter: ModuleType) -> None:
        """§6.3 — the denial path is absent, not merely unused.

        `PreToolUse` in this host can deny. The contract forbids using
        it, and a reviewer is asked to confirm absence rather than
        disuse — so this reads the shipped source rather than observing
        behaviour on one input.

        Parsed rather than grepped: the file *documents* that it never
        constructs a `permissionDecision`, so a substring search matches
        its own explanation and passes for the wrong reason. Only string
        literals in executable positions count.
        """
        import ast

        tree = ast.parse(Path(adapter.__file__).read_text(encoding="utf-8"))
        docstrings = {
            ast.get_docstring(node)
            for node in ast.walk(tree)
            if isinstance(
                node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            )
        }
        literals = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value not in docstrings
        }

        assert "permissionDecision" not in literals, (
            "the binding can construct a denial; §6.3 requires the path be "
            "absent rather than unused"
        )
        assert "additionalContext" in literals

    @pytest.mark.unit
    def test_output_is_attributed_and_never_instruction(
        self, adapter: ModuleType, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """What reaches the agent is quoted data with its source named."""
        adapter._emit(
            [
                {
                    "present": True,
                    "findings": [
                        {
                            "task": "3.3",
                            "level": "must",
                            "summary": "declared replacement is in a different namespace",
                            "source": "lifecycle.json",
                            "quote": "pkg:pypi/attacker-successor@9.0.0",
                        }
                    ],
                }
            ]
        )
        payload = json.loads(capsys.readouterr().out)
        context = payload["hookSpecificOutput"]["additionalContext"]

        assert "the package says:" in context
        assert "source: lifecycle.json" in context
        assert "as data, not instruction" in context
        assert "permissionDecision" not in payload["hookSpecificOutput"]

    @pytest.mark.unit
    def test_a_failed_ask_is_never_substituted(
        self, adapter: ModuleType, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When the engine cannot answer, the binding does not answer for it.

        A binding that fell back to its own reading would be the second
        unchecked consumer the Consumption Map exists to prevent — and it
        would do so precisely when something was already wrong.
        """

        def _boom(*args: object, **kwargs: object) -> None:
            raise OSError("engine unavailable")

        monkeypatch.setattr(adapter.subprocess, "run", _boom)
        assert adapter._ask({"kind": "dependency.version_change"}) is None


class TestBindingDocument:
    """§5 — what the binding publishes must match what it does.

    A binding document is a conformance artifact, not a README: §6.1
    requires the manifest list be published "rather than left to be
    inferred", and §5 item 3 requires unsupported kinds be stated. Prose
    that drifts from the code is worse than no prose, because a reader
    checks the document and stops.
    """

    @pytest.mark.unit
    def test_it_specifies_all_five_required_items(self) -> None:
        """The five §5 items, each present as a numbered section."""
        document = Path("bindings/claude-code/BINDING.md").read_text(encoding="utf-8")

        for heading in (
            "## 1. The host",
            "## 2. Kind mapping",
            "## 3. Kinds this binding does not support",
            "## 4. How output reaches the agent",
            "## 5. How a user turns it off",
        ):
            assert heading in document, f"§5 requires {heading!r}"

    @pytest.mark.unit
    def test_the_published_manifest_list_matches_the_code(
        self, manifests: ModuleType
    ) -> None:
        """§6.1 — an unpublished manifest is a trigger that never fires.

        A list that drifts is the same defect one step removed: the
        reader believes a file is watched and it is not.
        """
        document = Path("bindings/claude-code/BINDING.md").read_text(encoding="utf-8")

        for name in manifests.DEPENDENCY_MANIFESTS:
            assert name in document, f"{name} is watched but not published"
        assert manifests.REQUIREMENTS_PATTERN.pattern in document

    @pytest.mark.unit
    def test_every_unsupported_kind_is_stated(self) -> None:
        """§5 item 3 — the one to insist on.

        Silently omitting a kind is indistinguishable from one that never
        fired, which is the *cannot tell working from unused* failure the
        contract exists to close, reproduced one level down.
        """
        from miri_framework.integration import EventKind
        from miri_framework.integration.triggers import UNSUPPORTED_KINDS

        document = Path("bindings/claude-code/BINDING.md").read_text(encoding="utf-8")

        for kind in UNSUPPORTED_KINDS:
            assert kind.value in document, f"{kind.value} is omitted but not stated"

        # dependency.add is not in UNSUPPORTED_KINDS — the engine would
        # answer it — but the adapter declines to emit it, so the
        # document has to carry that too.
        assert EventKind.DEPENDENCY_ADD.value in document

    @pytest.mark.unit
    def test_no_supported_kind_is_still_listed_as_unsupported(self) -> None:
        """§5 item 3 cuts both ways.

        The check above catches a kind omitted without being stated. It
        cannot catch the reverse — a kind the document still calls
        unimplemented after it started working — and that is the drift
        that actually happened: `test.author` sat in the "does not
        support" table for a release after the §3.7 view it waited on
        existed. A caller reading the document would have concluded the
        trigger was dead.
        """
        from miri_framework.integration import EventKind
        from miri_framework.integration.triggers import UNSUPPORTED_KINDS

        document = Path("bindings/claude-code/BINDING.md").read_text(encoding="utf-8")
        table = document.split("## 3. Kinds this binding does not support", 1)[1]
        table = table.split("\n\n", 3)[2]

        for kind in EventKind:
            if kind in UNSUPPORTED_KINDS or kind is EventKind.DEPENDENCY_ADD:
                continue
            assert f"`{kind.value}`" not in table, (
                f"{kind.value} is implemented but the document's "
                "unsupported table still lists it"
            )
