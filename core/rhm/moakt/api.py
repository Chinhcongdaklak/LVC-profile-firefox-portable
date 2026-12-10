# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Đọc mail tạm moakt.com — trang không có API nên đọc như trình duyệt (cookie phiên).

Moakt gắn mỗi địa chỉ với PHIÊN đã tạo ra nó (cookie `tm_session`): phiên khác mở
cùng địa chỉ sẽ bị "Address is currently in use". Vì vậy tool giữ cookie riêng cho
từng địa chỉ (data/moakt_sessions.json). Địa chỉ sống 1 giờ; mỗi lần đọc tool tự
"Extend" thêm 1 giờ.

Interface giống inboxes.api / fvia.api (list_messages / get_message / DOMAINS /
MailMessage / InboxError) để tab đọc dùng chung.
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests

from core.rhm.otp import extract_code
from core.rhm.paths import base_dir
from core.rhm.tempmail.mail import parse_message

BASE_URL = "https://www.moakt.com"
DEFAULT_DOMAIN = "tmpmail.org"
TIMEOUT = 30
SESSIONS_PATH = os.path.join(base_dir(), "data", "moakt_sessions.json")
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
_ADDR_RE = re.compile(r'id="email-address"[^>]*>\s*([^<\s]+)')
_ROW_RE = re.compile(r'href="/\w+/email/([0-9a-f-]{36})"')
_lock = threading.Lock()

# Đuôi dự phòng nếu không tải được danh sách (ô chọn vẫn gõ tay được).
DOMAINS = ["tmpmail.org", "tmpmail.net", "tmpbox.net", "moakt.co", "moakt.cc",
           "moakt.ws", "disbox.net", "bareed.ws", "tmails.net", "teml.net"]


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


# ---------------------------------------------------------------- cookie từng địa chỉ
def _load_cookies() -> dict:
    try:
        with open(SESSIONS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cookie(email: str, value: str | None) -> None:
    with _lock:
        data = _load_cookies()
        if value:
            data[email] = value
        else:
            data.pop(email, None)
        try:
            os.makedirs(os.path.dirname(SESSIONS_PATH), exist_ok=True)
            with open(SESSIONS_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError:
            pass


def _session(email: str) -> requests.Session:
    s = requests.Session()
    s.headers.update(_HEADERS)
    cookie = _load_cookies().get(email)
    if cookie:
        s.cookies.set("tm_session", cookie, domain="www.moakt.com", path="/")
    return s


def _request(s: requests.Session, method: str, path: str, **kw) -> requests.Response:
    try:
        r = s.request(method, f"{BASE_URL}{path}", timeout=TIMEOUT, **kw)
    except requests.RequestException as e:
        raise InboxError(f"Lỗi mạng moakt.com: {e}") from None
    if r.status_code == 429:
        raise InboxError("moakt.com tạm chặn vì đọc quá nhiều — đợi một lúc rồi đọc lại.")
    if r.status_code in (403, 503) and "cloudflare" in r.text.lower():
        raise InboxError("moakt.com đang bật chống bot (Cloudflare) — tạm thời không đọc "
                         "được, mở https://www.moakt.com để đọc.")
    if not r.ok:
        raise InboxError(f"moakt.com báo lỗi HTTP {r.status_code} — thử lại sau.")
    return r


def _current_address(page: str) -> str:
    m = _ADDR_RE.search(page)
    return html.unescape(m.group(1)).strip().lower() if m else ""


def fetch_domains() -> list[str]:
    try:
        page = _request(requests.Session(), "GET", "/en").text
        form = page[page.find('name="domain"'):]
        form = form[:form.find("</select>")]
        doms = [d.lower() for d in re.findall(r'<option value="([^"]+)"', form)]
        return doms or list(DOMAINS)
    except InboxError:
        return list(DOMAINS)


def _open(email: str) -> tuple[requests.Session, str]:
    """Mở hộp thư bằng cookie đã giữ; chưa có/hết hạn thì tạo (nhận) lại địa chỉ."""
    user, domain = email.rsplit("@", 1)
    s = _session(email)
    page = _request(s, "GET", "/en/inbox").text
    if _current_address(page) != email:
        page = _request(s, "POST", "/en/inbox",
                        data={"domain": domain, "username": user, "setemail": "Create",
                              "preferred_domain": ""}).text
        if _current_address(page) != email:
            if "currently in use" in page.lower():
                raise InboxError("Địa chỉ này đang được người khác dùng trên moakt (moakt chỉ "
                                 "cho người tạo đọc) — hãy chọn tên khác.")
            raise InboxError("moakt.com không nhận tên này — thử tên khác (chỉ chữ, số, dấu "
                             "chấm, gạch ngang).")
    cookie = s.cookies.get("tm_session", domain="www.moakt.com")
    if cookie:
        _save_cookie(email, cookie)
    return s, page


def list_messages(email: str, limit: int = 20) -> list[MailMessage]:
    """`limit` thư mới nhất (mới nhất đứng đầu), kèm luôn nội dung đầy đủ."""
    email = (email or "").strip().lower()
    if "@" not in email:
        raise InboxError("Email không hợp lệ (thiếu @đuôi).")
    s, page = _open(email)
    try:   # gia hạn thêm 1 giờ để địa chỉ không hết hạn
        _request(s, "POST", "/en/inbox/extend", data={"getJson": "true"},
                 headers={"X-Requested-With": "XMLHttpRequest"})
    except InboxError:
        pass
    ids = list(dict.fromkeys(_ROW_RE.findall(page)))[:limit]
    if not ids:
        return []

    def one(mid: str) -> MailMessage:
        raw = _request(s, "GET", f"/en/email/{mid}/content/source").content
        pm = parse_message(raw)
        return MailMessage(
            uid=mid, date=pm.date, from_name=pm.from_name, from_addr=pm.from_addr,
            subject=pm.subject, body_text=pm.body_text, body_html=pm.body_html,
            code=pm.code or extract_code(f"{pm.subject}\n{pm.body_text}"),
        )

    with ThreadPoolExecutor(min(3, len(ids))) as ex:
        return list(ex.map(one, ids))


def get_message(uid: str) -> MailMessage:
    """moakt đã tải sẵn nội dung ở list_messages nên hàm này ít khi cần."""
    return MailMessage(uid=uid)
