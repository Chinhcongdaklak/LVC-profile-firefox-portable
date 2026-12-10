# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Danh sách mail tạm — lưu bền ở data/tempmail_accounts.json (cạnh exe).

Mail tạm chỉ sống 15 ngày: quá hạn thì tự xóa khỏi bảng khi mở tool (và khi gọi
``purge_old``). Mỗi mail nhớ ngày thêm (``created_at``, dạng YYYY-MM-DD).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime

from core.rhm.tempmail.mail import DEFAULT_PASS, MailMessage, domain_of
from core.rhm.paths import base_dir

DATA_PATH = os.path.join(base_dir(), "data", "tempmail_accounts.json")
RETENTION_DAYS = 15    # mail tạm quá 15 ngày thì tự xóa khỏi bảng


def _today() -> str:
    return date.today().isoformat()


def _age_days(created_at: str) -> int:
    """Số ngày kể từ ngày thêm. Không đọc được -> 0 (coi như mới)."""
    try:
        d = datetime.strptime(created_at[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return 0
    return (date.today() - d).days


@dataclass
class Account:
    email: str
    password: str = DEFAULT_PASS
    code: str = ""
    created_at: str = ""                                       # ngày thêm (YYYY-MM-DD)
    status: str = ""                                          # chỉ lúc chạy, không lưu
    messages: list[MailMessage] = field(default_factory=list)  # chỉ lúc chạy
    error: str = ""                                            # lỗi đọc gần nhất

    @property
    def domain(self) -> str:
        return domain_of(self.email)


class AccountStore:
    def __init__(self, path: str = DATA_PATH):
        self.path = path
        self.accounts: list[Account] = []
        self.last_purged = 0        # số mail quá hạn đã xóa lúc mở
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.accounts = [
                Account(d["email"], d.get("password") or DEFAULT_PASS,
                        d.get("code", ""),
                        # mail cũ chưa có ngày thêm -> coi như thêm hôm nay
                        d.get("created_at") or _today())
                for d in data]
        except (OSError, ValueError, KeyError, TypeError):
            self.accounts = []
        self.last_purged = self.purge_old()

    def purge_old(self, days: int = RETENTION_DAYS) -> int:
        """Xóa mail tạm quá hạn khỏi bảng. Trả số mail đã xóa."""
        keep = [a for a in self.accounts if _age_days(a.created_at) < days]
        removed = len(self.accounts) - len(keep)
        if removed:
            self.accounts = keep
            self.save()
        return removed

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([{"email": a.email, "password": a.password,
                            "code": a.code, "created_at": a.created_at or _today()}
                           for a in self.accounts], f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def add(self, pairs: list[tuple[str, str]]) -> list[Account]:
        """Thêm mail mới (bỏ trùng). Trả về các Account vừa thêm."""
        have = {a.email for a in self.accounts}
        new = []
        for email, pw in pairs:
            if email not in have:
                have.add(email)
                new.append(Account(email, pw, created_at=_today()))
        self.accounts.extend(new)
        self.save()
        return new

    def remove(self, accs: list[Account]):
        drop = {id(a) for a in accs}
        self.accounts = [a for a in self.accounts if id(a) not in drop]
        self.save()
