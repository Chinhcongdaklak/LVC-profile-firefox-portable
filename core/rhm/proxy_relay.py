# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Relay proxy nội bộ đặt giữa trình duyệt và proxy thật (học từ tool LVC Firefox).

Chromium không nhận user/pass trong cờ `--proxy-server` nên bật hộp "Sign in"
đòi nhập proxy. Giải pháp: mở một relay trên 127.0.0.1:PORT nói chuyện kiểu HTTP
proxy (KHÔNG auth) với trình duyệt, còn đầu ra thì tự đính kèm user/pass lên
upstream (HTTP hoặc SOCKS4/5):

    Chromium --(HTTP proxy, không auth)--> relay 127.0.0.1:PORT --> proxy thật

Trình duyệt chỉ cần `--proxy-server=127.0.0.1:PORT` nên không bao giờ bị hỏi
mật khẩu, và dùng được cả proxy SOCKS.
"""

from __future__ import annotations

import base64
import socket
import socketserver
import struct
import threading
from dataclasses import dataclass

from .proxyutil import parse_proxy

BUFFER = 65536
CONNECT_TIMEOUT = 20.0


@dataclass
class Proxy:
    scheme: str = "http"
    host: str = ""
    port: int = 0
    username: str = ""
    password: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.host and self.port)

    @property
    def needs_auth(self) -> bool:
        return bool(self.username or self.password)

    @property
    def is_socks(self) -> bool:
        return self.scheme.startswith("socks")


def proxy_from_string(text: str) -> Proxy:
    """Chuỗi proxy (mọi định dạng) -> Proxy; trả Proxy() rỗng nếu không hợp lệ."""
    info = parse_proxy(text)
    if not info:
        return Proxy()
    try:
        port = int(info["port"])
    except (TypeError, ValueError):
        return Proxy()
    scheme = (info["scheme"] or "http").lower().replace("socks5h", "socks5")
    if scheme not in ("http", "https", "socks5", "socks4"):
        scheme = "http"
    return Proxy(scheme=scheme, host=info["host"], port=port,
                 username=info["user"], password=info["pass"])


# ----------------------------------------------------------------------
def _pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while True:
            chunk = src.recv(BUFFER)
            if not chunk:
                break
            dst.sendall(chunk)
    except OSError:
        pass
    finally:
        for sock in (src, dst):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _bridge(client: socket.socket, upstream: socket.socket) -> None:
    thread = threading.Thread(target=_pipe, args=(client, upstream), daemon=True)
    thread.start()
    _pipe(upstream, client)
    thread.join(timeout=1.0)


def _recv_exactly(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("Kết nối bị đóng giữa chừng.")
        data += chunk
    return data


def _basic_auth(proxy: Proxy) -> bytes:
    token = f"{proxy.username}:{proxy.password}".encode("utf-8")
    return base64.b64encode(token)


def _split_host_port(authority: str, default_port: int) -> tuple[str, int]:
    if authority.startswith("["):
        host, _, rest = authority.partition("]")
        host = host[1:]
        port = rest.lstrip(":")
        return host, int(port) if port.isdigit() else default_port
    host, _, port = authority.rpartition(":")
    if not host:
        return authority, default_port
    return host, int(port) if port.isdigit() else default_port


def _socks_connect(sock: socket.socket, proxy: Proxy, host: str, port: int) -> None:
    """Bắt tay SOCKS (kèm user/pass nếu có) rồi CONNECT tới host:port."""
    if proxy.scheme == "socks4":
        user = proxy.username.encode("utf-8")
        sock.sendall(
            b"\x04\x01" + struct.pack(">H", port) + b"\x00\x00\x00\x01"
            + user + b"\x00" + host.encode("idna") + b"\x00")
        reply = _recv_exactly(sock, 8)
        if reply[1] != 0x5A:
            raise ConnectionError(f"SOCKS4 từ chối (mã {reply[1]}).")
        return

    sock.sendall(b"\x05\x02\x00\x02" if proxy.needs_auth else b"\x05\x01\x00")
    method = _recv_exactly(sock, 2)[1]
    if method == 0x02:
        user = proxy.username.encode("utf-8")
        password = proxy.password.encode("utf-8")
        sock.sendall(b"\x01" + bytes([len(user)]) + user
                     + bytes([len(password)]) + password)
        if _recv_exactly(sock, 2)[1] != 0x00:
            raise ConnectionError("SOCKS5 từ chối user/pass.")
    elif method != 0x00:
        raise ConnectionError("SOCKS5 không chấp nhận phương thức xác thực nào.")

    target = host.encode("idna")
    sock.sendall(b"\x05\x01\x00\x03" + bytes([len(target)]) + target
                 + struct.pack(">H", port))
    reply = _recv_exactly(sock, 4)
    if reply[3] == 0x01:
        _recv_exactly(sock, 4)
    elif reply[3] == 0x03:
        _recv_exactly(sock, _recv_exactly(sock, 1)[0])
    elif reply[3] == 0x04:
        _recv_exactly(sock, 16)
    _recv_exactly(sock, 2)
    if reply[1] != 0x00:
        raise ConnectionError(f"SOCKS5 báo lỗi mã {reply[1]}.")


class _HttpProxyHandler(socketserver.BaseRequestHandler):
    """Nhận yêu cầu HTTP proxy từ trình duyệt rồi đẩy ra upstream hiện hành."""

    def handle(self) -> None:
        relay: "RelayServer" = self.server.relay
        client: socket.socket = self.request
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        try:
            head, leftover = self._read_head(client)
        except OSError:
            return
        if not head:
            return

        lines = head.split(b"\r\n")
        request_line = lines[0]
        headers = lines[1:]
        pieces = request_line.split()
        if len(pieces) < 3:
            return
        method, target = pieces[0], pieces[1].decode("latin-1")
        is_connect = method.upper() == b"CONNECT"

        proxy = relay.upstream
        try:
            if proxy.enabled and not proxy.is_socks:
                self._via_http_proxy(client, proxy, request_line, headers,
                                     leftover, is_connect, relay)
            else:
                self._via_socks_or_direct(client, proxy, target, headers,
                                          leftover, is_connect, relay, pieces[0])
        except (OSError, ConnectionError, ValueError, struct.error, IndexError) as exc:
            self._fail(client, is_connect, str(exc))

    def _via_http_proxy(self, client, proxy, request_line, headers, leftover,
                        is_connect, relay):
        clean = [h for h in headers
                 if h and not h.lower().startswith(b"proxy-authorization:")]
        if proxy.needs_auth:
            clean.append(b"Proxy-Authorization: Basic " + _basic_auth(proxy))
        if not is_connect:
            drop = (b"connection:", b"proxy-connection:")
            clean = [h for h in clean if not h.lower().startswith(drop)]
            clean.append(b"Connection: close")

        upstream = socket.create_connection((proxy.host, proxy.port),
                                            timeout=CONNECT_TIMEOUT)
        upstream.settimeout(None)
        upstream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with upstream:
            relay.track(client, upstream)
            try:
                upstream.sendall(b"\r\n".join([request_line] + clean) + b"\r\n\r\n")
                if leftover:
                    upstream.sendall(leftover)
                _bridge(client, upstream)
            finally:
                relay.untrack(client, upstream)

    def _via_socks_or_direct(self, client, proxy, target, headers, leftover,
                             is_connect, relay, method):
        if is_connect:
            host, port = _split_host_port(target, 443)
            path = ""
        else:
            host, port, path = self._parse_absolute_uri(target)

        upstream = socket.create_connection(
            (proxy.host, proxy.port) if proxy.enabled else (host, port),
            timeout=CONNECT_TIMEOUT)
        upstream.settimeout(None)
        upstream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with upstream:
            relay.track(client, upstream)
            try:
                if proxy.enabled:
                    _socks_connect(upstream, proxy, host, port)
                if is_connect:
                    client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                    if leftover:
                        upstream.sendall(leftover)
                else:
                    drop = (b"connection:", b"proxy-connection:")
                    clean = [h for h in headers
                             if h and not h.lower().startswith(drop)]
                    clean.append(b"Connection: close")
                    rebuilt = method + b" " + path.encode("latin-1") + b" HTTP/1.1"
                    upstream.sendall(b"\r\n".join([rebuilt] + clean) + b"\r\n\r\n")
                    if leftover:
                        upstream.sendall(leftover)
                _bridge(client, upstream)
            finally:
                relay.untrack(client, upstream)

    @staticmethod
    def _parse_absolute_uri(target: str) -> tuple[str, int, str]:
        scheme, _, rest = target.partition("://")
        if not rest:
            raise ValueError(f"Không đọc được địa chỉ: {target}")
        authority, slash, tail = rest.partition("/")
        if "@" in authority:
            authority = authority.rpartition("@")[2]
        host, port = _split_host_port(authority, 443 if scheme == "https" else 80)
        return host, port, (slash + tail) or "/"

    @staticmethod
    def _fail(client: socket.socket, is_connect: bool, detail: str) -> None:
        try:
            if is_connect:
                client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            else:
                body = detail.encode("utf-8", "replace")[:400]
                client.sendall(
                    b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain; charset=utf-8\r\n"
                    + b"Content-Length: " + str(len(body)).encode()
                    + b"\r\nConnection: close\r\n\r\n" + body)
        except OSError:
            pass

    @staticmethod
    def _read_head(client: socket.socket) -> tuple[bytes, bytes]:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = client.recv(BUFFER)
            if not chunk:
                return b"", b""
            data += chunk
            if len(data) > 128 * 1024:
                return b"", b""
        head, _, leftover = data.partition(b"\r\n\r\n")
        return head, leftover


class _ThreadedServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
    relay: "RelayServer"


class RelayServer:
    """Một relay đang chạy. Upstream có thể đổi bất cứ lúc nào mà cổng không đổi."""

    def __init__(self, upstream: Proxy, host: str = "127.0.0.1", port: int = 0):
        self._upstream = upstream
        self._lock = threading.Lock()
        self._sockets: set[socket.socket] = set()

        self._server = _ThreadedServer((host, port), _HttpProxyHandler)
        self._server.relay = self
        self.port: int = self._server.server_address[1]
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.3}, daemon=True)

    @property
    def upstream(self) -> Proxy:
        with self._lock:
            return self._upstream

    def retarget(self, upstream: Proxy) -> None:
        with self._lock:
            if self._upstream == upstream:
                return
            self._upstream = upstream
            sockets = list(self._sockets)
            self._sockets.clear()
        for sock in sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def track(self, *sockets: socket.socket) -> None:
        with self._lock:
            self._sockets.update(sockets)

    def untrack(self, *sockets: socket.socket) -> None:
        with self._lock:
            self._sockets.difference_update(sockets)

    def start(self) -> int:
        self._thread.start()
        return self.port

    def stop(self) -> None:
        try:
            self._server.shutdown()
            self._server.server_close()
        except OSError:
            pass


class RelayManager:
    """Quản lý relay theo từng acc, mỗi acc một cổng riêng và giữ nguyên cổng đó."""

    def __init__(self) -> None:
        self._relays: dict[str, RelayServer] = {}
        self._lock = threading.Lock()

    def ensure(self, account_id: str, upstream: Proxy) -> int:
        with self._lock:
            relay = self._relays.get(account_id)
        if relay is not None:
            relay.retarget(upstream)
            return relay.port
        relay = RelayServer(upstream)
        relay.start()
        with self._lock:
            self._relays[account_id] = relay
        return relay.port

    def stop(self, account_id: str) -> None:
        with self._lock:
            relay = self._relays.pop(account_id, None)
        if relay:
            relay.stop()

    def stop_all(self) -> None:
        with self._lock:
            relays = list(self._relays.values())
            self._relays.clear()
        for relay in relays:
            relay.stop()


# Một RelayManager dùng chung cho toàn app (relay là luồng nền, chết theo app).
_manager = RelayManager()


def relay_port(account_id: str, proxy_text: str) -> int | None:
    """Đảm bảo có relay cho acc với proxy đã cho, trả cổng 127.0.0.1.

    account_id trống hoặc proxy không hợp lệ -> None (không cần relay).
    """
    proxy = proxy_from_string(proxy_text)
    if not proxy.enabled or not account_id:
        return None
    return _manager.ensure(account_id, proxy)
