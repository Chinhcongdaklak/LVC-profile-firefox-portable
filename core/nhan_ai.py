"""Sổ KIỂM NHÃN AI: bài nào của trang cá nhân / page đã kiểm (người dùng chốt 18/12).

Khách đăng tay rồi nhờ tool đi bật nhãn AI cho bài chưa có. Tool chỉ xét BÀI MỚI: nhớ id bài đã xong
trong ``data/nhan_ai.json`` (khoá ``acc:<id>`` / ``page:<id>``), lần sau agent gặp lại thì dừng lướt.
Chỉ nhớ bài có kết quả chắc chắn; bài lỗi không ghi để lần sau thử lại.
"""
from __future__ import annotations

import json
import os
import threading
import uuid

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data",
                            "nhan_ai.json")

#: Mỗi trang nhớ chừng này id gần nhất (đủ để nhận ra "đã tới bài cũ").
TOI_DA_NHO = 500
#: Lần đầu một trang chỉ xét chừng này bài gần nhất; các lần sau agent tự dừng ở bài đã kiểm.
LAN_DAU = 30
LAN_SAU = 60
#: Kết quả được ghi sổ (agent trả về): đã bật / có sẵn / bài không phải video.
CHAC = ("da_bat", "co_san", "khong_video")

_khoa = threading.Lock()


def _doc(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def da_kiem(khoa: str, path: str = DEFAULT_PATH) -> list:
    with _khoa:
        return list(_doc(path).get(khoa) or [])


def toi_da(khoa: str, path: str = DEFAULT_PATH) -> int:
    return LAN_SAU if da_kiem(khoa, path) else LAN_DAU


def ghi(khoa: str, ket_qua: dict, path: str = DEFAULT_PATH) -> None:
    """Thêm id bài có kết quả chắc chắn vào sổ của ``khoa``; giữ ``TOI_DA_NHO`` id mới nhất."""
    moi = [i for i, kq in (ket_qua or {}).items() if kq in CHAC]
    if not moi:
        return
    with _khoa:
        data = _doc(path)
        cu = [i for i in (data.get(khoa) or []) if i not in moi]
        data[khoa] = (cu + moi)[-TOI_DA_NHO:]
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tam = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tam, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tam, path)
