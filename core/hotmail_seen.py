"""Nhớ thư nào ĐÃ ĐỌC (y chang core/seen.py của tool LVC Read Hotmail).

Theo dõi tại máy (không đổi cờ trên server). Mỗi thư nhận diện bằng "dấu vân tay" (ngày + người gửi +
tiêu đề). Lưu data/hotmail_seen.json: {email_tài_khoản: [dấu_vân_tay, ...]}.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data",
                            "hotmail_seen.json")
MAX_PER_ACCOUNT = 500


def _g(m, k):
    return (m.get(k) if isinstance(m, dict) else getattr(m, k, "")) or ""


def message_key(m) -> str:
    raw = "\x1f".join([_g(m, "date"), _g(m, "from_addr").lower(), _g(m, "subject")])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


class SeenStore:
    def __init__(self, path: str = DEFAULT_PATH):
        self.path = path
        self._data: dict = {}
        self._lock = threading.Lock()
        self.load()

    def load(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._data = {str(k): list(v) for k, v in data.items() if isinstance(v, list)}
        except (OSError, ValueError):
            self._data = {}

    def save(self) -> None:
        if not self.path:
            return
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            except OSError:
                pass

    @staticmethod
    def _acc(email: str) -> str:
        return (email or "").strip().lower()

    def is_read(self, email: str, m) -> bool:
        return message_key(m) in self._data.get(self._acc(email), ())

    def unread_count(self, email: str, msgs: list) -> int:
        return sum(1 for m in msgs if not self.is_read(email, m))

    def mark_read(self, email: str, msgs: list) -> int:
        keys = self._data.setdefault(self._acc(email), [])
        have = set(keys)
        added = 0
        for m in msgs:
            k = message_key(m)
            if k not in have:
                keys.append(k)
                have.add(k)
                added += 1
        if added:
            del keys[:-MAX_PER_ACCOUNT]
            self.save()
        return added

    def mark_unread(self, email: str, msgs: list) -> None:
        acc = self._acc(email)
        drop = {message_key(m) for m in msgs}
        keys = self._data.get(acc)
        if keys and drop & set(keys):
            self._data[acc] = [k for k in keys if k not in drop]
            self.save()


_shared = None


def shared() -> SeenStore:
    global _shared
    if _shared is None:
        _shared = SeenStore()
    return _shared
