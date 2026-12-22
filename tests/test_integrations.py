import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from integrations import configure, server_issue


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="demo install ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "Home"
        self.project = self.base / "Team Project"
        self.output = self.base / "settings"
        self.output.mkdir()

    def run_import(self, *answers):
        log = io.StringIO()
        with patch("pathlib.Path.home", return_value=self.home), \
                patch("builtins.input", side_effect=answers), redirect_stdout(log):
            configure(self.output)
        mcp = self.output / "mcp.json"
        mounts = self.output / "mounts.json"
        for path in (mcp, mounts):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("sensitive-value", log.getvalue() + mcp.read_text() + mounts.read_text())
        return (json.loads(mcp.read_text())["mcpServers"],
                json.loads(mounts.read_text())["services"]["droid"]["volumes"])

    def profile(self, folder, servers):
        directory = folder / ".factory"
        (directory / "skills").mkdir(parents=True)
        (directory / "mcp.json").write_text(json.dumps({"mcpServers": servers}))

    def test_empty(self):
        self.assertEqual(self.run_import(""), ({}, []))

    def test_choose_project_and_refresh(self):
        remote = {"type": "http", "url": "https://personal.example.com/mcp"}
        team = {"type": "sse", "url": "https://team.example.org/v1/sse",
                "enabledTools": ["search"], "oauth": False}
        self.profile(self.home, {"docs": remote, "local": {"command": "sensitive-value"}})
        self.profile(self.project, {"docs": team})
        servers, mounts = self.run_import(str(self.project), "n", "y", "9", "2")
        self.assertEqual(servers, {"docs": team})
        self.assertEqual(len(mounts), 1)
        self.assertTrue(Path(mounts[0]["source"]).samefile(self.project / ".factory/skills"))
        self.assertTrue(mounts[0]["read_only"])
        self.assertFalse(mounts[0]["bind"]["create_host_path"])
        self.assertEqual(self.run_import("", "n", "1"), ({"docs": remote}, []))
        self.assertEqual(self.run_import("", "", ""), ({}, []))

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
        self.assertEqual(self.run_import("", "n"), ({}, []))

    def test_linked_folders_are_not_mounted(self):
        self.home.mkdir()
        (self.home / ".factory").symlink_to(self.base)
        self.assertEqual(self.run_import(""), ({}, []))

    def test_invalid_import_preserves_settings(self):
        self.run_import("")
        self.profile(self.home, {})
        (self.home / ".factory/mcp.json").write_text("not-json")
        with self.assertRaises(SystemExit):
            self.run_import("", "n")
        self.assertEqual(json.loads((self.output / "mcp.json").read_text()), {"mcpServers": {}})
