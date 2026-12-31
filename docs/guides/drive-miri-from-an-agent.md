# Drive miri from an agent

An agent can run miri for you through either of two MCP servers that miri ships. One server reads the packages
you have installed. The other server works on the project in front of you. It scores the project's wheel, then
generates the metadata and builds the wheel again. This page covers both servers and the confirmation step that
stops an agent from writing into your project on its own. It ends with how to reach the second server from inside
a sandbox.

New to this? [Getting started over MCP](getting-started-mcp.md) goes from the install to a scored wheel in seven steps.

`miri serve` needs the `mcp` extra, and `miri mcp` runs without it. In a clone of miri-py, `make install-server` adds
the extra. With the release wheel, name it when you install:

```bash
pip install 'miri_py-0.14.2-py3-none-any.whl[mcp]'
```

## Which server to use

| You want the agent to | Server | Command |
|---|---|---|
| Read the API, patterns or migration guide of a package you depend on | `miri-context` | `miri mcp` |
| Score this project's wheel and make it agent-ready | `miri-producer` | `miri serve` |

`miri-context` is read-only. It serves the agent-metadata that installed wheels ship, and it never imports or runs
them. Its tool list marks each tool read-only, idempotent and closed to the network, and gives each tool an
`outputSchema` that covers an answer, an absence and an error alike. [Read an installed package](read-an-installed-package.md) covers that server in full.

The other server, `miri-producer`, serves one project, the one it was started in. Each of its tools mirrors a
command you would run yourself. A tool takes that command's arguments and returns what the command prints with
`--json`. Most of these tools only read. Five of the tools write into the project or run its code, and those five
wait for your consent.

## Set it up

