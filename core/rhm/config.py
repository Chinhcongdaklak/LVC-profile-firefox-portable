# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Cấu hình đơn giản lưu ở data/config.json."""

from __future__ import annotations

import json
import os

from .paths import base_dir

_BASE_DIR = base_dir()
CONFIG_PATH = os.path.join(_BASE_DIR, "data", "config.json")

DEFAULTS = {
    "profile_keep_days": 3,   # số ngày giữ profile chromium trước khi tự xóa
    "theme": "dark",          # giao diện: "dark" (tối) / "light" (sáng)
    # NordVPN dùng cho chức năng "Mở khóa Press and Hold" (1 tài khoản dùng chung).
    "nordvpn_user": "",
    "nordvpn_pass": "",
    "nordvpn_country": "United States",
    "nordvpn_city": "",       # trống = để NordVPN tự chọn trong nước
    "nordvpn_recycle": 10,    # chạy bao nhiêu acc thì tự xóa + tạo lại profile dùng chung
}


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data.update(json.load(f) or {})
    except (OSError, ValueError):
        pass
    return data


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def set(key: str, value) -> None:  # noqa: A003
    data = load()
    data[key] = value
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
    except OSError:
        pass


# --- Nhóm quản lý (danh sách nhóm đã tạo, kể cả nhóm rỗng) ---
def groups() -> list[str]:
    g = load().get("groups", [])
    return [x for x in g if isinstance(x, str)]


def add_group(name: str) -> None:
    name = (name or "").strip()
    if not name:
        return
    g = groups()
    if name not in g:
        g.append(name)
        set("groups", g)


def remove_group(name: str) -> None:
    g = [x for x in groups() if x != name]
    set("groups", g)
