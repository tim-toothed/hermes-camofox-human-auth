import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("human_auth_test", Path(__file__).resolve().parents[1] / "__init__.py")
assert spec is not None and spec.loader is not None
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b'{"ok": true}'


class RequestAuthTests(unittest.TestCase):
    def run_request(self, key, admin="", backend="docker"):
        agent = types.ModuleType("agent")
        agent.__path__ = []
        scope = types.ModuleType("agent.secret_scope")
        setattr(scope, "get_secret", lambda name, default: key if name == "CAMOFOX_API_KEY" else default)
        with patch.dict(sys.modules, {"agent": agent, "agent.secret_scope": scope}), \
             patch.dict(os.environ, {"CAMOFOX_HUMAN_AUTH_ADMIN_KEY": admin, "CAMOFOX_HUMAN_AUTH_BACKEND": backend}, clear=True), \
             patch.object(plugin, "urlopen", return_value=Response()) as opened:
            self.assertEqual(plugin._request("/tabs", {"userId": "test", "sessionKey": "test"}), {"ok": True})
            request = opened.call_args.args[0]
            return dict(request.header_items()), json.loads(request.data)

    def test_profile_key_is_sent_as_bearer(self):
        headers, body = self.run_request("  fake-key  ")
        self.assertEqual(headers["Authorization"], "Bearer fake-key")
        self.assertNotIn("X-admin-key", headers)
        self.assertEqual(body, {"userId": "test", "sessionKey": "test"})

    def test_no_key_sends_no_authorization(self):
        headers, _ = self.run_request("")
        self.assertNotIn("Authorization", headers)

    def test_native_backend_does_not_receive_docker_key(self):
        headers, _ = self.run_request("fake-api-key", "fake-admin-key", backend="native")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(headers["X-admin-key"], "fake-admin-key")

    def test_admin_key_remains_independent(self):
        headers, _ = self.run_request("fake-api-key", "fake-admin-key")
        self.assertEqual(headers["Authorization"], "Bearer fake-api-key")
        self.assertEqual(headers["X-admin-key"], "fake-admin-key")


if __name__ == "__main__":
    unittest.main()