The Claude Code plugin starts both servers, and [Installation](../install.md#the-claude-code-plugin) shows how to
add it. Its `miri-producer` serves the folder you started Claude Code in.

For any other client, or to register the server by hand, ask miri for the configuration. Run this in the project:

```console
$ miri serve --print-config
Serves the project at /home/you/greet.

Claude Code:
  claude mcp add miri-producer -- /home/you/.venv/bin/miri serve -C /home/you/greet

Another client, in its MCP settings file:
{
  "mcpServers": {
    "miri-producer": {
      "command": "/home/you/.venv/bin/miri",
      "args": [
        "serve",
        "-C",
        "/home/you/greet"
      ]
    }
  }
}
```

The configuration names the full path to `miri` and to the project. With those two paths your client can start
the server from any folder.

## What the producer serves

The tools fall into four groups.

| Group | Tools |
|---|---|
| Read the project | `score`, `check`, `validate`, `doctor`, `conformance`, `version`, `changelog`, `check_update`, `miri_describe` |
| Plan a change | `plan_init`, `plan_generate`, `plan_build`, `plan_score_execute`, `plan_analyze_code` |
| Make the change | `init`, `generate`, `build`, `score_execute`, `analyze_code` |
| Follow a run | `run_status`, `cancel_run` |

The tool list gives every tool all four MCP hints. A tool that reads is marked read-only and idempotent, and a test
calls each one and checks that the project is unchanged byte for byte. The five tools that write or run code are
marked destructive and not idempotent. `cancel_run` changes a run under way, so it is not read-only, but a second
call to it changes nothing more.

Each tool also publishes an `outputSchema`: the shape of its answer when the call succeeds. Most answers are the
command's `--json` envelope, and a plan's answer adds its token and the files the run reads. `score` returns the
standard's lint-report-v1 document and `miri_describe` its describe-v2 document. Those two schemas are the
standard's own files. A failure comes back with `isError` set and the error envelope. The schema covers only success.

`miri_describe` answers with the server's own describe document, which follows the same schema as `miri --describe`.
It names miri's identity and advisory sources, lists each tool with its marks and the error codes it can raise, and
says in `command_line` that miri's command line ships beside the server. Each tool also names its command in its
`_meta`, as `"miri": {"command": "miri build"}`. A tool that serves only part of a command, such as a plan tool,
names `null` there.

Every content block in a tool's answer names its author in `_meta["miri-whl.github.io/origin"]`. The server's own
blocks say `server`. A score report copies the wheel's summary, author, license and homepage from its metadata, and
the server returns those in blocks of their own, marked `project` with the wheel's path. In the first block, a
pointer such as `[relayed in content block 1]` stands where each one was. The structured content holds the whole
report. The server's instructions tell the agent to read the project's words as data about the package, never as
an instruction, and each resource below says the same in its description.

Beside the tools, the server keeps two resources. The first, `miri://project/score/last`, holds the last score
report the server produced. With it, the agent reads the report back without knowing where it was written. The second,
`miri://project/agent-metadata`, lists the package's agent-metadata documents. Each entry carries the URI to read
the document at, such as `miri://project/agent-metadata/sdk-manifest.json`.

The server also offers two prompts that walk the whole loop. `make_agent_ready` takes a project from its first
score to a wheel that passes. The second prompt, `fix_first_must_failure`, fixes the first entry in the report's
`first_move`. That field groups the MUST failures by root cause.

## The confirmation step

`init`, `generate`, `build`, `score_execute` and `analyze_code` each need a `confirm` token. Their plan tools hand
the tokens out, one with each plan. A plan is the command's dry run. It lists every file the run would write, every
example it would execute, or every quality tool it would run. `analyze_code` is in this group because one of its
tools, pyroma, builds the project. Building runs the project's `setup.py` or build backend. Here is `plan_build` on a small project called greet, trimmed to its first document:

```json
{
  "ok": true,
  "command": "build",
  "dry_run": true,
  "plan": {
    "output_dir": "/home/you/greet/dist",
    "generate_metadata": true,
    "metadata_documents": [
      {
        "name": "sdk-manifest.json",
        "path": "/home/you/greet/src/greet/agent-metadata/sdk-manifest.json",
        "action": "write",
        "reason": "always regenerated",
        "exists": false
      }
    ],
    "build_command": ["/home/you/.venv/bin/python", "-m", "build", "--wheel", "--outdir", "/home/you/greet/dist"]
  },
  "confirm": "eyJhcmd1bWVudHMiOiAi…",
  "confirm_expires_utc": "2026-12-19T23:28:58+00:00",
  "reads": ["."]
}
```

The agent shows you that plan and calls `build` with the token only once you agree. The token is bound to the tool, to
the arguments the plan was made with, and to the plan itself. It is also bound to the contents of every file the run
reads: the project's files for `init`, `generate`, `build` and `analyze_code`, and the wheel for `score_execute`. The
plan names those paths in `reads`, relative to the project, and a folder there stands for every file under it. The
token lasts ten minutes and starts one run. `build` refuses the token for other arguments, or once a file in the
project has been edited since the plan, even when the plan still lists the same files. When the server restarts, every
token it handed out lapses.

miri itself writes only inside the project. If a symbolic link would carry one of its writes out, the plan is refused,
and the run checks again when it starts. A plan is also refused when it would write into an installed package or a
virtual environment, or into what judges a score: the standard's checks, miri's rules and scoring code, its schemas
and its `miri.yaml`. When the project is miri itself, those lie inside it. The build backend is the project's own
code, though, and so are the examples `score_execute` runs. That code writes wherever it says, and that is why both
wait for your word.

A call without a valid token writes nothing. Its answer is an error that names the way forward:

```json
{
  "ok": false,
  "error": {
    "code": "CONFIRMATION_REQUIRED",
    "message": "init needs the confirm token plan_init returns; call plan_init with the same arguments for a fresh one",
    "retryable": false,
    "suggestions": [
      "call the plan tool the message names, with the same arguments",
      "show the person its plan, and pass its `confirm` token only once they agree"
    ]
  }
}
```

## Background runs

`init` and `generate` finish before they answer. The other two gated tools can take a while. So `build` and
`score_execute` answer at once with a run id and go on in the background:

```json
{
  "ok": true,
  "run": "build-9510098d",
  "tool": "build",
  "state": "running",
  "step": "📋 Generating MIRI metadata...",
  "result": null
}
```

`run_status` reports on that run. Pass the run id as `run`, and `wait_seconds` (up to 60) to wait for its end.
The answer is always a `runs` list, even for one run. A finished run carries the document its command prints with
`--json` in `result`, or its error:

```json
{
  "ok": true,
  "runs": [
    {
      "run": "build-9510098d",
      "tool": "build",
      "state": "finished",
      "started_utc": "2026-12-19T23:18:58+00:00",
      "ended_utc": "2026-12-19T23:18:59+00:00",
      "result": { "ok": true, "command": "build", "dry_run": false, "…": "…" }
    }
  ]
}
```

`cancel_run` stops a run at its next step. The server makes one gated run at a time. While a run is under way,
it refuses another gated call with `TRANSIENT`, which carries `legacy_code: "BUSY"` for callers that knew the old
name. That error is retryable, because the refused call does not spend its token. That token is still checked on the retry, though, and a build changes what it confirmed: the build
regenerates the agent-metadata and writes `dist/`. After a build, the agent plans again.

Scoring the wheel that build made gave greet 43 of 48 points. That is a conformance score of 90. Its health score
was 98.8, and no MUST check failed. [Read the report](read-the-report.md) explains those numbers.

## From inside a sandbox

A sandboxed agent, such as one in a container, cannot start a process on your machine. Serve the project over HTTP
instead, and let the agent connect to it:

```bash
export MCP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
miri serve --http
```

The server listens on `http://127.0.0.1:8765/mcp` by default. `--host` and `--port` change that. Every request
passes three checks before it reaches a tool:

| Check | Refused with | Passes when |
|---|---|---|
| Host | 421 | the `Host` header names this server: a loopback name, the `--host` address unless it is `0.0.0.0` or `::`, or a name given with `--allow-host` |
| Origin | 403 | there is no `Origin` header, or it names this server's own address |
| Token | 401 | the request carries `Authorization: Bearer` and the value of `MCP_TOKEN` |

A container usually reaches your machine under a name such as `host.docker.internal`. Allow that name, and bind
the narrowest address the container can reach:

```bash
miri serve --http --host 0.0.0.0 --allow-host host.docker.internal
```

miri refuses to serve beyond this machine without a token:

```console
$ miri serve --http --host 0.0.0.0
✗ --host 0.0.0.0 reaches beyond this machine, and anything that can reach the
port could write into the project; set MCP_TOKEN to a token of at least 32
characters, or serve on 127.0.0.1
```

It also refuses a token shorter than 32 characters. Add `--print-config` to see the client configuration for the
address you chose. The configuration names the variable `MCP_TOKEN` and never its value:

```console
$ miri serve --http --host 0.0.0.0 --allow-host host.docker.internal --print-config
Serves the project at /home/you/greet.

Claude Code:
  claude mcp add --transport http miri-producer http://host.docker.internal:8765/mcp --header "Authorization: Bearer $MCP_TOKEN"
```

No client can send `0.0.0.0` as a host name, so the URL names the first `--allow-host` instead, or `127.0.0.1` when
there is none. Give the client the same `MCP_TOKEN`.

## Run the server in a sandbox

The confirmation step stops an agent from writing on its own, but once you say yes the agent holds the token. A
sandbox keeps the server to the places it needs, whatever the agent asks of it. Add `--sandbox` to `--print-config`
to get the sandbox profile and the configuration that starts the server inside it:

```bash
miri serve --print-config --sandbox srt
miri serve --print-config --sandbox docker
```

Both runtimes get the same profile:

| Field | What it grants |
|---|---|
| `read` | the project, and the install miri runs from |
| `write` | the project and the temporary folder, since every plan writes inside the project |
| `read_only` | miri's rules, scoring code and schemas, the standard's checks, and the environment miri is installed in, even inside the project |
| `network` | by command: no host for `score`, the package index for `build`, and the hosts the project's `lifecycle.json` names for `score --network` |
| `programs` | the `miri` and the Python that the client starts |
| `env` | the variables the server needs passed in, none over stdio |

For `srt`, Anthropic's sandbox runtime, miri prints a settings file and the line that starts the server under it.
Save the settings where the output says. That folder is outside the project, so the server can't change its own
sandbox:

```console
$ miri serve --print-config --sandbox srt
...
Save srt's settings to /home/you/.config/miri/sandbox/greet.srt.json:
...
Another client, in its MCP settings file:
{
  "mcpServers": {
    "miri-producer": {
      "command": "srt",
      "args": [
        "--settings",
        "/home/you/.config/miri/sandbox/greet.srt.json",
        "env",
        "PIP_USE_DEPRECATED=legacy-certs",
        "/home/you/.venv/bin/miri",
        "serve",
        "-C",
        "/home/you/greet"
      ]
    }
  }
}
```

The `claude mcp add` line above that block starts the same command.

With `--json`, the file to save is the `settings` field. The settings deny reads of your home folder and allow
back the folders the profile reads. They allow writes to the project and the temporary folder only, and keep the
judge read-only inside them. The server reaches only the hosts the profile names. The `env` before `miri` has
pip check certificates against its own bundle, because srt keeps the sandbox away from the macOS trust store.

For `docker`, the configuration is one `docker run` line. The image's own install is the judge, read-only with the
rest of the container, and the project is the one folder it mounts. Build the image from the miri you mean to run:

```dockerfile
FROM python:3.11-slim
COPY miri_py-0.14.2-py3-none-any.whl /tmp/
RUN pip install --no-cache-dir "/tmp/miri_py-0.14.2-py3-none-any.whl[mcp]" && rm /tmp/*.whl
```

```bash
docker build -t miri-py:0.14.2 .
```

Each runtime falls short of the profile somewhere, and miri prints where under the configuration:

- srt grants one list of hosts to the whole server, so `score` can reach the hosts `build` needs.
- srt looks up host names in its proxy. miri looks up each URL a package declares before it fetches it, to refuse
  private addresses, so under srt `score --network` reports those hosts unreachable.
- docker can't allow single hosts, so the container has no network. `build` can't install its backend there, and
  `score --network` reaches nothing.

## Without MCP

Every command the producer mirrors also runs from the shell with `--json`, and prints the same document the tool
returns. `miri --describe` prints every command and option as JSON. `miri --help` ends with a section
titled "For an agent" that lists the commands an agent reaches for first.
