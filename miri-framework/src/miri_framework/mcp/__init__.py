"""The MCP wire layer: the Discovery Contract served over JSON-RPC.

`serve(provider)` runs the stdio server against an injected metadata
provider — the framework never constructs its own source. The envelope
models, handshake, and document confinement live beside it; a product
wires its provider and the same surface answers for any package
ecosystem the provider can read.

This file also declares the package properly: without it the directory
rode along as an accidental namespace package, importable everywhere
and declared nowhere — found by MIRI-PY-037's truth rung when the docs
referenced `miri_framework.mcp` and the wheel carried no such package
member.
"""
