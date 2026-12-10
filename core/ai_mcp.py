"""Cầu "MCP": phơi các MÔ-ĐUN (core/modun) thành CÔNG CỤ để AI gọi -> AI điều khiển tool.

AI (Claude/GPT/DeepSeek/Gemini) nhận danh sách công cụ (tên + mô tả + schema tham số) rồi
TỰ GỌI khi người dùng ra lệnh bằng lời ("check live 10 acc nhóm A"). Mỗi công cụ = một
mô-đun đã đăng ký; chọn acc qua tham số ``acc`` (all | tên nhóm | danh sách UID). Thêm vài
công cụ CHỈ ĐỌC (liệt kê acc/nhóm) để AI tự định hướng mà KHÔNG lộ bí mật (mật khẩu/cookie/
token/proxy KHÔNG bao giờ gửi cho AI).

An toàn: công cụ xoá acc/profile/bài BỊ LOẠI mặc định (AI gọi nhầm là mất dữ liệu); mô-đun
cần kho acc RIÊNG (X/YouTube) cũng loại ở v1 vì NguCanh dùng kho Facebook.

THUẦN: không import ui/tkinter. Chạy mô-đun qua ``modun.chay`` (đồng bộ, trong luồng chat).
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any, Callable

from core import modun

#: Công cụ khó hoàn tác -> LOẠI mặc định (bật lại bằng cho_nguy_hiem=True).
NGUY_HIEM = {"xoa_acc", "xoa_profile", "xoa_bai"}
#: Mô-đun cần kho acc RIÊNG (X/YouTube) -> v1 chưa nối (NguCanh dùng kho Facebook).
CAN_KHO_RIENG = {"tuong_tac_x", "dang_lai_x", "kich_ban_x"}

#: Tên các công cụ CHỈ ĐỌC (không trùng mã mô-đun nào).
CC_LIET_KE_NHOM = "liet_ke_nhom"
CC_LIET_KE_ACC = "liet_ke_acc"

_TACH = re.compile(r"[,;\n\r\t ]+")


def _tokens(s: str) -> list[str]:
    return [t for t in _TACH.split((s or "").strip()) if t]


def danh_sach_acc(store) -> list:
    return list(getattr(store, "accounts", []) or [])


def _nhom_cua(store) -> list[str]:
    try:
        return list(store.groups())
    except Exception:  # noqa: BLE001
        return []


def giai_acc(store, sel: str) -> list:
    """Chuỗi chọn acc -> danh sách Account.

    "" / all / het / tất cả / * -> TOÀN BỘ. Trùng TÊN NHÓM (không phân biệt hoa thường) ->
    cả nhóm. Còn lại -> tách token, khớp id (chính xác) hoặc id/ghi chú/tên chứa token.
    """
    accs = danh_sach_acc(store)
    s = (sel or "").strip()
    if not s or s.lower() in ("all", "het", "hết", "tatca", "tất cả", "tat ca", "*", "toàn bộ"):
        return list(accs)
    nhoms = {g.strip().lower(): g for g in _nhom_cua(store)}
    if s.lower() in nhoms:
        ten = nhoms[s.lower()]
        return [a for a in accs if (getattr(a, "group", "") or "").strip() == ten]
    toks = [t.lower() for t in _tokens(s)]
    if not toks:
        return []
    ra = []
    for a in accs:
        aid = (getattr(a, "id", "") or "").lower()
        extra = getattr(a, "extra", {}) or {}
        ghi = f"{aid} {getattr(a, 'note', '') or ''} {extra.get('fb_name', '')}".lower()
        if any(t == aid for t in toks) or any(t in ghi for t in toks):
            ra.append(a)
    return ra


# --------------------------------------------------------------------------- công cụ
def _mo_ta_modun(m: modun.Modun) -> str:
    ten = re.sub(r"^[^\w(]+", "", m.ten or "").strip() or m.ma
    phan = [ten]
    if m.mo_ta and m.mo_ta.strip() not in ten:
        phan.append(m.mo_ta.strip())
    return " — ".join(phan)


def _schema_modun() -> dict:
    return {
        "type": "object",
        "properties": {
            "acc": {
                "type": "string",
                "description": "Chọn acc chạy: 'all' = tất cả · tên NHÓM · hoặc danh sách UID "
                               "cách nhau dấu phẩy. Dùng liet_ke_nhom/liet_ke_acc nếu chưa chắc.",
            },
            "so_luong": {
                "type": "integer",
                "description": "Số acc chạy song song (tuỳ chọn, bỏ trống = dùng mặc định của tool).",
            },
            "tham_so": {
                "type": "object",
                "description": "Tham số thêm cho mô-đun (tuỳ chọn, thường bỏ trống).",
            },
        },
        "required": ["acc"],
    }


def cac_cong_cu(cho_nguy_hiem: bool = False) -> list[dict]:
    """Danh sách công cụ (chuẩn trung lập name/description/input_schema) cho AI.

    Gồm 2 công cụ CHỈ ĐỌC + mỗi mô-đun hợp lệ một công cụ. ``modun`` phải đã nạp
    (``tat_ca.nap()``) — App nạp lúc khởi động.
    """
    tools: list[dict] = [
        {
            "name": CC_LIET_KE_NHOM,
            "description": "Liệt kê các NHÓM acc và số acc mỗi nhóm (chỉ đọc).",
            "input_schema": {"type": "object", "properties": {}},
        },
        {
            "name": CC_LIET_KE_ACC,
            "description": "Liệt kê acc (id · tên · nhóm · trạng thái) — KHÔNG gồm mật khẩu/"
                           "cookie/token. Lọc theo 'acc' nếu cần.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "acc": {"type": "string", "description": "all | tên nhóm | danh sách UID. Bỏ trống = tất cả."}
                },
            },
        },
    ]
    for m in modun.danh_sach():
        if m.ma in CAN_KHO_RIENG:
            continue
        if m.ma in NGUY_HIEM and not cho_nguy_hiem:
            continue
        tools.append({"name": m.ma, "description": _mo_ta_modun(m), "input_schema": _schema_modun()})
    return tools


def _dong_acc(a) -> str:
    extra = getattr(a, "extra", {}) or {}
    ten = extra.get("fb_name") or getattr(a, "note", "") or ""
    return f"{getattr(a, 'id', '')} · {ten or '(chưa có tên)'} · nhóm: {getattr(a, 'group', '') or '-'} · {getattr(a, 'status', '') or '-'}"


def goi_cong_cu(nc: modun.NguCanh, ten: str, args: dict, cho_nguy_hiem: bool = False) -> str:
    """Chạy một công cụ AI yêu cầu -> trả CHUỖI mô tả kết quả (để đưa lại cho AI).

    Loi tung acc nam trong KetQua; loi he thong duoc bat va tra ve dang text (khong lam chet
    vong lap chat). KHONG gui bi mat acc cho AI.
    """
    args = dict(args or {})
    store = nc.store

    if ten == CC_LIET_KE_NHOM:
        nhoms = _nhom_cua(store)
        accs = danh_sach_acc(store)
        if not nhoms:
            return f"Chưa có nhóm nào. Tổng {len(accs)} acc."
        dong = []
        for g in nhoms:
            n = sum(1 for a in accs if (getattr(a, "group", "") or "").strip() == g)
            dong.append(f"- {g}: {n} acc")
        return f"Tổng {len(accs)} acc. Các nhóm:\n" + "\n".join(dong)

    if ten == CC_LIET_KE_ACC:
        accs = giai_acc(store, args.get("acc", ""))
        if not accs:
            return f"Không có acc nào khớp '{args.get('acc', '')}'."
        dong = [_dong_acc(a) for a in accs[:200]]
        them = f"\n... (+{len(accs) - 200})" if len(accs) > 200 else ""
        return f"{len(accs)} acc:\n" + "\n".join(dong) + them

    if not modun.co(ten):
        return f"Không có công cụ tên '{ten}'."
    if ten in CAN_KHO_RIENG:
        return f"Công cụ '{ten}' cần kho acc riêng (X/YouTube) — chưa hỗ trợ ở tab này."
    if ten in NGUY_HIEM and not cho_nguy_hiem:
        return (f"Công cụ '{ten}' bị khoá vì an toàn (xoá dữ liệu). "
                "Hãy làm thủ công trong tool nếu thật sự cần.")

    m = modun.lay(ten)
    accs = giai_acc(store, args.get("acc", ""))
    if m.can_profile and not accs:
        return f"Không có acc nào khớp '{args.get('acc', '')}'. Dùng liet_ke_nhom để xem nhóm."

    nc_dung = nc
    if args.get("so_luong"):
        try:
            nc_dung = dataclasses.replace(nc, so_luong=max(1, int(args["so_luong"])))
        except Exception:  # noqa: BLE001
            nc_dung = nc
    tham_so = dict(args.get("tham_so") or {})
    try:
        kq = modun.chay(ten, nc_dung, accs, **tham_so)
    except Exception as e:  # noqa: BLE001
        return (f"❌ LỖI HỆ THỐNG khi chạy '{ten}': {type(e).__name__}: {e}\n"
                "Nguyên nhân có thể: tham số sai, acc chưa có profile/chưa đăng nhập, hoặc lỗi mạng/proxy.\n"
                "Cách khắc phục đề xuất: kiểm tra lại acc + tham số (dùng liet_ke_acc), đảm bảo acc đã "
                "đăng nhập/còn phiên, kiểm tra proxy của acc, rồi thử lại.")
    try:
        if store is not None:
            store.save()
    except Exception:  # noqa: BLE001
        pass
    kq_mo_ta = f"[{m.ma}] {kq.tom_tat()}"
    if kq.loi:
        dong = [f"  - acc {acc}: {ly}" for acc, ly in kq.loi[:8]]
        them = f"\n  ... (+{len(kq.loi) - 8} acc lỗi nữa)" if len(kq.loi) > 8 else ""
        kq_mo_ta += ("\n⚠ Có acc lỗi (báo lại người dùng theo: lỗi gì · nguyên nhân · cách khắc phục):\n"
                     + "\n".join(dong) + them)
    return kq_mo_ta


def chuan_bi(nc: modun.NguCanh, cho_nguy_hiem: bool = False) -> tuple[list[dict], Callable[[str, dict], str]]:
    """Trả (danh sách công cụ, hàm chạy) cho vòng lặp AI."""
    tools = cac_cong_cu(cho_nguy_hiem=cho_nguy_hiem)

    def chay(ten: str, args: dict) -> str:
        return goi_cong_cu(nc, ten, args, cho_nguy_hiem=cho_nguy_hiem)

    return tools, chay
