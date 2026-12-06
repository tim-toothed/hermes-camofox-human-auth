import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("human_auth_display_test", Path(__file__).resolve().parents[1] / "__init__.py")
assert spec is not None and spec.loader is not None
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class DisplayTests(unittest.TestCase):
    def test_idle_docker_backend_is_ready_for_first_tab(self):
        with patch.dict(os.environ, {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker"}, clear=True), patch.object(plugin, "_request", return_value={"ok": True, "browserConnected": False}):
            result = json.loads(plugin._status())
        self.assertTrue(result["api_ok"])
        self.assertTrue(result["ready"])
        self.assertFalse(result["health"]["browserConnected"])

    def test_native_idle_backend_is_not_ready(self):
        with patch.dict(os.environ, {"CAMOFOX_HUMAN_AUTH_BACKEND": "native"}, clear=True), patch.object(plugin, "_request", return_value={"ok": True, "browserConnected": False}):
            result = json.loads(plugin._status())
        self.assertFalse(result["ready"])

    def test_virtual_restarts_same_user_and_reopens_same_url(self):
        env = {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker", "CAMOFOX_HUMAN_AUTH_DOCKER_DISPLAY": "virtual", "CAMOFOX_NOVNC_PUBLIC_URL": "https://viewer.example.org"}
        replies = [{"tabId": "old"}, {"ok": True, "headless": "virtual", "vncUrl": "http://internal/vnc.html?token=SECRET"}, {"tabId": "new"}]
        args = {"url": "https://example.com/login", "user_id": "person", "session_key": "session"}
        with patch.dict(os.environ, env, clear=True), patch.object(plugin, "_request", side_effect=replies) as request:
            raw = plugin._auth_open(args)
        result = json.loads(raw)
        self.assertTrue(result["ok"])
        self.assertEqual(result["tab"]["tabId"], "new")
        self.assertEqual(result["user_action_url"], "https://viewer.example.org/vnc.html?autoconnect=true&resize=scale")
        self.assertNotIn("SECRET", raw)
        self.assertEqual([x.args[0] for x in request.call_args_list], ["/tabs", "/sessions/person/toggle-display", "/tabs"])
        self.assertEqual(request.call_args_list[0].args[1], request.call_args_list[2].args[1])

    def test_existing_mode_preserves_behavior(self):
        with patch.dict(os.environ, {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker"}, clear=True), patch.object(plugin, "_request", return_value={"tabId": "one"}) as request:
            result = json.loads(plugin._auth_open({"url": "https://example.com"}))
        self.assertTrue(result["ok"])
        self.assertEqual(request.call_count, 1)

    def test_missing_or_untrusted_viewer_fails_before_mutation(self):
        for value in ("", "http://example.org", "https://user:password@example.org", "https://example.org?token=SECRET"):
            with self.subTest(value=value), patch.dict(os.environ, {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker", "CAMOFOX_HUMAN_AUTH_DOCKER_DISPLAY": "virtual", "CAMOFOX_NOVNC_PUBLIC_URL": value}, clear=True), patch.object(plugin, "_request") as request:
                result = json.loads(plugin._auth_open({"url": "https://example.com"}))
                self.assertFalse(result["ok"])
                request.assert_not_called()

    def test_display_without_viewer_fails_closed(self):
        env = {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker", "CAMOFOX_HUMAN_AUTH_DOCKER_DISPLAY": "virtual", "CAMOFOX_NOVNC_PUBLIC_URL": "https://viewer.example.org"}
        with patch.dict(os.environ, env, clear=True), patch.object(plugin, "_request", side_effect=[{"tabId": "old"}, {"ok": True, "headless": "virtual"}]) as request:
            result = json.loads(plugin._auth_open({"url": "https://example.com"}))
        self.assertFalse(result["ok"])
        self.assertEqual(request.call_count, 2)
        self.assertNotIn("user_action_url", result)

    def test_user_id_is_encoded_in_toggle_path(self):
        env = {"CAMOFOX_HUMAN_AUTH_BACKEND": "docker", "CAMOFOX_HUMAN_AUTH_DOCKER_DISPLAY": "virtual", "CAMOFOX_NOVNC_PUBLIC_URL": "https://viewer.example.org"}
        replies = [{"tabId": "old"}, {"ok": True, "headless": "virtual", "vncUrl": "present"}, {"tabId": "new"}]
        with patch.dict(os.environ, env, clear=True), patch.object(plugin, "_request", side_effect=replies) as request:
            plugin._auth_open({"url": "https://example.com", "user_id": "name/other", "session_key": "s"})
        self.assertEqual(request.call_args_list[1].args[0], "/sessions/name%2Fother/toggle-display")


if __name__ == "__main__":
    unittest.main()
