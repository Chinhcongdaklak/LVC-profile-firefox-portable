# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Làm mới access token từ refresh_token + client_id, và dựng chuỗi SASL XOAUTH2.

Dùng chung cho 3 cách tự chạy: Graph API, IMAP, POP3.
"""

from __future__ import annotations

import base64

import requests

# Scope cho từng mục đích. offline_access để nhận lại refresh_token mới.
SCOPE_GRAPH = "https://graph.microsoft.com/Mail.Read offline_access"
SCOPE_IMAP = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"
SCOPE_POP = "https://outlook.office.com/POP.AccessAsUser.All offline_access"

# Client Thunderbird được đăng ký dùng "common" -> để ĐẦU (mặc định) vì
# "consumers" hay làm endpoint cá nhân trả 'server_error'. Vẫn cho chọn khác.
TENANTS = ["common", "consumers", "organizations"]


class OAuthError(RuntimeError):
    pass


def get_access_token(refresh_token: str, client_id: str, scope: str,
                     tenant: str = "common", timeout: int = 30,
                     proxies: dict | None = None) -> dict:
    """Đổi refresh_token lấy access_token mới.

    Trả về dict JSON của Microsoft (có access_token, có thể có refresh_token mới,
    expires_in...). Ném OAuthError nếu thất bại.
    """
    if not refresh_token or not client_id:
        raise OAuthError("Thiếu refresh_token hoặc client_id.")

    url = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
    data = {
        "client_id": client_id,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "scope": scope,
    }
    try:
        r = requests.post(url, data=data, timeout=timeout, proxies=proxies)
    except requests.RequestException as e:
        raise OAuthError(f"Lỗi mạng khi lấy token: {e}") from e

    try:
        js = r.json()
    except ValueError:
        raise OAuthError(f"Phản hồi token không phải JSON (HTTP {r.status_code}): "
                         f"{r.text[:200]}")

    if r.status_code != 200 or "access_token" not in js:
        desc = js.get("error_description") or js.get("error") or r.text[:200]
        raise OAuthError(f"Lấy token thất bại (HTTP {r.status_code}): {desc}")

    return js


def xoauth2_bytes(user: str, access_token: str) -> bytes:
    """Chuỗi SASL XOAUTH2 (dạng bytes thô, CHƯA base64).

    imaplib tự base64; với poplib ta tự base64 (xem hàm dưới).
    """
    s = f"user={user}\x01auth=Bearer {access_token}\x01\x01"
    return s.encode("utf-8")


def xoauth2_b64(user: str, access_token: str) -> str:
    """Chuỗi XOAUTH2 đã base64 (dùng cho POP3 AUTH XOAUTH2 ...)."""
    return base64.b64encode(xoauth2_bytes(user, access_token)).decode("ascii")
