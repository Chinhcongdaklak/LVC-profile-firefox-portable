# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Đọc mail tạm từ inboxes.com (gồm cả đuôi getnada.com) qua API công khai.

Không cần API key, không cần đăng nhập — đây là API REST công khai của web:
    GET https://inboxes.com/api/v2/inbox/<email>   -> danh sách thư (rút gọn)
    GET https://inboxes.com/api/v2/message/<uid>    -> nội dung 1 thư

Hộp thư là catch-all: bất kỳ <tên>@<đuôi> nào cũng nhận thư, đọc được ngay.
Thư bị xóa trên server sau 7 ngày (theo chính sách của inboxes.com).
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

from core.rhm.otp import extract_code, strip_html

BASE = "https://inboxes.com/api/v2"
TIMEOUT = 30

# Các đuôi mail inboxes.com hỗ trợ (lấy từ hộp "Add Inbox" của web).
DOMAINS = [
    "getnada.com", "blondmail.com", "chapsmail.com", "clowmail.com",
    "dropjar.com", "fivermail.com", "getairmail.com", "getmule.com",
    "gimpmail.com", "givmail.com", "guysmail.com", "inboxbear.com",
    "replyloop.com", "robot-mail.com", "tafmail.com", "temptami.com",
    "tupmail.com", "vomoto.com",
]
DEFAULT_DOMAIN = "getnada.com"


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


def list_messages(email: str, limit: int = 20) -> list[MailMessage]:
    """Danh sách thư (bản rút gọn: người gửi, tiêu đề, xem nhanh, mã nếu có)."""
    email = (email or "").strip()
    if "@" not in email:
        raise InboxError("Email không hợp lệ (thiếu @đuôi).")
    try:
        r = requests.get(f"{BASE}/inbox/{email}", timeout=TIMEOUT)
        r.raise_for_status()
        msgs = (r.json() or {}).get("msgs") or []
    except requests.RequestException as e:
        raise InboxError(f"Lỗi mạng inboxes.com: {e}") from None
    except ValueError:
        raise InboxError("inboxes.com trả về không phải JSON.") from None

    out: list[MailMessage] = []
    for m in msgs[:limit]:
        subj = m.get("s", "") or ""
        preview = m.get("ph", "") or ""
        out.append(MailMessage(
            uid=str(m.get("uid", "")),
            date=m.get("cr", "") or m.get("rr", ""),
            from_name=m.get("f", "") or m.get("sf", ""),
            from_addr="",
            subject=subj,
            body_text=preview,
            body_html="",
            code=extract_code(f"{subj}\n{preview}"),
        ))
    return out


def get_message(uid: str) -> MailMessage:
    """Nội dung đầy đủ của 1 thư (html + text + người gửi)."""
    uid = (uid or "").strip()
    if not uid:
        raise InboxError("Thiếu uid thư.")
    try:
        r = requests.get(f"{BASE}/message/{uid}", timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json() or {}
    except requests.RequestException as e:
        raise InboxError(f"Lỗi mạng inboxes.com: {e}") from None
    except ValueError:
        raise InboxError("inboxes.com trả về không phải JSON.") from None

    m = data.get("msg") or data
    html = m.get("html", "") or ""
    text = m.get("text", "") or strip_html(html)
    frm = m.get("ff") or []
    if frm and isinstance(frm[0], dict):
        name = frm[0].get("name", "") or m.get("sf", "")
        addr = frm[0].get("address", "")
    else:
        name, addr = (m.get("f", "") or m.get("sf", "")), ""
    return MailMessage(
        uid=str(m.get("uid", uid)),
        date=m.get("cr", "") or m.get("rr", ""),
        from_name=name,
        from_addr=addr,
        subject=m.get("s", "") or "",
        body_text=text,
        body_html=html,
        code=extract_code(f"{m.get('s','')}\n{text}"),
    )
