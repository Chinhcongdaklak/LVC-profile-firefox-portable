"""Tab con "TikTok" trong "Quan ly acc" — bang acc TikTok.

GIONG HET tab Facebook/X: ke thua ui/x_acc_tab.XAccTab roi doi cac HANG SO cua nen
tang (kho acc, thu muc profile, cot bang, cookie, trang mo) nen co day du bang acc,
bang thong tin ben phai, keo chuot chon nhieu, menu chuot phai, proxy, User Agent,
nhom, cache... ma khong chep lai nghin dong.

KHAC tab X (theo yeu cau nguoi dung 2026-11-17):
  * NHAP HANG LOAT theo dinh dang CO DINH 8 cot — xem core/tiktok_import.py:
    ``username | pass | mail KP | pass mail KP | token | client_id | mail KP 2 | cookie``;
  * Menu BO cac muc rieng cua X (dang nhap Google, NordVPN) — vong nay chi import +
    luu + mo profile bang cookie (dang nhap web/OTP de vong sau).

Kho acc RIENG data/accounts_tiktok.json, profile RIENG <profiles_root>_tt -> khong
tron voi acc Facebook/X/YouTube.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from core import store as store_module
from core import tiktok_import
from core import useragent

from .x_acc_tab import STATUSES, XAccTab
from .x_dialogs import XBulkImportDialog

TT_ACCOUNTS_PATH = os.path.join(os.path.dirname(store_module.ACCOUNTS_PATH),
                                "accounts_tiktok.json")
TT_TAB_TITLE = "🎵 TikTok"
TT_START_URL = "https://www.tiktok.com/"
TT_HOME_URL = "https://www.tiktok.com/"
#: Cookie TikTok: mien mac dinh khi dan + host tinh la "cua TikTok".
TT_COOKIE_DOMAIN = ".tiktok.com"
TT_COOKIE_HOSTS = ("tiktok.com",)
#: Co cookie nay = profile da dang nhap TikTok.
TT_AUTH_COOKIE = "sessionid"

#: Cot bang acc TikTok (kieu Facebook: Treeview + panel chi tiet ben phai).
TT_COLUMNS = (
    ("stt", "#", 44, "center"),
    ("id", "Username", 180, "w"),
    ("password", "Pass TikTok", 140, "w"),
    ("recovery_mail", "Mail KP", 190, "w"),
    ("token", "Token", 70, "center"),
    ("group", "Nhóm", 100, "w"),
    ("profile", "Profile", 85, "center"),
    ("cookie", "Cookie", 80, "center"),
    ("running", "Đang chạy", 85, "center"),
    ("status", "Trạng thái", 95, "center"),
    ("proxy", "Proxy", 200, "w"),
    ("note", "Ghi chú", 200, "w"),
)


class TikTokBulkImportDialog(XBulkImportDialog):
    """Nhap hang loat acc TikTok — dinh dang CO DINH 8 cot (xem core/tiktok_import)."""

    MODULE = tiktok_import
    FIELDS = tiktok_import.TT_FIELDS
    FIELD_LABEL = tiktok_import.TT_FIELD_LABEL
    FIELD_KEY = tiktok_import.TT_FIELD_KEY
    MAC_DINH = tiktok_import.TT_MAC_DINH
    COT_BAT_BUOC = "username"
    NHAN_BAT_BUOC = "Username"
    TIEU_DE = "Nhập hàng loạt acc TikTok"
    NHAN_DAN = ("Dán danh sách acc TikTok — mỗi dòng một acc, định dạng: "
                "username | pass | mail KP | pass mail KP | token | client_id | mail KP 2 | cookie")


class TikTokAccTab(XAccTab):
    """Bang acc TikTok: kho acc + ProfileManager rieng (hau to thu muc "_tt")."""

    ACCOUNTS_PATH = TT_ACCOUNTS_PATH
    HAU_TO_PROFILE = "_tt"
    START_URL = TT_START_URL
    HOME_URL = TT_HOME_URL
    COOKIE_DOMAIN = TT_COOKIE_DOMAIN
    COOKIE_HOSTS = TT_COOKIE_HOSTS
    AUTH_COOKIE = TT_AUTH_COOKIE
    COLUMNS = TT_COLUMNS
    THREADS_KEY = "tt_threads"
    #: Cac o trong BANG THONG TIN acc ben phai (khoa phai la truong show_detail/save_detail
    #: biet). Token + client_id nam trong extra -> tu hien o muc "Truong phu" (chi xem/chep).
    DETAIL_ROWS = (
        ("Username", "id", 0),
        ("Pass TikTok", "password", 0),
        ("Mail KP", "recovery_mail", 0),
        ("Pass Mail KP", "recovery_mail_password", 0),
        ("Mail KP 2", "recovery_mail_backup", 0),
        ("Cookie TikTok", "cookie", 0),
        ("Proxy", "proxy", 0),
        ("Nhóm", "group", 0),
    )

    # ---- nhap hang loat theo dinh dang TikTok ---------------------------
    def bulk_import(self) -> None:
        result = TikTokBulkImportDialog(self.winfo_toplevel(), groups=self.store.groups()).show()
        if not result:
            return
        text, sep, fields, group, ua_loai = result
        added, errors = tiktok_import.nhap_vao_store(self.store, text, group, sep=sep,
                                                     fields=fields, ua_loai=ua_loai)
        self.refresh()
        tin = f"Đã thêm {added} acc TikTok" + (f" vào nhóm “{group}”" if group else "") + "."
        if errors:
            tin += "\n\nBỏ qua:\n" + "\n".join(errors[:15])
            if len(errors) > 15:
                tin += f"\n... và {len(errors) - 15} dòng nữa."
        messagebox.showinfo("Nhập hàng loạt (TikTok)", tin, parent=self.winfo_toplevel())

    def row_values(self, index: int, account) -> tuple:
        """Gia tri tung o theo TT_COLUMNS. Mat khau che; token/cookie chi "có/—"."""
        show = self._show_secrets.get()
        installed = self.manager.is_installed(account)
        extra = account.extra or {}

        def an(value: str) -> str:
            value = value or ""
            if show:
                return value or "—"
            return "•" * min(len(value), 10) or "—"

        cells = {
            "stt": index,
            "id": account.id,
            "password": an(account.password),
            "recovery_mail": account.recovery_mail or "—",
            "token": "có" if str(extra.get("mail_token", "")).strip() else "—",
            "group": account.group or "—",
            "profile": "đã tạo" if installed else "chưa tạo",
            "cookie": "có" if (account.cookie or "").strip() else "—",
            "running": "▶" if installed and self.manager.is_running(account) else "",
            "status": account.status or "—",
            "proxy": account.get_proxy().display(mask=not show) or "—",
            "note": (account.note or "").replace(chr(10), " ")[:120],
        }
        return tuple(cells[key] for key, *_ in self.COLUMNS)

    # ---- menu chuot phai: bo cac muc rieng cua X (Google / NordVPN) -----
    def _make_menu(self) -> tk.Menu:
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="▶ Mở profile", command=self.open_profiles)
        menu.add_command(label="🔑 Đăng nhập với cookie", command=self.login_cookie)
        menu.add_command(label="⏹ Đóng profile", command=self.close_profiles)
        menu.add_command(label="🧩 Tạo profile", command=self.create_profiles)

        ua_menu = tk.Menu(menu, tearoff=0)
        for ten in useragent.cac_loai().keys():
            ua_menu.add_command(label=ten, command=lambda l=ten: self.change_user_agent(l))
        ua_menu.add_separator()
        ua_menu.add_command(label="Xoá User Agent (dùng mặc định)",
                            command=lambda: self.change_user_agent(""))
        menu.add_cascade(label="🕶 Đổi user agent", menu=ua_menu)
        menu.add_separator()

        self._group_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="🗂 Chuyển vào nhóm", menu=self._group_menu)
        menu.add_command(label="🗂 Quản lý nhóm...", command=self.manage_groups)

        edit_menu = tk.Menu(menu, tearoff=0)
        edit_menu.add_command(label="Sửa tất cả...", command=self.edit_account)
        edit_menu.add_separator()
        edit_menu.add_command(label="Sửa Username", command=self.edit_id)
        edit_menu.add_command(label="Sửa Pass TikTok",
                              command=lambda: self._edit_field("password", "Pass TikTok"))
        edit_menu.add_command(label="Sửa Mail KP",
                              command=lambda: self._edit_field("recovery_mail", "Mail KP"))
        edit_menu.add_command(
            label="Sửa Pass Mail KP",
            command=lambda: self._edit_field("recovery_mail_password", "Pass Mail KP"))
        edit_menu.add_command(
            label="Sửa Mail KP 2",
            command=lambda: self._edit_field("recovery_mail_backup", "Mail KP 2"))
        edit_menu.add_command(label="Sửa Cookie TikTok...", command=self.edit_cookie)
        edit_menu.add_command(label="Sửa proxy...", command=self.change_proxy)
        edit_menu.add_separator()
        edit_menu.add_command(label="Sửa nhóm",
                              command=lambda: self._edit_field("group", "Nhóm"))
        edit_menu.add_command(
            label="Sửa trạng thái",
            command=lambda: self._edit_field("status", "Trạng thái", options=list(STATUSES)))
        edit_menu.add_command(label="Sửa ghi chú...",
                              command=lambda: self._edit_field("note", "Ghi chú", multiline=True))
        edit_menu.add_separator()
        edit_menu.add_command(label="Xoá cookie đã lưu", command=self.clear_cookie_field)
        menu.add_cascade(label="✏️ Sửa", menu=edit_menu)
        menu.add_separator()

        menu.add_command(label="🌐 Đổi proxy...", command=self.change_proxy)
        check_menu = tk.Menu(menu, tearoff=0)
        check_menu.add_command(label="Check proxy", command=self.check_proxies)
        check_menu.add_command(label="Check cookie", command=self.check_cookies)
        menu.add_cascade(label="🔍 Check", menu=check_menu)
        menu.add_separator()

        copy_menu = tk.Menu(menu, tearoff=0)
        copy_menu.add_command(label="Username", command=lambda: self._copy_field("id"))
        copy_menu.add_command(label="Pass TikTok", command=lambda: self._copy_field("password"))
        copy_menu.add_command(label="Mail KP", command=lambda: self._copy_field("recovery_mail"))
        copy_menu.add_command(label="Cookie TikTok", command=lambda: self._copy_field("cookie"))
        copy_menu.add_separator()
        copy_menu.add_command(label="Ghi chú", command=lambda: self._copy_field("note"))
        menu.add_cascade(label="📋 Copy", menu=copy_menu)
        menu.add_separator()

        menu.add_command(label="Mở thư mục profile", command=self.open_folder)
        menu.add_command(label="🧽 Xoá cache trình duyệt", command=self.clear_cache)
        menu.add_command(label="💾 Lưu cookie từ profile vào acc",
                         command=self.save_cookie_from_profile)
        menu.add_command(label="Xuất cookie từ profile", command=self.export_cookie)
        menu.add_separator()
        menu.add_command(label="🗑 Xoá acc", command=self.delete_accounts)
        return menu
