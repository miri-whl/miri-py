"""The `miri` command line: the group in `main`, and the serve command.

This package re-exports nothing. It imported `main` to offer it here, and
importing `main` registers every command. While the commands imported
the CLI kit from this package (`cli.output`, `cli.service_bridge`), any
command module imported before anything else came back round to itself
half loaded. The kit lives in `core` and the framework now, so that path
is gone; loading nothing here keeps it from coming back. The console
script names `miri_py.cli.main:main` and imports the module itself.
"""
