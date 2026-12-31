# Where the metadata lives

This page describes where the Miri Standard puts a package's agent metadata, and where `miri generate` and
`miri build` write it today.

## The standard's layout

The [Wheel Extensions specification](https://miri-whl.github.io) (§3.1) puts the metadata documents in an
`agent-metadata/` directory inside the import package. The wheel's `.dist-info/` carries index files only, such as
`AGENT_EXAMPLES.json`.

```text
package-1.0.0-py3-none-any.whl
├── package/
│   ├── __init__.py
│   ├── agent-metadata/
│   │   ├── sdk-manifest.json      # required
│   │   ├── usage-patterns.json    # required
│   │   ├── lifecycle.json         # required
│   │   └── migration-guide.json   # version-dependent
│   └── examples/
└── package-1.0.0.dist-info/
    ├── METADATA
    ├── RECORD
    └── AGENT_EXAMPLES.json
```

Because the directory sits inside the package, pip installs it unchanged to `site-packages/package/agent-metadata/`.

## What `miri generate` writes

`miri generate <path>` writes into the package directory of the project at `<path>`. For a `src/` layout project
named `greet_loc` it wrote:

```text
src/greet_loc/
├── __init__.py              # a block importing the discovery functions is appended
├── _miri.py                 # the discovery functions (get_agent_metadata, list_examples, ...)
└── agent-metadata/
    ├── README.md
    ├── lifecycle.json
    ├── sdk-manifest.json
    └── usage-patterns.json
```

`--output-dir` writes the documents somewhere else. `usage-patterns.json` is built from runnable example files.
With examples only in a top-level `examples/` directory, generation of that document fails, the message says which
folder to move them to, and the command exits 1. With the same file in `src/greet_loc/examples/`, all five files are
generated.

## What `miri build` adds

`miri build` regenerates the metadata, runs the project's own build backend, and writes the wheel to `dist/`. It
then adds `AGENT_EXAMPLES.json` to the wheel's `.dist-info/` and rewrites `RECORD` to match. With `--attest` it also
writes a conformance receipt, `MIRI-CONFORMANCE.json`, into the same `.dist-info/`.

Packaging `agent-metadata/` is the build backend's job, and `miri build` does not add it to the wheel. With
setuptools and no package-data setting, the wheel carried `_miri.py` and the examples but no `agent-metadata/`.
`miri build` warns about such a wheel and exits 0, and `miri score` fails the MUST check `MIRI-PY-006`. Declaring the
files as package data fixes it:

```toml
[tool.setuptools.package-data]
greet_loc = ["agent-metadata/*", "examples/*"]
```

Poetry and Hatch need their own settings. With Poetry, each `include` entry needs `format = ["sdist", "wheel"]`,
or the files reach the sdist and not the wheel.
[Build with metadata embedded](../guides/make-a-wheel-agent-ready.md#4-build-with-metadata-embedded) gives the
Poetry and Hatch forms in full.

Check any wheel before you publish it:

```bash
unzip -l dist/greet_loc-1.0.0-py3-none-any.whl | grep agent-metadata
```

## Reading it at run time

The generated `_miri.py` reads `Path(__file__).parent / "agent-metadata"`. Installed from the wheel above,
`greet_loc.get_agent_metadata()` returned the three JSON documents keyed by file name.

## A known mismatch

In a source checkout, `find_metadata_directory()` in `src/miri_py/core/package_layout.py` returns
`package/agent-metadata/`. When the package's parent directory is named `site-packages`, it returns the matching
`.dist-info/` directory instead. That directory holds `AGENT_EXAMPLES.json` and no metadata documents. `MiriValidator`, the version
manager and the template helpers call this function. Code that relies on it for an installed package looks in the
wrong place until the function follows §3.1.

## Tests

```bash
poetry run pytest tests/unit/core/test_metadata_directory_detection.py -v
```
