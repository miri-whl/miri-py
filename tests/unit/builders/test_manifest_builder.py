"""
Unit tests for ManifestBuilder class.
"""

from miri_py.features.generate.engine.builders.manifest_builder import ManifestBuilder


class TestManifestBuilder:
    """Test cases for ManifestBuilder."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = ManifestBuilder()

    def test_manifest_builder_initialization(self):
        """Test manifest builder initialization."""
        assert self.builder is not None

    def test_build_manifest_basic(self):
        """Test basic manifest building."""
        package_info = {
            "name": "test-package",
            "version": "1.0.0",
            "description": "Test package",
        }

        api_index = {
            "test_function": {
                "name": "test_function",
                "type": "function",
                "parameters": [],
                "returns": "str",
            }
        }

        result = self.builder.build_manifest(
            package_info=package_info, api_index=api_index
        )

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result
        assert "quick_reference" in result

    def test_build_manifest_with_complexity(self):
        """Test manifest building with complexity analysis."""
        package_info = {"name": "complex-package", "version": "2.0.0"}

        api_index = {
            "complex_function": {
                "name": "complex_function",
                "type": "function",
                "parameters": [
                    {"name": "param1", "type": "str"},
                    {"name": "param2", "type": "int"},
                ],
                "returns": "Dict[str, Any]",
            }
        }

        result = self.builder.build_manifest(
            package_info=package_info, api_index=api_index, include_complexity=True
        )

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result

    def test_build_manifest_empty_api_index(self):
        """Test manifest building with empty API index."""
        package_info = {"name": "empty-package", "version": "1.0.0"}

        api_index = {}

        result = self.builder.build_manifest(
            package_info=package_info, api_index=api_index
        )

        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result


class TestSourceEvidence:
    """Evidence-based sections: only what the source actually shows."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = ManifestBuilder()

    def _write_module(self, tmp_path, name: str, source: str):
        """Write one module file and return its path."""
        path = tmp_path / name
        path.write_text(source)
        return path

    def test_collect_env_reads_and_raises(self, tmp_path):
        """The collector records real env reads and raised exceptions."""
        from miri_py.features.generate.engine.builders.manifest_builder import (
            collect_source_evidence,
        )

        module = self._write_module(
            tmp_path,
            "config.py",
            "import os\n\n\n"
            "def load():\n"
            '    token = os.getenv("SERVICE_TOKEN")\n'
            '    url = os.environ["SERVICE_URL"]\n'
            '    region = os.environ.get("SERVICE_REGION")\n'
            "    if not token:\n"
            '        raise AuthError("missing token")\n'
            "    return token, url, region\n",
        )
        evidence = collect_source_evidence([module], root=tmp_path)
        assert set(evidence.environment_variables) == {
            "SERVICE_TOKEN",
            "SERVICE_URL",
            "SERVICE_REGION",
        }
        assert "os.getenv" in evidence.environment_variables["SERVICE_TOKEN"]
        assert "config.py:load" in evidence.raised_exceptions["AuthError"][0]

    def test_manifest_sections_from_evidence(self, tmp_path):
        """Evidenced facts populate configuration and error_handling."""
        from miri_py.features.generate.engine.builders.manifest_builder import (
            collect_source_evidence,
        )

        module = self._write_module(
            tmp_path,
            "client.py",
            "import os\n\n\n"
            "def connect():\n"
            '    key = os.getenv("CLIENT_KEY")\n'
            "    if key is None:\n"
            '        raise ValueError("CLIENT_KEY is required")\n'
            "    return key\n",
        )
        evidence = collect_source_evidence([module], root=tmp_path)
        result = self.builder.build_manifest(
            package_info={"name": "client", "version": "1.0.0"},
            api_index={},
            evidence=evidence,
        )
        assert list(result["configuration"]["environment_variables"]) == ["CLIENT_KEY"]
        assert "config_files" not in result["configuration"]
        assert "ValueError" in result["error_handling"]
        entry = result["error_handling"]["ValueError"]
        assert "client.py:connect" in entry["when"]
        # No invented causes: every cause names the raising location.
        assert all("client.py:connect" in cause for cause in entry["common_causes"])

    def test_no_fabricated_env_vars(self):
        """Nothing is invented from the package name alone."""
        result = self.builder.build_manifest(
            package_info={"name": "acme-sdk", "version": "2.0.0"},
            api_index={},
        )
        manifest_text = str(result)
        assert "ACME_SDK_API_KEY" not in manifest_text
        assert "configuration" not in result
        assert "error_handling" not in result

    def test_evidenced_manifest_is_schema_valid(self, tmp_path):
        """A manifest with evidenced sections validates against the schema."""
        import json

        import jsonschema

        from miri_py.features.generate.engine.builders.manifest_builder import (
            collect_source_evidence,
        )

        module = self._write_module(
            tmp_path,
            "api.py",
            "import os\n\n\n"
            "def call():\n"
            '    if not os.getenv("API_TOKEN"):\n'
            '        raise RuntimeError("no token")\n',
        )
        evidence = collect_source_evidence([module], root=tmp_path)
        result = self.builder.build_manifest(
            package_info={"name": "api", "version": "1.2.0"},
            # `api_index: {}` until 0.5.0, when the schema gained
            # `minProperties: 1` — a manifest indexing nothing satisfied
            # MIRI-PY-007 vacuously, which is the finding this project
            # reported and the maintainers fixed. The fixture had been
            # shaped to the weaker rule.
            api_index={"call": {"type": "function", "purpose": "Call the API."}},
            evidence=evidence,
        )
        schema = json.loads(open("src/miri_py/schemas/sdk-manifest-v1.json").read())
        jsonschema.validate(result, schema)
