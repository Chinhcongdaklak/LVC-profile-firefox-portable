# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Đọc mail tạm của fviainboxes.com qua API công khai của chính trang.

    GET /domains                               -> {"result": ["fviainboxes.com", …]}
    GET /messages?username=&domain=            -> {"result": [{id, subject, from,
                                                   createdAt, seenAt}]}
    GET /message?username=&domain=&id=         -> chuỗi HTML nội dung thư

Không cần tạo hộp thư, không cần mật khẩu. Khi trang bật captcha Cloudflare, API
trả 403 {"error": "captcha_required"} -> báo rõ cho người dùng.

Interface giống inboxes.api (list_messages / get_message / DOMAINS / MailMessage /
InboxError) để tab đọc dùng chung.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

import requests

from core.rhm.otp import extract_code, strip_html

BASE = "https://fviainboxes.com"
TIMEOUT = 30
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json",
            "Authorization": "Bearer "}   # web gửi token rỗng khi captcha tắt

# Đuôi dự phòng nếu không tải được danh sách từ server.
DOMAINS = ["fviainboxes.com", "fviadropinbox.com", "fviamail.work", "dropinboxes.com"]
DEFAULT_DOMAIN = "fviainboxes.com"


@dataclass
class MailMessage:
    uid: str = ""
    date: str = ""
    from_name: str = ""
    from_addr: str = ""
    subject: str = ""
    body_text: str = ""
    body_html: str = ""
    code: str = ""

    @property
    def sender(self) -> str:
        if self.from_name and self.from_addr:
            return f"{self.from_name} <{self.from_addr}>"
        return self.from_addr or self.from_name


class InboxError(Exception):
    pass


def _get(path: str, params: dict | None = None):
    try:
        r = requests.get(f"{BASE}{path}", params=params, headers=_HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise InboxError(f"Lỗi mạng fviainboxes.com: {e}") from None
    if r.status_code == 403:
        try:
            captcha = r.json().get("error") == "captcha_required"
        except ValueError:
            captcha = False
        raise InboxError(
            "fviainboxes.com đang bật captcha chống bot — tạm thời không đọc được, "
            "mở https://fviainboxes.com để đọc." if captcha else
            "fviainboxes.com từ chối truy cập (HTTP 403) — thử lại sau.")
    if r.status_code == 429:
        raise InboxError("fviainboxes.com tạm chặn vì đọc quá nhiều — đợi một lúc rồi đọc lại.")
    if not r.ok:
        raise InboxError(f"fviainboxes.com báo lỗi HTTP {r.status_code} — thử lại sau.")
    try:
        return r.json()
    except ValueError:
        raise InboxError("fviainboxes.com trả về dữ liệu lạ — thử lại sau.") from None


def fetch_domains() -> list[str]:
    try:
        doms = [d.lower() for d in (_get("/domains").get("result") or []) if d]
        return doms or list(DOMAINS)
    except InboxError:
        return list(DOMAINS)


def _fmt_ts(ts) -> str:
    try:
        s = datetime.fromtimestamp(int(ts)).astimezone().strftime("%d/%m/%Y %H:%M:%S %z")
        return s[:-2] + ":" + s[-2:]
    except (TypeError, ValueError, OSError):
        return ""


def _split(email: str) -> tuple[str, str]:
    email = (email or "").strip().lower()
    if "@" not in email:
        raise InboxError("Email không hợp lệ (thiếu @đuôi).")
    user, domain = email.rsplit("@", 1)
    return user, domain


def _body(user: str, domain: str, mid: str) -> tuple[str, str]:
    body = _get("/message", {"username": user, "domain": domain, "id": mid})
    body = body if isinstance(body, str) else ""
    low = body.lower()
    is_html = any(h in low for h in ("<html", "<body", "<div", "<p>", "<p ", "<table", "<br"))
    html = body if is_html else ""
    text = strip_html(body) if is_html else body
    return text, html


def list_messages(email: str, limit: int = 20) -> list[MailMessage]:
    """Danh sách thư mới nhất, kèm luôn nội dung đầy đủ (tải song song)."""
    user, domain = _split(email)
    items = _get("/messages", {"username": user, "domain": domain}).get("result") or []
    items = sorted(items, key=lambda m: m.get("createdAt") or 0, reverse=True)[:limit]
    if not items:
        return []

    def one(meta: dict) -> MailMessage:
        subj = str(meta.get("subject") or "")
        try:
            text, html = _body(user, domain, meta.get("id", ""))
        except InboxError:
            text, html = "", ""
        return MailMessage(
            uid=str(meta.get("id", "")),
            date=_fmt_ts(meta.get("createdAt")),
            from_name="",
            from_addr=str(meta.get("from") or ""),
            subject=subj,
            body_text=text,
            body_html=html,
            code=extract_code(f"{subj}\n{text}"),
        )

    with ThreadPoolExecutor(min(5, len(items))) as ex:
        return list(ex.map(one, items))


def get_message(uid: str) -> MailMessage:
    """fvia đã tải sẵn nội dung ở list_messages nên hàm này ít khi cần.

    Không tra được chỉ bằng uid (thiếu username/domain) -> trả thư rỗng.
    """
    return MailMessage(uid=uid)
