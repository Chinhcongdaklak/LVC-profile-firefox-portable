# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Đọc mã xác minh gửi về EMAIL KHÔI PHỤC (mail tạm) khi đăng nhập Hotmail.

Khi Microsoft bắt xác minh danh tính và gửi mã về email khôi phục dạng
...@fviainboxes.com / ...@getnada.com / ...@moakt... , module này tự chọn đúng
dịch vụ đọc mail tạm theo ĐUÔI email rồi lấy mã (OTP) mới nhất.

Hàm chính:
  reader_for(email)          -> module đọc (fvia/inboxes/moakt) hoặc None
  snapshot_uids(email)       -> tập uid thư hiện có (để biết thư nào MỚI)
  wait_for_code(email, seen, timeout, on_log) -> mã mới, hoặc "" nếu hết giờ
"""

from __future__ import annotations

import time
from typing import Callable, Optional, Set


def _noop(_m: str) -> None:
    pass


def reader_for(email: str):
    """Trả về module api (có list_messages/DOMAINS) khớp ĐUÔI của email, hoặc None.

    Nhận diện theo DOMAINS của từng dịch vụ; khớp cả tên miền con (endswith).
    """
    email = (email or "").strip().lower()
    if "@" not in email:
        return None
    domain = email.rsplit("@", 1)[1]

    # Import trễ để tránh tải mạng/khởi tạo không cần thiết.
    try:
        from core.rhm.fvia import api as fvia_api
    except Exception:
        fvia_api = None
    try:
        from core.rhm.inboxes import api as inbox_api
    except Exception:
        inbox_api = None
    try:
        from core.rhm.moakt import api as moakt_api
    except Exception:
        moakt_api = None

    for mod in (fvia_api, inbox_api, moakt_api):
        if mod is None:
            continue
        for d in getattr(mod, "DOMAINS", []):
            d = str(d).lower()
            if domain == d or domain.endswith("." + d):
                return mod
    return None


def can_read(email: str) -> bool:
    """True nếu đuôi email khôi phục thuộc dịch vụ mail tạm mà tool đọc được."""
    return reader_for(email) is not None


def _messages(mod, email: str, limit: int = 15):
    try:
        return mod.list_messages(email, limit=limit) or []
    except Exception:
        return []


def snapshot_uids(email: str) -> Set[str]:
    """Tập uid thư hiện có trong hộp mail tạm (để phân biệt thư MỚI sau khi gửi)."""
    mod = reader_for(email)
    if mod is None:
        return set()
    return {m.uid for m in _messages(mod, email) if getattr(m, "uid", "")}


def wait_for_code(email: str,
                  seen: Optional[Set[str]] = None,
                  timeout: int = 120,
                  on_log: Callable[[str], None] = None,
                  poll: float = 4.0) -> str:
    """Chờ và trả MÃ (OTP) từ thư MỚI gửi về email khôi phục.

    - email: địa chỉ email khôi phục (mail tạm).
    - seen: tập uid đã có TRƯỚC khi bấm gửi mã (snapshot_uids); thư có uid nằm
      ngoài tập này mới được coi là mã mới. None -> lấy mã của thư mới nhất có mã.
    - timeout: tổng thời gian chờ (giây).
    Trả "" nếu hết giờ hoặc không đọc được.
    """
    log = on_log or _noop
    mod = reader_for(email)
    if mod is None:
        log(f"Không nhận ra dịch vụ mail tạm của '{email}' — không tự đọc mã được.")
        return ""
    seen = set(seen or ())
    log(f"Đang chờ mã xác minh gửi về {email}…")
    deadline = time.time() + max(10, timeout)
    while time.time() < deadline:
        msgs = _messages(mod, email)
        # Ưu tiên thư MỚI (uid chưa thấy trước khi gửi) và có mã.
        for m in msgs:
            uid = getattr(m, "uid", "")
            code = getattr(m, "code", "")
            if code and (not seen or uid not in seen):
                log(f"Đã lấy được mã: {code}")
                return code
        time.sleep(poll)
    log("Hết giờ chờ mã email khôi phục.")
    return ""
