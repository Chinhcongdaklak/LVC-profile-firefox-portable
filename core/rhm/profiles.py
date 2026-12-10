# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Quản lý profile chromium theo từng tài khoản (data/profiles/<email>).

- Mỗi acc một profile riêng -> lần sau mở/đăng nhập vào ĐÚNG profile cũ (giữ phiên).
- Mỗi lần dùng sẽ "chạm" (touch) để cập nhật thời điểm dùng gần nhất.
- Quá N ngày không dùng -> tự xóa (cleanup). N do người dùng chỉnh (core/config).
"""

from __future__ import annotations

import os
import re
import shutil
import threading
import time

from .paths import base_dir

_BASE_DIR = base_dir()
PROFILES_DIR = os.path.join(_BASE_DIR, "data", "profiles")
_MARK = ".lvc_lastused"          # file mốc thời gian dùng gần nhất (epoch giây)

# Khóa chống MỘT profile bị mở 2 lần cùng lúc (giữa các tab / các luồng).
_in_use: set[str] = set()
_in_use_lock = threading.Lock()


def _safe(email: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]", "_", (email or "").strip().lower())
    return s or "default"


def acquire(email: str) -> bool:
    """Giữ chỗ profile của acc. Trả False nếu đang được dùng ở nơi khác."""
    key = _safe(email)
    with _in_use_lock:
        if key in _in_use:
            return False
        _in_use.add(key)
        return True


def release(email: str) -> None:
    with _in_use_lock:
        _in_use.discard(_safe(email))


def _active_keys() -> set[str]:
    with _in_use_lock:
        return set(_in_use)


def profile_dir(email: str) -> str:
    return os.path.join(PROFILES_DIR, _safe(email))


def ensure(email: str) -> str:
    """Tạo (nếu chưa có) và trả về đường dẫn profile của acc. Có 'chạm' luôn."""
    path = profile_dir(email)
    os.makedirs(path, exist_ok=True)
    touch(email)
    return path


def touch(email: str) -> None:
    """Đánh dấu profile vừa được dùng (để tính hạn xóa)."""
    path = profile_dir(email)
    try:
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, _MARK), "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
    except OSError:
        pass


def _last_used(path: str) -> float:
    """Thời điểm dùng gần nhất của một profile (epoch). Lỗi -> mtime thư mục."""
    try:
        with open(os.path.join(path, _MARK), "r", encoding="utf-8") as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        try:
            return os.path.getmtime(path)
        except OSError:
            return time.time()


def cleanup(keep_days: int) -> list[str]:
    """Xóa các profile quá 'keep_days' ngày không dùng. Trả danh sách đã xóa."""
    if keep_days is None or keep_days < 0:
        return []
    deadline = time.time() - keep_days * 86400
    removed: list[str] = []
    active = _active_keys()          # KHÔNG xóa profile đang được dùng
    try:
        names = os.listdir(PROFILES_DIR)
    except OSError:
        return removed
    for name in names:
        if name in active:
            continue
        path = os.path.join(PROFILES_DIR, name)
        if not os.path.isdir(path):
            continue
        if _last_used(path) < deadline:
            shutil.rmtree(path, ignore_errors=True)
            removed.append(name)
    return removed
