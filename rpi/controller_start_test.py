"""Regressions for Base controller startup, stale edits and network authentication."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import server


class ControllerStartTest(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.engine = self.root / "build-rpi/rpit3k"
        self.engine.parent.mkdir()
        self.engine.touch()
        with patch.object(server, "ROOT", self.root):
            self.controller = server.Controller(SimpleNamespace(
                data=str(self.root / "data"), device="null", disable_cloud=True))
        self.addCleanup(self.controller.stop)

    def program(self, body):
        self.engine.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        self.engine.chmod(0o700)

    def test_delayed_failure_never_activates_preset(self):
        self.program("sleep .5\nprintf 'Cannot open PCM\\n' >&2\nexit 1\n")
        with self.assertRaisesRegex(ValueError, "Cannot open PCM"):
            self.controller.start([str(self.engine)], "1")
        self.assertIsNone(self.controller.proc)
        self.assertIsNone(self.controller.active)

    def test_process_exit_after_readiness_clears_active_preset(self):
        self.program("printf 'ALSA started: test\\n' >&2\nsleep .6\nexit 1\n")
        c = self.controller
        c.start([str(self.engine)], "1")
        self.assertTrue(c.status()["running"])
        c.proc.wait(timeout=4)
        state = c.status()
        self.assertFalse(state["running"])
        self.assertIsNone(state["active"])
        self.assertIsNone(c.proc)

    def test_stale_preset_cannot_replace_a_newer_save(self):
        c = self.controller
        updates = dict(slot="1", preset=dict(c.presets["1"], input=.75), revision=c.preset_revision("1"))
        c.save("1", dict(c.presets["1"], input=.5))
        handler = server.Handler.__new__(server.Handler)
        handler.authorized = lambda: True
        handler.headers = {"X-RPiT3K": "1"}
        handler.server = SimpleNamespace(controller=c)
        handler.path = "/api/save"
        handler.body = lambda _: server.json.dumps(updates).encode()
        results = []
        handler.send = lambda code, body: results.append((code, body))
        handler.handle_post()
        self.assertEqual(results[0][0], 409)
        self.assertEqual(c.presets["1"]["input"], .5)

    def test_lan_credentials_are_persistent_and_private(self):
        with patch.dict(os.environ, {"RPIT3K_PASSWORD": ""}):
            password = server.http_password(self.controller.data)
            self.assertEqual(password, server.http_password(self.controller.data))
        self.assertEqual((self.root / "data-http-password").stat().st_mode & 0o777, 0o600)


class NetworkAuthorizationTest(unittest.TestCase):
    def test_no_auth_allows_lan_and_configured_auth_challenges(self):
        handler = server.Handler.__new__(server.Handler)
        handler.server = SimpleNamespace(server_address=("0.0.0.0", 80), server_port=80,
                                          password=None, username="rpit3k")
        handler.headers = {"Host": "127.0.0.1"}
        handler.client_address = ("127.0.0.1", 20000)
        self.assertTrue(handler.authorized())
        handler.headers = {"Host": "192.0.2.1"}
        handler.client_address = ("192.0.2.2", 20000)
        self.assertTrue(handler.authorized())
        handler.server.password = "test-password"
        handler.wfile = io.BytesIO()
        handler.request_version = "HTTP/1.1"
        handler.requestline = "GET /"
        handler.log_request = lambda *args: None
        self.assertFalse(handler.authorized())
        self.assertIn(b"401", handler.wfile.getvalue())
        handler.headers["Authorization"] = "Basic " + server.base64.b64encode(b"rpit3k:test-password").decode()
        self.assertTrue(handler.authorized())


if __name__ == "__main__":
    unittest.main()
