"""Kho tài khoản Hotmail RIÊNG cho tab "📧 Hotmail" (data/hotmail.json).

Làm Y CHANG tool "LVC Read Hotmail" (D:\\congcode\\LVC readrehotmail: core/accounts.py + core/store.py):
cùng trường (ID · Email · Mật khẩu · Email khôi phục · Email khôi phục 2 · Refresh token · Client ID ·
2FA · Proxy · Nhóm), cùng cách tách dòng theo NỘI DUNG, cùng luật "Thiếu: email/refresh_token/client_id",
thêm vào thì BỎ TRÙNG email, thay thế thì nạp lại cả danh sách. Nhóm = nhóm đã tạo ∪ nhóm đang dùng.

PROXY: tùy chọn. Acc có proxy thì đọc mail đi qua proxy đó; không có thì đi thẳng.
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, dataclass, field

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_EMAIL = re.compile(r"^[^@\s]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
_SPLIT = re.compile(r"[|\t]")
_HOTMAIL = re.compile(r"@(?:hotmail|outlook|live|msn)\.", re.I)
_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "hotmail.json")


def _is_email(s: str) -> bool:
    return bool(_EMAIL.match(str(s or "").strip()))


def _is_uuid(s: str) -> bool:
    return bool(_UUID.match(str(s or "").strip()))


def _looks_like_token(s: str) -> bool:
    """refresh_token của Microsoft: bắt đầu bằng 'M.'/'0.'/'1.'/'EwA'/'EwB' hoặc rất dài (>= 40)."""
    s = str(s or "").strip()
    return s.startswith(("M.", "0.", "1.", "EwA", "EwB")) or len(s) >= 40


@dataclass
class HotmailAccount:
    uid: str = ""               # ID quản lý (ID Facebook / Gmail… — tùy chọn)
    email: str = ""
    password: str = ""
    recovery: str = ""          # email khôi phục (chính)
    recovery2: str = ""         # email khôi phục thứ 2
    refresh_token: str = ""
    client_id: str = ""
    twofa: str = ""             # khoá 2FA (TOTP) của hotmail
    group: str = ""             # "" = chưa nhóm
    proxy: str = ""             # "" = đi thẳng
    tenant: str = ""
    extra: list = field(default_factory=list)
    raw: str = ""
    # runtime (KHÔNG lưu)
    status: str = ""
    code: str = ""

    @property
    def id(self) -> str:
        return self.email

    @property
    def label(self) -> str:
        return self.email or (self.raw[:40] if self.raw else "(trống)")

    def thieu(self) -> list:
        """Trường còn thiếu để đọc mail bằng token (y chang tool: email, refresh_token, client_id)."""
        return [t for t, v in (("email", self.email), ("refresh_token", self.refresh_token),
                               ("client_id", self.client_id)) if not v]

    def co_the_doc(self) -> bool:
        return not self.thieu()

    def co_token(self) -> bool:
        return bool(self.refresh_token and self.email)

    def du_lay_token(self) -> bool:
        return bool(self.email and self.password)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("status", None)          # trạng thái runtime đổi liên tục -> không ghi đĩa
        return d


KHOA = set(HotmailAccount().__dict__.keys())


def tu_dict(d: dict) -> HotmailAccount:
    return HotmailAccount(**{k: v for k, v in (d or {}).items() if k in KHOA})


def parse_line(line: str) -> HotmailAccount | None:
    """Tách một dòng theo NỘI DUNG (y chang tool): neo theo email hotmail; phần trước là ID."""
    raw = str(line or "").strip()
    if not raw or raw.startswith("#"):
        return None
    parts = [p.strip() for p in _SPLIT.split(raw) if p.strip() != ""]
    if not parts:
        return None
    acc = HotmailAccount(raw=raw)
    i = next((k for k, p in enumerate(parts) if _HOTMAIL.search(p)), None)
    if i is None:
        i = 1 if (len(parts) >= 2 and not _is_email(parts[0]) and _is_email(parts[1])) else 0
    if i > 0:
        acc.uid = parts[0]
        acc.extra.extend(parts[1:i])
    rest = parts[i:]
    acc.email = rest[0]
    for p in rest[1:]:
        if _is_uuid(p):
            acc.client_id = p
        elif _is_email(p):
            if not acc.recovery:
                acc.recovery = p
            elif not acc.recovery2:
                acc.recovery2 = p
            else:
                acc.extra.append(p)
        elif _looks_like_token(p):
            if not acc.refresh_token:
                acc.refresh_token = p
            else:
                acc.extra.append(p)
        elif not acc.password:
            acc.password = p
        else:
            acc.extra.append(p)
    return acc


def parse_text(text: str) -> list:
    out = []
    for line in str(text or "").splitlines():
        a = parse_line(line)
        if a is not None:
            out.append(a)
    return out


def dong_dinh_dang(a: HotmailAccount, kieu: int) -> str:
    """Copy theo định dạng: 1 = mail|pass · 2 = mail|pass|mail khôi phục · 3 = …|token|client id."""
    if kieu == 1:
        bits = [a.email, a.password]
    elif kieu == 2:
        bits = [a.email, a.password, a.recovery]
    else:
        bits = [a.email, a.password, a.recovery, a.refresh_token, a.client_id]
    return "|".join(bits)


class HotmailStore:
    """Danh sách HotmailAccount + nhóm đã tạo, lưu data/hotmail.json."""

    def __init__(self, path: str = _DATA):
        self.path = path
        self.accounts: list = []
        self.groups: list = []          # nhóm đã tạo (kể cả nhóm chưa có acc)
        self._lock = threading.Lock()
        self.load()

    # ---------- đĩa ----------
    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            self.accounts, self.groups = [], []
            return
        self.accounts = [tu_dict(x) for x in (d.get("accounts") or []) if isinstance(x, dict) and x.get("email")]
        self.groups = [str(g) for g in (d.get("groups") or []) if str(g).strip()]

    def save(self) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = f"{self.path}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"accounts": [a.to_dict() for a in self.accounts], "groups": self.groups},
                          fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    # ---------- truy vấn ----------
    def get(self, email: str):
        e = str(email or "").strip().lower()
        return next((a for a in self.accounts if a.email.strip().lower() == e), None)

    def all_groups(self) -> list:
        """Nhóm đã tạo ∪ nhóm đang dùng trên acc, xếp theo chữ cái."""
        s = set(self.groups) | {a.group for a in self.accounts if a.group}
        return sorted(s, key=str.lower)

    @property
    def group_names(self) -> list:
        return self.all_groups()

    # ---------- sửa ----------
    def set_accounts(self, accounts: list) -> int:
        """Thay thế toàn bộ danh sách."""
        self.accounts = list(accounts)
        self.save()
        return len(self.accounts)

    def add_accounts(self, accounts: list) -> int:
        """Thêm (BỎ TRÙNG theo email). Trả số acc mới."""
        have = {a.email.lower() for a in self.accounts if a.email}
        added = 0
        for a in accounts:
            key = a.email.lower()
            if key and key in have:
                continue
            self.accounts.append(a)
            if key:
                have.add(key)
            added += 1
        if added:
            self.save()
        return added

    def remove_indexes(self, indexes) -> None:
        bo = set(int(i) for i in indexes)
        self.accounts = [a for i, a in enumerate(self.accounts) if i not in bo]
        self.save()

    def clear(self) -> None:
        self.accounts = []
        self.save()

    def add_group(self, name: str) -> None:
        name = str(name or "").strip()
        if name and name not in self.groups:
            self.groups.append(name)
            self.save()

    def remove_group(self, name: str) -> None:
        if name in self.groups:
            self.groups = [g for g in self.groups if g != name]
            self.save()

    # ---------- tương thích (thước cũ hm02/hm03) ----------
    def them_text(self, text: str) -> int:
        """Nhập nhiều dòng; trùng email thì CẬP NHẬT trường có giá trị. Trả số acc mới."""
        moi = 0
        for a in parse_text(text):
            cu = self.get(a.email)
            if cu is None:
                self.accounts.append(a)
                moi += 1
            else:
                for k in ("password", "recovery", "recovery2", "refresh_token", "client_id", "tenant",
                          "twofa", "uid", "group", "proxy"):
                    v = getattr(a, k)
                    if v:
                        setattr(cu, k, v)
        self.save()
        return moi

    def xoa(self, emails) -> int:
        bo = {str(e).lower() for e in emails or []}
        truoc = len(self.accounts)
        self.accounts = [a for a in self.accounts if a.email.lower() not in bo]
        if len(self.accounts) != truoc:
            self.save()
        return truoc - len(self.accounts)
