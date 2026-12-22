"""Select Mac skill folders and import remote MCP definitions without Mac credentials."""

import json
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def write_private(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data.encode())
            out.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def server_issue(server):
    if not isinstance(server, dict):
        return "invalid definition"
    if server.get("type") not in ("http", "sse"):
        return "local commands require a Linux installation"
    if server.get("disabled", False) is not False:
        return "disabled"
    allowed = {"type", "url", "oauth", "disabled", "enabledTools", "disabledTools", "headers"}
    if set(server) - allowed or server.get("headers", {}) != {}:
        return "headers, credentials or other custom settings"
    if not isinstance(server.get("oauth", True), bool):
        return "custom OAuth settings"
    for key in ("enabledTools", "disabledTools"):
        tools = server.get(key, [])
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            return "invalid tool restrictions"

    # Some MCP services embed a bearer token in the URL path itself.
    url = server.get("url")
    if not isinstance(url, str) or not re.fullmatch(
        r"https://[a-zA-Z0-9.-]+(?::[0-9]+)?(?:/(?:api/|v[0-9]+/)?(?:mcp|sse))?/?", url
    ):
        return "requires plain HTTPS with a standard path and no credentials or query"
    try:
        endpoint = urlsplit(url)
        if endpoint.port == 0:
            return "invalid port"
    except ValueError:
        return "invalid URL"
    host = endpoint.hostname.rstrip(".")
    if host.startswith("127.") or host in ("localhost", "0.0.0.0") or "." not in host:
        return "not a remote host"
    return None


def select_servers(sources):
    choices = {}
    for label, profile in sources:
        path = profile / "mcp.json"
        if path.is_symlink():
            print(f"Skipping linked {label} MCP file.")
            continue
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers", {}) if isinstance(data, dict) else None
            if not isinstance(servers, dict):
                raise ValueError
        except (ValueError, OSError):
            raise SystemExit(f"Cannot read {label} mcp.json. Fix the file before importing.")
        for name, server in servers.items():
            if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
                print(f"Skipping {label} server with unsupported name.")
                continue
            reason = server_issue(server)
            if reason:
                print(f"Skipping {label}/{name}: {reason}.")
                continue
            choices.setdefault(name, []).append((label, server))

    selected = {}
    for name, options in sorted(choices.items()):
        print(f"MCP {name}:")
        for i, (label, server) in enumerate(options, 1):
            print(f"  {i}. {label} ({server['type']})")
        while True:
            answer = input("Select one source number, or Enter to skip: ").strip()
            if not answer:
                break
            if answer in [str(i) for i in range(1, len(options) + 1)]:
                selected[name] = options[int(answer) - 1][1]
                break
            print("Choose a listed number.")
    return selected


def configure(directory):
    print("Select trusted sources only. Selected skill trees are readable and executable.")
    sources = [("personal", Path.home() / ".factory")]
    project = input("Optional project folder (Enter for none): ").strip()
    if project:
        root = Path(project).expanduser().resolve()
        if not root.is_dir():
            raise SystemExit("Project folder not found.")
        if root != Path.home():
            sources.append(("project", root / ".factory"))

    mounts = []
    profiles = []
    for label, profile in sources:
        if profile.is_symlink():
            print(f"Skipping linked {label} profile.")
            continue
        profiles.append((label, profile))
        skills = profile / "skills"
        if skills.is_symlink():
            print(f"Skipping linked {label} skills folder.")
            continue
        if not skills.is_dir():
            continue
        if input(f"Mount {label} .factory/skills read-only? [y/N] ").lower() in ("y", "yes"):
            mounts.append({
                "type": "bind",
                "source": str(skills).replace("$", "$$"),
                "target": f"/home/ubuntu/.factory/skills/mac-{label}",
                "read_only": True,
                "bind": {"create_host_path": False},
            })

    servers = select_servers(profiles)
    override = {"services": {"droid": {"volumes": mounts}}}
    write_private(directory / "mcp.json", json.dumps({"mcpServers": servers}, indent=2) + "\n")
    write_private(directory / "mounts.json", json.dumps(override, indent=2) + "\n")
    print(f"Saved selections. Skill folders: {len(mounts)}. MCP servers: {len(servers)}.")
