"""TRẠNG THÁI GẦN NHẤT CỦA ACC — một nguồn duy nhất cho cột "Trạng thái".

Trước đây cột này chỉ hiện ``account.status`` (Live / Checkpoint / Die / Chưa rõ do check tường
hoặc người dùng tự chọn), còn kết quả test proxy nằm ở ``proxy_status`` và chỉ hiện khi status
trống. Những việc khác — acc bị Facebook/X giới hạn đăng bài, bị chặn vì spam, bị đăng xuất giữa
chừng, đăng nhập lại được — không để lại dấu gì trên bảng.

Mô-đun này (THUẦN, không đụng giao diện) ghi việc GẦN NHẤT vào ``account.extra["tt"]``:

    {"ma": "han_che", "chu": "X: đã hết hạn mức đăng hôm nay", "nguon": "đăng bài", "luc": "..."}

``hien(account)`` dựng chuỗi cho cột: "⏳ Live · hạn chế đăng bài — 5 phút trước".
``ghi(...)`` cũng đồng bộ ``account.status`` về một trong ``store.STATUSES`` khi suy ra được, để
ô lọc "Tất cả trạng thái" và các chỗ đọc ``status`` cũ vẫn chạy như trước.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

#: Khoá trong ``account.extra`` giữ bản ghi gần nhất.
KHOA = "tt"
DINH_DANG = "%Y-%m-%d %H:%M:%S"

# --- các mã trạng thái -------------------------------------------------------
LIVE = "live"                  # acc sống, dùng bình thường
HAN_CHE = "han_che"            # acc SỐNG nhưng nền tảng đang chặn đăng (giới hạn / spam)
CHECKPOINT = "checkpoint"      # bị checkpoint, phải xác minh tay
DANG_XUAT = "dang_xuat"        # phiên hết hạn, cần đăng nhập lại
DIE = "die"                    # acc chết / bị vô hiệu hoá
COOKIE_CHET = "cookie_chet"    # cookie lưu không dùng được nữa
LOI_PROXY = "loi_proxy"        # proxy của acc không ra được mạng
LOI_VPN = "loi_vpn"            # có NordVPN nhưng chưa nối -> không làm gì được
LOI = "loi"                    # lỗi khác, có chi tiết kèm theo

#: Nhãn hiện trên bảng. Giữ ngắn — cột "Trạng thái" hẹp.
NHAN = {
    LIVE: "✅ Live",
    HAN_CHE: "⏳ Live · hạn chế đăng bài",
    CHECKPOINT: "⛔ Checkpoint",
    DANG_XUAT: "🚪 Đã đăng xuất",
    DIE: "❌ Die",
    COOKIE_CHET: "🍪 Cookie chết",
    LOI_PROXY: "🌐 Lỗi proxy",
    LOI_VPN: "🛡 VPN chưa nối",
    LOI: "⚠ Lỗi",
}

#: Suy ra ``account.status`` (ô lọc cũ chỉ có 4 giá trị) từ mã trạng thái.
#: Mã nào không nằm đây thì GIỮ NGUYÊN status cũ — ví dụ lỗi proxy không có nghĩa acc đã chết.
STATUS_CU = {
    LIVE: "Live",
    HAN_CHE: "Live",           # vẫn là acc sống, chỉ đang bị chặn đăng
    CHECKPOINT: "Checkpoint",
    DIE: "Die",
}


# --- phan mau nen dong bang acc theo SUC KHOE -------------------------------
#: Nhom mau: "live" (xanh la) · "do" (do) · "vang" (vang nhat) · "" (trang = chua ro).
_MA_DO = {CHECKPOINT, DIE}                         # checkpoint / die / vo hieu hoa
_MA_VANG = {DANG_XUAT, COOKIE_CHET, LOI_PROXY, LOI_VPN, LOI}  # loi chua dang nhap duoc
_MA_LIVE = {LIVE, HAN_CHE}                         # acc song (ke ca han che dang bai)


def phan_mau(account) -> str:
    """Nhom mau nen cho dong bang acc theo trang thai GAN NHAT cua acc.

    Tra ve: "live" (xanh), "do" (do), "vang" (vang nhat), "" (trang = acc moi / chua ro).

    Uu tien ban ghi gan nhat (extra["tt"]). Khong co ma ro rang thi quay ve
    ``account.status`` (Live/Checkpoint/Die) roi den ``cookie_ok`` (da dang nhap
    cookie -> coi nhu live). Acc moi them (status "Chua ro", chua co ban ghi) -> trang.
    """
    ban = doc(account)
    ma = ban.get("ma", "")
    if ma in _MA_DO:
        return "do"
    if ma in _MA_VANG:
        return "vang"
    if ma in _MA_LIVE:
        return "live"
    # Khong co ma (hoac ma la) -> suy tu status cu / cookie.
    status = str(getattr(account, "status", "") or "")
    if status in ("Checkpoint", "Die"):
        return "do"
    if status == "Live":
        return "live"
    if getattr(account, "cookie_ok", False):
        return "live"
    return ""


#: URL checkpoint cua Facebook: /checkpoint/<so dai>/ -> loai checkpoint = 3 SO CUOI cua so do
#: (nguoi dung goi theo cach nay: /checkpoint/1501092823525282/ = "checkpoint 282",
#: /checkpoint/828281030927956 = "checkpoint 956").
_CP_URL = re.compile(r"checkpoint/(\d{3,})")


def ma_checkpoint(*chuoi) -> str:
    """Loai checkpoint ("282", "956"...) doc tu URL /checkpoint/<so> trong cac chuoi. Rong neu khong co."""
    for c in chuoi:
        m = _CP_URL.search(str(c or ""))
        if m:
            return m.group(1)[-3:]
    return ""


def _nhan_ban(ban: dict) -> str:
    ra = nhan(ban.get("ma", ""))
    if ban.get("ma") == CHECKPOINT and ban.get("cp"):
        ra += f" {ban['cp']}"
    return ra


def _now(now: Optional[datetime] = None) -> datetime:
    return now or datetime.now()


def ghi(account, ma: str, chu: str = "", nguon: str = "",
        now: Optional[datetime] = None, url: str = "") -> dict:
    """Ghi việc GẦN NHẤT của acc. Trả bản ghi vừa ghi.

    ``ma``   một trong các hằng ở trên (mã lạ vẫn ghi, hiện ra bằng chính mã đó);
    ``chu``  chi tiết đọc được của người (câu nền tảng báo, lý do proxy chết...);
    ``nguon`` việc nào ghi: "check tường", "đăng bài", "check proxy", "đăng nhập"...
    ``url``  URL trang lúc đó (nếu có) — checkpoint thì đọc ra loại "282"/"956" từ đây hoặc từ ``chu``.
    """
    ban = {"ma": str(ma or ""), "chu": str(chu or "")[:200],
           "nguon": str(nguon or ""), "luc": _now(now).strftime(DINH_DANG)}
    if ban["ma"] == CHECKPOINT:
        cp = ma_checkpoint(url, chu)
        if cp:
            ban["cp"] = cp
    try:
        account.extra[KHOA] = ban
    except Exception:  # noqa: BLE001  (acc giả trong thước có thể không có extra)
        return ban
    moi = STATUS_CU.get(ban["ma"])
    if moi:
        account.status = moi
    return ban


def doc(account) -> dict:
    """Bản ghi gần nhất, {} nếu chưa có."""
    try:
        ban = account.extra.get(KHOA)
    except Exception:  # noqa: BLE001
        return {}
    return dict(ban) if isinstance(ban, dict) else {}


def nhan(ma: str) -> str:
    return NHAN.get(ma, ma or "")


def khi_nao(luc: str, now: Optional[datetime] = None) -> str:
    """Khoảng cách thời gian cho người đọc: "vừa xong" / "5 phút trước" / "hôm qua 14:05"."""
    try:
        t = datetime.strptime(luc, DINH_DANG)
    except (ValueError, TypeError):
        return ""
    giay = (_now(now) - t).total_seconds()
    if giay < 0:
        return t.strftime("%H:%M")
    if giay < 60:
        return "vừa xong"
    if giay < 3600:
        return f"{int(giay // 60)} phút trước"
    if giay < 86400 and t.date() == _now(now).date():
        return t.strftime("%H:%M")
    if (_now(now).date() - t.date()).days == 1:
        return "hôm qua " + t.strftime("%H:%M")
    return t.strftime("%d/%m %H:%M")


def hien(account, now: Optional[datetime] = None, kem_gio: bool = True) -> str:
    """Chuỗi cho cột "Trạng thái". Rỗng nếu chưa có bản ghi nào."""
    ban = doc(account)
    if not ban.get("ma"):
        return ""
    ra = _nhan_ban(ban)
    if kem_gio:
        gio = khi_nao(ban.get("luc", ""), now)
        if gio:
            ra += f" — {gio}"
    return ra


def chi_tiet(account, now: Optional[datetime] = None) -> str:
    """Câu đầy đủ cho tooltip / bảng chi tiết: nhãn + nguồn + chữ nền tảng báo + lúc nào."""
    ban = doc(account)
    if not ban.get("ma"):
        return ""
    phan = [_nhan_ban(ban)]
    if ban.get("nguon"):
        phan.append(f"({ban['nguon']})")
    if ban.get("chu"):
        phan.append("— " + ban["chu"])
    gio = khi_nao(ban.get("luc", ""), now)
    if gio:
        phan.append(f"· {gio}")
    return " ".join(phan)
