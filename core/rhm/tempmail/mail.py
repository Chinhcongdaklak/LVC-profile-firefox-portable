# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Đọc thư qua POP3 + gọi API máy chủ mail (port từ Mail.cs).

- API (http://45.76.150.179:8000): danh sách domain, kiểm tra/tạo user.
- POP3: mail.<domain>:110 (không SSL) — domain lấy từ phần sau @ của email.
"""

from __future__ import annotations

import html
import poplib
import re
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.utils import parseaddr, parsedate_to_datetime

import requests

API_URL = "http://45.76.150.179:8000"
DEFAULT_PASS = "12345678"
TIMEOUT = 30

_CODE_RE = re.compile(r"\b\d{6,10}\b")
_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
_HTML_HINTS = ("<html", "<body", "<div", "<p>", "<p ", "<table", "<br")


@dataclass
class MailMessage:
    subject: str = ""
    from_name: str = ""
    from_addr: str = ""
    date: str = ""
    body_text: str = ""
    body_html: str = ""
    code: str = ""

    @property
    def sender(self) -> str:
        if self.from_name and self.from_addr:
            return f"{self.from_name} <{self.from_addr}>"
        return self.from_addr or self.from_name


class MailError(Exception):
    pass


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[1].strip().lower() if "@" in email else ""


# ---------------------------------------------------------------- API máy chủ
def fetch_domains() -> list[str]:
    """Danh sách domain khả dụng (bỏ 'localhost'). Lỗi mạng -> ném requests.RequestException."""
    r = requests.get(f"{API_URL}/domains", timeout=TIMEOUT)
    r.raise_for_status()
    return [d.lower() for d in r.json() if d and d != "localhost"]


def email_exists(email: str) -> bool:
    try:
        r = requests.head(f"{API_URL}/users/{email.strip()}", timeout=TIMEOUT)
        return r.status_code == 200
    except requests.RequestException:
        return False


def create_email(email: str, password: str = DEFAULT_PASS) -> bool:
    try:
        r = requests.put(f"{API_URL}/users/{email.strip()}",
                         json={"password": password or DEFAULT_PASS}, timeout=TIMEOUT)
        return r.ok
    except requests.RequestException:
        return False


def ensure_email(email: str, password: str = DEFAULT_PASS) -> str:
    """Có rồi -> 'exists'; chưa có -> tạo: 'created' / 'failed'."""
    if email_exists(email):
        return "exists"
    return "created" if create_email(email, password) else "failed"


# ---------------------------------------------------------------- nội dung thư
def is_html(content: str) -> bool:
    low = (content or "").lower()
    return any(h in low for h in _HTML_HINTS)


def html_to_text(content: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", content or "")
    text = re.sub(r"(?s)<.*?>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract_code(*texts: str) -> str:
    """Mã xác nhận 6–10 chữ số đầu tiên. Bỏ thẻ HTML + đường link trước (tránh số trong
    link/CSS bị nhận nhầm là mã)."""
    for t in texts:
        if not t:
            continue
        m = _CODE_RE.search(_URL_RE.sub(" ", html_to_text(t) if is_html(t) else t))
        if m:
            return m.group(0)
    return ""


def _part_text(part) -> str:
    try:
        return part.get_content()
    except Exception:  # noqa: BLE001 — charset lạ
        raw = part.get_payload(decode=True) or b""
        return raw.decode(part.get_content_charset() or "utf-8", errors="replace")


def _fmt_date(value: str) -> str:
    try:
        d = parsedate_to_datetime(value)
        s = d.strftime("%d/%m/%Y %H:%M:%S %z")
        return s[:-2] + ":" + s[-2:] if d.tzinfo else s
    except (TypeError, ValueError):
        return value or ""


def parse_message(raw: bytes) -> MailMessage:
    msg = message_from_bytes(raw, policy=policy.default)
    plain = msg.get_body(preferencelist=("plain",))
    rich = msg.get_body(preferencelist=("html",))
    text = _part_text(plain) if plain is not None else ""
    body_html = _part_text(rich) if rich is not None else ""
    if not text and body_html:
        text = html_to_text(body_html)
    name, addr = parseaddr(str(msg.get("From", "") or ""))
    subject = str(msg.get("Subject", "") or "")
    return MailMessage(subject=subject, from_name=name, from_addr=addr,
                       date=_fmt_date(str(msg.get("Date", "") or "")),
                       body_text=text, body_html=body_html,
                       code=extract_code(text, subject))


def read_inbox(email: str, password: str = DEFAULT_PASS, count: int = 5) -> list[MailMessage]:
    """`count` thư MỚI NHẤT (mới nhất đứng đầu) qua POP3 mail.<domain>:110.
    Lỗi kết nối/đăng nhập -> ném MailError."""
    email = (email or "").strip()
    domain = domain_of(email)
    if not domain:
        raise MailError("Email không hợp lệ (thiếu @domain)")
    client = None
    try:
        client = poplib.POP3(f"mail.{domain}", 110, timeout=TIMEOUT)
        client.user(email)
        client.pass_(password or DEFAULT_PASS)
        total, _ = client.stat()
        out = []
        for i in range(total, max(0, total - count), -1):
            _, lines, _ = client.retr(i)
            out.append(parse_message(b"\r\n".join(lines)))
        return out
    except (poplib.error_proto, OSError, ValueError) as e:
        arg = e.args[0] if e.args else e
        raise MailError(arg.decode("utf-8", "replace") if isinstance(arg, bytes)
                        else str(arg)) from None
    finally:
        if client is not None:
            try:
                client.quit()
            except (poplib.error_proto, OSError):
                pass
