# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Danh sách hộp thư inboxes.com của người dùng — lưu ở data/inboxes_accounts.json.

Mỗi hộp thư chỉ là một địa chỉ email (catch-all, không mật khẩu). Lưu để mở tool
lần sau vẫn còn; thư thì luôn lấy mới từ server (server tự xóa thư sau 7 ngày).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from core.rhm.paths import base_dir

DATA_PATH = os.path.join(base_dir(), "data", "inboxes_accounts.json")


@dataclass
class Account:
    email: str
    code: str = ""
    status: str = ""                                 # chỉ lúc chạy
    messages: list = field(default_factory=list)     # chỉ lúc chạy (MailMessage)
    error: str = ""


class AccountStore:
    def __init__(self, path: str = DATA_PATH):
        self.path = path
        self.accounts: list[Account] = []
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.accounts = [Account(d["email"], d.get("code", "")) for d in data
                             if d.get("email")]
        except (OSError, ValueError, KeyError, TypeError):
            self.accounts = []

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([{"email": a.email, "code": a.code}
                           for a in self.accounts], f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def add(self, emails: list[str]) -> list[Account]:
        """Thêm hộp thư mới (bỏ trùng). Trả về các Account vừa thêm."""
        have = {a.email.lower() for a in self.accounts}
        new = []
        for em in emails:
            em = (em or "").strip().lower()
            if em and em not in have:
                have.add(em)
                new.append(Account(em))
        self.accounts.extend(new)
        if new:
            self.save()
        return new

    def remove(self, accs: list[Account]):
        drop = {id(a) for a in accs}
        self.accounts = [a for a in self.accounts if id(a) not in drop]
        self.save()
