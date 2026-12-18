"""The front ends: the `miri` command line and the MCP server.

`cli` holds the Click group that registers every feature's command, and
`serve` holds `miri serve`, the one command that starts the server. The
package imports nothing, so a feature's command module can be imported
first without loading the group, which imports it back. The console
script names `miri_py.app.cli:main` and imports that module itself.
"""
