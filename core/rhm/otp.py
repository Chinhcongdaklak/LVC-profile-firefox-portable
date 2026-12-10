# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Tách mã OTP / mã xác minh từ nội dung mail."""

from __future__ import annotations

import html
import re

# Bỏ thẻ HTML để lấy text thuần.
_TAG_RE = re.compile(r"<[^>]+>")
# Các mẫu mã hay gặp: 4-8 chữ số, hoặc mã chữ-số 6-8 ký tự.
_DIGIT_RE = re.compile(r"\b(\d{4,8})\b")
_ALNUM_RE = re.compile(r"\b([A-Z0-9]{5,8})\b")

# Từ khóa gợi ý vị trí mã -> ưu tiên số đứng gần các từ này.
_HINT_RE = re.compile(
    r"(code|m[aã]|otp|verification|confirm|x[aá]c\s*minh|x[aá]c\s*nh[aậ]n|pin)",
    re.IGNORECASE,
)


def strip_html(s: str) -> str:
    """HTML -> text thuần (gọn, không cần thư viện ngoài)."""
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def extract_code(text: str) -> str:
    """Trả về mã tìm được, hoặc chuỗi rỗng nếu không thấy."""
    if not text:
        return ""
    plain = strip_html(text)

    # 1) Ưu tiên dãy số đứng ngay sau/trước từ khóa gợi ý.
    for m in _HINT_RE.finditer(plain):
        window = plain[m.start(): m.start() + 60]
        d = _DIGIT_RE.search(window)
        if d:
            return d.group(1)

    # 2) Dãy số 4-8 chữ số đầu tiên trong toàn bộ nội dung.
    d = _DIGIT_RE.search(plain)
    if d:
        return d.group(1)

    # 3) Mã chữ-số in hoa (vd G-ABC123) — lọc bỏ từ thường gặp.
    for m in _ALNUM_RE.finditer(plain):
        token = m.group(1)
        if any(c.isdigit() for c in token):
            return token

    return ""
