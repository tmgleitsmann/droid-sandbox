import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from integrations import configure, current_mounts, initialize_local, server_issue


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="demo install ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "Home"
        self.local = self.base / ".factory"
        self.output = self.base / ".sandbox"
        self.output.mkdir()

    def run_import(self, *answers):
        log = io.StringIO()
        with patch("pathlib.Path.home", return_value=self.home), \
                patch("builtins.input", side_effect=answers), redirect_stdout(log):
            configure(self.output)
            self.assertTrue(current_mounts(self.output))
        mcp = self.output / "mcp.json"
        mounts = self.output / "mounts.json"
        for path in (mcp, mounts):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("sensitive-value", log.getvalue() + mcp.read_text() + mounts.read_text())
        volumes = json.loads(mounts.read_text())["services"]["droid"]["volumes"]
        self.assertEqual(volumes[0]["source"], str(self.local / "skills"))
        self.assertEqual(volumes[0]["target"], "/home/ubuntu/.factory/skills/sandbox")
        for mount in volumes:
            self.assertTrue(mount["read_only"])
            self.assertFalse(mount["bind"]["create_host_path"])
        return json.loads(mcp.read_text())["mcpServers"], volumes[1:]

    def profile(self, folder, servers):
        directory = folder / ".factory"
        (directory / "skills").mkdir(parents=True)
        (directory / "mcp.json").write_text(json.dumps({"mcpServers": servers}))

    def test_empty_install_requires_no_input(self):
        self.assertEqual(self.run_import(), ({}, []))
        self.assertEqual(list((self.local / "skills").iterdir()), [])
        self.assertEqual(json.loads((self.local / "mcp.json").read_text()), {"mcpServers": {}})
        self.assertFalse(self.home.exists())

    def test_choose_sandbox_and_refresh(self):
        remote = {"type": "http", "url": "https://personal.example.com/mcp"}
        team = {"type": "sse", "url": "https://team.example.org/v1/sse",
                "enabledTools": ["search"], "oauth": False}
        self.profile(self.home, {"docs": remote, "local": {"command": "sensitive-value"}})
        self.profile(self.base, {"docs": team})
        skill = self.local / "skills" / "SKILL.md"
        skill.write_text("keep me")
        original = (self.local / "mcp.json").read_bytes()
        servers, mounts = self.run_import("y", "9", "2")
        self.assertEqual(servers, {"docs": team})
        self.assertEqual(len(mounts), 1)
        self.assertEqual(mounts[0]["source"], str(self.home / ".factory/skills"))
        self.assertEqual(self.run_import("n", "1"), ({"docs": remote}, []))
        self.assertEqual(self.run_import("", ""), ({}, []))
        self.assertEqual(skill.read_text(), "keep me")
        self.assertEqual((self.local / "mcp.json").read_bytes(), original)

    def test_old_project_and_mcp_only_selections_require_refresh(self):
        for volumes in ([], [{"source": "/old/project/.factory/skills"}]):
            old = {"services": {"droid": {"volumes": volumes}}}
            (self.output / "mounts.json").write_text(json.dumps(old))
            (self.output / "mcp.json").write_text('{"mcpServers":{"old":{}}}')
            self.assertFalse(current_mounts(self.output))
            self.assertEqual(self.run_import(), ({}, []))

    def test_sensitive_and_disabled_entries(self):
        server = {"type": "http", "url": "https://docs.example.com/api/mcp"}
        self.assertIsNone(server_issue(server))
        bad = [
            {"headers": {"Authorization": "sensitive-value"}},
            {"oauth": {"clientSecret": "sensitive-value"}},
            {"env": {"TOKEN": "sensitive-value"}},
            {"url": "https://docs.example.com/mcp?key=sensitive-value"},
            {"url": "https://docs.example.com/mcp/sensitive-value"},
            {"url": "https://user:sensitive-value@docs.example.com/mcp"},
            {"url": "http://localhost/mcp"}, {"disabled": True},
            {"type": "stdio", "command": "sensitive-value"},
        ]
        self.profile(self.home, {f"server-{i}": {**server, **item} for i, item in enumerate(bad)})
        self.profile(self.base, {"unsafe": {**server, **bad[0]}})
        self.assertEqual(self.run_import("n"), ({}, []))

    def test_linked_folders_are_not_mounted(self):
        self.home.mkdir()
        (self.home / ".factory").symlink_to(self.base)
        self.assertEqual(self.run_import(), ({}, []))

    def test_local_links_cannot_redirect_initialization_or_cached_mounts(self):
        self.local.symlink_to(self.home)
        with self.assertRaises(SystemExit):
            initialize_local(self.output)
        self.assertFalse(self.home.exists())
        self.local.unlink()
        self.run_import()
        skills = self.local / "skills"
        skills.rmdir()
        skills.symlink_to(self.home)
        self.assertFalse(current_mounts(self.output))
        with self.assertRaises(SystemExit):
            initialize_local(self.output)

    def test_invalid_import_preserves_settings(self):
        self.run_import()
        self.profile(self.home, {})
        (self.home / ".factory/mcp.json").write_text("not-json")
        with self.assertRaises(SystemExit):
            self.run_import("n")
        self.assertEqual(json.loads((self.output / "mcp.json").read_text()), {"mcpServers": {}})
