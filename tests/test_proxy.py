import http.client
import io
import json
import os
from pathlib import Path
import queue
import runpy
import struct
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import requests
import websocket

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "hp1_" + "x" * 43
AUTH = {"Authorization": "Bearer " + TOKEN}
URL = "/v1/audio/transcriptions"


class Proxy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ, {"XDG_DATA_HOME": tmp.name, "XDG_CONFIG_HOME": tmp.name,
                                     "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            self.p = runpy.run_path(str(ROOT / "bin/hyprwhspr-gemini-transcribe-proxy"))
        self.creds = self.p["CREDENTIALS_PATH"]
        self.creds.parent.mkdir()
        self.creds.write_text(json.dumps({"custom": TOKEN, "google": "dummy-upstream"}))
        self.creds.chmod(0o600)
        server = self.p["ReusableThreadingHTTPServer"](("127.0.0.1", 0), self.p["Handler"])
        self.host = f"127.0.0.1:{server.server_port}"
        self.base = "http://" + self.host
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.shutdown)
        self.client = requests.Session()
        self.client.trust_env = False
        self.addCleanup(self.client.close)

    def post(self, headers=AUTH):
        return self.client.post(self.base + URL, headers=headers, timeout=2,
                                files={"file": ("a.wav", b"sample", "audio/wav")})

    def test_health_and_auth(self):
        self.assertEqual(self.client.get(self.base + "/health", timeout=2).status_code, 200)
        for header in ({}, {"Authorization": "Bearer wrong"}):
            self.assertEqual(self.post(header).status_code, 401)
        self.creds.chmod(0o644)
        self.assertEqual(self.post().status_code, 401)

    def test_local_only(self):
        for name in ("Origin", "Host"):
            self.assertEqual(self.post({**AUTH, name: "other.invalid"}).status_code, 403)

    def test_batch_privacy(self):
        session = Mock()
        response = session.post.return_value
        response.status_code = 200
        response.json.return_value = {"outputs": [{"type": "text", "text": "hello"}]}
        with patch.dict(self.p["transcribe_with_gemini"].__globals__, _http_session=lambda: session):
            self.assertEqual(self.post().json(), {"text": "hello"})
            payload = session.post.call_args.kwargs
            self.assertIs(payload["json"]["store"], False)
            self.assertFalse(payload["allow_redirects"])
            self.assertEqual(payload["headers"]["x-goog-api-key"], "dummy-upstream")
            response.status_code = 400
            response.text = "private content"
            self.assertNotIn("private content", self.post().text)

    def test_upload_limit_before_read(self):
        conn = http.client.HTTPConnection(self.host, timeout=2)
        self.addCleanup(conn.close)
        conn.request("POST", URL, headers={**AUTH, "Content-Length": str(self.p["MAX_UPLOAD"]+1)})
        self.assertEqual(conn.getresponse().status, 413)

    def test_live_idle_and_auth(self):
        url = "ws://" + self.host + "/v1/listen"
        with self.assertRaises(websocket.WebSocketBadStatusException) as error:
            websocket.create_connection(url, timeout=2)
        self.assertEqual(error.exception.status_code, 401)
        ws = websocket.create_connection(url, header={"Authorization": "Token " + TOKEN}, timeout=2)
        self.addCleanup(ws.close)
        ws.send('{"type":"KeepAlive"}')
        ws.send('{"type":"Finalize"}')
        self.assertEqual(json.loads(ws.recv())["type"], "Metadata")

    def test_message_limit(self):
        data = bytes([0x82, 0xff]) + struct.pack(">Q", self.p["MAX_MESSAGE"]+1)
        with self.assertRaises(OverflowError):
            self.p["LocalWebSocket"](io.BytesIO(data), Mock()).recv_message()

    def test_queue_full_cancels_without_blocking(self):
        bridge = self.p["GeminiLiveBridge"](Mock(), {}, "dummy", 16000)
        bridge._started = True
        for _ in range(self.p["MAX_QUEUE"]):
            bridge.push_audio(b"x")
        with self.assertRaises(queue.Full):
            bridge.push_audio(b"x")
        bridge.cancel()
        self.assertTrue(bridge.finished)

    def test_live_audio_round_trip(self):
        ended = threading.Event()
        upstream = Mock()
        def send(raw):
            if "activityEnd" in json.loads(raw).get("realtimeInput", {}):
                ended.set()

        def replies():
            yield '{"setupComplete":{}}'
            if not ended.wait(2):
                raise TimeoutError
            yield '{"serverContent":{"inputTranscription":{"text":"hello"},"turnComplete":true}}'

        upstream.send.side_effect = send
        upstream.recv.side_effect = replies()
        connect = websocket.create_connection
        with patch.object(websocket, "create_connection", return_value=upstream) as mock_connect:
            ws = connect("ws://" + self.host + "/v1/listen",
                         header={"Authorization": "Token " + TOKEN}, timeout=4)
            try:
                ws.send_binary(b"sample")
                ws.send('{"type":"Finalize"}')
                reply = json.loads(ws.recv())
                self.assertEqual(reply["channel"]["alternatives"][0]["transcript"], "hello")
                self.assertTrue(reply["is_final"])
                self.assertEqual(json.loads(ws.recv())["type"], "Metadata")
                self.assertNotIn("dummy-upstream", mock_connect.call_args.args[0])
                self.assertEqual(mock_connect.call_args.kwargs["header"]["x-goog-api-key"], "dummy-upstream")
            finally:
                ws.close()
