Task guides for people using miri-py. Each guide starts from a job you want done and walks it end to end with real
output. These files are the source for the docs site, where [index.md](index.md) is the section's front page.

| Page | Read it to |
|---|---|
| [index.md](index.md) | pick a guide by what you want to do, and see the two commands the rest build on |
| [make-a-wheel-agent-ready.md](make-a-wheel-agent-ready.md) | generate the agent metadata for your own package and ship it in the wheel |
| [check-before-you-push.md](check-before-you-push.md) | catch a missing changelog entry or a broken example on your machine, before CI does |
| [gate-your-release.md](gate-your-release.md) | stop a release that breaks the standard from reaching the index |
| [evaluate-a-dependency.md](evaluate-a-dependency.md) | judge somebody else's package before you depend on it |
| [read-an-installed-package.md](read-an-installed-package.md) | read an installed package's API, patterns and deprecations the way an agent does |
| [getting-started-mcp.md](getting-started-mcp.md) | connect an agent to miri for the first time, from the install to a scored wheel |
| [drive-miri-from-an-agent.md](drive-miri-from-an-agent.md) | let an agent score and build your project through miri's two MCP servers |
| [read-the-report.md](read-the-report.md) | understand each part of what `miri score` prints, and what to fix first |
| [example-reports.md](example-reports.md) | see real reports from real wheels before you run one |
| [where-miri-fits.md](where-miri-fits.md) | see where miri sits in the Python packaging chain, and what it leaves alone |
