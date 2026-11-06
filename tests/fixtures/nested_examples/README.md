# nested_examples

A package whose examples are grouped into subdirectories, which is how a
real SDK organises 74 of them and which nothing in this suite had before.

The only example fixture here was `fixtures/python/src/_template`: two
files, flat, no subdirectories. That tree is vendored from the standard
and carries a `content_sha256` in its `PROVENANCE.json`, so it cannot be
edited to add a shape. This one is ours.

A producer running a 1,350-module SDK with `examples/<topic>/` got an
empty list from `list_examples()` and nothing from `show_quickstart()`,
because both read one directory deep. The surface we GENERATE for other
packages had recursed since it was written; miri-py's own had not
(miri-py #58).

`tests/integration/test_nested_examples_wheel.py` zips this tree into a
wheel and scores it. No build backend runs: the layout is the point, and
a zip of it is the artifact every check reads.
