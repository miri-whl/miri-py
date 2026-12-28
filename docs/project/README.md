How miri-py is built, and the plans and audits behind it. The first two pages describe the code as it is. The rest
record a decision: each opens with a status line that says how much of it is built. These files are the source for the
docs site's Internals section, and the pages marked "not in the site menu" are built but reached only by link.

## The code as it is

| Page | Read it to |
|---|---|
| [architecture.md](architecture.md) | see the CLI, the generator and the linter, and how the two pipelines fit together |
| [directory-structure.md](directory-structure.md) | find code: the repository root, the `miri_py` package and the `miri-framework` engine |

## Plans and audits

| Page | Read it to |
|---|---|
| [layout-audit.md](layout-audit.md) | see why each command moved into its own feature package, step by step (not in the site menu) |
| [mcp-readiness-audit.md](mcp-readiness-audit.md) | see what had to change so the CLI and an MCP server share one path |
| [mcp-plan.md](mcp-plan.md) | read the plan for miri's MCP servers, built and released in 0.12.0 |
| [shared-layout.md](shared-layout.md) | see how miri lines up with the layout its sister tools use, and why the judge comes first |
| [miri-families.md](miri-families.md) | see what each family of checks judges, and when it runs |
| [house-rules/explained.md](house-rules/explained.md) | see what house-rules checks in this repo, how it runs and why |
| [house-rules/plan.md](house-rules/plan.md) | read the phase plan house-rules was built from (not in the site menu) |
| [serena/plan.md](serena/plan.md) | read the draft plan for choosing, making and proving refactors with Serena (not in the site menu) |
| [type-sweep/plan.md](type-sweep/plan.md) | read the plan for modelling the data and dropping `isinstance` checks (not in the site menu) |

## The shared-layout working papers

Not in the site menu. [shared-layout/plan.md](shared-layout/plan.md) is the detailed plan behind
[shared-layout.md](shared-layout.md), and three answer papers record the questions the other tools asked about it:
[answers.md](shared-layout/answers.md), [answers-2.md](shared-layout/answers-2.md) and
[answers-3.md](shared-layout/answers-3.md).

The `.svg` files in the subfolders are the drawings these pages show.
