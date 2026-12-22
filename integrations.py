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


def initialize_local(directory):
    local = directory.parent / ".factory"
    skills = local / "skills"
    mcp = local / "mcp.json"
    if local.is_symlink() or skills.is_symlink() or mcp.is_symlink():
        raise SystemExit("Sandbox .factory, skills and mcp.json must not be symbolic links.")
    skills.mkdir(parents=True, exist_ok=True)
    if not mcp.exists():
        with mcp.open("x", encoding="utf-8") as out:
            out.write('{"mcpServers": {}}\n')


def skill_mount(profile, label):
    return {
        "type": "bind",
        "source": str(profile / "skills").replace("$", "$$"),
        "target": f"/home/ubuntu/.factory/skills/{label}",
        "read_only": True,
        "bind": {"create_host_path": False},
    }


def current_mounts(directory):
    # Old imports didn't record MCP provenance, but never mounted the sandbox skills.
    try:
        saved = json.loads((directory / "mounts.json").read_text(encoding="utf-8"))
        mounts = saved["services"]["droid"]["volumes"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    local = directory.parent / ".factory"
    personal = Path.home() / ".factory"
    required = [skill_mount(local, "sandbox")]
    if local.is_symlink() or (local / "skills").is_symlink():
        return False
    if mounts == required:
        return True
    return (not personal.is_symlink() and not (personal / "skills").is_symlink()
            and mounts == required + [skill_mount(personal, "mac-personal")])


def configure(directory):
    initialize_local(directory)
    local = directory.parent / ".factory"
    personal = Path.home() / ".factory"
    mounts = [skill_mount(local, "sandbox")]
    profiles = []
    print("Sandbox .factory/skills is mounted read-only. Use only trusted skills.")
    if personal.is_symlink():
        print("Skipping linked personal profile.")
    else:
        profiles.append(("personal", personal))
        skills = personal / "skills"
        if skills.is_symlink():
            print("Skipping linked personal skills folder.")
        elif skills.is_dir() and input("Mount personal .factory/skills read-only? [y/N] ").lower() in ("y", "yes"):
            mounts.append(skill_mount(personal, "mac-personal"))
    profiles.append(("sandbox", local))

    servers = select_servers(profiles)
    override = {"services": {"droid": {"volumes": mounts}}}
    write_private(directory / "mcp.json", json.dumps({"mcpServers": servers}, indent=2) + "\n")
    write_private(directory / "mounts.json", json.dumps(override, indent=2) + "\n")
    print(f"Saved selections. Skill folders: {len(mounts)}. MCP servers: {len(servers)}.")
