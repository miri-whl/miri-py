# The refactoring cycle

A refactor changes how code is written and leaves what it does alone. These six steps help you choose one worth doing,
and show afterwards that nothing else changed. Make each refactor its own commit.

| Step | What you do | Tool |
|---|---|---|
| 1. Pick | Choose code that is long, complex, changed often or repeated | `house-rules refactor report` ranks the files |
| 2. Map | List the callers, the classes built on it and the places that name it as text | Serena, `house-rules refactor`, `git grep` |
| 3. Record | Save what the code outputs today | A small script for that feature |
| 4. Change | Edit, rename, move or delete with a tool that updates every use | Serena, or `house-rules refactor move` |
| 5. Prove | Compare the new output with the recording, then run every check | The same script, then the repo's checks |
| 6. Lock | Lower a ceiling, so that the problem can't come back | `house-rules.toml` |

## Pick

Take the evidence before the opinion. `house-rules refactor report` ranks the files by their findings, complexity and
length, and `house-rules refactor unused` lists code you may be able to delete. Add `git log`, because code that
changes often repays a refactor sooner. Together they point at different code than the pattern you happen to be fixing. In one repo, a ranking by length
showed a function of 336 lines that the rule being followed had never flagged.

## Map

No single tool finds every caller. [Serena](../serena/index.md) finds the real uses of a name, `refactor uses` also
follows calls through a protocol, and `git grep` finds names written as text. Write down what must stay the same, such
as the printed output or a public name.

## Change

Run the formatter after Serena's edits. Its deletes can leave blank lines that a format check rejects.

After every delete, run the type checker too. Serena can report that a delete is safe when a `Protocol` still requires
the deleted member. [Serena's limits](../serena/limits.md) lists the other uses it misses.

## Record and prove

Run the old code on real inputs and save what it prints or returns. After the change, run the new code on the same
inputs and compare the two byte for byte.

Check that the runs succeeded before you trust a match. Two versions that both fail with the same error also give
identical output, and a comparison of errors proves nothing.

## Lock

When a count falls, lower that rule's ceiling in `house-rules.toml` in the same commit. The next change that brings the
problem back then fails `house-rules check`. After you split a complex function, the ceiling to lower is the one on
[the number of complex functions](../configuration.md#hold-the-number-of-complex-functions).
