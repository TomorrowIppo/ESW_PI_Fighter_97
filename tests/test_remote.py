import base64
import os
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.input import A, RIGHT, UP, InputState  # noqa: E402
from pifighter.remote import RemoteServer  # noqa: E402


def ws_frame(text):
    data = text.encode()
    mask = b"\x01\x02\x03\x04"
    body = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
    return bytes([0x81, 0x80 | len(data)]) + mask + body


class RemoteTest(unittest.TestCase):
    def setUp(self):
        self.srv = RemoteServer(port=0)
        self.port = self.srv.httpd.server_address[1]
        self.srv.start()

    def tearDown(self):
        self.srv.stop()

    def test_page_served(self):
        s = socket.create_connection(("127.0.0.1", self.port))
        s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
        data = b""
        while b"</html>" not in data:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
        s.close()
        self.assertIn(b"200", data.split(b"\r\n")[0])
        self.assertIn(b"WebSocket", data)

    def test_websocket_buttons(self):
        s = socket.create_connection(("127.0.0.1", self.port))
        key = base64.b64encode(b"0123456789abcdef").decode()
        s.sendall(("GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % key).encode())
        resp = s.recv(1024)
        self.assertIn(b"101", resp)
        s.sendall(ws_frame("U,R,A"))
        for _ in range(50):
            if self.srv.pad.read():
                break
            time.sleep(0.01)
        self.assertEqual(self.srv.pad.read(), frozenset((UP, RIGHT, A)))
        self.assertEqual(self.srv.pad.connected, 1)
        s.close()
        for _ in range(50):
            if self.srv.pad.connected == 0:
                break
            time.sleep(0.01)
        self.assertEqual(self.srv.pad.read(), frozenset())     # 끊기면 모두 뗌


class VsModeTest(unittest.TestCase):
    def test_phone_vs_flow(self):
        from pifighter.arcade import Arcade

        class FakePad:
            connected = 1

            def __init__(self):
                self.held = frozenset()

            def read(self):
                return self.held

        class FakeServer:
            def __init__(self):
                self.pad = FakePad()

            def url(self):
                return "http://test:8000"

        a = Arcade()
        srv = FakeServer()
        a.attach_phone(srv)
        none = InputState(0, frozenset(), frozenset(), frozenset())
        for _ in range(25):
            a.tick(none)
        srv.pad.held = frozenset((A,))                 # 폰에서 A -> VS 모드
        a.tick(none)
        srv.pad.held = frozenset()
        self.assertEqual((a.scene.name, a.mode), ("select", "vs"))
        for _ in range(20):
            a.tick(none)
        a.tick(InputState(0, frozenset((A,)), frozenset((A,)), frozenset()))   # 1P 선택
        srv.pad.held = frozenset((A,))
        a.tick(none)                                                            # 2P 선택
        srv.pad.held = frozenset()
        for _ in range(200):
            a.tick(none)
            if a.scene.name == "fight":
                break
        self.assertEqual(a.scene.name, "fight")
        self.assertEqual((a.player, a.opponent()[0]), ("kangcheol", "yuna"))
        m = a.scene.game.bout.match
        for _ in range(2):
            while a.scene.game.bout.phase != "FIGHT":
                a.tick(none)
            m.p1.hp = 0
            a.tick(none)
        for _ in range(1200):                          # K.O. 리플레이 포함
            a.tick(none)
            if a.scene.name == "vsresult":
                break
        self.assertEqual(a.scene.winner, 2)


if __name__ == "__main__":
    unittest.main()
