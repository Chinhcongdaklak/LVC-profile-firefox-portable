"""Đăng nhập Claude kiểu OAuth (giống Claude Code CLI) — KHÔNG CHÍNH THỐNG cho app bên thứ ba.

Anthropic thường KHOÁ credential này cho riêng Claude Code -> có thể bị từ chối
("This credential is only authorized for use with Claude Code"). Giữ lại vì người dùng muốn
thử. Luồng: mở trình duyệt duyệt quyền -> Anthropic hiện MÃ -> người dùng dán mã -> đổi lấy
access/refresh token. Token lưu data/ai_connect.json (gitignore); KHÔNG log token.

THUẦN: requests nạp trong hàm.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time

CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"   # client_id công khai của Claude Code
AUTHORIZE = "https://claude.ai/oauth/authorize"
TOKEN_URL = "https://console.anthropic.com/v1/oauth/token"
REDIRECT = "https://console.anthropic.com/oauth/code/callback"
SCOPES = "org:create_api_key user:profile user:inference"
BETA = "oauth-2025-04-20"   # header anthropic-beta khi gọi Messages API bằng token OAuth


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def tao_pkce() -> tuple[str, str]:
    verifier = _b64(secrets.token_bytes(32))
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def url_dang_nhap() -> tuple[str, str]:
    """Trả (URL mở trình duyệt, verifier cần giữ để đổi mã)."""
    from urllib.parse import urlencode
    verifier, challenge = tao_pkce()
    q = urlencode({
        "code": "true",
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "scope": SCOPES,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": verifier,
    })
    return f"{AUTHORIZE}?{q}", verifier


def _chuan(d: dict) -> dict:
    het = d.get("expires_in")
    return {
        "access_token": d.get("access_token", ""),
        "refresh_token": d.get("refresh_token", ""),
        "expires_at": (time.time() + float(het)) if het else 0,
    }


def doi_ma(ma: str, verifier: str) -> dict:
    """Đổi MÃ người dùng dán (dạng 'code' hoặc 'code#state') lấy token."""
    import requests
    code = (ma or "").strip()
    state = verifier
    if "#" in code:
        code, state = code.split("#", 1)
    r = requests.post(TOKEN_URL, json={
        "grant_type": "authorization_code",
        "code": code.strip(),
        "redirect_uri": REDIRECT,
        "client_id": CLIENT_ID,
        "code_verifier": verifier,
        "state": state.strip(),
    }, headers={"Content-Type": "application/json"}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {(r.text or '')[:300]}")
    return _chuan(r.json())


def lam_moi(refresh_token: str) -> dict:
    import requests
    r = requests.post(TOKEN_URL, json={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": CLIENT_ID,
    }, headers={"Content-Type": "application/json"}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {(r.text or '')[:300]}")
    return _chuan(r.json())


def token_con_han(oauth: dict, truoc: float = 60) -> bool:
    exp = (oauth or {}).get("expires_at") or 0
    return bool((oauth or {}).get("access_token")) and (exp == 0 or time.time() < exp - truoc)
