"""스마트폰 2P 컨트롤러 (차별점)

라즈베리파이가 Wi-Fi 로 작은 웹 서버를 띄우고, 같은 네트워크의 폰 브라우저가 접속하면
화면에 조이스틱(8방향)과 A/B 버튼이 나온다. 앱 설치 없이 주소만 입력하면 된다.

- 표준 라이브러리만 사용 : http.server + 직접 구현한 웹소켓(RFC 6455, 텍스트 프레임만)
- 폰은 누르고 있는 버튼 목록이 바뀔 때마다 "U,R,A" 같은 문자열을 보낸다
- 게임 쪽은 RemoteBackend 를 InputReader 에 꽂아, 본넷 버튼과 똑같이 매 판정 틱에 읽는다
  (누른 순간/누르는 중 구분, 커맨드 버퍼 등 규칙이 그대로 적용됨)
- 연결이 끊기면 모든 버튼을 뗀 것으로 처리
"""
import base64
import hashlib
import os
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .input import A, B, DOWN, LEFT, RIGHT, UP

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
KEYS = {"U": UP, "D": DOWN, "L": LEFT, "R": RIGHT, "A": A, "B": B}
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class RemotePad:
    """폰에서 받은 버튼 상태 (스레드 사이에서 공유)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._held = frozenset()
        self.connected = 0
        self.messages = 0

    def set(self, held):
        with self._lock:
            self._held = frozenset(held)
            self.messages += 1

    def read(self):
        with self._lock:
            return self._held

    def close(self):
        pass


class RemoteBackend:
    """InputReader 백엔드 : 폰 버튼 상태를 매 틱 읽는다."""

    def __init__(self, pad):
        self.pad = pad

    def read(self):
        return self.pad.read()

    def close(self):
        pass


def _handler(pad):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.headers.get("Upgrade", "").lower() == "websocket":
                return self._websocket()
            path = "pad.html" if self.path in ("/", "/index.html") else None
            if path is None:
                self.send_error(404)
                return
            with open(os.path.join(WEB, path), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _websocket(self):
            key = self.headers.get("Sec-WebSocket-Key", "")
            accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            self.send_response(101, "Switching Protocols")
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            pad.connected += 1
            try:
                while True:
                    msg = _read_frame(self.rfile)
                    if msg is None:
                        break
                    pad.set(KEYS[c] for c in msg.split(",") if c in KEYS)
            except (OSError, ValueError):
                pass
            finally:
                pad.connected -= 1
                pad.set(())            # 끊기면 모두 뗀 것으로

    return Handler


def _read_frame(rfile):
    """클라이언트 프레임 하나를 읽어 텍스트로 돌려준다. 닫힘이면 None."""
    head = rfile.read(2)
    if len(head) < 2:
        return None
    b1, b2 = head
    op = b1 & 0x0F
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack(">H", rfile.read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", rfile.read(8))[0]
    mask = rfile.read(4) if b2 & 0x80 else b"\0\0\0\0"
    data = bytes(c ^ mask[i % 4] for i, c in enumerate(rfile.read(n)))
    if op == 0x8:              # close
        return None
    if op in (0x9, 0xA):       # ping/pong : 무시하고 다음 프레임
        return ""
    return data.decode("utf-8", "ignore")


class RemoteServer:
    def __init__(self, port=8000):
        self.pad = RemotePad()
        self.port = port
        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), _handler(self.pad))
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="remote-pad", daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def url(self):
        """폰에 띄울 주소 (같은 Wi-Fi 의 IP)."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
        except OSError:
            ip = socket.gethostname() + ".local"
        return "http://%s:%d" % (ip, self.port)
