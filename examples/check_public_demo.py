"""Offline smoke tests using only synthetic data and an in-process ASGI client."""

from unittest import TestCase, main

from fastapi.testclient import TestClient
from public_demo import application
from starlette.websockets import WebSocketDisconnect

ORIGIN = "http://127.0.0.1:8797"


class DemoTest(TestCase):
    def setUp(self):
        self.client = TestClient(application(8797, "PL"), base_url=ORIGIN)
        self.addCleanup(self.client.close)

    def connect(self, origin=ORIGIN):
        return self.client.websocket_connect(
            "ws://127.0.0.1:8797/scene", headers={"origin": origin}
        )

    def test_isolation(self):
        self.assertEqual(self.client.get("/settings").json(), {"site": "PL"})
        for path in ("/", "/geometry", "/three.module.js", "/app.js"):
            self.assertEqual(self.client.get(path).status_code, 200)
        for path in ("/.profiles", "/dialogue", "/public_demo.py", "/docs"):
            self.assertEqual(self.client.get(path).status_code, 404)
        for header in ("host", "origin"):
            self.assertEqual(
                self.client.get("/", headers={header: "other.invalid"}).status_code, 403
            )
        with (
            self.assertRaises(WebSocketDisconnect),
            self.connect("https://other.invalid"),
        ):
            pass

    def test_binary_rejected(self):
        with self.connect() as ws:
            ws.send_bytes(b"0:hello")
            with self.assertRaises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_bytes()
            self.assertEqual(error.exception.code, 1008)

    def test_reactions_and_refusal(self):
        with self.connect() as ws:
            for command, expected in (
                ("0:laugh", "infuser"),
                ("1:downturned", "Pologne"),
                ("1:agenda", "confidentiels"),
            ):
                ws.send_text(command)
                while True:
                    message = ws.receive()
                    if "text" in message:
                        self.assertIn(expected, message["text"])
                        break
                    self.assertTrue(message.get("bytes"))
            ws.send_text("0:private")
            with self.assertRaises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_bytes()
            self.assertEqual(error.exception.code, 1008)


if __name__ == "__main__":
    main()
