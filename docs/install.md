<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# Install and connect

## Choose a reviewed revision

Replace `REVIEWED_TAG_OR_FULL_COMMIT` below with a published tag or full commit
SHA containing this installer. The current reviewed tag is `v0.2.0-rc.1`
(commit `b482319bb02fd1d92879e1f8f83963ec160cba02`). Prefer an immutable full
SHA; do not use `main` for reproducible installations. Use the **same ref** for
setup and every client.

`uvx --from git+https://github.com/kapanet-dev/kapa_mcp@<ref> kapa-mcp` runs the
existing console entry point. Git installation resolves Python dependencies;
it does **not** apply the project's `uv.lock` to transitive dependencies. For
locked dependencies, clone the reviewed adapter revision and use
`uv sync --locked --python 3.12`, then the installed `kapa-mcp` executable.
The SDK direct requirement stays `mcp==2.3.0`.

## MCPB pilot (Windows)

The [v0.2.0-rc.1 pre-release](https://github.com/kapanet-dev/kapa_mcp/releases/tag/v0.2.0-rc.1)
provides `kapa-mcp-0.2.0.mcpb`, its `.sha256` file, and `server.json`. There is
no MCP Registry listing yet. The pilot uses an MCPB 0.4 client with `uv` runtime
support and provisions Python 3.12 and the
locked dependencies (`mcp==2.3.0`); Python and wheels are not in the bundle.
The first launch normally needs access to PyPI and, if Python 3.12 is not
already available to uv, access to the client's Python provisioning source.
The client must honor the manifest's `uv run --locked --no-build` launch
arguments. The builder generates a dependency-only uv project from the
reviewed repository lock. uv installs only locked runtime wheels; the launcher
runs the bundled source directly without building or installing the adapter.
If a required wheel is unavailable, installation fails rather than building
from a source distribution.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
   [Git](https://git-scm.com/downloads). In PowerShell, prepare a new dedicated
   workspace on a local disk (not a redirected or symlinked home folder), using
   the same release ref as the bundle:

   ```powershell
   $workspace = Join-Path $HOME 'kapa-workspace'
   $jobs = Join-Path $workspace '_kapa_jobs'
   uvx --from git+https://github.com/kapanet-dev/kapa_mcp@v0.2.0-rc.1 kapa-mcp-setup --workspace $workspace
   if ($LASTEXITCODE -ne 0) { throw 'Setup failed; do not install the extension' }
   ```

   This prepares the four pinned upstream checkouts. Set `$workspace` to a new
   absolute path on a local disk if the example home directory is redirected.
2. Download `kapa-mcp-0.2.0.mcpb` from the pre-release link above. In
   PowerShell, verify the downloaded file before opening it (replace the path):

   ```powershell
   $bundle = 'C:\path\to\kapa-mcp-0.2.0.mcpb'
   $expected = 'a4e39b801fc1dea564a6e119ea590bfc130bb5fd075c92fb79e34f277c1e179d'
   if ((Get-FileHash -Algorithm SHA256 -LiteralPath $bundle).Hash -ne $expected) { throw 'SHA-256 mismatch; do not open the bundle' }
   ```

   The bundle is unsigned: the hash checks integrity, not publisher identity.
3. Open the `.mcpb` in Claude Desktop, or drag it into **Settings → Extensions**.
   Follow the installation prompts and set these absolute paths in the extension
   settings:

   - `KAPA_WORKSPACE`: the workspace prepared above, parent of the four checkouts.
   - `KAPA_JOBS_DIR`: an isolated output directory outside the source checkouts
     and extracted bundle, such as `$jobs` above. Create an empty directory first
     if the client requires an existing directory for its picker.

No token is needed. The bundle runs only via local stdio and does not clone
sources or change client settings by itself. An empty existing workspace is
sufficient for the protocol smoke test (`initialize` and `tools/list`), not
for source lookup or typesetting. On 2026-12-07 the maintainer verified the hash
and installed the extension successfully in Claude Desktop on Windows. Upgrade
and uninstall remain untested; macOS and Linux have not been tested.

Maintainers can build locally with Python 3.12 (no dependency installation
needed for the build):

```powershell
python -I -B scripts/build_mcpb.py --output dist/mcpb
```

Use a new output directory for each build. The builder writes the unsigned
bundle, `.sha256`, and a resolved `server.json` with the hash of that exact
bundle. The tracked `server.json` is a template: its URL is a placeholder and
its current pilot hash is informational; always use the generated output for
a later authorized release. See the official [MCPB manifest specification](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)
and [Registry package types](https://modelcontextprotocol.io/registry/package-types#mcpb-packages).

## Windows PowerShell

Run in a normal terminal. Choose a new dedicated directory on a local disk,
not a redirected/symlinked home folder. Replace the ref before copying commands.

```powershell
$ref = 'REVIEWED_TAG_OR_FULL_COMMIT'
$package = "git+https://github.com/kapanet-dev/kapa_mcp@$ref"
$workspace = Join-Path $HOME 'kapa-workspace'
$jobs = Join-Path $workspace '_kapa_jobs'
uvx --from $package kapa-mcp-setup --workspace $workspace
if ($LASTEXITCODE -ne 0) { throw 'Setup failed; do not register the server' }
$env:KAPA_WORKSPACE = $workspace
$env:KAPA_JOBS_DIR = $jobs
$env:KAPA_TRANSPORT = 'stdio'
```

Choose either or both CLI clients (these commands intentionally register a server
only when **you** run them; the installer never edits client configuration).

```powershell
claude mcp add --scope local --transport stdio --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio kapa -- uvx --from $package kapa-mcp
codex mcp add kapa --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio -- uvx --from $package kapa-mcp
```

## macOS / Linux

```sh
ref='REVIEWED_TAG_OR_FULL_COMMIT'
package="git+https://github.com/kapanet-dev/kapa_mcp@$ref"
workspace="$HOME/kapa-workspace"
jobs="$workspace/_kapa_jobs"
uvx --from "$package" kapa-mcp-setup --workspace "$workspace" || exit 1
export KAPA_WORKSPACE="$workspace"
export KAPA_JOBS_DIR="$jobs"
export KAPA_TRANSPORT=stdio
claude mcp add --scope local --transport stdio --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio kapa -- uvx --from "$package" kapa-mcp
codex mcp add kapa --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio -- uvx --from "$package" kapa-mcp
```

Claude Code local scope applies to the current project. Run its command in the
project where you want KAPA available. The installer prints both shell forms of
the required environment variables. It clones all four public repos, checks out
the bundled full SHAs in detached HEAD mode and verifies each HEAD. Existing
non-matching directories are refused, not reset or cleaned.

If you installed before the `pacappkor` to `kapanet` move, use a reviewed ref
that supports migration and run [the same-workspace `--update`](maintenance.md#update).
It migrates the origin and installer marker for a clean, installer-managed detached
checkout at the same bundled commit when the marker has the exact old HTTPS URL
for that repository (with or without `.git`). The origin must have that old URL
form or already be the canonical new URL. If migration is refused, leave the old
workspace intact and install in a new one. Use a new workspace for snapshots whose
installer marker names the former `kapanet` organization.

## Claude Desktop (local stdio)

Use Settings → Developer → Edit Config, then manually merge the following entry
into `mcpServers`; preserve other servers. The usual file is
`%APPDATA%\Claude\claude_desktop_config.json` on Windows or
`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS.
This is a local Desktop integration, not a cloud remote connector. Desktop's
availability/support on Linux is client-dependent.

Replace all placeholders with absolute paths and the same reviewed ref. GUI apps
may not inherit terminal PATH: use the full path from `Get-Command uvx` on
PowerShell or `command -v uvx` on macOS/Linux. JSON does not expand `$HOME` or `~`.
Use forward slashes for Windows paths, or escape backslashes as `\\`.

```json
{
  "mcpServers": {
    "kapa": {
      "command": "ABSOLUTE_PATH_TO_UVX",
      "args": ["--from", "git+https://github.com/kapanet-dev/kapa_mcp@REVIEWED_TAG_OR_FULL_COMMIT", "kapa-mcp"],
      "env": {
        "KAPA_WORKSPACE": "ABSOLUTE_WORKSPACE_DIRECTORY",
        "KAPA_JOBS_DIR": "ABSOLUTE_WORKSPACE_DIRECTORY/_kapa_jobs",
        "KAPA_TRANSPORT": "stdio"
      }
    }
  }
}
```

Quit and restart Desktop after saving. No token or model API key belongs here.

## Use with Codex

The `.mcpb` is for Claude Desktop, not a Codex installation format. Register the
same local stdio server with `codex mcp add` using the current reviewed tag
`v0.2.0-rc.1`: follow the [Windows](#windows-powershell) or
[macOS / Linux](#macos-linux) setup and Codex registration commands above, using
that tag for `$ref` or `ref`.

## Codex TOML alternative

Instead of `codex mcp add`, manually merge into `~/.codex/config.toml` (or your
explicit `CODEX_HOME/config.toml`). Do not duplicate an existing `kapa` entry.
Replace placeholders; TOML literal single-quoted paths can contain Windows
backslashes. Neither shell variables nor `~` expand in these values.

```toml
[mcp_servers.kapa]
command = 'ABSOLUTE_PATH_TO_UVX'
args = ['--from', 'git+https://github.com/kapanet-dev/kapa_mcp@REVIEWED_TAG_OR_FULL_COMMIT', 'kapa-mcp']

[mcp_servers.kapa.env]
KAPA_WORKSPACE = 'ABSOLUTE_WORKSPACE_DIRECTORY'
KAPA_JOBS_DIR = 'ABSOLUTE_WORKSPACE_DIRECTORY/_kapa_jobs'
KAPA_TRANSPORT = 'stdio'
```

## Command sources

CLI flags were checked against installed `claude mcp add --help` and
`codex mcp add --help`. Official references:
[Claude Code MCP](https://code.claude.com/docs/en/mcp),
[Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), and
[local Desktop server configuration](https://modelcontextprotocol.io/docs/develop/connect-local-servers).
Follow [verification](maintenance.md) before relying on a connection. The
instructions do not claim new native client handshake acceptance.
