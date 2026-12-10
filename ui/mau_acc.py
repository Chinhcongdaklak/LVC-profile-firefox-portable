"""Màu nền dòng bảng acc theo SỨC KHOẺ acc — dùng chung cho cả 4 tab acc.

Quy tắc (người dùng chốt 2026-11-21):
  * Xanh lá  — acc Live (kể cả "Live · hạn chế đăng bài") hoặc đã đăng nhập cookie.
  * Đỏ       — checkpoint / die / vô hiệu hoá.
  * Vàng nhạt— lỗi chưa đăng nhập được (đăng xuất / cookie chết / lỗi proxy / VPN / lỗi khác).
  * Trắng    — acc mới thêm, chưa làm gì (status "Chưa rõ", chưa có bản ghi).

Acc ĐANG MỞ trình duyệt vẫn ưu tiên màu xanh dương (như trước); đóng lại mới hiện màu sức khoẻ.
Phân loại sức khoẻ nằm ở core.trang_thai.phan_mau (thuần); ở đây chỉ còn màu + tên tag.
"""

from __future__ import annotations

from core import trang_thai

#: Tên tag trên Treeview (một namespace riêng, không đụng cột "running").
TAG_LIVE = "sk_live"
TAG_DO = "sk_do"
TAG_VANG = "sk_vang"
TAG_RUNNING = "sk_running"   # đang mở trình duyệt -> xanh dương
TAG_MISSING = "sk_missing"   # chưa tạo profile -> chữ xám (nền vẫn trắng)

#: Màu theo chế độ sáng/tối. Xanh lá dùng lại tông "đã đăng nhập" cũ.
MAU = {
    "light": {
        "live": "#d9ead3",
        "do": "#f4cccc",
        "vang": "#fff2c2",
        "running": "#cfe3f7",
        "missing_fg": "#8d8d8d",
    },
    "dark": {
        "live": "#1d3b2a",
        "do": "#4a2626",
        "vang": "#4a4420",
        "running": "#1e3550",
        "missing_fg": "#9a9a9a",
    },
}

_TAG_THEO_MAU = {"live": TAG_LIVE, "do": TAG_DO, "vang": TAG_VANG}


def cau_hinh(tree, mode: str = "light") -> None:
    """Cấu hình màu các tag sức khoẻ cho MỘT Treeview (gọi lại khi đổi giao diện)."""
    m = MAU.get(mode if mode in MAU else "light")
    tree.tag_configure(TAG_LIVE, background=m["live"])
    tree.tag_configure(TAG_DO, background=m["do"])
    tree.tag_configure(TAG_VANG, background=m["vang"])
    tree.tag_configure(TAG_RUNNING, background=m["running"])
    tree.tag_configure(TAG_MISSING, foreground=m["missing_fg"])


def tags(account, *, installed: bool, running: bool) -> tuple:
    """Tuple tag cho một dòng acc. Đang mở browser -> xanh dương (ưu tiên cao nhất)."""
    if installed and running:
        return (TAG_RUNNING,)
    nhom = trang_thai.phan_mau(account)
    tag = _TAG_THEO_MAU.get(nhom)
    if tag:
        return (tag,)
    # Trắng (chưa rõ / mới): chưa tạo profile thì để chữ xám cho dễ nhìn.
    return () if installed else (TAG_MISSING,)
