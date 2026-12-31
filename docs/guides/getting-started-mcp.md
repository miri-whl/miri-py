# Getting started over MCP

Connect an agent to miri and let it make your wheel agent-ready. You install miri, connect the agent, and approve
each plan before anything is written. The agent does the rest through the server's tools.

miri ships two MCP servers, and each one works without the other:

| Server | Started by | What the agent gets |
|---|---|---|
| `miri-producer` | `miri serve` | Your project: score the wheel, generate the metadata, build the wheel again |
| `miri-context` | `miri mcp` | Your installed packages: their real API, usage patterns, deprecations and migration steps |

## 1. Install miri with the mcp extra

Install miri in your project's own environment. The context server reads the packages installed beside it, and it sees
only that environment.

```bash
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.2/miri_py-0.14.2-py3-none-any.whl
curl -fsSLO https://github.com/miri-whl/miri-py/releases/download/v0.14.2/SHA256SUMS
shasum -a 256 --ignore-missing -c SHA256SUMS
pip install "miri_py-0.14.2-py3-none-any.whl[mcp]"
```

`miri serve` needs the `mcp` extra. `miri mcp` runs without it.

## 2. Connect your agent

Pick the plugin if you use Claude Code. Any other client takes the printed configuration.

### Claude Code, with the plugin

The plugin starts both servers and installs a skill for each:

```bash
claude plugin marketplace add miri-whl/miri-py
claude plugin install miri@miri
```

Start Claude Code again, in your project's folder. `miri-producer` serves the folder Claude Code was started in. The
plugin looks for `miri` on your PATH and in the project's virtual environment.

### Any other client

Ask miri for the configuration, in your project's folder:

```bash
miri serve --print-config
```

It prints a `claude mcp add` line, and the block that other clients take in their MCP settings file:

```json
{
  "mcpServers": {
    "miri-producer": {
      "command": "/home/you/greet/.venv/bin/miri",
      "args": ["serve", "-C", "/home/you/greet"]
    }
  }
}
```

To add the context server, put a second entry in the same block:

```json
{
  "mcpServers": {
    "miri-context": {
      "command": "/home/you/greet/.venv/bin/miri",
      "args": ["mcp"]
    }
  }
}
```

In Claude Code without the plugin, one line adds it:

```bash
claude mcp add miri-context -- /home/you/greet/.venv/bin/miri mcp
```

## 3. Check the connection

Ask the agent: "Run miri's doctor and tell me which project you are serving." It calls `doctor` and `version`, which
read the install and change nothing. In Claude Code, `/mcp` lists both servers and their tools.

A `miri-producer` that connects with no tools is missing the `mcp` extra. Go back to step 1 and install it.

## 4. Score the wheel

Build your wheel once, then ask: "Score the wheel in dist and tell me what to fix first."

The agent calls `score`. That tool reads the wheel and runs none of its code. In the answer, `first_move` groups the
failing MUST checks by cause, starting with the cause that clears the most checks. For `greet`, a package with one
documented function, the first score was 19%. One missing folder, `agent-metadata/`, was behind most of its 11 failures.

## 5. Approve each plan

Ask: "Make this project agent-ready. Show me each plan before you run it." Clients that offer MCP prompts have the same
request ready as `make_agent_ready`.

The agent works through three pairs of tools:

| It plans with | You see | It runs |
|---|---|---|
| `plan_init` | The files a first setup adds to your project | `init` |
| `plan_generate` | The metadata documents to write | `generate` |
| `plan_build` | The build command, and where the wheel goes | `build` |

Each plan comes with a token that lasts ten minutes and starts one run. If you edit a file that the run reads, the token
is refused and the agent plans again. `build` goes on in the background, and the agent follows it with `run_status`.

## 6. Score again

Ask for the score once more. `greet` went from 19% to 94%, and no MUST check failed. Six MUST checks stay unassessed in
a default run: some need to run the wheel's code, and others need the release before this one.
[Read the report](read-the-report.md) explains the verdict.

Read the generated documents before you publish. An agent that installs your package takes them as your word.

## 7. Ask about a package you depend on

The context server answers questions about any installed package that ships the metadata. Try: "Which of my installed
packages ship agent metadata? What does the author of one of them warn about?"

The agent calls `miri_list_packages`, then `miri_patterns` or `miri_api_index`. Before it writes a call, it can ask
`miri_resolve` whether the symbol exists in the installed source.

`miri consume --list` prints the same list in your terminal.

## When something is off

| You see | Do this |
|---|---|
| `miri-producer` connects and lists no tools | Install the `mcp` extra, then restart the client |
| `CONFIRMATION_REQUIRED` | The token lapsed or the project changed. The agent calls the plan tool again |
| `TRANSIENT` | Another run is under way. The agent waits for it with `run_status` |
| The context server lists no packages | miri runs from another environment. Install it beside your project's packages |
| A path is refused | The tools reach only the served folder. Start the server with `-C` and the right one |

## Next

- [Drive miri from an agent](drive-miri-from-an-agent.md): the confirmation step in full, serving over HTTP, and
  running the server in a sandbox.
- [Read an installed package](read-an-installed-package.md): the context server's answers and how far to trust them.
- [Gate your release](gate-your-release.md): the same checks in CI.
