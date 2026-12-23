# PanTLDR Agent Plugin

This directory is PanTLDR's Agent Plugin: a portable Agent Plugins 1.0.0
package holding one MCP server declaration and one Agent Skill. The server
serves one tool, `pantldr_summarize`, which reads local files and directories
and returns what they mean with every unit addressed back to its source. The
`pantldr` Agent Skill has the host's model ask for evidence and write the
answer itself, citing those addresses and carrying the reported gaps. PanTLDR
and this Agent Plugin are licensed under the Apache License 2.0.

`mcp.json` carries PanCode's policy fields; `.mcp.json` declares the same server
for Claude Code and Codex. Claude Code installs this directory through the
repository's `.claude-plugin/marketplace.json`. Codex installs the repository root,
whose `.codex-plugin/plugin.json` points at the skill and server here. Without the
server the Agent Skill runs the `pantldr` CLI.

## Install in PanCode

Once the hub lists it as a community pack:

```bash
pancode hub install plugin:pantldr
```

From a checkout of this repository:

```bash
pancode hub install <checkout>/pancode --user
```

Installing launches nothing.

### Project scope, from a local checkout

To use a development checkout in one project instead of the PyPI release:

```bash
pancode hub install <checkout>/pancode --project   # into <project>/.pancode/plugins
```

Then override the Agent Plugin's server in the project's `.pancode/mcp.yaml`,
under the same id so it replaces the plugin's `uvx` launch, pointing at the
checkout's own entry point:

```yaml
version: 1
servers:
  - id: pantldr
    command: <checkout>/.venv/bin/pantldr-mcp
    args: [--root, /path/to/root, --refuse-hidden-sources]
    timeoutMs: 600000
    toolActionClasses:
      pantldr_summarize: read
```

In the session, run `/reload hub` and `/reload mcp`, then the two MCP approvals
below, both in-session: `/mcp trust pantldr` for launch, then
`/mcp trust pantldr --surface` for the tool surface. An absolute
`command` inside the project is bound into the trust digest, so reinstalling
the checkout's `.venv` makes the trust stale until you approve it again.

A project install needs these approvals, in order:

1. The hub install itself, which writes into the project's `.pancode/` and,
   in new project state, also approves the package it wrote. If the plugin
   still shows as untrusted afterwards, approve the project's plugin state
   with `/trust` in the session or `pancode config trust plugins` from a shell.
2. Launch trust for the project declaration (`/mcp trust pantldr`). Changing
   its command, args, environment, timeout or action classes needs it again.
3. The tool-surface approval (`/mcp trust pantldr --surface`), separate from
   launch trust. Until it is given, the tool is listed but every call is
   refused.
4. Only for prose mode in a fleet worker: the network grant
   (`pancode mcp trust pantldr --network`). Evidence mode needs none.

## Approve it

PanCode asks for two approvals before the model can call the tool:

```bash
pancode mcp trust pantldr             # approves the launch
pancode mcp trust pantldr --surface   # approves the tool surface it serves
```

`pancode mcp test pantldr --call pantldr_summarize --args '<json>'` checks the
server from outside a session.

## Launch and pin

The server starts as `uvx --from pantldr==0.5.0 pantldr-mcp`. The exact version
pins what uv is asked to install, not the bytes PyPI serves for it. The first
launch downloads the package from PyPI, so it needs network access, and `uvx` must
be on `PATH`.

## What it can read

An Agent Plugin's arguments are fixed text, so it cannot name your project. The server is
rooted at your home directory (`--root ~`) and started with
`--refuse-hidden-sources`: it can read any visible file under your home directory,
and it refuses any source whose resolved path passes through a directory or file
whose name starts with `.`, such as `~/.ssh` or `~/.config`, including through a
visible symlink. Directory walks skip hidden entries and never follow symlinks.

To confine it to one project, declare the server yourself in PanCode's user
`mcp.yaml` (`~/.config/pancode/mcp.yaml` on Linux) with that root, and disable the
Agent Plugin with `pancode hub disable plugin:pantldr`:

```yaml
version: 1
servers:
  - id: pantldr-project
    command: uvx
    args: [--from, "pantldr==0.5.0", pantldr-mcp, --root, /path/to/project, --refuse-hidden-sources]
    timeoutMs: 600000
    toolActionClasses:
      pantldr_summarize: read
```

## Action class

`pantldr_summarize` is classed `read`. It changes no file of yours; the only
thing it writes is its own task state, owner-only, under
`$XDG_STATE_HOME/pantldr/mcp-tasks` (`~/.local/state/pantldr/mcp-tasks` by
default). In prose mode it sends a bounded evidence pack to the model you
configured, the same exposure as PanCode's own read tool handing file content to
the session model. `mcp.json` declares no `toolPathArguments`: `sources` is an array,
and PanTLDR's own root check is the boundary.

The request timeout is 600000 ms because prose runs wait on model requests. A
directory, archive or multi-source call returns an MCP task at once and is polled,
so the timeout bounds one request, not the whole run.

## Evidence and prose

The Agent Skill calls the tool with `"mode": "evidence"`: PanTLDR extracts, fuses and
budgets, needs no model, and works offline; PanCode's session model writes the
prose from that evidence. Nothing else needs configuring.

The tool's own default is prose mode, which uses the model in your PanTLDR
configuration (`~/.config/pantldr/config.toml`, written by `pantldr setup`), a
second model beside PanCode's. PanCode passes the server no credential, so a
direct prose call works only with a model server that takes no key. Inside a
PanCode fleet worker, that call reaches the network, even a model on the
loopback address, only after you approve the launch with the grant:

```bash
pancode mcp trust pantldr --network
```

Approving it again without `--network` drops the grant. Evidence mode needs no
grant.

## Formats that need an extra

The Agent Plugin installs PanTLDR without extras: the base package uses the Python
standard library only. A file whose format needs an extra answers
`MISSING_OPTIONAL_DEPENDENCY` and names the extra. To add one, declare the server
in your user `mcp.yaml` as above with `--from "pantldr[pdf]==0.5.0"` (or `office`,
`structured`, `code`, `web`, `data`, `all`). The `code` extra has wheels for
Python 3.12 only, so add `--python`, `"3.12"` before `--from` when you use it. The
`pdf` extra brings PyMuPDF, which is licensed AGPL.
