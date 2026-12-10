# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Phân tích chuỗi proxy theo NHIỀU định dạng -> dùng chung cho requests + trình duyệt.

Hỗ trợ:
    host:port
    host:port:user:pass            (định dạng danh sách proxy hay gặp)
    user:pass@host:port
    http(s)://... / socks5://...    (kèm bất kỳ dạng nào ở trên)
"""

from __future__ import annotations


def parse_proxy(proxy: str) -> dict | None:
    """Trả dict {scheme, host, port, user, pass} hoặc None nếu trống/không hợp lệ."""
    raw = (proxy or "").strip()
    if not raw:
        return None
    s = raw
    scheme = "http"
    if "://" in s:
        scheme, s = s.split("://", 1)
        scheme = scheme.strip().lower() or "http"

    user = pw = host = port = ""
    if "@" in s:
        cred, hostpart = s.rsplit("@", 1)
        if ":" in cred:
            user, pw = cred.split(":", 1)
        else:
            user = cred
        hp = hostpart.split(":")
        host = hp[0]
        port = hp[1] if len(hp) > 1 else ""
    else:
        parts = s.split(":")
        if len(parts) >= 4:            # host:port:user:pass
            host, port, user = parts[0], parts[1], parts[2]
            pw = ":".join(parts[3:])
        elif len(parts) == 3:          # host:port:user
            host, port, user = parts[0], parts[1], parts[2]
        elif len(parts) == 2:          # host:port
            host, port = parts[0], parts[1]
        else:
            host = parts[0]
    if not host:
        return None
    return {"scheme": scheme, "host": host, "port": port, "user": user, "pass": pw}


def _hostport(info: dict) -> str:
    return f"{info['host']}:{info['port']}" if info["port"] else info["host"]


def requests_url(proxy: str) -> str | None:
    """URL cho requests: scheme://user:pass@host:port (None nếu trống)."""
    info = parse_proxy(proxy)
    if not info:
        return None
    cred = ""
    if info["user"]:
        cred = info["user"] + (f":{info['pass']}" if info["pass"] else "") + "@"
    return f"{info['scheme']}://{cred}{_hostport(info)}"


def playwright(proxy: str) -> dict | None:
    """Dict proxy cho Playwright: {server, username?, password?} (None nếu trống)."""
    info = parse_proxy(proxy)
    if not info:
        return None
    out = {"server": f"{info['scheme']}://{_hostport(info)}"}
    if info["user"]:
        out["username"] = info["user"]
    if info["pass"]:
        out["password"] = info["pass"]
    return out
