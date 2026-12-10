# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Lấy refresh_token lần đầu bằng OAuth2 Authorization-Code + PKCE.

Học theo UvA-FNWI/M365-IMAP nhưng KHÔNG dùng thư viện MSAL: tự dựng luồng bằng
requests + http.server có sẵn trong Python. Dùng cho account chỉ có email|pass
và chưa có token.

Luồng:
  1) Mở trình duyệt tới trang đăng nhập Microsoft (authorize).
  2) Sau khi đăng nhập, Microsoft chuyển hướng về http://localhost:<port> kèm
     ?code=...  -> một HTTP server nhỏ tại máy bắt lấy code.
  3) Đổi code lấy access_token + refresh_token (token endpoint).

Lưu ý: redirect_uri phải nằm trong danh sách đã đăng ký của client_id. client_id
mặc định là client công khai của Thunderbird (có sẵn quyền IMAP/SMTP). Nếu
redirect bị từ chối, hãy tự đăng ký Azure app và điền redirect_uri tương ứng.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

# client công khai của Thunderbird (không cần secret).
THUNDERBIRD_CLIENT_ID = "9e5f94bc-e8a4-4e73-b8be-63364c29d753"
DEFAULT_REDIRECT = "http://localhost:7598/"

# Bộ scope dùng chung một "resource" outlook.office.com (IMAP + POP), xin được
# trong một lần đồng ý. Bỏ SMTP.Send cho gọn (đọc mail không cần gửi) -> ít scope
# hơn, giảm khả năng Microsoft trả 'server_error' ở bước đồng ý.
SCOPE_OUTLOOK = ("offline_access "
                 "https://outlook.office.com/IMAP.AccessAsUser.All "
                 "https://outlook.office.com/POP.AccessAsUser.All")
SCOPE_GRAPH = "offline_access https://graph.microsoft.com/Mail.Read"

SCOPE_CHOICES = {
    "IMAP/POP (3 tab tự chạy)": SCOPE_OUTLOOK,
    "Graph API": SCOPE_GRAPH,
}


class TokenError(RuntimeError):
    pass


def _pkce() -> tuple[str, str]:
    """Tạo cặp (code_verifier, code_challenge) cho PKCE S256."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


def build_authorize_url(client_id: str, tenant: str, redirect_uri: str,
                        scope: str, state: str, challenge: str,
                        login_hint: str = "") -> str:
    base = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize"
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "response_mode": "query",
        "scope": scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    # Có email -> vào THẲNG tài khoản đó, bỏ trang "chọn tài khoản" (trang này
    # hay gây 'server_error' trên endpoint consumer). Không có thì mới hỏi chọn.
    if login_hint:
        params["login_hint"] = login_hint
    else:
        params["prompt"] = "select_account"
    return base + "?" + urllib.parse.urlencode(params)


class _CatchHandler(BaseHTTPRequestHandler):
    """Bắt lần chuyển hướng về localhost để lấy code/error."""
    result: dict = {}

    def do_GET(self):  # noqa: N802
        qs = urllib.parse.urlparse(self.path).query
        _CatchHandler.result = {k: v[0] for k, v in urllib.parse.parse_qs(qs).items()}
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        ok = "code" in _CatchHandler.result
        msg = ("Đã nhận code. Quay lại ứng dụng LVC Read Hotmail."
               if ok else "Không nhận được code. Xem lại cửa sổ ứng dụng.")
        self.wfile.write(f"<html><body style='font-family:sans-serif'>"
                         f"<h3>{msg}</h3></body></html>".encode("utf-8"))

    def log_message(self, *args):  # tắt log ra stderr
        pass


def _bind_server(redirect_uri: str):
    """Bind server bắt code; port yêu cầu bận thì lấy port trống. Trả (server, redirect)."""
    want_port = urllib.parse.urlparse(redirect_uri).port or 80
    _CatchHandler.result = {}
    server = None
    for p in (want_port, 0):
        try:
            server = HTTPServer(("127.0.0.1", p), _CatchHandler)
            break
        except OSError:
            continue
    if server is None:
        raise TokenError("Không mở được cổng cục bộ để bắt code.")
    actual = server.server_address[1]
    return server, f"http://localhost:{actual}/"


def _serve_until(server, timeout: int) -> dict:
    import time
    server.timeout = timeout
    try:
        deadline = time.time() + timeout
        while time.time() < deadline and not _CatchHandler.result:
            server.handle_request()
    finally:
        server.server_close()
    return dict(_CatchHandler.result)


def _wait_for_code(redirect_uri: str, timeout: int) -> dict:
    server, _ = _bind_server(redirect_uri)
    return _serve_until(server, timeout)


def exchange_code(code: str, client_id: str, tenant: str, redirect_uri: str,
                  scope: str, verifier: str, timeout: int = 30) -> dict:
    url = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
    data = {
        "client_id": client_id,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "code_verifier": verifier,
    }
    try:
        r = requests.post(url, data=data, timeout=timeout)
        js = r.json()
    except requests.RequestException as e:
        raise TokenError(f"Lỗi mạng khi đổi code: {e}") from e
    except ValueError:
        raise TokenError(f"Phản hồi token không phải JSON (HTTP {r.status_code}).")
    if r.status_code != 200 or "refresh_token" not in js:
        desc = js.get("error_description") or js.get("error") or r.text[:200]
        raise TokenError(f"Đổi code thất bại (HTTP {r.status_code}): {desc}")
    return js


def run_login(client_id: str = THUNDERBIRD_CLIENT_ID,
              tenant: str = "common",
              redirect_uri: str = DEFAULT_REDIRECT,
              scope: str = SCOPE_OUTLOOK,
              timeout: int = 180,
              login_hint: str = "",
              open_browser=webbrowser.open) -> dict:
    """Chạy trọn luồng và trả về JSON token (có refresh_token). Ném TokenError."""
    # Bind server TRƯỚC để biết port thực tế (7598 bận -> lấy port trống) rồi mới
    # dựng URL theo đúng port đó (tránh đụng cổng với luồng đăng nhập khác).
    server, redirect_uri = _bind_server(redirect_uri)
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(16)
    auth_url = build_authorize_url(client_id, tenant, redirect_uri, scope,
                                   state, challenge, login_hint=login_hint)
    open_browser(auth_url)

    got = _serve_until(server, timeout)
    if not got:
        raise TokenError("Hết thời gian chờ đăng nhập (không nhận được chuyển hướng).")
    if "error" in got:
        desc = got.get("error_description") or got["error"]
        raise TokenError(f"Microsoft trả lỗi: {desc}")
    if got.get("state") != state:
        raise TokenError("State không khớp (có thể bị can thiệp) — hủy để an toàn.")
    code = got.get("code")
    if not code:
        raise TokenError("Không tìm thấy 'code' trong chuyển hướng.")

    return exchange_code(code, client_id, tenant, redirect_uri, scope, verifier)
