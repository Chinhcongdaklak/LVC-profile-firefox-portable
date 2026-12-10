"""Tự đoán định dạng khi nhập hàng loạt acc Hotmail — y chang core/importfmt.py của tool LVC Read Hotmail.

Dán danh sách acc -> đoán mỗi cột là gì (ID / Email / Mật khẩu / Email khôi phục / Email khôi phục 2 /
Refresh token / Client ID). Không chắc thì để "(bỏ qua)" cho người dùng chọn. Khoá cột khớp thuộc tính
HotmailAccount: "" (bỏ qua), id, email, password, recovery, recovery2, refresh_token, client_id.
"""

from __future__ import annotations

import re

from .hotmail_acc import HotmailAccount, _is_email, _is_uuid, _looks_like_token

SEPARATORS = ["|", "\t", ";", ","]
_HOTMAIL_RE = re.compile(r"@(?:hotmail|outlook|live|msn)\.", re.I)
_UID_RE = re.compile(r"^\d{8,20}$")

FIELD_LABELS = [
    ("", "(bỏ qua)"),
    ("id", "ID"),
    ("email", "Email"),
    ("password", "Mật khẩu"),
    ("recovery", "Email khôi phục"),
    ("recovery2", "Email khôi phục 2"),
    ("refresh_token", "Refresh token"),
    ("client_id", "Client ID"),
]
MAX_COLUMNS = 8


def clean_lines(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def detect_separator(lines: list) -> str:
    """Ưu tiên dấu có mặt ở MỌI dòng, rồi đến dấu tách nhiều nhất."""
    if not lines:
        return "|"
    for sep in SEPARATORS:
        if all(sep in line for line in lines):
            return sep
    best, best_total = "|", 0
    for sep in SEPARATORS:
        total = sum(line.count(sep) for line in lines)
        if total > best_total:
            best, best_total = sep, total
    return best


def guess_value(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if _is_uuid(v):
        return "client_id"
    if _HOTMAIL_RE.search(v) and _is_email(v):
        return "email"
    if _is_email(v):
        return "recovery"
    if _looks_like_token(v):
        return "refresh_token"
    if _UID_RE.match(v):
        return "id"
    return ""


def _column_vote(values: list) -> str:
    nonempty = [v for v in values if v.strip()]
    if not nonempty:
        return ""
    votes: dict = {}
    for value in nonempty:
        g = guess_value(value)
        if g:
            votes[g] = votes.get(g, 0) + 1
    if not votes:
        return ""
    winner = max(votes, key=lambda k: votes[k])
    return winner if votes[winner] * 2 >= len(nonempty) else ""


def detect_fields(lines: list, separator: str, max_cols: int = MAX_COLUMNS) -> list:
    rows = [[p.strip() for p in line.split(separator)] for line in lines[:50]]
    ncols = min(max((len(r) for r in rows), default=0), max_cols)
    fields = [""] * max_cols
    email_seen = 0
    for col in range(ncols):
        guess = _column_vote([r[col] for r in rows if col < len(r)])
        if guess == "email" and email_seen > 0:
            guess = "recovery"
        if guess == "email":
            email_seen += 1
        if guess == "recovery" and "recovery" in fields:
            guess = "recovery2" if "recovery2" not in fields else ""
        if guess == "recovery2" and "recovery2" in fields:
            guess = ""
        if guess in ("refresh_token", "client_id") and guess in fields:
            guess = ""
        fields[col] = guess
    for col in range(ncols - 1):
        if fields[col] == "email" and not fields[col + 1]:
            sample = [r[col + 1] for r in rows if col + 1 < len(r) and r[col + 1]]
            if sample and all(not guess_value(s) for s in sample):
                fields[col + 1] = "password"
            break
    return fields


def detect(text: str, max_cols: int = MAX_COLUMNS) -> tuple:
    """(dấu_phân_cách, danh_sách_khoá_cột)."""
    lines = clean_lines(text)
    if not lines:
        return "|", [""] * max_cols
    sep = detect_separator(lines)
    return sep, detect_fields(lines, sep, max_cols)


def parse_rows(text: str, separator: str, fields: list, limit: int = 300) -> list:
    active = [i for i, key in enumerate(fields) if key]
    rows = []
    for line in clean_lines(text)[:limit]:
        parts = [p.strip() for p in line.split(separator)]
        rows.append([parts[i] if i < len(parts) else "" for i in active])
    return rows


_THUOC = {"id": "uid", "email": "email", "password": "password", "recovery": "recovery",
          "recovery2": "recovery2", "refresh_token": "refresh_token", "client_id": "client_id"}


def build_accounts(text: str, separator: str, fields: list, group: str = "") -> list:
    """Dựng HotmailAccount theo ĐÚNG cột người dùng chọn."""
    out = []
    for line in clean_lines(text):
        parts = [p.strip() for p in line.split(separator)]
        acc = HotmailAccount(raw=line.strip(), group=group)
        got = False
        for i, key in enumerate(fields):
            if not key or i >= len(parts) or not parts[i]:
                continue
            setattr(acc, _THUOC[key], parts[i])
            got = True
        if got or acc.email:
            out.append(acc)
    return out
