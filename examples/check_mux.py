"""Fake server and synthetic token only. No listener or real model required."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from public_demo import application
from public_mux import PROMPT, greeting, load_config

ORIGIN = "http://127.0.0.1:8797"
HEADERS = {"origin": ORIGIN, "x-demo-action": "greeting"}


class MuxTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.token = Path(folder.name) / "test.token"
        self.token.write_text("test-only")
        self.token.chmod(0o600)
        self.path = Path(folder.name) / "test.toml"
        example = Path(__file__).with_name("cortexmux.example.toml").read_text()
        self.path.write_text(
            example.replace("~/.config/cortexreachy/demo.token", str(self.token))
        )
        self.config = load_config(self.path, 8797)
        self.item = {
            "id": "robot-demo",
            "physical_model": "modele-fictif",
            "binding_id": "0" * 64,
            "operations": ["structured"],
            "capture_private": False,
            "structured_think": [False],
            "structured_profile": {"id": "demo", "revision": 1},
            "max_tokens": 512,
            "strict_json_schema": True,
        }
        self.audit = {
            "binding_id": "0" * 64,
            "identity_verified": True,
            "reported_model": "modele-fictif",
            "terminal": "success",
            "finish_reason": "stop",
        }
        self.calls = []

    def fake(self, request):
        self.calls.append(request.url.path)
        self.assertEqual(request.url.host, "127.0.0.1")
        self.assertEqual(request.headers["authorization"], "Bearer test-only")
        if request.method == "GET":
            return httpx.Response(200, json={"data": [self.item]})
        data = json.loads(request.content)
        self.assertEqual(data["prompt"], PROMPT)
        self.assertEqual(data["behavior_profile"], "demo@1")
        self.assertEqual(
            set(data),
            {
                "prompt",
                "think",
                "binding_id",
                "model",
                "json_schema",
                "behavior_profile",
                "max_tokens",
                "strict_json_schema",
            },
        )
        return httpx.Response(
            200,
            json={
                "model": "robot-demo",
                "audit": self.audit,
                "parsed": {"answer": "Bonjour !"},
            },
        )

    def ask(self):
        return asyncio.run(greeting(self.config, httpx.MockTransport(self.fake)))

    def test_contract(self):
        self.assertEqual(self.ask(), "Bonjour !")
        self.assertEqual(self.calls, ["/v1/models", "/v1/structured"])

    def test_read_only_config(self):
        self.token.chmod(0o644)
        with self.assertRaises(PermissionError):
            self.ask()
        self.assertFalse(self.calls)

    def test_binding_drift_and_capture_blocked_before_post(self):
        for field, value in (("binding_id", "f" * 64), ("capture_private", True)):
            with patch.dict(self.item, {field: value}), self.assertRaises(ValueError):
                self.ask()
        self.assertEqual(self.calls, ["/v1/models"] * 2)

    def test_unverified_answer(self):
        self.audit["identity_verified"] = False
        with self.assertRaises(ValueError):
            self.ask()
        self.assertEqual(len(self.calls), 2)

    def test_no_redirect(self):
        with self.assertRaises(httpx.HTTPStatusError):
            asyncio.run(
                greeting(
                    self.config,
                    httpx.MockTransport(
                        lambda req: httpx.Response(
                            307, headers={"location": "https://example.invalid"}
                        )
                    ),
                )
            )

    def test_disabled(self):
        with TestClient(application(8797, "BE"), base_url=ORIGIN) as client:
            self.assertNotIn("prompt", client.get("/settings").json())
            self.assertEqual(client.post("/greeting", headers=HEADERS).status_code, 405)

    def test_explicit_action(self):
        with (
            TestClient(application(8797, "BE", self.config), base_url=ORIGIN) as client,
            patch("public_demo.greeting") as generate,
        ):
            self.assertEqual(
                client.get("/settings").json(), {"site": "BE", "prompt": PROMPT}
            )
            self.assertEqual(
                client.post("/greeting", headers=HEADERS, content="test").status_code,
                403,
            )
            self.assertEqual(client.post("/greeting").status_code, 403)
            generate.assert_not_called()
            generate.return_value = "Bonjour !"
            self.assertEqual(
                client.post("/greeting", headers=HEADERS).text, "Bonjour !"
            )
            generate.side_effect = ValueError("test-only")
            response = client.post("/greeting", headers=HEADERS)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.content, b"")


if __name__ == "__main__":
    main()
