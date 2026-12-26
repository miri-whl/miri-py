"""What every feature's producer-server tools share (phase 0.12.0, track M).

`workspace` is the project the server serves, and reads every path an
agent passes against it; `confirm` issues and checks the token a gated
tool needs; `arguments` holds the arguments several tools take; `origin`
marks who wrote the text in each content block a tool returns. None
imports the MCP SDK: the server in `miri_py.app.mcp` is the one module
that does. They live in core because each feature's `mcp` module uses
them, and a feature may not import a front end.
"""
