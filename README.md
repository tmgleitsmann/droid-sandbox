# Droid Sandbox for Apple Silicon Macs

Run a personal [Factory Remote Control computer](https://docs.factory.com/remote-control)
in Docker Desktop. Each person clones this repository on their own Mac, uses their
own Factory account, and chooses their own skills and MCP servers. Work files
appear in Finder. This isn't a shared server or a Factory-hosted cloud computer.

**Use only for trusted development.** Code in the container can read your
sandbox API key, use the tools you authorize, change files under `shared/`,
and make network requests. Don't run untrusted code here.

## Install

You'll need:

- An Apple Silicon Mac, Git, Python 3.9 or newer (`python3 --version`), and
  [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/)
  with the `desktop-linux` context. Start Docker Desktop and complete first-run setup.
- [Factory Desktop](https://docs.factory.com/factory-app/quickstart) open and
  signed in to the organization where you want to work. Check that your Mac
  appears under **Settings → Droid Computers** and your organization allows Remote Control.
- A dedicated **personal** key from **Settings → API Keys** in that same Factory
  organization. Never use someone else's key, a service account key or a GitHub token.
- Read access to this private GitHub repository. Sign in to GitHub on your Mac
  using your usual Git credentials or `gh auth login`.

In **Terminal on your Mac**, from the parent directory where you want to keep
the sandbox:

```sh
git clone https://github.com/tmgleitsmann/droid-sandbox.git
cd droid-sandbox
./sandbox setup
```

You can clone into any Docker-accessible path, including a folder with spaces.
Choose a permanent location. The launcher supports one installation per Mac
and ties the Docker state volume to the clone's absolute path. Run the examples
below from the clone, not inside Docker.

1. Setup creates `.factory/skills/` and `.factory/mcp.json` in this clone
   if missing. The new folder is empty and the file starts with
   `{"mcpServers": {}}`. Existing files are never overwritten.
2. If you have personal skills, choose whether to mount them. Review the
   available MCP servers and select a source number for each one you want.
   Enter skips it. With no personal or local sources to select, setup
   continues without integration prompts.
3. Wait for the Linux image to build. Paste your personal Factory key only at
   the hidden prompt. Setup checks that the key can see this Mac in Factory
   before saving it and registering **droid-sandbox**. Repeating setup uses
   your existing selections, key and registration.
4. In Factory Desktop, look for **droid-sandbox** under **Settings → Droid
   Computers**. Wait for it to come online, then select it for a new session.

## Work in a named folder

Create a directory on the Mac, even while the sandbox is stopped:

```sh
mkdir -p shared/quarterly-report
open shared/quarterly-report
```

Choose `/home/ubuntu/quarterly-report` as the working directory when you
create the session or workstream. Ask Droid to save `report.txt` there and
check Finder. Agents in that workstream on the same sandbox start in the same
directory. Use a different folder for unrelated work.

`shared/` is mounted directly as `/home/ubuntu`; `/shared` is a Linux alias.
Changes and deletions are immediate on both sides. Folder names organize work,
not access permissions. The clone's `.factory/` is for integration settings,
not work files.

## Daily commands

```sh
./sandbox up       # Start Docker Desktop if needed, verify the account and start Droid
./sandbox status   # Show local containers, not Factory connectivity
./sandbox logs     # Show recent daemon output
./sandbox shell    # Open Bash in the running container; type exit to return
./sandbox stop     # Stop Droid without stopping Docker Desktop or unrelated containers
```

Finish active sessions before stopping or rebuilding. Use `./sandbox setup`
after pulling image changes. Don't run setup and other lifecycle commands at
the same time.

## Skills, MCP servers and connectors

### Skills

To bring in a [skill](https://docs.factory.com/harness/skills) from another
project, copy its folder (including `SKILL.md` and supporting files) into
`.factory/skills/` in this clone. No other project directory is requested.

| Mac source | Read-only path inside the sandbox |
| --- | --- |
| `./.factory/skills` (automatic) | `/home/ubuntu/.factory/skills/sandbox` |
| `~/.factory/skills` (opt-in) | `/home/ubuntu/.factory/skills/mac-personal` |

Edits on your Mac are live. Start a **new** session and check `/skills` for
discovery. The entire selected skill tree is readable, and Droid can run
included scripts. Read-only protects against edits, not execution. Mac-only
paths, runtimes and tools may need Linux equivalents in the `Dockerfile`.
If a skill is missing, check for a `SKILL.md` file, duplicate skill names
and linked folders. Use real files and directories rather than symlinks.

### MCP servers

Copy the server entries you want into `mcpServers` in `./.factory/mcp.json`,
then [refresh integrations](#refresh-integrations). The guided importer reads
this file (`sandbox`) and `~/.factory/mcp.json` (`personal`).
It lists names, transports and sources, not
credential values. Choose one source when two servers have the same name.
Only the selected definitions go into `.sandbox/mcp.json`, mounted read-only
as the sandbox's user MCP configuration. No servers are bundled.

- Supported: `http` and `sse` servers with simple HTTPS URLs, e.g.
  `https://docs.example.com/mcp` or `/api/mcp` on that host. Standard
  root, `/mcp`, `/sse`, `/api/…` and `/v1/…` MCP/SSE routes are supported.
  Tool allow/deny lists are retained.
- Skipped: disabled servers, local `stdio` commands, symlinked source files,
  URLs with credentials, queries or custom paths, nonempty headers, custom
  OAuth objects and unsupported fields. A local server needs a Linux-compatible
  executable and separate setup. Don't put credentials in this repository.
- Your Mac's keychain and OAuth sessions are **not** copied. Run
  `./sandbox shell`, then `droid mcp list` to check status. For remote
  servers that need it, run `droid mcp auth` and follow the sign-in prompt.
  Some browser callbacks require a local port that this container does not
  publish. Those providers may not work here. See [Factory MCP](https://docs.factory.com/harness/mcp).

### Refresh integrations

The MCP import is a snapshot. To update it or change your personal skills
selection, finish active work and run:

```sh
./sandbox stop
./sandbox integrations
./sandbox up
```

Select everything you want to keep. This replaces the previous selections,
not the original files. Starting again recreates the container. Save work
under `shared/` before doing this.

**Upgrading from the project-folder prompt?** Run the refresh once, even if
you previously skipped that prompt. Old settings don't identify which MCP
servers came from another project. The launcher won't start with those
settings. If setup never finished, run `./sandbox setup` instead of `up`
after refreshing.

### Connectors

[Factory connectors](https://docs.factory.com/harness/connectors/index)
belong to your Factory user and organization. Nothing is exported from
another person's computer. Check **Settings → Connectors** in the correct
organization. In a personal sandbox session, ask Droid to list available
connector tools **without calling them**. Access depends on organization
policy. Shared work that runs as an Agent Profile uses that profile's
connectors instead.

## Persistence and recovery

| Location | Contents |
| --- | --- |
| `shared/` | Your files, including hidden Linux home files. Back these up separately. |
| `.env` | Your verified plaintext API key, mode `600`, mounted as a read-only Docker secret. |
| `.factory/` | Your sandbox-specific skills and MCP source file. |
| `.sandbox/` | Local skill mount paths and selected MCP definitions. |
| Docker volume `droid-sandbox_state` | `/home/ubuntu/.factory`, including registration and private session state, separate from Finder. |

The local paths above are ignored by Git and excluded from the Docker build.
**Share the Git repository, never zip an installed copy.** No full Mac profile,
SSH agent or Docker socket is mounted. The non-root container has no published
ports, drops Linux capabilities and uses at most 4 CPUs and 8 GiB RAM.

- `./sandbox delete` removes the container after confirmation and leaves it off.
  `./sandbox reset` removes it and starts a replacement. Both keep the
  locations above. Neither securely erases data. Anything outside the mounts,
  such as `/tmp` or manually installed packages, is lost on replacement.
- `./sandbox stop`, `./sandbox login`, then `./sandbox up` rotates the key.
  A rejected key does not replace the previous one.
- Don't delete the state volume, prune volumes, unregister the computer or
  move the clone if you want to retain the same identity. If a different
  installation owns the volume, use the original clone. A conflicting
  registration stops setup instead of replacing another computer.
- If startup fails, check Docker Desktop file sharing, the selected skill
  paths, Desktop sign-in and organization, and outbound access to Factory.
  Use `chmod 600 .env` if prompted. A missing Desktop computer ID means you
  need to open Factory Desktop and finish signing in. Don't copy credentials
  or `computer.json` between machines.

## Development

Run the offline importer tests with `python3 -m unittest discover -s tests -v`.
The Linux ARM64 CLI version and checksum are pinned in `Dockerfile`.
