"""Cua so chinh cua tool quan ly profile Firefox Portable."""

from __future__ import annotations

import inspect
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

import customtkinter as ctk

from core import config
from core import cookies as cookie_module
from core import licensing
from core import proxy as proxy_module
from core import autostart
from core import che_do
from core import autoup as autoup_module
from core import avatar as avatar_module
from core import fbbusiness
from core import fbthongtin as tt_module
from core import fblocale
from core import fbpage
from core import fbupload
from core import store as store_module
from core import totp
from core.config import Settings
from core.profiles import ProfileError, ProfileManager
from core.proxy import Proxy
from core.proxy_relay import RelayManager, test_proxy
from core import trang_thai as trang_thai_module
from core.store import Account, AccountStore, STATUSES

from . import login
from . import mau_acc
from .autoup_tab import AutoUpTab, AutoUpTabs
from .chon_nhanh import ChonNhanhCombo
from .dialogs import (
    AccountDialog,
    ColumnDialog,
    BulkImportDialog,
    BulkProxyDialog,
    CookieDialog,
    CopyCustomDialog,
    FieldEditDialog,
    GroupManagerDialog,
    NoteDialog,
    ProxyDialog,
    SettingsDialog,
    SimplePromptDialog,
)

PAD = 8

#: Nhan hai che do giao dien tren thanh tieu de.
SANG = "☀ Sáng"
TOI = "🌙 Tối"
DETAIL_WIDTH = 340   # be ngang bang thong tin acc ben phai

# Tab "Auto dang nhom" gom hai tab con: dang nhom (JobPanel) va quet bai (AiLabTab).
# Menu chuot phai co muc "🧩 Mô-đun" (sinh tu registry) hay khong — nguoi dung 10/10 cho AN.
HIEN_MENU_MODUN = False

NHOM_TAB = "👥 Auto đăng nhóm"
NHOM_CON_DANG = "👥 Đăng nhóm"
NHOM_CON_QUET = "🔎 Quét bài"
# Tab "Tuong tac" cung co hai tab con: acc Facebook va acc X.com (kho acc rieng).
TT_CON_FB = "📘 Facebook"
TT_CON_X = "𝕏 X.com"

# Treeview va tk.Menu khong tu doi mau theo customtkinter, phai to tay.
THEMES = {
    "light": {
        "row_bg": "#ffffff",
        "row_fg": "#1c1c1c",
        "head_bg": "#e9e9ec",
        "head_fg": "#2b2b2b",
        "head_hover": "#dadade",
        "selected": "#1f6aa5",
        "logged_bg": "#d9ead3",   # da dang nhap bang cookie
        "running_bg": "#cfe3f7",  # trinh duyet dang mo
        "missing_fg": "#8d8d8d",
        "grid": "#c9ccd2",        # duong ke o
        "menu_bg": "#fbfbfb",
        "menu_fg": "#1c1c1c",
    },
    "dark": {
        "row_bg": "#242424",
        "row_fg": "#e6e6e6",
        "head_bg": "#1b1b1b",
        "head_fg": "#d0d0d0",
        "head_hover": "#2a2a2a",
        "selected": "#1f6aa5",
        "logged_bg": "#1d3b2a",
        "running_bg": "#1e3550",
        "missing_fg": "#9a9a9a",
        "grid": "#3d3d3d",
        "menu_bg": "#242424",
        "menu_fg": "#e6e6e6",
    },
}

COLUMNS = (
    ("stt", "#", 44, "center"),
    ("id", "ID acc", 170, "w"),
    ("fb_name", "Tên acc", 150, "w"),
    ("avatar", "Avatar", 85, "center"),
    ("dob", "Ngày sinh", 95, "center"),
    ("gender", "Giới tính", 80, "center"),
    ("password", "Mật khẩu", 120, "w"),
    ("mail", "Mail khôi phục", 190, "w"),
    ("twofa", "2FA", 90, "center"),
    ("group", "Nhóm", 110, "w"),
    ("profile", "Profile", 90, "center"),
    ("cookie", "Cookie", 80, "center"),
    ("token", "Token", 120, "center"),
    ("running", "Đang chạy", 85, "center"),
    ("status", "Trạng thái", 95, "center"),
    ("pro", "Chuyên nghiệp", 105, "center"),
    ("proxy", "Proxy", 210, "w"),
    ("note", "Ghi chú", 220, "w"),
    ("identity", "Múi giờ / Ngôn ngữ", 200, "w"),
)

#: THU TU COT MAC DINH cua bang Quan ly acc Facebook (nguoi dung chot 08/10 theo anh):
#: # · ID acc · Ten acc · Nhom · Dang chay · Ghi chu · Trang thai · Ngay sinh · Mail khoi phuc ·
#: Mat khau · 2FA · Profile · Cookie · Proxy · Mui gio · Chuyen nghiep · Token. Chi ap khi nguoi
#: dung CHUA tung chinh "Cot hien thi" (settings.column_order rong); da chinh thi theo lan cuoi.
THU_TU_COT_MAC_DINH = ("stt", "id", "fb_name", "avatar", "group", "running", "note", "status",
                       "dob", "gender", "mail", "password", "twofa", "profile", "cookie",
                       "proxy", "identity", "pro", "token")


def thu_tu_cot_mac_dinh(da_luu) -> list:
    """Thu tu cot dang dung: ``da_luu`` (lan cuoi nguoi dung chinh) neu co, khong thi MAC DINH.
    Cot co trong COLUMNS ma thieu o danh sach thi xep ra CUOI (cot them sau nay). THUAN."""
    keys = [key for key, *_ in COLUMNS]
    goc = [k for k in (da_luu or []) if k in keys] or [k for k in THU_TU_COT_MAC_DINH if k in keys]
    return goc + [k for k in keys if k not in goc]


class App(ctk.CTk):
    #: Mo tool len thi tu lay ngay sinh cho TOI DA bao nhieu acc (ngay sinh phai mo trinh duyet
    #: tung acc). Acc con lai de lan mo sau hoac bam chuot phai "Lay ten + ngay sinh".
    TU_LAY_NGAY_SINH_MOI_LUOT = 3

    def __init__(self):
        super().__init__()
        ctk.set_default_color_theme("blue")

        self.title(che_do.tieu_de("LVC firefox"))
        self.geometry("1500x820")
        self.minsize(1100, 600)
        self._set_window_icon()

        # Cong dang nhap: an cua so chinh, cho dang nhap tai khoan + key tool
        # xong moi dung giao dien. An truoc chu khong dung cua so goc rieng vi
        # Tk chi nen co mot goc (xem ui/login.py).
        self.withdraw()
        self.session = login.gate(self)
        if self.session is None:
            self.destroy()
            return

        self.settings = Settings.load()
        self.settings.save()  # ghi lai duong dan paf.exe tim duoc o lan chay dau
        # Cong tac "Ẩn trình duyệt" cho ProfileManager.launch doc (mo len la da nam san ben canh).
        try:
            from core import an_cua_so as _an_cs
            _an_cs.lay_cai_dat = lambda: getattr(self.settings, "an_trinh_duyet", None)
        except Exception:  # noqa: BLE001
            pass
        ctk.set_appearance_mode(self.settings.appearance)
        self.store = AccountStore()
        # MOI request dung cookie/token cua acc phai di qua proxy cua CHINH acc do.
        from core import proxy_acc as _pxa
        _pxa.dat_kho(self.store)
        self.relays = RelayManager()
        self.manager = ProfileManager(self.settings, self.relays)
        self.manager.hoi_proxy = True      # acc Facebook chua co proxy -> hoi truoc khi mo
        # Nap REGISTRY MO-DUN (ADR-028): moi chuc nang la 1 mo-dun trong core/modun,
        # tool goi theo ma qua App.goi_modun. Them mo-dun = them 1 file, khong sua App.
        try:
            from core.modun import tat_ca as _modun_tat_ca
            _modun_tat_ca.nap()
        except Exception as exc:  # noqa: BLE001 - registry hong khong duoc lam tool khong mo
            print("nap mo-dun loi:", exc)

        self._events: queue.Queue = queue.Queue()
        from core import hoi_proxy
        from ui.hoi_proxy_dialog import tao_hop_hoi
        hoi_proxy.dat_hop_hoi(tao_hop_hoi(self, self._post))
        # Khoa theo TUNG ACC (khong con _busy toan tool): tac vu tren acc khac nhau
        # chay song song, chi chan khi trung acc dang ban. _busy_accs = id acc dang
        # co tac vu chay; _task_count = so tac vu dang chay (de an/hien thanh tien trinh).
        self._busy_accs: set = set()
        #: id acc -> {"ten": tác vụ đang giữ, "luc": epoch bắt đầu, "tk": mã tác vụ} — để báo RÕ
        #: acc đang bận việc gì, từ bao giờ, và cho GIẢI PHÓNG khi tác vụ treo không bao giờ xong.
        self._busy_info: dict = {}
        self._busy_lock = threading.Lock()
        self._task_count = 0
        self._show_secrets = tk.BooleanVar(value=True)
        self._rows: list[Account] = []
        self._menus: list[tk.Menu] = []

        # Bo canh gio tu dang video. Tao TRUOC khi dung tab vi tab doc no ra.
        self.autoup = autoup_module.AutoUpManager(
            os.path.dirname(self.store.path), log=lambda m: self._post(
                lambda: self.set_status(m[:160])))
        self.autoup.ghi_trang_thai = self._tt_tu_job("fb")
        self._wire_uploader()
        # Comment link bai web duoi bai fanpage: trinh duyet cua acc da dang bai (qua proxy acc).
        def _cua_so_fanpage(acc):
            from core import an_cua_so as _an
            _an.danh_dau(_an.NHOM_FANPAGE, self.manager, acc)
        self.autoup.bat_comment(self.store.get, self.manager, truoc_khi_mo=_cua_so_fanpage)
        # Thong ke follow + luot xem video tung fanpage (hien ngay duoi ten page o thanh ben).
        # DA TAT (nguoi dung 25/11): lay token de doc so lam acc bi checkpoint nhieu -> _ptk.BAT = False:
        # khong kho, khong lich tu cap nhat, an nut "Thong ke view" + khung thong ke + muc chuot phai.
        from core import page_thong_ke as _ptk
        self.thong_ke_page = _ptk.KhoThongKe(
            os.path.join(os.path.dirname(self.store.path), "page_thong_ke.json")) if _ptk.BAT else None
        self._dang_cap_nhat_tk = False

        # Auto dang X: manager RIENG (data/x_autoup) -> job X khong tron voi job Facebook.
        # platform="x": job nhan ca anh/bai chu (effective_kind "auto"), khong lay ten
        # file lam noi dung, va JobPanel hien hang "Dang len" kieu X.
        self.autoup_x = autoup_module.AutoUpManager(
            os.path.join(os.path.dirname(self.store.path), "x_autoup"),
            log=lambda m: self._post(lambda: self.set_status(m[:160])),
            platform="x")
        self.autoup_x.ghi_trang_thai = self._tt_tu_job("x")
        self._wire_uploader_x()

        # Auto dang YouTube: manager RIENG (data/yt_autoup) + kho acc YouTube rieng.
        self.autoup_yt = autoup_module.AutoUpManager(
            os.path.join(os.path.dirname(self.store.path), "yt_autoup"),
            log=lambda m: self._post(lambda: self.set_status(m[:160])),
            platform="yt")
        self.autoup_yt.ghi_trang_thai = self._tt_tu_job("yt")
        self._wire_uploader_yt()

        # Don muc "Firefox tu khoi dong cung Windows" do cac profile tu ghi vao.
        # Khong hoi han gi: de nguyen thi bat may len la ca chuc cua so tu mo.
        self._clean_autostart(quiet=True)

        self._build_header()
        # Thanh tieu de va thanh trang thai nam ngoai tab (chung cho ca hai tab).
        self._build_statusbar()

        from .autoup_tab import nhan_manh_tab_con
        self.tabs = ctk.CTkTabview(self, anchor="w")
        self.tabs.pack(fill="both", expand=True, padx=PAD, pady=(0, 4))
        tab_acc = self.tabs.add("📋 Quản lý acc")
        tab_page = self.tabs.add("🎬 Auto đăng fanpage")
        tab_group = self.tabs.add(NHOM_TAB)
        tab_x_dang = self.tabs.add("🐦 Auto đăng X")
        tab_yt_dang = self.tabs.add("▶️ Auto đăng YouTube")
        # Tab "Nhắn tin AI" + "Tạo fanpage" AN khoi thanh tab (yeu cau nguoi dung 07/12):
        # van dung noi dung trong frame ROI (khong add vao tabview) -> cac tham chieu /
        # dinh tuyen mo-dun khong vo; chi la khong hien tab de bam.
        tab_chat = ctk.CTkFrame(self)
        tab_create = ctk.CTkFrame(self)
        tab_tuongtac = self.tabs.add("🤝 Tương tác")
        tab_rename = self.tabs.add("✏️ Đổi tên file")
        tab_xoabai = self.tabs.add("🗑 Xoá bài viết")
        tab_checkpx = self.tabs.add("🌐 Check proxy")
        tab_hotmail = self.tabs.add("📧 Hotmail")
        tab_ketnoi_ai = self.tabs.add("🔗 Kết nối AI")

        # "Quan ly acc" co HAI TAB CON: Facebook (bang acc nhu cu) va X.com (danh
        # sach acc + thu muc profile RIENG, khong tron voi acc Facebook).
        from .x_acc_tab import XAccTab, X_TAB_TITLE
        from .yt_acc_tab import YtAccTab, YT_TAB_TITLE
        from .tt_acc_tab import TikTokAccTab, TT_TAB_TITLE
        self.acc_tabs = ctk.CTkTabview(tab_acc, anchor="w")
        self.acc_tabs.pack(fill="both", expand=True)
        tab_fb = self.acc_tabs.add("📘 Facebook")
        tab_x = self.acc_tabs.add(X_TAB_TITLE)
        tab_yt = self.acc_tabs.add(YT_TAB_TITLE)
        tab_tt = self.acc_tabs.add(TT_TAB_TITLE)
        self._build_toolbar(tab_fb)
        self._build_table(tab_fb)
        self._build_detail()
        self.x_acc_tab = XAccTab(tab_x, self)
        self.x_acc_tab.pack(fill="both", expand=True)
        self.yt_acc_tab = YtAccTab(tab_yt, self)
        self.yt_acc_tab.pack(fill="both", expand=True)
        self.tt_acc_tab = TikTokAccTab(tab_tt, self)
        self.tt_acc_tab.pack(fill="both", expand=True)
        nhan_manh_tab_con(self.acc_tabs)
        self.acc_tabs.set("📘 Facebook")
        # "Auto dang fanpage": hai tab con mac dinh "🌐 Công khai" (dang ngay) va
        # "🕒 Đặt lịch" (hen gio), nguoi dung THEM duoc tab moi. Moi tab co danh sach
        # trang RIENG (AutoUpConfig.tab_id), khong tron vao nhau.
        from core import an_cua_so as _an
        self.fanpage_tabs = AutoUpTabs(tab_page, self, nhom_an=_an.NHOM_FANPAGE)
        self.fanpage_tabs.pack(fill="both", expand=True)
        # "Auto dang nhom" co HAI TAB CON: "Dang nhom" (JobPanel nhu cu) va "Quet bai"
        # (AiLabTab, truoc day la tab rieng o thanh tren). Chi doi CHO, chuc nang khong doi:
        # quet -> gui vao job nhom -> xao o hang doi -> dang theo lich (ADR-009).
        from .ai_lab_tab import AiLabTab
        self.cong_tac_an_nhom = self._thanh_an(tab_group, _an.NHOM_NHOM)
        self.group_tabs = ctk.CTkTabview(tab_group, anchor="w")
        self.group_tabs.pack(fill="both", expand=True)
        g_dang = self.group_tabs.add(NHOM_CON_DANG)
        g_quet = self.group_tabs.add(NHOM_CON_QUET)
        self.group_tab = AutoUpTab(g_dang, self, kind="group")
        self.group_tab.pack(fill="both", expand=True)
        self.ai_lab_tab = AiLabTab(g_quet, self)
        self.ai_lab_tab.pack(fill="both", expand=True)
        self.group_tabs.set(NHOM_CON_DANG)
        # "Auto dang X" giong het "Auto dang fanpage": 2 tab con Cong khai + Dat lich.
        # Dung manager RIENG self.autoup_x -> job X khong tron voi job Facebook.
        self.cong_tac_an_x = self._thanh_an(tab_x_dang, _an.NHOM_X)
        self.x_fanpage_tabs = ctk.CTkTabview(tab_x_dang, anchor="w")
        self.x_fanpage_tabs.pack(fill="both", expand=True)
        x_congkhai = self.x_fanpage_tabs.add("🌐 Công khai")
        x_datlich = self.x_fanpage_tabs.add("🕒 Đặt lịch")
        # Chon acc tu tab Quan ly acc X (store + profile RIENG cua X, khong dinh acc FB).
        self.x_autoup_tab = AutoUpTab(x_congkhai, self, kind="page", manager=self.autoup_x,
                                      acc_store=self.x_acc_tab.store,
                                      profiles=self.x_acc_tab.manager)
        self.x_autoup_tab.pack(fill="both", expand=True)
        self.x_lich_tab = AutoUpTab(x_datlich, self, kind="lich", manager=self.autoup_x,
                                    acc_store=self.x_acc_tab.store,
                                    profiles=self.x_acc_tab.manager)
        self.x_lich_tab.pack(fill="both", expand=True)
        nhan_manh_tab_con(self.x_fanpage_tabs)   # tab con X: cùng kiểu chữ to + viền như fanpage
        self.x_fanpage_tabs.set("🌐 Công khai")
        # "Auto dang YouTube": GIAO DIEN y het Auto dang fanpage (2 tab con Cong khai +
        # Dat lich), manager RIENG self.autoup_yt (data/yt_autoup) va kho acc YouTube.
        self.yt_fanpage_tabs = ctk.CTkTabview(tab_yt_dang, anchor="w")
        self.yt_fanpage_tabs.pack(fill="both", expand=True)
        yt_congkhai = self.yt_fanpage_tabs.add("🌐 Công khai")
        yt_datlich = self.yt_fanpage_tabs.add("🕒 Đặt lịch")
        self.yt_autoup_tab = AutoUpTab(yt_congkhai, self, kind="page", manager=self.autoup_yt,
                                       acc_store=self.yt_acc_tab.store,
                                       profiles=self.yt_acc_tab.manager)
        self.yt_autoup_tab.pack(fill="both", expand=True)
        self.yt_lich_tab = AutoUpTab(yt_datlich, self, kind="lich", manager=self.autoup_yt,
                                     acc_store=self.yt_acc_tab.store,
                                     profiles=self.yt_acc_tab.manager)
        self.yt_lich_tab.pack(fill="both", expand=True)
        nhan_manh_tab_con(self.yt_fanpage_tabs)
        self.yt_fanpage_tabs.set("🌐 Công khai")
        from .chat_tab import ChatTab
        self.chat_tab = ChatTab(tab_chat, self)
        self.chat_tab.pack(fill="both", expand=True)
        from .create_page_tab import CreatePageTab
        self.create_page_tab = CreatePageTab(tab_create, self)
        self.create_page_tab.pack(fill="both", expand=True)
        # "Tuong tac" co HAI TAB CON: Facebook (giu nguyen) va X.com (giao dien y het,
        # kho acc + cau hinh RIENG cua X; co che tuong tac X lam sau).
        from .tuong_tac_tab import TuongTacTab
        self.cong_tac_an_tt = self._thanh_an(tab_tuongtac, _an.NHOM_TUONG_TAC)
        self.tuong_tac_tabs = ctk.CTkTabview(tab_tuongtac, anchor="w")
        self.tuong_tac_tabs.pack(fill="both", expand=True)
        tt_fb = self.tuong_tac_tabs.add(TT_CON_FB)
        tt_x = self.tuong_tac_tabs.add(TT_CON_X)
        self.tuong_tac_tab = TuongTacTab(tt_fb, self)
        self.tuong_tac_tab.pack(fill="both", expand=True)
        # Tab X = man KICH BAN (15/10): mau kich ban (chuoi node Luot -> Follow -> Trich dan),
        # gan mau tung acc, list kenh rieng acc. Thay hai tab con cu (Luot tuong tac / Dang lai trich dan).
        from .kich_ban_x_tab import KichBanXTab
        self.kich_ban_x_tab = KichBanXTab(tt_x, self, acc_store=self.x_acc_tab.store,
                                          profiles=self.x_acc_tab.manager)
        self.kich_ban_x_tab.pack(fill="both", expand=True)
        self.tuong_tac_tabs.set(TT_CON_FB)
        from .rename_tab import RenameTab
        self.rename_tab = RenameTab(tab_rename, self)
        self.rename_tab.pack(fill="both", expand=True)
        from .xoa_bai_tab import XoaBaiTab
        self.xoa_bai_tab = XoaBaiTab(tab_xoabai, self)
        self.xoa_bai_tab.pack(fill="both", expand=True)
        # Tab cuoi: check list proxy Live / Die (song song theo so luong, mac dinh 10).
        from .check_proxy_tab import CheckProxyTab
        self.check_proxy_tab = CheckProxyTab(tab_checkpx, self)
        self.check_proxy_tab.pack(fill="both", expand=True)

        from .hotmail_tab import HotmailTab
        self.hotmail_tab = HotmailTab(tab_hotmail, self)
        self.hotmail_tab.pack(fill="both", expand=True)

        # Tab "Ket noi AI": chat voi Claude/GPT/Antigravity(Gemini)/DeepSeek de dieu khien tool.
        # AI goi cong cu = cac mo-dun (core/ai_mcp phoi registry). Can modun da nap (ben duoi
        # hoac tat_ca.nap() da chay o khoi tao); phoi theo registry hien co.
        from .ai_tab import AiKetNoiTab
        self.ketnoi_ai_tab = AiKetNoiTab(tab_ketnoi_ai, self)
        self.ketnoi_ai_tab.pack(fill="both", expand=True)
        self.autoup.start()
        self.autoup_x.start()
        self.autoup_yt.start()
        self._apply_theme()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain_events)
        self.refresh()
        self._schedule_running_check()
        self._show_after_login()
        self.after(1500, self._bao_file_acc_hong)

    def _bao_file_acc_hong(self) -> None:
        for kho in (self.store, self._kho_acc("x"), self._kho_acc("yt")):
            if kho is not None and kho.canh_bao:
                messagebox.showwarning("Danh sách acc", kho.canh_bao, parent=self)

    def _show_after_login(self) -> None:
        """Hien cua so chinh sau khi qua cong dang nhap.

        Khong chi goi deiconify() la du: customtkinter ghi nho rang withdraw()
        da duoc goi TRUOC khi cua so kip hien lan dau, va trong mainloop() no
        an cua so mot lan nua de doi mau thanh tieu de roi chi hien lai neu co
        do chua bat. De nguyen thi tool chay nhung khong co cua so nao ca.
        Xoa co di de mainloop() di dung duong binh thuong (van doi mau tieu de
        theo sang/toi). Dat trong try vi day la thuoc tinh noi bo cua thu vien,
        ban khac co the bo -- luc do rieng deiconify() van du.
        """
        try:
            self._withdraw_called_before_window_exists = False
        except Exception:
            pass
        self.deiconify()

    # ------------------------------------------------------------------
    # Dung giao dien
    # ------------------------------------------------------------------
    def _set_window_icon(self) -> None:
        """Dat icon cua so + thanh tac vu bang logo LVC.

        Uu tien file .ico vi no chua san moi co (16 -> 256), Windows tu chon cai
        vua nhat. Chi khi thieu .ico moi vien den PNG: dung song song ca hai thi
        iconphoto de len iconbitmap va Tk cap nham co (da do: icon lon con 32px
        con icon nho lai thanh 256px).
        """
        ico = config.resource_path("assets", "logo.ico")
        if os.path.isfile(ico):
            try:
                self.iconbitmap(default=ico)
                return
            except Exception:
                pass

        try:
            from PIL import Image, ImageTk

            png = config.resource_path("assets", "logo_256.png")
            if os.path.isfile(png):
                # Phai giu tham chieu, neu khong anh bi thu gom rac va icon mat.
                self._icon_photo = ImageTk.PhotoImage(Image.open(png))
                self.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _clean_autostart(self, quiet: bool = False) -> None:
        """Xoa muc "Firefox tu khoi dong cung Windows" ma cac profile tu ghi vao.

        Firefox 154 tu ghi mot muc vao registry Run cho MOI profile no chay lan
        dau. Tool tao 20 acc la 20 muc -> bat may len 20 cua so Firefox cung mo.
        Da chan bang lockPref trong mozilla.cfg cho profile moi; ham nay don
        nhung cai da bi ghi tu truoc. Chay moi lan mo tool, khong hoi gi.
        """
        try:
            da_xoa = autostart.clean(self.settings.profiles_root)
        except Exception:
            return                      # registry hong thi thoi, khong chan tool
        if quiet:
            if da_xoa:
                self._post(lambda: self.set_status(
                    f"Đã bỏ {len(da_xoa)} mục Firefox tự khởi động cùng Windows."))
            return

        khac = autostart.others(self.settings.profiles_root)
        phan = [f"Đã bỏ {len(da_xoa)} mục tự khởi động của các profile trong tool."]
        if khac:
            ten = chr(10).join("  " + e.path for e in khac[:10])
            phan.append("Còn những mục này KHÔNG phải của tool nên tôi không đụng vào:"
                        + chr(10) + ten)
            phan.append("Muốn bỏ thì xoá tay trong Task Manager > Startup apps.")
        messagebox.showinfo("Dọn tự khởi động",
                            (chr(10) * 2).join(phan), parent=self)

    def _wire_uploader(self) -> None:
        """Cai cach dang cho TUNG cong viec: Graph API, hoac qua trinh duyet."""

        def factory(job):
            def dang(path: str, caption: str) -> str:
                cfg = job.config
                # Acc dang LUOT NAY -- co the la acc2 khi dang luan phien.
                acc_id = job.pick_account()
                # Trinh duyet sap mo thuoc tab Auto dang fanpage / nhom (cong tac An trinh duyet).
                from core import an_cua_so as _an
                _an.danh_dau(_an.NHOM_NHOM if cfg.is_group else _an.NHOM_FANPAGE,
                             self.manager, self.store.get(acc_id) if acc_id else None)
                # Gan MAU TUONG TAC -> xem reel + like TRUOC khi dang (khong dung delay cua tab).
                mau = getattr(cfg, "tuong_tac_mau", None)
                if mau and acc_id:
                    acc_tt = self.store.get(acc_id)
                    if acc_tt is not None:
                        from core import tuong_tac_mau as _ttm
                        try:
                            _ttm.chay_truoc(self.manager, acc_tt, mau,
                                            log=lambda m: self.set_status(m))
                        except Exception as exc:  # noqa: BLE001
                            self.set_status(f"Tương tác trước khi đăng lỗi (bỏ qua): {exc}")
                if cfg.is_group:
                    return self._upload_to_group(cfg, path, caption, acc_id)
                if cfg.is_truc_tiep and not cfg.is_lich:
                    return self._upload_truc_tiep(cfg, path, caption, acc_id)
                if not cfg.page_id and not cfg.is_canhan:   # trang ca nhan hen gio: khong co ID
                    raise fbupload.UploadError("Chưa nhập ID fanpage.")
                if cfg.is_lich:
                    # Trang ĐẶT LỊCH: không đăng ngay — hẹn bài vào giờ của khung.
                    # Business Suite đọc giờ theo ĐỒNG HỒ TRÌNH DUYỆT: acc chạy proxy Mỹ +
                    # đã khớp múi giờ theo proxy thì trang ĐANG Ở GIỜ MỸ -> phải điền giờ đó.
                    hen = job.lich_gio_hen(
                        mui_gio_trinh_duyet=self._mui_gio_acc(cfg, acc_id, job=job))
                    if not hen:
                        raise fbupload.UploadError(
                            "Trang đặt lịch nhưng không đọc được giờ hẹn của khung.")
                    job.bao_gio_hen(hen)
                    if cfg.is_truc_tiep:          # bat Gan nhan AI
                        return self._upload_truc_tiep(cfg, path, caption, acc_id, lich=hen)
                    return self._upload_via_browser(cfg, path, caption, acc_id, lich=hen)
                if cfg.method == "browser":
                    return self._upload_via_browser(cfg, path, caption, acc_id)
                from core import proxy_acc as _pxa
                acc_px = self.store.get(acc_id) if acc_id else None
                if acc_px is None:
                    raise fbupload.UploadError(
                        "Đăng bằng Graph token cần chọn ACC đăng (để đi qua proxy của acc đó) — "
                        "không đăng bằng IP máy.")
                from core import hoi_proxy
                if not hoi_proxy.xin_phep(acc_px):
                    raise fbupload.UploadError(hoi_proxy.ly_do(acc_px))
                return fbupload.upload_video(cfg.page_id, cfg.token, path,
                                             description=caption,
                                             proxies=_pxa.cua_acc(acc_px))
            return dang

        self.autoup.set_uploader_factory(factory)

        def kham(job):
            """Kham sang: mo composer cua trang nay xem giao dien con quen khong."""
            cfg = job.config
            acc_id = job.pick_account()
            acc = self.store.get(acc_id) if acc_id else None
            if acc is None:
                return False, "chưa chọn acc"
            if not self.manager.is_installed(acc):
                return False, f"acc {acc.id} chưa có profile"
            asset = self._resolve_page(cfg, acc)
            return fbbusiness.health_check(self.manager, acc, asset)

        self.autoup.canary = kham

    def _kho_acc(self, nen_tang: str):
        """Kho acc cua mot nen tang: "fb" -> bang chinh, "x"/"yt" -> tab Quan ly acc rieng."""
        if nen_tang == "fb":
            return self.store
        tab = getattr(self, "x_acc_tab" if nen_tang == "x" else "yt_acc_tab", None)
        return getattr(tab, "store", None)

    def _tt_tu_job(self, nen_tang: str):
        """Hook cho AutoUpManager: ghi TRANG THAI GAN NHAT cua acc ra bang Quan ly acc.

        Vong lap dang bai chi biet ID acc, khong giu kho acc -> App tra acc ve dung kho
        theo nen tang roi ghi + luu + ve lai bang.
        """
        def ghi(acc_id: str, ma: str, chu: str = "") -> None:
            kho = self._kho_acc(nen_tang)
            acc = kho.get(acc_id) if kho is not None else None
            if acc is None:
                return
            trang_thai_module.ghi(acc, ma, chu, "đăng bài")
            try:
                kho.save()
            except Exception:  # noqa: BLE001
                pass
            if nen_tang == "fb":
                self._post(self.refresh)
            else:
                tab = getattr(self, "x_acc_tab" if nen_tang == "x" else "yt_acc_tab", None)
                if tab is not None and hasattr(tab, "refresh"):
                    self._post(tab.refresh)
        return ghi

    def _nhac_mui_gio_vpn(self, job, account, tab) -> None:
        """Acc X co NordVPN (spoof mui gio) ma tool chua biet acc dang o mui gio nao.

        Khong doan bua mui gio theo nuoc VPN (nguoi dung chon thanh pho ngau nhien trong
        bang, doan sai la hen sai gio) -> noi ro mot lan de nguoi dung chon o
        "Mui gio cua acc dang bai" trong tab Dat lich.
        """
        try:
            from core import nordvpn
            if not nordvpn.da_cai(tab.manager, account):
                return
        except Exception:  # noqa: BLE001
            return
        if getattr(job, "_da_nhac_tz_vpn", False):
            return
        job._da_nhac_tz_vpn = True
        job.note("Acc này chạy NordVPN (có bật Timezone spoofing) nên đồng hồ trong trang "
                 "là giờ nước VPN, không phải giờ máy. Tool đang điền theo GIỜ MÁY. Hãy chọn "
                 "ô \"Múi giờ của acc đăng bài\" trong tab Đặt lịch cho khớp nước VPN.", ok=False)

    def _mui_gio_acc(self, cfg, acc_id: str, store=None, job=None) -> str:
        """Mui gio DONG HO TRINH DUYET cua acc ``acc_id`` (trang dat lich).

        Uu tien o "Mui gio acc dang bai" nguoi dung chon; rong thi TU DONG theo cot
        "Mui gio / Ngon ngu" da khop san cua acc (Account.identity), roi do bang geoip
        theo proxy; khong co gi thi "" = dong ho may.

        ``store``: kho acc de tra cuu (acc X / YouTube nam o kho RIENG, khong phai
        self.store cua Facebook).
        """
        from core import lich_dang as ld
        kho = store if store is not None else self.store
        acc = kho.get(acc_id) if acc_id else None
        r = ld.mui_gio_acc(acc, getattr(cfg, "mui_gio_acc", ""),
                           co_shim=bool(getattr(self.settings, "use_tz_shim", True)),
                           do_proxy=self._tz_tu_proxy)
        self.set_status(f"Múi giờ acc {acc_id}: {r['nhan']}")
        # NHO lai de hang "Múi giờ của acc đăng bài" hien ra tool DA LAY DUOC mui gio nao
        # (truoc day ket qua do chi chay qua thanh trang thai roi mat -- yeu cau 08/10).
        if job is not None:
            try:
                job.ghi_mui_gio_acc(acc_id, r["iana"], r["nhan"], r["nguon"])
            except Exception:  # noqa: BLE001
                pass
        return r["iana"]

    def _tz_tu_proxy(self, account) -> str:
        """Mui gio theo PROXY cua acc (do o core/lich_dang, cache theo acc — mang 1 lan/acc).

        Dung khi acc CHUA chay "Khop mui gio + ngon ngu theo proxy" nhung van muon tool
        tu biet acc dang o mui gio nao (nguoi dung chot 07/10: uu tien lay theo proxy).
        """
        if account is None:
            return ""
        kho = getattr(self, "_tz_proxy_cache", None)
        if kho is None:
            kho = self._tz_proxy_cache = {}
        if account.id in kho:
            return kho[account.id]
        # Do geoip nam o CORE (lich_dang.do_mui_gio_proxy) — UI khong goi geoip truc tiep
        # (cong kien truc md15 bat 08/10). Core cung tu cache theo acc.
        from core import lich_dang as ld
        tz = ld.do_mui_gio_proxy(account)
        if not tz:
            self.set_status(f"Không dò được múi giờ theo proxy của {account.id} — dùng giờ máy"[:150])
        kho[account.id] = tz
        return tz

    def _wire_uploader_x(self) -> None:
        """Cach dang cho job X: mo Firefox profile X cua acc, agent xpost dien
        composer x.com/home roi bam Dang (core/xpost.py).

        Acc lay tu tab Quan ly acc X. Ham nay chay LUC KHOI TAO, truoc khi
        x_acc_tab ton tai -> phai voi toi x_acc_tab LUOI, ben trong dang().
        """
        def factory(job):
            def dang(path: str, caption: str) -> str:
                tab = getattr(self, "x_acc_tab", None)
                if tab is None:
                    raise fbupload.UploadError("Tab Quản lý acc X chưa sẵn sàng.")
                acc_id = job.pick_account()
                if not acc_id:
                    raise fbupload.UploadError("Chưa chọn acc X cho trang này.")
                acc = tab.store.get(acc_id)
                if acc is None:
                    raise fbupload.UploadError(
                        f"Acc X {acc_id} không còn trong bảng Quản lý acc X.")
                from core import an_cua_so as _an
                _an.danh_dau(_an.NHOM_X, tab.manager, acc)
                from core import xpost
                lich = None
                if job.config.is_lich:
                    # X CO dat lich (nut lich trong composer). Gio dien vao hop lich la gio
                    # cua DONG HO TRINH DUYET acc do -- acc X chay NordVPN co BAT "Timezone
                    # spoofing" nen dong ho trong trang la gio NUOC VPN, khong phai gio may.
                    tz_acc = self._mui_gio_acc(job.config, acc_id, store=tab.store, job=job)
                    lich = job.lich_gio_hen(mui_gio_trinh_duyet=tz_acc)
                    if not lich:
                        raise fbupload.UploadError(
                            "Trang đặt lịch X nhưng không đọc được giờ hẹn của khung.")
                    job.bao_gio_hen(lich)
                    if not tz_acc:
                        self._nhac_mui_gio_vpn(job, acc, tab)
                # Mau TUONG TAC gan cho trang -> luot x.com/home (tha tim, xem video,
                # comment) TRUOC khi dang. Truoc day chi tab Facebook lam viec nay nen
                # trang X bat "Tuong tac" ma khong thay chay gi (nguoi dung bao 06/10).
                mau = getattr(job.config, "tuong_tac_mau", None)
                if mau:
                    from core import tuong_tac_mau as _ttm
                    ten_mau = str(mau.get("ten") or "mẫu")
                    job.note(f"Tương tác trước khi đăng ({ten_mau}) bằng acc {acc_id}...", ok=True)
                    try:
                        kq_tt = _ttm.chay_truoc(tab.manager, acc, mau, nen_tang="x",
                                                log=lambda m: self.set_status(m[:160])) or {}
                        job.note("Tương tác xong: xem {} bài · tim {} · video {} · comment {}{}"
                                 .format(kq_tt.get("xem", 0), kq_tt.get("like", 0),
                                         kq_tt.get("video", 0), kq_tt.get("cmt", 0),
                                         "" if kq_tt.get("ok") else
                                         f" (chưa trọn vẹn: {kq_tt.get('state') or ''} "
                                         f"{str(kq_tt.get('detail') or '')[:80]})"),
                                 ok=bool(kq_tt.get("ok")))
                    except Exception as exc:  # noqa: BLE001
                        # Tuong tac chi la khoi dong: hong thi VAN DANG BAI, khong bo luot.
                        job.note(f"Tương tác trước khi đăng lỗi (bỏ qua, vẫn đăng): {exc}", ok=False)
                        self.set_status(f"Tương tác trước khi đăng lỗi (bỏ qua): {exc}")

                def ghi(m: str) -> None:
                    # Tien do tai video len phai vao NHAT KY cua trang (nguoi dung doi tab
                    # la khong thay thanh trang thai nua) -- 06/10: mang yeu, video 120 MB,
                    # nguoi dung ngoi nhin 30 phut ma khong biet duoc bao nhieu phan tram.
                    self.set_status(m[:160])
                    if "tải video lên" in m:
                        job.bao_tien_do(m)

                try:
                    return xpost.upload(tab.manager, acc, path, caption, lich=lich, log=ghi)
                except BaseException:
                    # Luoi an toan cuoi: bat ky loi nao (ke ca loi lap trinh) cung phai
                    # DONG trinh duyet truoc khi nem len -- 06/10 mot loi goi ham da bo
                    # roi 5 Firefox mo suot 40 phut.
                    try:
                        tab.manager.close(acc, wait=6.0)
                    except Exception:  # noqa: BLE001
                        pass
                    raise
            return dang
        self.autoup_x.set_uploader_factory(factory)

    def _wire_uploader_yt(self) -> None:
        """Cach dang cho job YouTube: mo Firefox profile YouTube cua acc, agent
        ytpost tai video len YouTube Studio roi bam Xuat ban (core/ytpost.py).

        Acc lay tu tab Quan ly acc > YouTube. Ham nay chay LUC KHOI TAO, truoc khi
        yt_acc_tab ton tai -> phai voi toi yt_acc_tab LUOI, ben trong dang().
        """
        def factory(job):
            def dang(path: str, caption: str) -> str:
                tab = getattr(self, "yt_acc_tab", None)
                if tab is None:
                    raise fbupload.UploadError("Tab Quản lý acc YouTube chưa sẵn sàng.")
                acc_id = job.pick_account()
                if not acc_id:
                    raise fbupload.UploadError("Chưa chọn acc YouTube cho trang này.")
                acc = tab.store.get(acc_id)
                if acc is None:
                    raise fbupload.UploadError(
                        f"Acc YouTube {acc_id} không còn trong bảng Quản lý acc YouTube.")
                if job.config.is_lich:
                    # Studio CO dat lich, nhung chua lam -> bao ro thay vi dang NGAY (sai gio).
                    raise fbupload.UploadError(
                        "Trang ĐẶT LỊCH YouTube chưa hỗ trợ — hãy dùng tab Công khai "
                        "(đặt lịch trên Studio sẽ bổ sung sau).")
                from core import ytpost
                try:
                    return ytpost.upload(tab.manager, acc, path, caption,
                                         che_do=job.config.yt_che_do,
                                         log=lambda m: self.set_status(m[:160]))
                except BaseException:
                    # Luoi an toan cuoi: loi gi cung phai DONG trinh duyet truoc khi nem len.
                    try:
                        tab.manager.close(acc, wait=6.0)
                    except Exception:  # noqa: BLE001
                        pass
                    raise
            return dang
        self.autoup_yt.set_uploader_factory(factory)

    def _upload_to_group(self, cfg, path: str, caption: str,
                         account_id: str = "") -> str:
        """Dang video vao mot nhom Facebook bang acc da chon."""
        if not cfg.group_id:
            raise fbupload.UploadError("Chưa dán link nhóm.")
        acc_id = account_id or cfg.account_id
        acc = self.store.get(acc_id) if acc_id else None
        if acc is None:
            raise fbupload.UploadError("Chưa chọn acc đăng.")
        if not self.manager.is_installed(acc):
            raise fbupload.UploadError(f"Acc {acc.id} chưa có profile.")

        # Giao dien tieng la thi cac buoc khong con giong nhung gi da do.
        fblocale.ensure_supported(acc, self.manager.profile_dir(acc))
        self.store.save()
        # GOP nhieu media 1 bai + uu tien BAN XAO (anh da xao thay anh goc):
        # _gather_medias tra [file_chinh, ...]; [0] moi la file chinh thuc su (co
        # the la anh da xao, khong phai ``path`` goc).
        medias = self._gather_medias(path)
        primary = medias[0] if medias else path
        from core import reauth

        def _dang_nhom():
            # Acc bị logout khi đăng nhóm -> tự đăng nhập lại (cookie -> web) rồi đăng lại.
            return reauth.chay_lai_neu_logout(
                self.manager, acc,
                lambda: fbbusiness.upload_group(
                    self.manager, acc, cfg.group_id, primary, caption=caption,
                    kind=fbupload.kind_of(primary),   # tu nhan dien: video / anh / chu
                    publish=True, log=lambda m: None,
                    medias=medias if len(medias) > 1 else None),
                store=self.store, settings=self.settings,
                log=lambda m: self.set_status(f"{acc.id}: {m}"))

        try:
            # Giao dien dang o thu tieng la -> doi sang tieng Anh roi dang lai.
            return fblocale.chay_lai_neu_la_ngon_ngu(
                self.manager, acc, _dang_nhom,
                log=lambda m: self.set_status(f"{acc.id}: {m}"))
        except fbbusiness.BusinessError as exc:
            raise fbupload.UploadError(str(exc)) from exc

    def _upload_truc_tiep(self, cfg, path: str, caption: str, account_id: str = "",
                          lich=None) -> str:
        """Dang THANG len trang ca nhan / fanpage (khong qua Business Suite).

        ``lich`` khac None -> KHONG dang ngay ma hen dung gio."""
        acc_id = account_id or cfg.account_id
        acc = self.store.get(acc_id) if acc_id else None
        if acc is None:
            raise fbupload.UploadError("Chưa chọn acc đăng.")
        medias = self._gather_medias(path)
        primary = medias[0] if medias else path
        from core import reauth
        noi = lambda m: self.set_status(f"{acc.id}: {m}")  # noqa: E731

        def _dang():
            return reauth.chay_lai_neu_logout(
                self.manager, acc,
                lambda: fbbusiness.upload_truc_tiep(
                    self.manager, acc, "canhan" if cfg.is_canhan else "page", cfg.page_id,
                    primary, caption=caption, kind=fbupload.kind_of(primary), log=noi,
                    medias=medias if len(medias) > 1 else None,
                    # Fanpage: dang thang DUNG LA cong tac nhan AI. Trang ca nhan: cong tac rieng.
                    nhan_ai=bool(cfg.nhan_ai) if cfg.is_canhan else True, lich=lich),
                store=self.store, settings=self.settings, log=noi)

        try:
            return fblocale.chay_lai_neu_la_ngon_ngu(self.manager, acc, _dang, log=noi)
        except fbbusiness.BusinessError as exc:
            raise fbupload.UploadError(str(exc)) from exc

    @staticmethod
    def _gather_medias(path: str) -> list:
        """Danh sach media cua mot bai. [0] = file CHINH (video_path), [] = 1 file thuong.

        Uu tien BAN XAO: neu co '<base>_xao/' (AI) thi dung ANH DA XAO (video giu
        nguyen). Khong thi dung '<base>_media/' (album/anh kem video goc).
        """
        from core import fbupload
        base = os.path.splitext(path)[0]

        def files_in(folder, skip=()):
            out = []
            try:
                for name in sorted(os.listdir(folder)):
                    if name in skip:
                        continue
                    fp = os.path.join(folder, name)
                    if os.path.isfile(fp):
                        out.append(fp)
            except OSError:
                pass
            return out

        xao = base + "_xao"
        if os.path.isdir(xao):
            imgs = [f for f in files_in(xao, skip=("caption.txt",))
                    if not fbupload.is_text(f)]
            if fbupload.kind_of(path) == "video":
                return [path, *imgs] if imgs else []      # video goc + anh da xao
            return imgs if imgs else []                   # anh da xao thay anh goc

        sub = base + "_media"
        if os.path.isdir(sub):
            extras = files_in(sub)
            return [path, *extras] if extras else []
        return []

    def _upload_via_browser(self, cfg, path: str, caption: str,
                            account_id: str = "", lich=None) -> str:
        """Dang qua business.facebook.com bang chinh acc da chon.

        ``lich`` khac None -> KHONG dang ngay ma bat "Đặt lịch" + hen dung gio.
        """
        acc_id = account_id or cfg.account_id
        acc = self.store.get(acc_id) if acc_id else None
        if acc is None:
            raise fbupload.UploadError(
                "Chưa chọn acc — cách đăng qua Business Suite cần phiên đăng nhập.")
        if not self.manager.is_installed(acc):
            raise fbupload.UploadError(f"Acc {acc.id} chưa có profile.")

        # Cookie `locale` KHONG quyet dinh ngon ngu (da do that: cookie vi_VN ma
        # giao dien la es/he) -> chi sua cookie cho dong bo, con ngon ngu THAT do
        # agent kiem ngay tren trang va bao "NGÔN NGỮ LẠ" de doi qua giao dien.
        ma, da_doi = fblocale.ensure_supported(acc, self.manager.profile_dir(acc))
        if da_doi:
            self.store.save()
            self._post(self.refresh)

        asset = self._resolve_page(cfg, acc)
        from core import reauth

        def _dang():
            # Acc bị logout khi đăng fanpage -> tự đăng nhập lại (cookie -> web) rồi đăng lại.
            return reauth.chay_lai_neu_logout(
                self.manager, acc,
                lambda: fbbusiness.upload(
                    self.manager, acc, asset, path, caption=caption,
                    publish=True, log=lambda m: None, lich=lich),
                store=self.store, settings=self.settings,
                log=lambda m: self.set_status(f"{acc.id}: {m}"))

        try:
            # Giao dien dang o thu tieng la -> doi sang tieng Anh roi dang lai.
            return fblocale.chay_lai_neu_la_ngon_ngu(
                self.manager, acc, _dang,
                log=lambda m: self.set_status(f"{acc.id}: {m}"))
        except fbbusiness.BusinessError as exc:
            raise fbupload.UploadError(str(exc)) from exc

    def _resolve_page(self, cfg, acc) -> str:
        """ID fanpage ma Business Suite dung, quy doi neu can roi nho lai.

        Phai lam o DAY chu khong chi o hai nut "Nhan dien" va "Mo Business": mot
        fanpage co hai so khac nhau, dan so cong khai vao thi Business Suite chi
        hien trang "Sorry, this content isn't available right now". Da gap dung
        loi do khi bam "Dang thu 1 video" voi so chua quy doi.

        Quy doi xong thi ghi lai vao cau hinh, cac lan dang sau khoi hoi lai.
        """
        if cfg.asset_id:
            return cfg.asset_id             # da quy doi tu truoc
        asset, ten, loi = fbpage.resolve_asset_id(cfg.page_id, acc.cookie)
        if not asset:
            raise fbupload.UploadError(loi or "Không nhận diện được fanpage.")
        cfg.asset_id, cfg.page_name = asset, ten
        for job in self.autoup.jobs:
            if job.config is cfg:
                job.save()
        return asset

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, corner_radius=0, height=56)
        header.pack(fill="x")

        # Logo LVC canh tieu de.
        try:
            from PIL import Image
            logo = Image.open(config.resource_path("assets", "logo.png"))
            self._logo_img = ctk.CTkImage(light_image=logo, dark_image=logo, size=(36, 36))
            ctk.CTkLabel(header, image=self._logo_img, text="").pack(
                side="left", padx=(14, 6), pady=8
            )
        except Exception:
            pass

        ctk.CTkLabel(
            header,
            text=che_do.tieu_de("LVC firefox"),
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(side="left", padx=(0, 8), pady=10)
        from .nut_capnhat import NutCapNhat, phien_ban_hien
        ctk.CTkLabel(header, text=f"v{phien_ban_hien()}", text_color="gray60").pack(
            side="left", padx=(0, 6))
        self.root_label = ctk.CTkLabel(header, text="", text_color="gray60")
        self.root_label.pack(side="left", padx=6)
        ctk.CTkButton(header, text="Cài đặt", width=90, command=self.open_settings).pack(
            side="right", padx=14
        )
        # Doi sang/toi ngay tren thanh tieu de, khong phai vao Cai dat.
        self.theme_box = ctk.CTkSegmentedButton(
            header, values=[SANG, TOI], width=150, command=self._pick_theme)
        self.theme_box.set(TOI if self.settings.appearance == "dark" else SANG)
        self.theme_box.pack(side="right", padx=(0, 6))
        ctk.CTkButton(
            header, text="Đăng xuất", width=90, fg_color="gray50",
            hover_color="gray40", command=self.sign_out,
        ).pack(side="right", padx=(0, 4))
        # Tu do ban moi (nut vang chi hien khi co ban moi) + nut Phat hanh (chi khi chay ma nguon).
        self.nut_capnhat = NutCapNhat(self, header)
        self.nut_capnhat.bat_dau_do()

        self.account_label = ctk.CTkLabel(header, text="", text_color="gray60")
        self.account_label.pack(side="right", padx=8)
        self._update_account_label()

    def _pick_theme(self, value: str) -> None:
        """Doi giao dien sang/toi va nho lai cho lan mo sau."""
        self.settings.appearance = "dark" if value == TOI else "light"
        self.settings.save()
        self._apply_theme()

    def _update_account_label(self) -> None:
        """Ghi ten dang nhap va han key len header (doi lai sau khi dang nhap lai)."""
        info = licensing.summarize(self.session)
        self.account_label.configure(
            text=f"👤 {info['username']}   •   Hạn key: {info['expiry']}")

    def _build_toolbar(self, parent) -> None:
        filters = ctk.CTkFrame(parent, fg_color="transparent")
        filters.pack(fill="x", padx=PAD, pady=(PAD, 4))

        self.search_entry = ctk.CTkEntry(
            filters, width=400,
            placeholder_text="Tìm ID / mail / nhóm / ghi chú — dán nhiều UID cũng được",
        )
        self.search_entry.pack(side="left")
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())
        # Dan mot cot UID tu Excel se keo theo ky tu xuong dong; o mot dong khong
        # hien duoc chung. Doi thanh dau phay cho nhin ra danh sach.
        self.search_entry.bind("<<Paste>>", self._paste_search)

        self.group_filter = ChonNhanhCombo(filters, values=["Tất cả nhóm"], width=150, command=lambda _v: self.refresh())
        self.group_filter.pack(side="left", padx=6)
        self.group_filter.set("Tất cả nhóm")

        self.status_filter = ctk.CTkOptionMenu(
            filters, values=["Tất cả trạng thái", *STATUSES], width=160, command=lambda _v: self.refresh()
        )
        self.status_filter.pack(side="left")

        ctk.CTkCheckBox(
            filters, text="Hiện mật khẩu", variable=self._show_secrets, command=self.refresh
        ).pack(side="left", padx=12)

        ctk.CTkButton(
            filters, text="🧱 Cột hiển thị", width=130, command=self.choose_columns,
        ).pack(side="left", padx=4)

        self.count_label = ctk.CTkLabel(filters, text="", text_color="gray60")
        self.count_label.pack(side="right", padx=6)

        actions = ctk.CTkFrame(parent, fg_color="transparent")
        actions.pack(fill="x", padx=PAD, pady=(0, PAD))

        bold = ctk.CTkFont(weight="bold")

        def button(text, command, color=None, width=118):
            kwargs = {"fg_color": color} if color else {}
            btn = ctk.CTkButton(actions, text=text, width=width, command=command,
                                font=bold, **kwargs)
            btn.pack(side="left", padx=3)
            return btn

        # Bỏ các nút Sửa / Tạo profile / Nhóm / Xoá / Mở / Check / Bài viết nhóm khỏi thanh công cụ
        # (yêu cầu người dùng 2026-09-17) — các chức năng này vẫn dùng được qua menu CHUỘT PHẢI.
        button("➕ Thêm acc", self.add_account)
        button("📥 Nhập hàng loạt", self.bulk_import, width=140)
        ttk.Separator(actions, orient="vertical").pack(side="left", fill="y", padx=8)
        button("⏹ Đóng", self.close_profiles, color="#7a5", width=90)
        button("🔄 Quét thư mục", self.scan_existing, width=130)
        # Lich su hoat dong: bam -> khung 1/4 goc duoi PHAI tool, dong MOI NHAT len TREN.
        self.lich_su_btn = button("📜 Lịch sử", self.toggle_lich_su, width=110)
        # Chuyen may: goi acc + profile + trang auto dang -> GOP THEM vao may khac.
        self.chuyen_may_btn = button("📦 Chuyển máy", self.menu_chuyen_may, width=130)

        # MOT o "Luong" dung chung cho: dang nhap cookie, tao profile, bat chuyen nghiep, dang nhap web.
        self.login_threads_label = ctk.CTkLabel(actions, text="Luồng", font=bold)
        self.login_threads_label.pack(side="left", padx=(10, 4))
        self.login_threads_box = ctk.CTkOptionMenu(
            actions, values=[str(n) for n in range(1, 9)], width=64,
            font=bold, command=self._set_login_threads,
        )
        self.login_threads_box.set(str(self.settings.login_threads or 5))
        self.login_threads_box.pack(side="left")

    def _build_table(self, parent) -> None:
        # Bang va bang chi tiet nam canh nhau. Phai dung grid chu khong pack:
        # pack cap cho theo thu tu, bang chinh co expand=True se nuot het be ngang
        # va bang chi tiet (pack sau) khong con lai mot pixel nao.
        self._table_area = ctk.CTkFrame(parent, fg_color="transparent")
        self._table_area.pack(fill="both", expand=True, padx=PAD, pady=(0, PAD))
        self._table_area.grid_rowconfigure(0, weight=1)
        self._table_area.grid_columnconfigure(0, weight=1)

        wrapper = ctk.CTkFrame(self._table_area)
        wrapper.grid(row=0, column=0, sticky="nsew")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Accounts.Treeview", rowheight=28, borderwidth=0)
        # Treeview khong co san duong ke o -- phai tu boc them mot phan tu ve vien
        # vao bo cuc cua o. Xem _make_grid_element de biet vi sao khong dung
        # phan tu "border" san co.
        self._build_grid_layout(style)
        style.configure(
            "Accounts.Treeview.Heading",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        # Mau do _apply_theme dat, vi con doi theo giao dien sang/toi.

        self.tree = ttk.Treeview(
            wrapper,
            columns=[c[0] for c in COLUMNS],
            show="headings",
            selectmode="extended",
            style="Accounts.Treeview",
        )
        for key, title, width, anchor in COLUMNS:
            self.tree.heading(key, text=title, command=lambda k=key: self._sort_by(k))
            # stretch=False cho MOI cot: cot nao co stretch se bi bop lai khi bang
            # hep di -- bam vao mot dong la bang thong tin ben phai chiem cho va
            # cot do teo mat. Khong co cot nao gian thi be ngang cot giu nguyen,
            # thieu cho thi da co thanh cuon ngang.
            self.tree.column(key, width=width, anchor=anchor, stretch=False)

        self._apply_columns()

        vertical = ttk.Scrollbar(wrapper, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(wrapper, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        wrapper.grid_rowconfigure(0, weight=1)
        wrapper.grid_columnconfigure(0, weight=1)


        self.tree.bind("<Double-1>", lambda _e: self.open_profiles())
        self.tree.bind("<<TreeviewSelect>>", self._on_row_selected)
        self.tree.bind("<Button-3>", self._popup_menu)
        # Keo chuot de quet chon nhieu dong (rubber-band). Treeview khong co san.
        self._drag_anchor = None
        self.tree.bind("<Button-1>", self._drag_start)
        self.tree.bind("<B1-Motion>", self._drag_select)
        # Ctrl+A chon het. Chi gan tren bang, khong gan toan cua so -- de Ctrl+A
        # trong o tim kiem van la "chon het chu" nhu binh thuong.
        self.tree.bind("<Control-a>", self._select_all_rows)
        self.tree.bind("<Control-A>", self._select_all_rows)

        self._menu = self._make_menu(self)

        # Viec hay dung nhat len tren; "Tao profile" chi lam mot lan cho moi acc
        # nen de xuong duoi, tranh bam nham vao no khi dinh mo profile.
        self._menu.add_command(label="▶ Mở profile", command=self.open_profiles)
        self._menu.add_command(label="🔑 Đăng nhập với cookie", command=self.relogin_cookie)
        self._menu.add_command(label="🌐 Đăng nhập web (id|pass|2fa)", command=self.login_web_selected)
        # "Nhap / sua cookie" da nam trong menu con "Sua" -> bo o day cho do trung.
        self._menu.add_command(label="⏹ Đóng profile", command=self.close_profiles)
        self._menu.add_command(label="🧩 Tạo profile", command=self.create_profiles)
        self._menu.add_command(label="🗑 Xoá profile (giữ acc)", command=self.delete_profiles)
        self._menu.add_command(label="💼 Bật chế độ chuyên nghiệp",
                               command=self.enable_professional_selected)
        # Doi User Agent: mot muc con moi category (iOS/Android/TV/Mac/Win...)
        from core import useragent as _ua
        ua_menu = self._make_menu(self._menu)
        _loai = list(_ua.cac_loai().keys())
        if _loai:
            for _ten in _loai:
                ua_menu.add_command(label=_ten,
                                    command=lambda l=_ten: self.change_user_agent(l))
            ua_menu.add_separator()
        ua_menu.add_command(label="Xoá User Agent (dùng mặc định)",
                            command=lambda: self.change_user_agent(""))
        self._menu.add_cascade(label="🕶 Đổi user agent", menu=ua_menu)
        self._menu.add_separator()

        # Danh sach nhom doi theo thoi gian nen dung lai moi lan bung menu.
        self._group_menu = self._make_menu(self._menu)
        self._menu.add_cascade(label="🗂 Chuyển vào nhóm", menu=self._group_menu)
        # "Quan ly nhom" (doi ten / xoa nhom) truoc day o nut thanh cong cu; nut da bo -> dua vao day.
        self._menu.add_command(label="🗂 Quản lý nhóm...", command=self.manage_groups)
        # Gom moi thu "sua" vao mot menu con: truoc day chi co moi "Sua ghi chu"
        # nam le o day, con cac truong khac phai mo bang chi tiet ben phai.
        edit_menu = self._make_menu(self._menu)
        edit_menu.add_command(label="Sửa tất cả...", command=self.edit_account)
        edit_menu.add_command(label="Sửa custom (hàng loạt)...", command=self.bulk_update)
        edit_menu.add_separator()
        edit_menu.add_command(label="Sửa ID acc", command=self.edit_id)
        edit_menu.add_command(label="Sửa mật khẩu",
                              command=lambda: self._edit_field("password", "Mật khẩu"))
        edit_menu.add_command(label="Sửa 2FA",
                              command=lambda: self._edit_field("twofa", "Mã 2FA"))
        edit_menu.add_command(label="Sửa cookie...", command=self.edit_cookie)
        edit_menu.add_command(label="Sửa proxy...", command=self.change_proxy)
        edit_menu.add_separator()
        edit_menu.add_command(
            label="Sửa email khôi phục",
            command=lambda: self._edit_field("recovery_mail", "Email khôi phục"))
        edit_menu.add_command(
            label="Sửa pass email khôi phục",
            command=lambda: self._edit_field("recovery_mail_password", "Pass email khôi phục"))
        edit_menu.add_command(
            label="Sửa email KP của email KP",
            command=lambda: self._edit_field("recovery_mail_backup",
                                             "Email khôi phục của email khôi phục"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Sửa nhóm",
                              command=lambda: self._edit_field("group", "Nhóm"))
        edit_menu.add_command(
            label="Sửa trạng thái",
            command=lambda: self._edit_field("status", "Trạng thái", options=list(STATUSES)))
        pro_menu = self._make_menu(edit_menu)
        pro_menu.add_command(label="Đánh dấu ĐÃ bật",
                             command=lambda: self.set_pro_mode(store_module.PRO_BAT))
        pro_menu.add_command(label="Đánh dấu CHƯA bật",
                             command=lambda: self.set_pro_mode(store_module.PRO_CHUA))
        edit_menu.add_cascade(label="Chuyên nghiệp (cột)", menu=pro_menu)
        gender_menu = self._make_menu(edit_menu)
        for _gt in tt_module.GIOI_TINH_CHON:
            gender_menu.add_command(label=_gt, command=lambda g=_gt: self.set_gender(g))
        gender_menu.add_separator()
        gender_menu.add_command(label="Xoá giới tính", command=lambda: self.set_gender(""))
        edit_menu.add_cascade(label="Giới tính (cột)", menu=gender_menu)
        edit_menu.add_command(label="Sửa ghi chú...", command=self.edit_note)
        edit_menu.add_separator()
        lang_menu = self._make_menu(edit_menu)
        for ma, ten in fblocale.LANGUAGES.items():
            lang_menu.add_command(label=ten,
                                  command=lambda m=ma: self.set_fb_language(m))
        edit_menu.add_cascade(label="Ngôn ngữ Facebook", menu=lang_menu)
        edit_menu.add_separator()
        edit_menu.add_command(label="Xoá cookie đã lưu", command=self.clear_cookie_field)
        self._menu.add_cascade(label="✏️ Sửa", menu=edit_menu)
        self._menu.add_separator()

        # 🧩 MO-DUN (ADR-028): menu sinh tu registry — nguoi dung 10/10 yeu cau AN khoi menu
        # chuot phai (moi chuc nang da co muc rieng). Bat lai: them cascade _menu_modun o day.
        if HIEN_MENU_MODUN:
            self._menu.add_cascade(label="🧩 Mô-đun", menu=self._menu_modun(self._menu))
            self._menu.add_separator()

        self._menu.add_command(label="🌐 Đổi proxy...", command=self.change_proxy)
        check_menu = self._make_menu(self._menu)
        check_menu.add_command(label="Check proxy", command=self.check_proxies)
        check_menu.add_command(label="Check cookie", command=self.check_cookies)
        check_menu.add_command(label="Check tường (live/die)", command=self.check_walls)
        check_menu.add_separator()
        check_menu.add_command(label="🩺 Chẩn đoán trình duyệt trắng / không vào được",
                               command=self.chan_doan_selected)
        self._menu.add_cascade(label="🔍 Check", menu=check_menu)
        # Hai lenh khop / bo khop mui gio da an khoi menu theo yeu cau. Muc nay
        # van tu chay khi tao profile va khi doi proxy (xem ProfileManager), nen
        # bo nut di khong lam mat chuc nang -- match_identities/clear_identities
        # duoc giu lai de goi lai duoc khi can.
        self._menu.add_separator()

        # Gom cac lenh chep vao mot menu con cho menu chinh do dai.
        copy_menu = self._make_menu(self._menu)
        copy_menu.add_command(label="ID acc", command=lambda: self._copy_field("id"))
        copy_menu.add_command(label="Mật khẩu", command=lambda: self._copy_field("password"))
        copy_menu.add_command(label="Mail khôi phục", command=lambda: self._copy_field("recovery_mail"))
        copy_menu.add_command(label="Mã 2FA", command=self.copy_2fa)
        copy_menu.add_command(label="Cookie", command=lambda: self._copy_field("cookie"))
        copy_menu.add_separator()
        copy_menu.add_command(label="Proxy (host:port:user:pass)", command=self.copy_proxy)
        copy_menu.add_command(
            label="uid | mail | pass mail | mail KP của mail",
            command=lambda: self._copy_combo(
                "{id}|{recovery_mail}|{recovery_mail_password}|{recovery_mail_backup}",
                "uid|mail|pass mail|mail KP"))
        copy_menu.add_command(
            label="id | pass | 2fa",
            command=lambda: self._copy_combo("{id}|{password}|{twofa}", "id|pass|2fa"))
        copy_menu.add_command(
            label="mail | pass mail",
            command=lambda: self._copy_combo(
                "{recovery_mail}|{recovery_mail_password}", "mail|pass mail"))
        copy_menu.add_separator()
        copy_menu.add_command(label="Ghi chú", command=lambda: self._copy_field("note"))
        copy_menu.add_separator()
        copy_menu.add_command(label="Tuỳ chọn định dạng...", command=self.copy_custom)
        self._menu.add_cascade(label="📋 Copy", menu=copy_menu)
        self._menu.add_separator()

        self._menu.add_command(label="Mở thư mục profile", command=self.open_folder)
        self._menu.add_command(label="🧩 Cài extension vào Firefox...", command=self.install_extension)
        self._menu.add_command(label="🧩 Gỡ extension", command=self.remove_extension)
        self._menu.add_command(label="🧽 Xoá cache trình duyệt", command=self.clear_cache)
        self._menu.add_command(label="🧹 Xoá file cài đặt thừa", command=self.cleanup_installers)
        self._menu.add_command(label="🚫 Dọn Firefox tự khởi động cùng Windows",
                               command=lambda: self._clean_autostart(quiet=False))
        self._menu.add_command(label="🍪 Lấy lại cookie mới (từ profile)",
                               command=self.save_cookie_from_profile)
        self._menu.add_command(label="🔑 Passkey của acc (xem · xoá · xuất · nhập)",
                               command=self.open_passkeys)
        self._menu.add_command(label="🪪 Lấy thông tin acc (tên · ngày sinh · giới tính · avatar)",
                               command=self.lay_thong_tin_selected)
        self._menu.add_command(label="🔑 Lấy token (business_locations)",
                               command=self.lay_token_selected)
        self._menu.add_command(label="Xuất cookie từ profile", command=self.export_cookie)
        self._menu.add_separator()
        self._menu.add_command(label="Xoá acc", command=self.delete_accounts)

    # ------------------------------------------------------------------
    # Bang chi tiet ben phai
    # ------------------------------------------------------------------
    def _build_detail(self) -> None:
        """Bang thong tin acc, hien ra khi bam vao mot dong."""
        self._detail = ctk.CTkFrame(self._table_area, width=DETAIL_WIDTH)
        self._detail.grid_propagate(False)      # giu nguyen be ngang 330px
        self._detail_account: Optional[Account] = None
        self._detail_fields: dict[str, ctk.CTkBaseClass] = {}
        # Tu theo doi trang thai an/hien: winfo_ismapped() con phu thuoc ca cua so
        # cha da ve xong chua, khong dung de quyet dinh logic duoc.
        self._detail_open = False

        head = ctk.CTkFrame(self._detail, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(10, 4))
        self._detail_title = ctk.CTkLabel(
            head, text="", anchor="w", font=ctk.CTkFont(size=14, weight="bold")
        )
        self._detail_title.pack(side="left")
        ctk.CTkButton(
            head, text="✕", width=28, fg_color="#a33", hover_color="#c44",
            command=self.hide_detail,
        ).pack(side="right")

        body = ctk.CTkScrollableFrame(self._detail, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=6, pady=0)

        def row(label: str, key: str, height: int = 0):
            line = ctk.CTkFrame(body, fg_color="transparent")
            line.pack(fill="x", pady=(6, 0))
            ctk.CTkLabel(line, text=label, anchor="w", text_color="gray60",
                         font=ctk.CTkFont(size=11)).pack(side="left")
            ctk.CTkButton(
                line, text="⧉", width=26, height=18,
                fg_color="transparent", text_color="gray60", hover_color="gray30",
                command=lambda k=key: self._copy_detail(k),
            ).pack(side="right")
            if height:
                widget = ctk.CTkTextbox(body, height=height)
            else:
                widget = ctk.CTkEntry(body)
            widget.pack(fill="x")
            self._detail_fields[key] = widget
            return widget

        # Thu tu nay do nguoi dung chi dinh, moi thu mot dong tu tren xuong.
        row("ID acc", "id")
        self._detail_fields["id"].configure(state="disabled")

        row("Mật khẩu", "password")

        twofa = row("2FA (secret)", "twofa")
        self._detail_2fa = ctk.CTkLabel(body, text="", anchor="w", text_color="gray60",
                                        font=ctk.CTkFont(size=11), cursor="hand2")
        self._detail_2fa.pack(fill="x")
        self._detail_2fa.bind("<Button-1>", lambda _e: self._copy_ma_2fa())
        twofa.bind("<KeyRelease>", lambda _e: self._tick_detail_2fa())

        # Cookie de mot dong nhu cac o khac cho gon; noi dung dai thi cuon ngang,
        # can lay ca chuoi thi bam nut chep ben canh.
        row("Cookie", "cookie")
        row("Proxy", "proxy")
        row("Email khôi phục", "recovery_mail")
        row("Pass email khôi phục", "recovery_mail_password")
        row("Email khôi phục của email khôi phục", "recovery_mail_backup")

        row("Nhóm", "group")

        ctk.CTkLabel(body, text="Trạng thái", anchor="w", text_color="gray60",
                     font=ctk.CTkFont(size=11)).pack(fill="x", pady=(6, 0))
        self._detail_status = ctk.CTkOptionMenu(body, values=list(STATUSES))
        self._detail_status.pack(fill="x")

        ctk.CTkLabel(body, text="Múi giờ / Ngôn ngữ", anchor="w", text_color="gray60",
                     font=ctk.CTkFont(size=11)).pack(fill="x", pady=(6, 0))
        self._detail_identity = ctk.CTkLabel(body, text="", anchor="w", justify="left",
                                             wraplength=280)
        self._detail_identity.pack(fill="x")

        row("Ghi chú", "note", height=60)

        # Cac truong phu tu file nhap (token, phone, user agent...). Truoc day
        # chung nam trong Account.extra ma khong hien o dau ca.
        self._detail_extra = ctk.CTkFrame(body, fg_color="transparent")
        self._detail_extra.pack(fill="x", pady=(10, 0))

        foot = ctk.CTkFrame(self._detail, fg_color="transparent")
        foot.pack(fill="x", padx=10, pady=8)
        ctk.CTkButton(foot, text="💾 Lưu", command=self.save_detail).pack(
            side="left", fill="x", expand=True
        )
        ctk.CTkButton(foot, text="▶ Mở", width=70, fg_color="#1f6aa5",
                      command=self.open_profiles).pack(side="left", padx=(6, 0))

        self._tick_detail_2fa()

    def show_detail(self, account: Account) -> None:
        """Do thong tin cua acc vao bang ben phai va hien no ra."""
        self._detail_account = account
        self._detail_title.configure(text=account.id)

        values = {
            "id": account.id,
            "password": account.password,
            "recovery_mail": account.recovery_mail,
            "recovery_mail_password": account.recovery_mail_password,
            "recovery_mail_backup": account.recovery_mail_backup,
            "twofa": account.twofa,
            "proxy": account.get_proxy().as_text(),
            "group": account.group,
            "note": account.note,
            "cookie": account.cookie,
        }
        for key, widget in self._detail_fields.items():
            text = values.get(key, "")
            if isinstance(widget, ctk.CTkTextbox):
                widget.delete("1.0", "end")
                widget.insert("1.0", text)
            else:
                # O ID bi khoa, phai mo ra moi ghi duoc roi khoa lai.
                locked = str(widget.cget("state")) == "disabled"
                if locked:
                    widget.configure(state="normal")
                widget.delete(0, "end")
                widget.insert(0, text)
                if locked:
                    widget.configure(state="disabled")

        self._fill_extra(account)
        self._detail_status.set(account.status or STATUSES[0])
        identity = account.get_identity()
        self._detail_identity.configure(
            text=identity.summary() or "chưa khớp theo proxy",
            text_color="gray75" if identity.enabled else "gray50",
        )
        self._tick_detail_2fa()

        if not self._detail_open:
            # Dat minsize cho cot moi giu duoc be ngang: grid_propagate(False)
            # mot minh khong du, khung van bi bop lai theo noi dung ben trong.
            self._table_area.grid_columnconfigure(1, minsize=DETAIL_WIDTH)
            self._detail.grid(row=0, column=1, sticky="nsew", padx=(PAD, 0))
            self._detail_open = True

    def _fill_extra(self, account: Account) -> None:
        """Liet ke cac truong phu con lai trong ``extra``, chi de xem va chep."""
        for child in self._detail_extra.winfo_children():
            child.destroy()
        items = [(k, str(v)) for k, v in sorted(account.extra.items()) if str(v).strip()]
        if not items:
            return
        ctk.CTkLabel(
            self._detail_extra, text="Trường phụ từ file nhập", anchor="w",
            text_color="gray60", font=ctk.CTkFont(size=11),
        ).pack(fill="x")
        for key, value in items:
            line = ctk.CTkFrame(self._detail_extra, fg_color="transparent")
            line.pack(fill="x", pady=(4, 0))
            ctk.CTkLabel(line, text=key, anchor="w", width=90,
                         text_color="gray60", font=ctk.CTkFont(size=11)).pack(side="left")
            entry = ctk.CTkEntry(line)
            entry.insert(0, value)
            entry.configure(state="readonly")
            entry.pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                line, text="⧉", width=26,
                fg_color="transparent", text_color="gray60", hover_color="gray30",
                command=lambda v=value: self._copy_text(v),
            ).pack(side="left")

    #: Cac o co the chen vao mau copy: (khoa, ten hien ra).
    COPY_PLACEHOLDERS = (
        ("id", "ID acc"),
        ("password", "Mật khẩu"),
        ("twofa", "2FA secret"),
        ("twofa_code", "Mã 2FA hiện tại"),
        ("cookie", "Cookie"),
        ("proxy", "Proxy"),
        ("proxy_host", "Proxy host"),
        ("proxy_port", "Proxy port"),
        ("proxy_user", "Proxy user"),
        ("proxy_pass", "Proxy pass"),
        ("recovery_mail", "Email khôi phục"),
        ("recovery_mail_password", "Pass email KP"),
        ("recovery_mail_backup", "Email KP của email KP"),
        ("group", "Nhóm"),
        ("status", "Trạng thái"),
        ("note", "Ghi chú"),
        ("timezone", "Múi giờ"),
        ("language", "Ngôn ngữ"),
        ("folder", "Tên thư mục"),
        ("path", "Đường dẫn profile"),
    )

    def _copy_values(self, account: Account) -> dict:
        """Gia tri cua mot acc dung cho mau copy."""
        proxy = account.get_proxy()
        identity = account.get_identity()
        try:
            code = totp.generate(account.twofa) if account.twofa else ""
        except Exception:
            code = ""
        values = {
            "id": account.id,
            "password": account.password,
            "twofa": account.twofa,
            "twofa_code": code,
            "cookie": account.cookie,
            "proxy": proxy.as_text(),
            "proxy_host": proxy.host,
            "proxy_port": str(proxy.port or ""),
            "proxy_user": proxy.username,
            "proxy_pass": proxy.password,
            "recovery_mail": account.recovery_mail,
            "recovery_mail_password": account.recovery_mail_password,
            "recovery_mail_backup": account.recovery_mail_backup,
            "group": account.group,
            "status": account.status,
            "note": (account.note or "").replace("\n", " "),
            "timezone": identity.timezone,
            "language": (identity.accept_languages or "").split(",")[0].strip(),
            "folder": account.folder,
            "path": self.manager.app_dir(account),
        }
        # Cac truong phu tu file nhap (token, phone...) cung dung duoc trong mau.
        for key, value in account.extra.items():
            values.setdefault(key, str(value))
        return values

    def _render_template(self, template: str, account: Account) -> str:
        """Thay cac o {..} trong mau bang gia tri cua acc.

        O khong biet ten thi de trong chu khong nem loi, de nguoi dung go dang do
        van thay xem truoc chu khong bi bao loi lien tuc.
        """
        class _Blank(dict):
            def __missing__(self, key):
                return ""

        return template.format_map(_Blank(self._copy_values(account)))

    def copy_custom(self) -> None:
        """Copy hang loat theo dinh dang nguoi dung tu dat."""
        selected = self._require_selection()
        if not selected:
            return
        template = CopyCustomDialog(
            self, selected, self.settings.copy_template,
            self._render_template, self.COPY_PLACEHOLDERS,
        ).show()
        if not template:
            return

        self.settings.copy_template = template
        self.settings.save()
        lines = [self._render_template(template, a) for a in selected]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.set_status(f"Đã copy {len(lines)} dòng theo định dạng đã đặt.")

    def _copy_text(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        self.set_status("Đã copy.")

    def hide_detail(self) -> None:
        self._detail.grid_remove()
        # Tra cot ve 0, neu khong bang chinh se chua mot khoang trong 340px.
        self._table_area.grid_columnconfigure(1, minsize=0)
        self._detail_open = False
        self._detail_account = None

    def toggle_detail(self) -> None:
        if self._detail_open:
            self.hide_detail()
            return
        chosen = self._selected_accounts()
        if chosen:
            self.show_detail(chosen[0])

    def _on_row_selected(self, _event=None) -> None:
        """Bam mot dong thi do thong tin sang bang ben phai."""
        chosen = self._selected_accounts()
        if len(chosen) == 1:
            self.show_detail(chosen[0])
        elif self._detail_open:
            # Chon nhieu dong thi khong biet hien acc nao.
            self._detail_title.configure(text=f"{len(chosen)} acc đang chọn")
            self._detail_account = None

    def _copy_detail(self, key: str) -> None:
        widget = self._detail_fields.get(key)
        if widget is None:
            return
        text = (widget.get("1.0", "end") if isinstance(widget, ctk.CTkTextbox)
                else widget.get()).strip()
        if not text:
            self.set_status("Ô này đang trống.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.set_status(f"Đã copy {key}.")

    def _tick_detail_2fa(self) -> None:
        if not self.winfo_exists():
            return
        secret = self._detail_fields["twofa"].get().strip() if self._detail_fields else ""
        if secret:
            try:
                self._detail_2fa.configure(
                    text=f"Mã hiện tại: {totp.generate(secret)}  ({totp.seconds_remaining()}s)"
                         "  · bấm để copy"
                )
            except Exception:
                self._detail_2fa.configure(text="secret không hợp lệ")
        else:
            self._detail_2fa.configure(text="")
        self.after(1000, self._tick_detail_2fa)

    def _copy_ma_2fa(self) -> None:
        """Copy 6 chu so ma 2FA (tinh lai ngay luc bam, khong lay chu dang hien da cu)."""
        secret = self._detail_fields["twofa"].get().strip() if self._detail_fields else ""
        try:
            ma = totp.generate(secret) if secret else ""
        except Exception:  # noqa: BLE001 - secret dang go do
            ma = ""
        if not ma:
            self.set_status("Chưa có secret 2FA hợp lệ.")
            return
        self.clipboard_clear()
        self.clipboard_append(ma)
        self.set_status(f"Đã copy mã 2FA (còn {totp.seconds_remaining()}s).")

    def save_detail(self) -> None:
        """Ghi lai thay doi tu bang ben phai."""
        account = self._detail_account
        if account is None:
            messagebox.showinfo("Lưu", "Chọn đúng một acc rồi hãy lưu.", parent=self)
            return

        text = lambda k: (
            self._detail_fields[k].get("1.0", "end")
            if isinstance(self._detail_fields[k], ctk.CTkTextbox)
            else self._detail_fields[k].get()
        ).strip()

        try:
            proxy = Proxy() if not text("proxy") else proxy_module.parse(text("proxy"))
        except ValueError as exc:
            messagebox.showerror("Proxy", str(exc), parent=self)
            return

        account.password = text("password")
        account.recovery_mail = text("recovery_mail")
        account.recovery_mail_password = text("recovery_mail_password")
        account.recovery_mail_backup = text("recovery_mail_backup")
        account.twofa = text("twofa")
        account.group = text("group")
        account.note = text("note")
        account.cookie = text("cookie")
        account.status = self._detail_status.get()

        if proxy != account.get_proxy():
            # Doi proxy keo theo mui gio + ngon ngu, di duong rieng cho dung.
            self._apply_proxy_change([(account, proxy)])
        else:
            self.store.save()
            self.refresh()
        self.show_detail(account)
        self.set_status(f"Đã lưu {account.id}.")

    def _make_menu(self, parent) -> tk.Menu:
        """Tao menu chuot phai va nho lai de con to mau khi doi giao dien."""
        menu = tk.Menu(parent, tearoff=0, borderwidth=0)
        self._menus.append(menu)
        return menu

    def _apply_theme(self) -> None:
        """To mau cho Treeview va menu -- hai thu khong tu doi theo customtkinter."""
        mode = self.settings.appearance if self.settings.appearance in THEMES else "light"
        colors = THEMES[mode]
        ctk.set_appearance_mode(mode)

        style = ttk.Style()
        style.configure(
            "Accounts.Treeview",
            background=colors["row_bg"],
            fieldbackground=colors["row_bg"],
            foreground=colors["row_fg"],
        )
        style.configure(
            "Accounts.Treeview.Heading",
            background=colors["head_bg"],
            foreground=colors["head_fg"],
        )
        self._apply_grid_lines(style, colors["grid"])
        style.map("Accounts.Treeview",
                  background=[("selected", colors["selected"])],
                  foreground=[("selected", "#ffffff")])
        style.map("Accounts.Treeview.Heading", background=[("active", colors["head_hover"])])

        # Mau nen dong theo SUC KHOE acc (Live/checkpoint/die/loi login/moi).
        mau_acc.cau_hinh(self.tree, mode)
        # Bang acc X/YouTube/TikTok dung tag rieng tung widget -> to lai khi doi giao dien.
        for _ten in ("x_acc_tab", "yt_acc_tab", "tt_acc_tab"):
            _tab = getattr(self, _ten, None)
            _tree = getattr(_tab, "tree", None) if _tab is not None else None
            if _tree is not None:
                mau_acc.cau_hinh(_tree, mode)

        for menu in self._menus:
            menu.configure(
                bg=colors["menu_bg"], fg=colors["menu_fg"],
                activebackground=colors["selected"], activeforeground="#ffffff",
            )

    @staticmethod
    def _build_grid_layout(style) -> None:
        """Ke bang lien mach kieu Excel: moi ranh gioi MOT net, khong phai moi o mot khung.

        Cach hay gap la boc ca o trong phan tu "border". Nhung nhu vay moi o co
        vien rieng du bon canh: hai o canh nhau thanh hai net song song cach nhau
        mot khe ho -- nhin ra mot ro cac cai hop chu khong phai cai luoi (da do
        bang anh chup: net o x=88 va x=98, ho 8 pixel o giua).

        O day chi ve HAI canh: mot vach o day o va mot vach o ben phai o. Vach
        cua o nay dong thoi la ranh gioi voi o ben canh -> ca bang lien mach.
        Vach day phai dat TRUOC vach phai de duong ke ngang chay het chieu rong o.

        Da thu ca cach dung phan tu anh (chu dong duoc do day 1 pixel) nhung Tk ve
        anh cho tung o rat cham: bang 13 cot x 17 dong mat 6 giay moi lan ve, con
        cach nay chi 0,5 giay.
        """
        # Lay phan tu vien cua theme "alt", khong phai "clam" hay "default":
        #   clam    -- net day 4 pixel, dam qua
        #   default -- net manh 2 pixel nhung ve MAU DEN, khong nghe bordercolor
        #   alt     -- net manh 2 pixel VA to dung mau minh dat -> chon cai nay
        for name in ("qlfp.hline", "qlfp.vline"):
            try:
                style.element_create(name, "from", "alt", "border")
            except tk.TclError:
                pass          # da tao o lan truoc (chi xay ra khi mo lai cua so)
        # Hai vach nam NGOAI phan dem chu: de trong phan dem thi vach bi thut vao
        # vai pixel moi ben, duong ke ngang dut mot khuc o moi ranh cot.
        style.layout("Accounts.Treeview.Cell", [
            ("qlfp.hline", {"side": "bottom", "sticky": "ew"}),
            ("qlfp.vline", {"side": "right", "sticky": "ns"}),
            ("Treedata.padding", {"sticky": "nswe", "children": [
                ("Treeitem.text", {"sticky": "nswe"}),
            ]}),
        ])

    @staticmethod
    def _apply_grid_lines(style, color: str) -> None:
        """To mau hai vach ke theo giao dien sang/toi."""
        style.configure("Accounts.Treeview.Cell", bordercolor=color,
                        lightcolor=color, darkcolor=color,
                        borderwidth=1, relief="solid", padding=(6, 0))

    def _build_statusbar(self) -> None:
        bar = ctk.CTkFrame(self, height=34, corner_radius=0)
        bar.pack(fill="x", side="bottom")
        # Nut tat het trinh duyet: de o goc duoi ben trai, luon nhin thay o ca
        # hai tab (thanh trang thai nam ngoai tab).
        # Goc duoi ben trai: cong tac "Mo cung Windows" (mac dinh BAT) — qua mo-dun mo_cung_windows.
        self.mo_cung_win_var = tk.BooleanVar(value=bool(getattr(self.settings, "mo_cung_windows", True)))
        self.mo_cung_win_switch = ctk.CTkSwitch(
            bar, text="🚀 Mở cùng Windows", variable=self.mo_cung_win_var,
            command=self._doi_mo_cung_windows, width=150)
        self.mo_cung_win_switch.pack(side="left", padx=(10, 8), pady=3)
        self.kill_button = ctk.CTkButton(
            bar, text="🛑 Tắt hết Firefox", width=150, fg_color="#a33",
            hover_color="#c44", font=ctk.CTkFont(weight="bold"),
            command=self.kill_all_browsers,
        )
        self.kill_button.pack(side="left", padx=(0, 6), pady=3)
        # Ap trang thai da luu ngay luc mo (lan dau = mac dinh bat -> dang ky khoi dong).
        self.after(300, self._ap_mo_cung_windows)
        # Tu lay ten + ngay sinh cho acc con thieu (nen; mac dinh TAT trong Cai dat).
        self.after(2500, self._tu_lay_thong_tin)
        # Follow + view video tung fanpage: xem lich (hop Thong ke view) moi phut, bat dau sau 20 giay.
        if self.thong_ke_page is not None:
            self.after(20000, self._hen_thong_ke_page)
        self.status_label = ctk.CTkLabel(bar, text="Sẵn sàng.", anchor="w")
        self.status_label.pack(side="left", padx=6, pady=4)
        self.progress = ctk.CTkProgressBar(bar, width=180, mode="indeterminate")

        # GIUA thanh duoi: nut hen gio tat may (dung place de canh giua bat ke widget hai ben).
        self._shutdown_at = None        # datetime se tat (None = chua hen)
        self.shutdown_button = ctk.CTkButton(
            bar, text="⏻ Hẹn giờ tắt máy", width=170, fg_color="#7a5",
            hover_color="#8b6", font=ctk.CTkFont(weight="bold"),
            command=self.open_shutdown_dialog)
        self.shutdown_button.place(relx=0.5, rely=0.5, anchor="center")
        self._tick_shutdown()

    def _ap_mo_cung_windows(self) -> None:
        """Dong bo khoa Run cua Windows voi cai dat (goi luc mo tool, khong hoi)."""
        from core import modun as modun_module
        bat = bool(self.mo_cung_win_var.get())
        try:
            kq = modun_module.chay("mo_cung_windows", modun_module.ngu_canh_tu(self), [], bat=bat)
            if kq.loi:
                self.set_status(f"Mở cùng Windows: {kq.loi[0][1]}")
        except Exception as exc:  # noqa: BLE001
            self.set_status(f"Mở cùng Windows: lỗi {exc}")

    def _doi_mo_cung_windows(self) -> None:
        """Nguoi dung gat cong tac goc duoi trai."""
        from core import modun as modun_module
        bat = bool(self.mo_cung_win_var.get())
        kq = modun_module.chay("mo_cung_windows", modun_module.ngu_canh_tu(self), [], bat=bat)
        if kq.loi:
            self.mo_cung_win_var.set(not bat)          # khong ghi duoc -> tra cong tac ve cu
            messagebox.showwarning("Mở cùng Windows", kq.loi[0][1], parent=self)
            return
        self.set_status("🚀 " + kq.ghi_chu)

    # ------------------------------------------------------------------ hen tat may
    def open_shutdown_dialog(self) -> None:
        """Mo hop 'Hen gio tat may' (nut o GIUA thanh duoi)."""
        from ui.shutdown_dialog import ShutdownDialog
        dang = self._shutdown_at.strftime("%H:%M") if self._shutdown_at else None
        ShutdownDialog(self, dang_hen=dang, on_changed=self._shutdown_changed)

    def _shutdown_changed(self, giay) -> None:
        """Dialog bao vua dat (giay > 0) hoac vua huy (None) -> nho gio + doi nut."""
        if giay:
            from datetime import datetime, timedelta
            self._shutdown_at = datetime.now() + timedelta(seconds=int(giay))
        else:
            self._shutdown_at = None
        self._tick_shutdown()

    def _tick_shutdown(self) -> None:
        """Moi 20s: cap nhat chu tren nut theo lich con lai (het gio thi ve mac dinh)."""
        btn = getattr(self, "shutdown_button", None)
        if btn is not None:
            from datetime import datetime
            at = self._shutdown_at
            if at and at > datetime.now():
                con = int((at - datetime.now()).total_seconds()) // 60
                btn.configure(text=f"⏻ Tắt máy {at.strftime('%H:%M')} (còn {con}′)",
                              fg_color="#a33", hover_color="#c44")
            else:
                self._shutdown_at = None
                btn.configure(text="⏻ Hẹn giờ tắt máy", fg_color="#7a5", hover_color="#8b6")
        self.after(20000, self._tick_shutdown)

    # ------------------------------------------------------------------
    # Du lieu / bang
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.root_label.configure(text=self.settings.profiles_root)

        groups = self.store.groups()
        self.group_filter.configure(values=["Tất cả nhóm", *groups])
        if self.group_filter.get() not in ("Tất cả nhóm", *groups):
            self.group_filter.set("Tất cả nhóm")

        group = self.group_filter.get()
        status = self.status_filter.get()
        self._rows = self.store.search(
            keyword=self.search_entry.get(),
            group="" if group == "Tất cả nhóm" else group,
            status="" if status == "Tất cả trạng thái" else status,
        )

        selected = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for index, account in enumerate(self._rows, start=1):
            self.tree.insert("", "end", iid=account.id, values=self._row_values(index, account),
                             tags=self._row_tags(account, index))
        for item in selected:
            if self.tree.exists(item):
                self.tree.selection_add(item)

        self.count_label.configure(text=self._count_text())

    def _paste_search(self, _event=None) -> str:
        """Dan vao o tim kiem: gop nhieu dong thanh mot danh sach ngan bang dau phay."""
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return "break"
        parts = [p.strip() for p in re.split(r"[\r\n\t;,]+", text) if p.strip()]
        gop = ", ".join(parts)
        try:
            if self.search_entry.select_present():
                self.search_entry.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.search_entry.insert("insert", gop)
        self.refresh()
        return "break"          # chan Tk dan them lan nua

    def _count_text(self) -> str:
        """Chu o goc phai: bao nhieu acc dang hien, va UID nao dan vao ma khong co."""
        base = f"{len(self._rows)}/{len(self.store)} acc"
        terms = store_module.split_terms(self.search_entry.get())
        if len(terms) < 2:
            return base
        thay = set()
        for account in self._rows:
            kho = " ".join([account.id, account.recovery_mail, account.group,
                            account.note, account.get_proxy().as_text()]).lower()
            thay.update(t for t in terms if t in kho)
        thieu = len(terms) - len(thay)
        return f"{base} · tìm {len(terms)} từ khoá" + (f", {thieu} không thấy" if thieu else "")

    def _row_values(self, index: int, account: Account) -> tuple:
        """Gia tri tung o, tra ra dung thu tu COLUMNS.

        Dung tu dien chu khong phai tuple viet tay: doi thu tu cot trong COLUMNS
        thi bang van dung, khong con canh o nay nhay sang cot kia.
        """
        show = self._show_secrets.get()
        proxy = account.get_proxy()
        installed = self.manager.is_installed(account)
        cookie_count = self._cookie_count(account)
        cells = {
            "stt": index,
            "id": account.id,
            "password": (account.password or "") if show
                        else ("•" * min(len(account.password), 10) or "—"),
            "fb_name": tt_module.ten_cua(account) or "—",
            "avatar": "đã tải" if avatar_module.co_avatar(account.id) else "chưa tải",
            "dob": tt_module.ngay_sinh_cua(account) or "—",
            "gender": tt_module.gioi_tinh_cua(account) or "—",
            "mail": account.recovery_mail or "—",
            "twofa": "có" if account.twofa else "—",
            "cookie": f"{cookie_count}" if cookie_count else "—",
            "token": self._o_token(account),
            "proxy": proxy.display(mask=not show) or "—",
            "identity": self._identity_cell(account),
            "group": account.group or "—",
            "status": self._status_cell(account),
            "pro": store_module.nhan_pro(account),
            "profile": "đã tạo" if installed else "chưa tạo",
            "running": "▶" if installed and self.manager.is_running(account) else "",
            "note": (account.note or "").replace(chr(10), " ")[:120],
        }
        return tuple(cells[key] for key, *_ in COLUMNS)

    @staticmethod
    def _status_cell(account: Account) -> str:
        """Cot "Trạng thái": viec GAN NHAT cua acc (live / checkpoint / loi proxy /
        live nhung bi han che dang bai...), kem "bao lau roi".

        Moi viec trong tool (check tuong, check proxy, dang nhap, dang bai) deu ghi
        qua core.trang_thai.ghi -> o day chi viec hien ra. Acc chua co ban ghi nao
        thi quay ve cach cu: status nhap tay / ket qua test proxy.
        """
        gan = trang_thai_module.hien(account)
        if gan:
            return gan
        if account.status and account.status != "Chưa rõ":
            return account.status
        if account.proxy_status:
            return account.proxy_status
        return account.status or "—"

    @staticmethod
    def _o_token(account: Account) -> str:
        """Cot "Token": token Graph cua acc, CHE bot (khong bao gio hien het token).

        Luu o extra["token"] (data/ gitignore). Rong = chua lay. Bam chuot phai acc >
        "Lay token" de tool tu lay, hoac sua tay.
        """
        from core import fbxoabai as _xb
        tok = str((getattr(account, "extra", None) or {}).get("token") or "").strip()
        return _xb.che_token(tok) if tok else "—"

    @staticmethod
    def _identity_cell(account: Account) -> str:
        identity = account.get_identity()
        if not identity.enabled:
            return "chưa khớp" if account.get_proxy().enabled else "—"
        language = (identity.accept_languages or "").split(",")[0].strip()
        return " · ".join(p for p in (identity.timezone, language) if p)

    def _row_tags(self, account: Account, index: int = 0) -> tuple:
        """Mau nen dong theo SUC KHOE acc (xem ui/mau_acc + core/trang_thai).

        Xanh la = Live / da dang nhap cookie · Do = checkpoint / die / vo hieu hoa ·
        Vang nhat = loi chua dang nhap duoc · Trang = acc moi chua lam gi. Acc dang
        mo trinh duyet van uu tien mau xanh duong.
        """
        installed = self.manager.is_installed(account)
        running = installed and self.manager.is_running(account)
        return mau_acc.tags(account, installed=installed, running=running)

    @staticmethod
    def _cookie_count(account: Account) -> int:
        if not account.cookie.strip():
            return 0
        try:
            return len(cookie_module.parse(account.cookie, default_domain=".facebook.com"))
        except cookie_module.CookieError:
            return 0

    def _sort_by(self, key: str) -> None:
        rows = [(self.tree.set(item, key), item) for item in self.tree.get_children("")]
        reverse = getattr(self, "_sort_reverse", {}).get(key, False)
        rows.sort(key=lambda pair: pair[0].lower(), reverse=reverse)
        for position, (_value, item) in enumerate(rows):
            self.tree.move(item, "", position)
        if not hasattr(self, "_sort_reverse"):
            self._sort_reverse = {}
        self._sort_reverse[key] = not reverse

    def _selected_accounts(self) -> list[Account]:
        ids = set(self.tree.selection())
        return [account for account in self._rows if account.id in ids]

    def _require_selection(self, single: bool = False) -> list[Account]:
        selected = self._selected_accounts()
        if not selected:
            messagebox.showinfo("Chưa chọn", "Hãy chọn ít nhất một acc trong bảng.", parent=self)
            return []
        if single and len(selected) > 1:
            messagebox.showinfo("Chọn một acc", "Chức năng này chỉ áp dụng cho một acc.", parent=self)
            return []
        return selected

    #: Bit trang thai phim bo tro trong su kien chuot cua Tk.
    SHIFT_HELD = 0x0001
    CTRL_HELD = 0x0004

    def _drag_start(self, event) -> None:
        """Ghi lai dong bam xuong lam moc cho thao tac keo chon."""
        # Bam tren tieu de cot / vung thay doi do rong -> khong phai keo chon.
        if self.tree.identify_region(event.x, event.y) in ("heading", "separator"):
            self._drag_anchor = None
            return

        # Giu Ctrl/Shift thi de Treeview tu xu ly (cong don / chon khoang).
        # Khong nhuong thi chi can nhich chuot 1px la _drag_select ghi de len
        # lua chon vua cong don, coi nhu Ctrl+click khong dung duoc.
        if event.state & (self.SHIFT_HELD | self.CTRL_HELD):
            self._drag_anchor = None
            return

        self._drag_anchor = self.tree.identify_row(event.y)

    def _drag_select(self, event) -> None:
        """Keo chuot: chon tat ca dong tu moc toi dong duoi con tro."""
        if not self._drag_anchor:
            return
        current = self.tree.identify_row(event.y)
        if not current:
            return
        items = self.tree.get_children("")
        try:
            lo, hi = sorted((items.index(self._drag_anchor), items.index(current)))
        except ValueError:
            return
        self.tree.selection_set(items[lo:hi + 1])
        # Keo toi bien tren/duoi thi cuon theo cho chon duoc dong ngoai tam nhin.
        self.tree.see(current)

    def _apply_columns(self) -> None:
        """Dat thu tu va an/hien cot theo cai dat.

        Dung displaycolumns cua Treeview: no nhan danh sach cot theo DUNG thu tu
        hien thi, nen khong phai dung lai ca bang.
        """
        keys = [key for key, *_ in COLUMNS]
        # Chua tung chinh (column_order rong) -> THU TU MAC DINH nguoi dung chot 08/10;
        # da chinh qua "Cot hien thi" thi theo lan cuoi (settings). Cot moi them sau nay
        # chua co trong danh sach thi xep ra CUOI.
        order = [k for k in thu_tu_cot_mac_dinh(self.settings.column_order) if k in keys]
        order += [k for k in keys if k not in order]
        hidden = {k for k in (self.settings.column_hidden or []) if k in keys}

        shown = [k for k in order if k not in hidden]
        if not shown:                      # an het thi bang thanh vo dung
            shown = keys
        self.tree.configure(displaycolumns=shown)

    def choose_columns(self) -> None:
        """Cho nguoi dung chon cot nao hien va sap lai thu tu."""
        columns = [(key, title) for key, title, *_ in COLUMNS]
        # Hop chon cot mo ra theo thu tu DANG HIEN (mac dinh neu chua tung chinh).
        picked = ColumnDialog(
            self, columns, thu_tu_cot_mac_dinh(self.settings.column_order),
            self.settings.column_hidden
        ).show()
        if picked is None:
            return
        self.settings.column_order, self.settings.column_hidden = picked
        self.settings.save()
        self._apply_columns()
        self.set_status(
            f"Đang hiện {len(self.settings.column_order) - len(self.settings.column_hidden)}"
            f"/{len(COLUMNS)} cột."
        )

    def _so_luong(self) -> int:
        """So luong DUNG CHUNG (o "Luong" tren bang): dang nhap cookie, tao profile,
        bat chuyen nghiep, dang nhap web. Nguon duy nhat, kep 1..8 (ADR-015)."""
        try:
            return max(1, min(8, int(self.settings.login_threads or 5)))
        except (TypeError, ValueError):
            return 5

    def _set_login_threads(self, value: str) -> None:
        """Doi o "Luong" dung chung (so acc chay cung luc)."""
        try:
            self.settings.login_threads = max(1, min(8, int(value)))
        except ValueError:
            return
        self.settings.save()
        self.set_status(
            f"Luồng dùng chung = {self.settings.login_threads}: đăng nhập cookie / tạo profile / "
            "bật chuyên nghiệp / đăng nhập web sẽ chạy chừng đó acc cùng lúc."
        )

    def _select_all_rows(self, _event=None) -> str:
        """Ctrl+A: chon toan bo dong dang hien (theo bo loc hien tai)."""
        items = self.tree.get_children("")
        if items:
            self.tree.selection_set(items)
            self.tree.focus(items[0])
            self.set_status(f"Đã chọn {len(items)} acc.")
        return "break"

    def _popup_menu(self, event) -> None:
        item = self.tree.identify_row(event.y)
        if item and item not in self.tree.selection():
            self.tree.selection_set(item)
        if not self.tree.selection():
            return
        self._rebuild_group_menu()
        self._menu.tk_popup(event.x_root, event.y_root)

    def _rebuild_group_menu(self) -> None:
        """Dung lai menu con 'Chuyen vao nhom' theo danh sach nhom hien tai."""
        self._group_menu.delete(0, "end")
        selected = self._selected_accounts()
        current = {a.group.strip() for a in selected}

        # "Nhóm mới" + "Bỏ khỏi nhóm" ĐƯA LÊN ĐẦU (yêu cầu người dùng) — hay dùng, khỏi kéo xuống cuối.
        self._group_menu.add_command(
            label="➕ Nhóm mới...", command=self.assign_new_group
        )
        self._group_menu.add_command(
            label="✖ Bỏ khỏi nhóm", command=lambda: self.assign_group("")
        )
        if self.store.groups():
            self._group_menu.add_separator()
        for name in self.store.groups():
            # Cham danh dau nhom ma toan bo acc dang chon deu thuoc ve.
            mark = "● " if current == {name} else "○ "
            self._group_menu.add_command(
                label=mark + name,
                command=lambda n=name: self.assign_group(n),
            )

    # ------------------------------------------------------------------
    # Chay tac vu nen
    # ------------------------------------------------------------------
    def _drain_events(self) -> None:
        try:
            while True:
                callback = self._events.get_nowait()
                callback()
        except queue.Empty:
            pass
        self.after(100, self._drain_events)

    def _post(self, callback: Callable[[], None]) -> None:
        self._events.put(callback)

    def set_status(self, message: str) -> None:
        self._post(lambda: self._status_va_lich_su(message))

    # ---- LICH SU hoat dong (nut "📜 Lịch sử" tab Quan ly acc) ------------------------
    #: Giu toi da bay nhieu dong (cu nhat bi bo) — tool chay ca ngay khong phinh bo nho.
    LICH_SU_TOI_DA = 2000

    def _status_va_lich_su(self, message: str) -> None:
        """Thanh trang thai + ghi vao lich su (LUONG CHINH). Dong trung dong ngay truoc thi bo."""
        try:
            self.status_label.configure(text=message)
        except Exception:  # noqa: BLE001
            pass
        chu = str(message or "").strip()
        ls = self.__dict__.setdefault("_lich_su", [])
        if not chu or (ls and ls[-1][1] == chu):
            return
        dong = (time.strftime("%d/%m %H:%M:%S"), chu)
        ls.append(dong)
        if len(ls) > self.LICH_SU_TOI_DA:
            del ls[: len(ls) - self.LICH_SU_TOI_DA]
        box = self.__dict__.get("_lich_su_box")
        if box is not None:
            self._lich_su_chen(box, dong)

    @staticmethod
    def _lich_su_chen(box, dong) -> None:
        """Chen MOT dong len DAU khung (moi nhat tren cung, cu troi xuong)."""
        try:
            box.configure(state="normal")
            box.insert("1.0", f"{dong[0]}  {dong[1]}\n")
            box.configure(state="disabled")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ CHUYEN MAY
    def _nen_tang_chuyen_may(self) -> dict:
        """Doi tuong THAT dang chay cua ca 3 nen tang (core/chuyen_may.NenTang)."""
        from core import chuyen_may as cm
        data = os.path.dirname(self.store.path)
        ra = {"fb": cm.NenTang(self.store, self.manager, self.autoup, data)}
        for p, tab, mgr in (("x", "x_acc_tab", "autoup_x"), ("yt", "yt_acc_tab", "autoup_yt")):
            t = getattr(self, tab, None)
            if t is not None:
                ra[p] = cm.NenTang(t.store, t.manager, getattr(self, mgr, None), data)
        return ra

    def menu_chuyen_may(self) -> None:
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="📤 Xuất gói (làm ở MÁY CŨ)", command=self.xuat_chuyen_may)
        m.add_command(label="📥 Nhập gói — gộp thêm (làm ở MÁY MỚI)",
                      command=self.nhap_chuyen_may)
        b = self.chuyen_may_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _acc_dang_mo(self, nt: dict) -> list:
        ra = []
        for p, n in nt.items():
            for a in list(n.store.accounts):
                try:
                    if n.profiles.is_installed(a) and n.profiles.is_running(a):
                        ra.append((n, a))
                except Exception:
                    pass
        return ra

    def xuat_chuyen_may(self) -> None:
        from core import chuyen_may as cm
        from ui.chuyen_may_dialog import XuatGoiDialog
        nt = self._nen_tang_chuyen_may()
        so_acc = sum(len(n.store.accounts) for n in nt.values())
        so_trang = sum(len(n.autoup.jobs) for n in nt.values() if n.autoup is not None)
        so_pf = 0
        for n in nt.values():
            for a in list(n.store.accounts):
                try:
                    so_pf += bool(n.profiles.is_installed(a))
                except Exception:
                    pass
        self.set_status("Đang đếm kho video...")
        chon = XuatGoiDialog(self, so_trang, so_acc, so_pf, cm.uoc_luong_video(nt)).show()
        if not chon:
            return
        dang_mo = self._acc_dang_mo(nt) if chon["co_profile"] else []
        tat = False
        if dang_mo:
            tat = messagebox.askyesnocancel(
                "Xuất gói chuyển máy",
                f"{len(dang_mo)} acc đang MỞ trình duyệt — profile của acc đang mở không gói "
                "được (dữ liệu đăng nhập đang ghi dở).\n\nCó = TẮT các trình duyệt đó rồi gói "
                "đủ\nKhông = vẫn gói, bỏ profile các acc đang mở\nHuỷ = thôi", parent=self)
            if tat is None:
                return
        dich = filedialog.asksaveasfilename(
            parent=self, title="Lưu gói chuyển máy", defaultextension=".zip",
            initialfile=f"LVC-chuyen-may-{time.strftime('%Y%m%d-%H%M')}.zip",
            filetypes=[("Gói chuyển máy", "*.zip")])
        if not dich:
            return

        def work():
            if tat:
                for n, a in dang_mo:
                    try:
                        n.profiles.close(a, wait=8.0)
                    except Exception:
                        pass
            bc = cm.xuat_goi(dich, nt, co_profile=chon["co_profile"], co_acc=chon["co_acc"],
                             co_trang=chon["co_trang"], co_video=chon["co_video"],
                             tien_do=lambda m: self._post(
                lambda m=m: self.set_status(m)))
            mb = os.path.getsize(dich) / 1e6
            chu = (f"Đã xuất gói: {dich}\n({mb:.1f} MB)\n\n"
                   f"• {sum(bc['acc'].values())} acc · {bc['profile']} profile · "
                   f"{sum(bc['trang'].values())} trang auto đăng"
                   f" · {bc['hang_doi']} file hàng đợi nhóm\n")
            if bc["profile_bo"]:
                chu += ("\n⚠ KHÔNG gói được profile (đang mở): "
                        + ", ".join(bc["profile_bo"][:10]) + "\n")
            v = bc.get("video") or {}
            if chon["co_video"]:
                chu += (f"• Kho video: {v.get('thu_muc', 0)} thư mục, {v.get('file', 0)} file, "
                        f"{v.get('byte', 0) / 1e9:.2f} GB\n")
            else:
                chu += "\nVideo KHÔNG nằm trong gói — tự chép thư mục video sang máy mới.\n"
            if chon["co_acc"]:
                chu += "Gói chứa mật khẩu, 2FA, cookie: giữ kín, đừng gửi qua kênh công khai."
            self._post(lambda: messagebox.showinfo("Xuất gói chuyển máy", chu, parent=self))

        self._run_async(work, "Đã xuất gói chuyển máy.", ten="Xuất gói chuyển máy")

    def nhap_chuyen_may(self) -> None:
        from core import chuyen_may as cm
        from ui.chuyen_may_dialog import NhapGoiDialog
        duong = filedialog.askopenfilename(parent=self, title="Chọn gói chuyển máy",
                                           filetypes=[("Gói chuyển máy", "*.zip")])
        if not duong:
            return
        try:
            goi = cm.doc_goi(duong)
        except cm.GoiLoi as exc:
            messagebox.showerror("Nhập gói chuyển máy", str(exc), parent=self)
            return
        nt = self._nen_tang_chuyen_may()
        kh = cm.lap_ke_hoach(goi, nt)
        kq = NhapGoiDialog(
            self, goi, kh,
            lap=lambda a, t, p: cm.lap_ke_hoach(goi, nt, co_acc=a, co_trang=t, co_profile=p),
            video_mac_dinh=os.path.join(os.path.dirname(os.path.dirname(self.store.path)),
                                        "Kho video chuyen may")).show()
        if kq is None:
            return
        ban_do, kh, video_vao = kq
        can_tat = cm.acc_can_tat(goi, kh, nt)
        if can_tat:
            if not messagebox.askyesno(
                    "Nhập gói chuyển máy",
                    f"{len(can_tat)} acc sẽ bị GHI ĐÈ profile đang MỞ trình duyệt:\n"
                    + ", ".join(a.id for _p, a in can_tat[:10])
                    + "\n\nTắt các trình duyệt đó rồi nhập?\n(Không = thôi, chưa nhập gì)",
                    parent=self):
                return
        # Khoa cac acc bi ghi de: dang co viec khac dung thi khong nhap chen vao.
        khoa = [nt[p].store.get(ma) for p in cm.NEN_TANG if p in nt
                for ma in kh["acc_ghi_de"].get(p) or []]
        khoa = [a for a in khoa if a is not None]

        def work():
            for p, a in can_tat:
                try:
                    nt[p].profiles.close(a, wait=8.0)
                except Exception:
                    pass
            bc = cm.ap_dung(goi, kh, nt, ban_do, so_luong=self._so_luong(), video_vao=video_vao,
                            tien_do=lambda m: self._post(lambda m=m: self.set_status(m)))
            self._post(lambda: self._sau_nhap_chuyen_may(bc))

        self._run_async(work, "Đã nhập gói chuyển máy.", accs=khoa or None,
                        ten="Nhập gói chuyển máy")

    def _sau_nhap_chuyen_may(self, bc: dict) -> None:
        """Ve lai moi bang/tab sau khi gop, roi bao ket qua."""
        for ve in (self.refresh, self._rebuild_group_menu,
                   lambda: self.x_acc_tab.refresh(), lambda: self.yt_acc_tab.refresh(),
                   lambda: self.fanpage_tabs._ve(), lambda: self.group_tab._rebuild()):
            try:
                ve()
            except Exception:
                pass
        for ten in ("x_autoup_tab", "x_lich_tab", "yt_autoup_tab", "yt_lich_tab"):
            try:
                getattr(self, ten)._rebuild()
            except Exception:
                pass
        dong = [f"Acc thêm mới: {len(bc['acc_them'])} · ghi đè: {len(bc['acc_ghi_de'])}",
                f"Profile đặt xong: {len(bc['profile_ok'])}"]
        if bc["profile_loi"]:
            dong.append(f"⚠ Profile LỖI: {len(bc['profile_loi'])}")
            dong += [f"   {a}: {l}" for a, l in bc["profile_loi"][:10]]
        if bc.get("video"):
            dong.append(f"Kho video giải nén: {len(bc['video'])} thư mục, "
                        f"{sum(so for _c, _d, so in bc['video'])} file")
            dong += [f"   {cu}  →  {dich}" for cu, dich, _s in bc["video"][:10]]
        dong.append(f"Trang auto đăng thêm: {len(bc['trang_them'])} (đã TẮT tự động đăng)")
        dong += [f"   {nt} · {ten} (trang số {ma})" for nt, ten, ma, _f in bc["trang_them"][:15]]
        if bc["trang_bo_qua"]:
            dong.append(f"Trang bỏ qua (trùng): {len(bc['trang_bo_qua'])}")
            dong += [f"   {nt} · {ten}" for nt, ten, _l in bc["trang_bo_qua"][:10]]
        if bc["loi"]:
            dong += ["⚠ Lỗi:"] + [f"   {x}" for x in bc["loi"]]
        dong.append("\nKiểm lại thư mục video từng trang rồi bật “Bật tự động đăng”. "
                    "Nhớ TẮT các trang này ở máy cũ để không đăng trùng.")
        canh = bc["profile_loi"] or bc["loi"]
        (messagebox.showwarning if canh else messagebox.showinfo)(
            "Nhập gói chuyển máy", "\n".join(dong), parent=self)

    def toggle_lich_su(self) -> None:
        """Bat/tat khung lich su o 1/4 goc duoi ben phai cua so tool."""
        khung = self.__dict__.get("_lich_su_khung")
        if khung is not None:
            self._dong_lich_su()
            return
        khung = ctk.CTkFrame(self, border_width=2, border_color=("gray55", "gray35"))
        khung.place(relx=0.5, rely=0.5, relwidth=0.5, relheight=0.5)
        khung.lift()
        dau = ctk.CTkFrame(khung, fg_color="transparent")
        dau.pack(fill="x", padx=6, pady=(6, 2))
        ctk.CTkLabel(dau, text="📜 Lịch sử hoạt động (mới nhất ở trên)",
                     font=ctk.CTkFont(weight="bold")).pack(side="left", padx=4)
        ctk.CTkButton(dau, text="✕ Đóng", width=70, fg_color="gray40",
                      command=self._dong_lich_su).pack(side="right", padx=2)
        ctk.CTkButton(dau, text="🗑 Xoá", width=70, fg_color="gray40",
                      command=self._xoa_lich_su).pack(side="right", padx=2)
        ctk.CTkButton(dau, text="📋 Copy", width=70, fg_color="gray40",
                      command=self._copy_lich_su).pack(side="right", padx=2)
        box = ctk.CTkTextbox(khung, wrap="word")
        box.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        noi = "".join(f"{t}  {m}\n" for t, m in reversed(self.__dict__.get("_lich_su", [])))
        box.insert("1.0", noi or "(chưa có hoạt động nào)\n")
        box.configure(state="disabled")
        self._lich_su_khung, self._lich_su_box = khung, box

    def _dong_lich_su(self) -> None:
        khung = self.__dict__.pop("_lich_su_khung", None)
        self.__dict__.pop("_lich_su_box", None)
        if khung is not None:
            khung.destroy()

    def _xoa_lich_su(self) -> None:
        self.__dict__["_lich_su"] = []
        box = self.__dict__.get("_lich_su_box")
        if box is not None:
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.configure(state="disabled")

    def _copy_lich_su(self) -> None:
        chu = "\n".join(f"{t}  {m}" for t, m in reversed(self.__dict__.get("_lich_su", [])))
        try:
            self.clipboard_clear()
            self.clipboard_append(chu)
            self.set_status(f"Đã copy {len(self.__dict__.get('_lich_su', []))} dòng lịch sử.")
        except Exception:  # noqa: BLE001
            pass

    def _run_async(self, work: Callable[[], None], done_message: str = "Xong.",
                   accs: Optional[list] = None, ten: str = "") -> None:
        """Chay ``work`` o luong nen, KHOA theo tung acc.

        ``accs``: danh sach id acc (hoac Account) tac vu se dung. Chi chan khi CO
        acc dang ban trong tac vu khac -> bao ro acc nao, con lai cho chay song
        song. ``accs=None`` = tac vu khong dung profile (vd test proxy) -> luon
        chay, khong khoa acc nao.
        """
        # work co nhan tham so? work(accs) = tac vu batch -> chay tren acc RANH, bo
        # acc ban. work() = tac vu don/toan cuc -> chan khi trung bat ky acc nao.
        nhan_acc = False
        try:
            nhan_acc = len(inspect.signature(work).parameters) >= 1
        except (TypeError, ValueError):
            nhan_acc = False
        acc_objs = list(accs or [])
        ids = {getattr(a, "id", a) for a in acc_objs}

        def _ten(tap):
            xs = sorted(str(x) for x in tap)
            return ", ".join(xs[:6]) + (f" (+{len(xs) - 6})" if len(xs) > 6 else "")

        bao_ban = None
        ten_tv = (ten or getattr(work, "ten_tac_vu", "") or done_message
                  or getattr(work, "__name__", "") or "tác vụ").strip()

        with self._busy_lock:
            ban = ids & self._busy_accs
            mo_ta_ban = self._mo_ta_acc_ban(ban) if ban else ""
            if ban:
                ranh = ids - ban
                if nhan_acc and ranh:
                    # Chay tren acc RANH, bo acc dang ban (bao cho nguoi dung biet).
                    run_ids = ranh
                    run_objs = [a for a in acc_objs if getattr(a, "id", a) in ranh]
                    self._post(lambda t=_ten(ban), n=len(run_ids), b=len(ban): messagebox.showinfo(
                        "Bỏ qua acc đang bận",
                        f"{b} acc đang chạy tác vụ khác nên bỏ qua: {t}.\n\n"
                        f"Vẫn chạy trên {n} acc còn lại.",
                        parent=self))
                else:
                    # Het acc ranh, hoac tac vu don/toan cuc -> chan; neu tac vu giu acc da qua
                    # lau (nhieu kha nang TREO) thi cho nguoi dung GIAI PHONG roi chay luon.
                    bao_ban = (set(ban), mo_ta_ban, self._acc_giu_lau(ban))
            else:
                run_ids = ids
                run_objs = acc_objs
            if bao_ban is None:
                self._busy_accs |= run_ids
                tk = object()
                for i in run_ids:
                    self._busy_info[i] = {"ten": ten_tv, "luc": time.time(), "tk": tk}
                self._task_count += 1
                if self._task_count == 1:
                    self.progress.pack(side="right", padx=12)
                    self.progress.start()

        if bao_ban is not None:
            # Bao NGOAI khoa (hop thoai co the chay lai _run_async -> khong duoc giu _busy_lock).
            self._post(lambda b=bao_ban: self._bao_acc_ban(b[0], b[1], b[2], work, done_message,
                                                           accs, ten))
            return

        def runner():
            try:
                work(run_objs) if nhan_acc else work()
                if done_message:      # rong = giu thong bao do work tu dat (vd KetQua.tom_tat)
                    self.set_status(done_message)
            except Exception as exc:  # loi cua tac vu nen phai hien ra cho nguoi dung
                message = str(exc)
                self.set_status(f"Lỗi: {message}")
                self._post(lambda: messagebox.showerror("Lỗi", message, parent=self))
            finally:
                self._post(lambda: self._finish_async(run_ids, tk=tk))

        threading.Thread(target=runner, daemon=True).start()

    #: Tác vụ giữ acc quá chừng này giây thì coi là CÓ THỂ TREO -> cho người dùng giải phóng.
    BAN_LAU_GIAY = 180

    def _mo_ta_acc_ban(self, ban) -> str:
        """'61581… — Đăng nhập web, từ 15:02 (12 phút)' mỗi acc một dòng (gọi khi đang giữ _busy_lock)."""
        dong = []
        bay_gio = time.time()
        for i in sorted(str(x) for x in ban)[:8]:
            info = self._busy_info.get(i) or self._busy_info.get(int(i) if i.isdigit() else i) or {}
            if info:
                phut = int((bay_gio - info["luc"]) // 60)
                tu = time.strftime("%H:%M", time.localtime(info["luc"]))
                dong.append(f"• {i} — {info['ten']}, từ {tu} ({phut} phút)")
            else:
                dong.append(f"• {i}")
        if len(ban) > 8:
            dong.append(f"• … và {len(ban) - 8} acc nữa")
        return "\n".join(dong)

    def _acc_giu_lau(self, ban) -> bool:
        """Có acc nào bị giữ quá BAN_LAU_GIAY (gọi khi đang giữ _busy_lock)."""
        bay_gio = time.time()
        return any(bay_gio - (self._busy_info.get(i) or {}).get("luc", bay_gio) >= self.BAN_LAU_GIAY
                   for i in ban)

    def giai_phong_acc(self, ids) -> int:
        """Nhả khoá acc bị tác vụ treo giữ (người dùng chọn). Tác vụ cũ xong muộn cũng không nhả
        nhầm khoá mới (so mã tác vụ). Trả số acc đã nhả."""
        ids = {getattr(a, "id", a) for a in ids}
        with self._busy_lock:
            nha = ids & self._busy_accs
            for i in nha:
                self._busy_info.pop(i, None)
            self._busy_accs -= nha
        return len(nha)

    def _bao_acc_ban(self, ban, mo_ta, lau, work, done_message, accs, ten) -> None:
        """Báo acc đang bận VIỆC GÌ + từ bao giờ; giữ quá lâu thì hỏi giải phóng rồi chạy luôn."""
        dau = "Các acc này đang chạy tác vụ khác:\n" + mo_ta + "\n\n"
        if not lau:
            messagebox.showinfo("Acc đang bận", dau + "Chờ tác vụ đó xong rồi thao tác lại — acc không "
                                "bận vẫn dùng được bình thường.", parent=self)
            return
        dang_mo = []
        for i in ban:
            try:
                a = self.store.get(str(i))
                if a is not None and self.manager.is_running(a):
                    dang_mo.append(a.id)
            except Exception:  # noqa: BLE001
                pass
        canh = ("Trình duyệt của acc này vẫn đang mở — nếu tác vụ cũ còn chạy thật, hai việc có thể "
                "giẫm lên nhau." if dang_mo else
                "Trình duyệt của acc không mở — gần như chắc tác vụ cũ đã TREO.")
        if messagebox.askyesno("Acc đang bận", dau + canh + "\n\nGiải phóng acc rồi chạy lệnh vừa bấm luôn?",
                               parent=self):
            n = self.giai_phong_acc(ban)
            self.set_status(f"Đã giải phóng {n} acc bị tác vụ cũ giữ.")
            self._run_async(work, done_message, accs=accs, ten=ten)

    def _finish_async(self, ids: Optional[set] = None, tk: object = None) -> None:
        with self._busy_lock:
            if ids:
                if tk is not None:
                    ids = {i for i in ids if (self._busy_info.get(i) or {}).get("tk") is tk}
                for i in ids:
                    self._busy_info.pop(i, None)
                self._busy_accs -= ids
            self._task_count = max(0, self._task_count - 1)
            het = self._task_count == 0
        if het:
            self.progress.stop()
            self.progress.pack_forget()
        self.refresh()

    # ------------------------------------------------------------------
    # Dieu khien MO-DUN (ADR-028): tool goi dung mo-dun theo ma khi nguoi dung bam lenh
    # ------------------------------------------------------------------
    def goi_modun(self, ma: str, accs: list, *, done_message: str = "",
                  so_luong: Optional[int] = None, tieu_de: str = "", khoa: bool = True,
                  tu_tao_profile: bool = False, sau: Optional[Callable] = None, **tham_so) -> None:
        """Chay mo-dun ``ma`` (core/modun) tren ``accs`` o luong nen, khoa per-acc.

        Dung NguCanh tu App (manager/store/settings, log=set_status, post=_post, so_luong
        = o "Luong" tru khi truyen), goi ``modun.chay``; KetQua -> thanh trang thai, luu store,
        ve lai bang; co loi tung acc -> hop thoai tom tat. Lenh menu chi con 1 dong goi ham nay.
        ``khoa=False``: tac vu khong dung profile (vd test proxy) -> khong khoa acc, chay song song
        voi moi thu (nhung mo-dun van nhan du ``accs``).

        ``sau(kq)``: goi o luong nen khi mo-dun chay xong (vd ghi ket qua vao nhat ky tung trang).

        ``tu_tao_profile=True``: acc CHUA co profile -> tu tao (mo-dun tao_profile) TRUOC khi
        chay mo-dun chinh (yeu cau nguoi dung 2026-09-17). Danh cho cac mo-dun tu loc acc theo
        is_installed / lam viec voi profile truoc khi mo (cookie/web/pro/mo profile); tao khong
        duoc thi bao loi acc do, cac acc con lai van chay.
        """
        from core import modun as modun_module
        m = modun_module.lay(ma)
        ten = tieu_de or m.ten
        nc = modun_module.ngu_canh_tu(self, so_luong=so_luong)

        def work(accs_chay):
            if not khoa:
                accs_chay = list(accs)      # khong khoa -> _run_async khong dua acc, tu lay du
            loi_tao: list = []
            if tu_tao_profile:
                thieu = [a for a in accs_chay if not self.manager.is_installed(a)]
                if thieu:
                    self.set_status(f"{ten}: tạo profile cho {len(thieu)} acc chưa có...")
                    kq_tao = modun_module.chay("tao_profile", nc, thieu)
                    self._post(self.refresh)
                    loi_tao = list(kq_tao.loi)          # acc tao profile khong duoc
                    van_thieu = {i for i, _ in loi_tao}
                    accs_chay = [a for a in accs_chay if a.id not in van_thieu]
                    if not accs_chay:
                        self.set_status(f"{ten}: không tạo được profile nào.")
                        if loi_tao:
                            dong = [f"{i}: {ly}" for i, ly in loi_tao[:12]]
                            self._post(lambda: messagebox.showwarning(
                                ten, "Không tạo được profile cho acc:\n" + "\n".join(dong),
                                parent=self))
                        return
            kq = modun_module.chay(ma, nc, accs_chay, **tham_so)
            if sau is not None:
                sau(kq)
            for i, ly in loi_tao:
                kq.them_loi(i, f"tạo profile lỗi: {ly}")
            try:
                self.store.save()
            except Exception:  # noqa: BLE001
                pass
            self._post(self.refresh)
            self.set_status(f"{ten}: {kq.tom_tat()}")
            if kq.loi:
                dong = [f"{i}: {ly}" for i, ly in kq.loi[:12]]
                them = f"\n... (+{len(kq.loi) - 12})" if len(kq.loi) > 12 else ""
                self._post(lambda: messagebox.showwarning(
                    ten,
                    f"Xong {kq.so_ok}/{kq.so_ok + kq.so_loi} acc"
                    + (f" — {kq.ghi_chu}" if kq.ghi_chu else "") + ".\n\nChưa xong / lỗi:\n"
                    + "\n".join(dong) + them,
                    parent=self))

        work.ten_tac_vu = ten        # _run_async ghi vao so "acc dang ban viec gi"
        self._run_async(work, done_message, accs=accs if khoa else None)

    # ---- Menu Mo-dun sinh tu registry ----------------------------------------
    #: Ten nhom hien tren menu (ma nhom -> nhan).
    TEN_NHOM = {"acc": "👤 Acc", "proxy": "🌐 Proxy", "fanpage": "🏗 Fanpage",
                "dang_bai": "📤 Đăng bài", "khac": "🧰 Khác"}
    #: Mo-dun can NHAP THAM SO / co luong rieng -> uy quyen cho lenh/tab UI da co (thu thap tham so
    #: roi moi goi_modun). Khong co trong day -> chay thang tren acc dang chon (co hoi xac nhan).
    def _uy_quyen_modun(self) -> dict:
        def tab(ten: str) -> None:
            try:
                self.tabs.set(ten)       # tab bi an (Nhắn tin AI / Tạo fanpage) -> bo qua
            except Exception:            # noqa: BLE001
                pass
        return {
            "dang_nhap_cookie": self.relogin_cookie, "dang_nhap_web": self.login_web_selected,
            "tao_profile": self.create_profiles, "check_tuong": self.check_walls,
            "bat_chuyen_nghiep": self.enable_professional_selected,
            "kiem_nhan_ai": lambda: self.mo_tab_fanpage("🌐 Công khai"),   # chuột phải trang trong tab
            "mo_profile": self.open_profiles, "dong_profile": self.close_profiles,
            "xoa_acc": self.delete_accounts, "doi_proxy": self.change_proxy,
            "check_proxy": self.check_proxies, "khop_mui_gio": self.match_identities,
            "bo_khop_mui_gio": self.clear_identities, "xoa_cache": self.clear_cache,
            "extension": self.install_extension,
            "doi_user_agent": None,                         # cascade category rieng (ben duoi)
            "tao_fanpage_acc": lambda: tab("🏗 Tạo fanpage"), "tao_fanpage_bm": lambda: tab("🏗 Tạo fanpage"),
            "add_page_bm": lambda: tab("🏗 Tạo fanpage"), "tao_bm": lambda: tab("🏗 Tạo fanpage"),
            "dang_fanpage_tu_dong": lambda: self.mo_tab_fanpage("🌐 Công khai"),
            "dang_nhom_tu_dong": lambda: self.mo_tab_nhom(NHOM_CON_DANG),
            "quet_bai": lambda: self.mo_tab_nhom(NHOM_CON_QUET), "nhan_tin_ai": lambda: tab("💬 Nhắn tin AI"),
            "tuong_tac": lambda: self.mo_tab_tuong_tac(TT_CON_FB),
            "tuong_tac_x": lambda: self.mo_tab_tuong_tac(TT_CON_X),
            "dang_lai_x": lambda: self.mo_tab_tuong_tac(TT_CON_X),
            "kich_ban_x": lambda: self.mo_tab_tuong_tac(TT_CON_X),
            "doi_ten_file": lambda: tab("✏️ Đổi tên file"),
            "xoa_bai": lambda: tab("🗑 Xoá bài viết"),
            "mo_cung_windows": self._gat_mo_cung_windows,   # cong tac goc duoi trai
            # Ba mo-dun them sau (05/10) chua duoc dinh tuyen -> menu "Mo-dun" chay generic,
            # mat hop thoai hoi/xac nhan cua lenh chuot phai tuong ung (md14 bat, 08/10).
            "lay_cookie": self.save_cookie_from_profile,
            "lay_thong_tin": self.lay_thong_tin_selected,
            "lay_token": self.lay_token_selected, "xoa_profile": self.delete_profiles,
        }

    def mo_tab_tuong_tac(self, con: str = TT_CON_FB) -> None:
        """Mo tab "Tuong tac" roi chon dung TAB CON (Facebook / X.com)."""
        try:
            self.tabs.set("🤝 Tương tác")
        except Exception:  # noqa: BLE001
            pass
        try:
            self.tuong_tac_tabs.set(con)
        except Exception:  # noqa: BLE001
            pass

    def mo_tab_nhom(self, con: str = NHOM_CON_DANG) -> None:
        """Mo tab "Auto dang nhom" roi chon dung TAB CON (Dang nhom / Quet bai)."""
        try:
            self.tabs.set(NHOM_TAB)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.group_tabs.set(con)
        except Exception:  # noqa: BLE001
            pass

    def mo_tab_fanpage(self, con: str = "🌐 Công khai") -> None:
        """Mo tab "Auto dang fanpage" roi chon dung TAB CON (Cong khai / Dat lich)."""
        self.tabs.set("🎬 Auto đăng fanpage")
        try:
            self.fanpage_tabs.set(con)
        except Exception:  # noqa: BLE001
            pass

    def _gat_mo_cung_windows(self) -> None:
        """Muc menu Mo-dun -> dao cong tac 'Mo cung Windows' roi ap."""
        self.mo_cung_win_var.set(not self.mo_cung_win_var.get())
        self._doi_mo_cung_windows()

    def _menu_modun(self, parent) -> tk.Menu:
        """Dung menu Mo-dun TU registry: cascade theo nhom, moi mo-dun 1 muc. Khong hardcode ma."""
        from core import modun as modun_module
        from core import useragent
        root = self._make_menu(parent)
        uy = self._uy_quyen_modun()
        for nhom in modun_module.NHOM:
            ds = modun_module.danh_sach(nhom)
            if not ds:
                continue
            sub = self._make_menu(root)
            for m in ds:
                if m.ma == "doi_user_agent":
                    ua = self._make_menu(sub)
                    for ten in useragent.cac_loai():
                        ua.add_command(label=ten, command=lambda l=ten: self.change_user_agent(l))
                    ua.add_command(label="Xoá User Agent", command=lambda: self.change_user_agent(""))
                    sub.add_cascade(label=m.ten, menu=ua)
                    continue
                lenh = uy.get(m.ma, "generic")
                if lenh == "generic":
                    sub.add_command(label=m.ten, command=lambda ma=m.ma: self.chay_modun_tren_chon(ma))
                elif lenh is not None:
                    sub.add_command(label=m.ten, command=lenh)
            root.add_cascade(label=self.TEN_NHOM.get(nhom, nhom), menu=sub)
        return root

    def chay_modun_tren_chon(self, ma: str) -> None:
        """Chay mo-dun KHONG can tham so tren cac acc dang chon (hoi xac nhan truoc)."""
        from core import modun as modun_module
        selected = self._require_selection()
        if not selected:
            return
        m = modun_module.lay(ma)
        if not messagebox.askyesno(m.ten, f"{m.ten} cho {len(selected)} acc?"
                                   + (f"\n\n{m.mo_ta}" if m.mo_ta else ""), parent=self):
            return
        self.goi_modun(ma, selected, tieu_de=m.ten)

    def _schedule_running_check(self) -> None:
        self.after(4000, self._running_check)

    def _running_check(self) -> None:
        # Cap nhat cot '▶' luon luon (khong con khoa toan tool) — nhieu tac vu co
        # the dang chay tren cac acc khac nhau, van muon thay acc nao dang mo.
        for index, account in enumerate(self._rows, start=1):
            if self.tree.exists(account.id):
                self.tree.item(account.id, tags=self._row_tags(account, index))
                self.tree.set(account.id, "running",
                              "▶" if self.manager.is_installed(account) and self.manager.is_running(account) else "")
        try:
            self._tu_thong_tin_khi_mo()
        except Exception:  # noqa: BLE001 — viec phu, khong duoc lam chet nhip giao dien
            pass
        self._tu_xep_cua_so()
        self._tu_an_cua_so()           # SAU khi xep: vi tri "cu" de tra ve = vi tri da xep
        self._giu_cua_so_duc()         # chong phan mem ngoai ep cua so trong suot (alpha < 255)
        self._schedule_running_check()

    def _giu_cua_so_duc(self) -> None:
        # Tool KHONG tu dat do trong suot. Neu mot tien ich ngoai (phim tat chinh
        # trong suot...) ep WS_EX_LAYERED alpha < 255 len cua so chinh -> tra ve duc 100%.
        if sys.platform != "win32":
            return
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = u.GetAncestor(self.winfo_id(), 2)  # GA_ROOT
            if not hwnd:
                return
            ex = u.GetWindowLongW(hwnd, -20)           # GWL_EXSTYLE
            if not (ex & 0x00080000):                  # WS_EX_LAYERED
                return
            key = ctypes.c_uint(0)
            alpha = ctypes.c_ubyte(0)
            flags = ctypes.c_uint(0)
            if u.GetLayeredWindowAttributes(hwnd, ctypes.byref(key),
                                            ctypes.byref(alpha), ctypes.byref(flags)):
                # chi can thiep khi dang bi lam mo bang alpha
                if (flags.value & 0x2) and alpha.value < 255:   # LWA_ALPHA
                    u.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)
        except Exception:
            pass

    def _goc_profile(self) -> list:
        """Thu muc profile cua ca 3 kho acc (Facebook / X / YouTube) de loc firefox CUA TOOL."""
        goc = [getattr(self.settings, "profiles_root", "") or ""]
        for ten in ("x_acc_tab", "yt_acc_tab"):
            tab = getattr(self, ten, None)
            mgr = getattr(tab, "manager", None)
            r = getattr(getattr(mgr, "settings", None), "profiles_root", "")
            if r:
                goc.append(r)
        return [g for g in goc if g]

    def _thanh_an(self, cha, nhom: str):
        """Thanh mong tren cung cua mot tab, chua cong tac "🙈 Ẩn trình duyệt" cua tab do."""
        from .an_trinh_duyet import CongTacAn
        thanh = ctk.CTkFrame(cha, fg_color="transparent")
        thanh.pack(fill="x", padx=8, pady=(4, 0))
        ct = CongTacAn(thanh, self, nhom)
        ct.pack(side="left")
        ctk.CTkLabel(thanh, text="· dời trình duyệt của tab này sang trái màn hình, chừa 1 cm",
                     text_color="gray60").pack(side="left", padx=8)
        return ct

    def _tu_an_cua_so(self) -> None:
        """An / tra trinh duyet theo cong tac tung tab (core.an_cua_so). Khong duoc lam chet
        vong giao dien."""
        try:
            from core import an_cua_so as _an
            if getattr(self, "_an", None) is None:
                self._an = _an.bo_chung()          # dung chung voi luong canh nhanh
            kq = self._an.quet(getattr(self.settings, "an_trinh_duyet", None))
            if kq["an"] or kq["hien"]:
                self.set_status(f"Ẩn trình duyệt: dời {len(kq['an'])} cửa sổ, "
                                f"trả lại {len(kq['hien'])} cửa sổ")
        except Exception:  # noqa: BLE001
            pass

    def _tu_xep_cua_so(self) -> None:
        """Cai dat chon "Xếp lớp 3 cột" -> cua so Firefox MOI cua tool duoc xep vao 3 cot co dinh."""
        from core import cuaso as _cs
        if getattr(self.settings, "kieu_cua_so", _cs.KIEU_BINH_THUONG) != _cs.KIEU_BA_COT:
            return
        try:
            from core import sapxep as _sx
            if getattr(self, "_xep", None) is None:
                self._xep = _sx.SapXepCuaSo()
            hwnds = _sx.cua_so_cua_tool(self._goc_profile())
            da = self._xep.quet(hwnds)
            if da:
                self.set_status(f"Đã xếp {len(da)} cửa sổ trình duyệt vào 3 cột")
        except Exception:  # noqa: BLE001  (sap xep hong KHONG duoc lam chet vong lap giao dien)
            pass

    # ------------------------------------------------------------------
    # Hanh dong
    # ------------------------------------------------------------------
    def add_account(self) -> None:
        account = AccountDialog(self, groups=self.store.groups()).show()
        if not account:
            return
        try:
            self.store.add(account)
        except ValueError as exc:
            messagebox.showerror("Không thêm được", str(exc), parent=self)
            return
        self.refresh()
        self.set_status(f"Đã thêm acc {account.id}.")

    def edit_account(self) -> None:
        selected = self._require_selection(single=True)
        if not selected:
            return
        original = selected[0]
        edited = AccountDialog(self, account=original, groups=self.store.groups()).show()
        if not edited:
            return
        try:
            self.store.update(original.id, edited)
        except ValueError as exc:
            messagebox.showerror("Không lưu được", str(exc), parent=self)
            return
        if edited.proxy != original.proxy:
            # Proxy doi thi di duong rieng de con ap dung duoc cho trinh duyet dang mo.
            self._apply_proxy_change([(edited, edited.get_proxy())])
        elif self.manager.is_installed(edited):
            try:
                self.manager.configure(edited)
            except ProfileError:
                pass
        self.refresh()
        self.set_status(f"Đã lưu acc {edited.id}.")

    # ---- nhom ---------------------------------------------------------
    def manage_groups(self) -> None:
        if GroupManagerDialog(self, self.store).show():
            self.refresh()
            self.set_status("Đã cập nhật danh sách nhóm.")

    def assign_group(self, name: str) -> None:
        """Chuyen cac acc dang chon sang nhom ``name``; rong = bo khoi nhom."""
        selected = self._require_selection()
        if not selected:
            return
        moved = self.store.assign_group([a.id for a in selected], name)
        self.refresh()
        if not name:
            self.set_status(f"Đã bỏ {moved} acc khỏi nhóm.")
        elif moved:
            self.set_status(f"Đã chuyển {moved} acc vào nhóm “{name}”.")
        else:
            self.set_status(f"Các acc đã chọn vốn đã ở nhóm “{name}”.")

    def assign_new_group(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        name = SimplePromptDialog(
            self,
            "Nhóm mới",
            f"Tên nhóm mới cho {len(selected)} acc đang chọn:",
        ).show()
        if name:
            self.assign_group(name)

    #: Ten hien thi cua tung truong, dung trong loi bao sau khi sua.
    FIELD_LABELS = {
        "password": "mật khẩu",
        "twofa": "mã 2FA",
        "recovery_mail": "email khôi phục",
        "recovery_mail_password": "pass email khôi phục",
        "recovery_mail_backup": "email khôi phục của email khôi phục",
        "group": "nhóm",
        "status": "trạng thái",
        "cookie": "cookie",
    }

    def _edit_field(self, key: str, label: str, multiline: bool = False,
                    options: Optional[list] = None) -> None:
        """Sua nhanh MOT truong cho cac acc dang chon.

        Chon nhieu acc thi ghi de cung mot gia tri cho tat ca -- dung khi ca lo
        cung mot mat khau, cung mot nhom, cung mot trang thai.
        """
        selected = self._require_selection()
        if not selected:
            return
        values = [str(getattr(account, key, "") or "") for account in selected]
        result = FieldEditDialog(self, selected, "Sửa " + label.lower(), label,
                                 values, multiline=multiline, options=options).show()
        if result is None:
            return                    # bam Huy; de trong van la mot thay doi hop le

        changed = 0
        for account in selected:
            if str(getattr(account, key, "") or "") != result:
                setattr(account, key, result)
                changed += 1
        self.store.save()
        self.refresh()
        ten = self.FIELD_LABELS.get(key, label.lower())
        self.set_status(
            f"Đã sửa {ten} cho {changed} acc." if changed
            else f"Không có gì thay đổi ({ten} vẫn như cũ)."
        )

    def edit_id(self) -> None:
        """Doi ID acc -- chi cho sua tung acc mot vi ID la khoa dinh danh.

        Thu muc profile duoc dat ten theo ID, nen doi ID khi da tao profile la
        acc mat lien ket voi thu muc cu. Bao truoc chu khong am tham lam.
        """
        selected = self._require_selection()
        if not selected:
            return
        if len(selected) > 1:
            messagebox.showinfo(
                "Sửa ID acc",
                "ID acc là khoá phân biệt từng acc nên chỉ sửa được một acc mỗi lần.",
                parent=self,
            )
            return
        account = selected[0]
        moi = FieldEditDialog(self, selected, "Sửa ID acc", "ID acc",
                              [account.id]).show()
        if moi is None or moi == account.id:
            return
        if not moi:
            messagebox.showerror("Sửa ID acc", "ID acc không được để trống.", parent=self)
            return
        if any(a is not account and a.id == moi for a in self.store.accounts):
            messagebox.showerror("Sửa ID acc", f"Đã có acc mang ID '{moi}'.", parent=self)
            return
        if self.manager.is_installed(account):
            if not messagebox.askyesno(
                "Sửa ID acc",
                f"Acc '{account.id}' đã có profile trong thư mục '{account.folder}'."
                + chr(10) * 2
                + f"Đổi ID thành '{moi}' thì tool sẽ tìm profile ở thư mục mới và coi như "
                  f"acc này chưa có profile. Thư mục cũ vẫn còn nguyên trên đĩa."
                + chr(10) * 2 + "Vẫn đổi?",
                parent=self,
            ):
                return
        cu = account.id
        account.id = moi
        self.store.save()
        self.refresh()
        self.set_status(f"Đã đổi ID acc {cu} thành {moi}.")

    def set_fb_language(self, code: str) -> None:
        """Doi ngon ngu giao dien Facebook cua cac acc dang chon.

        Sua ca cookie luu trong bang lan cookies.sqlite cua profile, nen lan mo
        trinh duyet ke tiep la thay ngay va lan dang nhap lai cung giu nguyen.
        """
        selected = self._require_selection()
        if not selected:
            return
        co_cookie = [a for a in selected if (a.cookie or "").strip()]
        if not co_cookie:
            messagebox.showinfo("Ngôn ngữ Facebook",
                                "Các acc đã chọn chưa lưu cookie.", parent=self)
            return

        doi, vao_profile = 0, 0
        for account in co_cookie:
            sua_cookie, sua_profile = fblocale.set_language(
                account, code, self.manager.profile_dir(account))
            doi += 1 if sua_cookie else 0
            vao_profile += 1 if sua_profile else 0
        self.store.save()
        self.refresh()

        dang_mo = [a.id for a in co_cookie
                   if self.manager.is_installed(a) and self.manager.is_running(a)]
        tin = (f"Đã đổi {doi} acc sang {fblocale.label(code)} "
               f"({vao_profile} profile áp dụng ngay).")
        if dang_mo:
            tin += " Acc đang mở phải đóng rồi mở lại mới thấy."
        self.set_status(tin)

    def change_user_agent(self, loai: str) -> None:
        """Doi User Agent cua cac acc dang chon.

        ``loai`` rong = xoa UA (dung UA mac dinh cua Firefox). Nguoc lai moi acc
        lay MOT UA ngau nhien trong category do. Sau khi gan xong ap lai vao
        profile (mozilla.cfg) o luong nen; acc dang mo phai mo lai moi thay.
        """
        from core import useragent
        selected = self._require_selection()
        if not selected:
            return
        if loai and not useragent.doc_loai(loai):
            messagebox.showinfo("Đổi user agent",
                                f"Category “{loai}” chưa có UA nào.", parent=self)
            return

        # Nghiep vu (gan UA, luu, configure lai profile) o mo-dun core/modun/doi_user_agent (ADR-028).
        self.goi_modun("doi_user_agent", selected, tieu_de="Đổi user agent", loai=loai)

    def set_pro_mode(self, gia_tri: str) -> None:
        """Danh dau tay cot 'Chuyen nghiep' (Bật / Chưa bật) cho cac acc dang chon."""
        selected = self._require_selection()
        if not selected:
            return
        for account in selected:
            account.pro_mode = gia_tri
        self.store.save()
        self.refresh()
        nhan = "ĐÃ bật" if gia_tri == store_module.PRO_BAT else "CHƯA bật"
        self.set_status(f"Đã đánh dấu {len(selected)} acc: chuyên nghiệp {nhan}.")

    def set_gender(self, gia_tri: str) -> None:
        """Dat cot "Gioi tinh" (Nam / Nữ / Khác, hoac rong = xoa) cho cac acc dang chon."""
        selected = self._require_selection()
        if not selected:
            return
        changed = 0
        for account in selected:
            if tt_module.dat_gioi_tinh(account, gia_tri):
                changed += 1
        self.store.save()
        self.refresh()
        nhan = tt_module.chuan_gioi_tinh(gia_tri) or "— (xoá)"
        self.set_status(
            f"Đã đặt giới tính '{nhan}' cho {changed} acc." if changed
            else "Không có gì thay đổi (giới tính vẫn như cũ).")

    def clear_cookie_field(self) -> None:
        """Xoa cookie da luu trong acc (khong dung toi profile tren dia)."""
        selected = self._require_selection()
        if not selected:
            return
        co = [a for a in selected if (a.cookie or "").strip()]
        if not co:
            self.set_status("Các acc đã chọn vốn không có cookie.")
            return
        if not messagebox.askyesno(
            "Xoá cookie đã lưu",
            f"Xoá cookie đã lưu của {len(co)} acc?" + chr(10) * 2
            + "Chỉ xoá cookie trong bảng, profile trên đĩa vẫn giữ nguyên phiên đăng nhập.",
            parent=self,
        ):
            return
        for account in co:
            account.cookie = ""
        self.store.save()
        self.refresh()
        self.set_status(f"Đã xoá cookie đã lưu của {len(co)} acc.")

    def edit_note(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        # Chuoi rong van la ket qua hop le (xoa ghi chu); chi None moi la huy.
        outcome = NoteDialog(self, selected).show()
        if outcome is None:
            return
        text, append = outcome

        changed = 0
        for account in selected:
            old = account.note or ""
            if append:
                new = f"{old.rstrip()}\n{text}" if old.strip() else text
            else:
                new = text
            if new != old:
                account.note = new
                changed += 1
        self.store.save()
        self.refresh()

        if len(selected) == 1:
            self.set_status(f"Đã lưu ghi chú cho {selected[0].id}.")
        elif append:
            self.set_status(f"Đã thêm ghi chú cho {changed} acc.")
        else:
            self.set_status(f"Đã cập nhật ghi chú của {changed}/{len(selected)} acc.")

    def bulk_import(self) -> None:
        result = BulkImportDialog(self, groups=self.store.groups()).show()
        if not result:
            return
        text, separator, fields, group, ua_loai = result
        truoc = {a.id for a in self.store.accounts}
        added, errors = self.store.import_lines(
            text, separator, fields=fields, group=group, ua_loai=ua_loai)
        self._hien_acc_moi(group, [a.id for a in self.store.accounts if a.id not in truoc])
        into =f" vào nhóm “{group}”" if group else ""
        ua_note = f" (gán UA {', '.join(ua_loai)})" if ua_loai else ""
        summary = f"Đã thêm {added} acc{into}{ua_note}."
        if errors:
            summary += "\n\nBỏ qua:\n" + "\n".join(errors[:15])
            if len(errors) > 15:
                summary += f"\n... và {len(errors) - 15} dòng nữa."
        messagebox.showinfo("Nhập hàng loạt", summary, parent=self)

    def _hien_acc_moi(self, group: str, ids: list) -> None:
        """Nhap xong: nhay toi DUNG nhom vua them (bo o tim + loc trang thai de acc moi khong bi an),
        chon cac acc moi va cuon toi dong dau. Khong ghi nhom -> 'Tat ca nhom'."""
        self.search_entry.delete(0, "end")
        self.status_filter.set("Tất cả trạng thái")
        self.group_filter.set(group if group and group in self.store.groups() else "Tất cả nhóm")
        self.refresh()
        moi = [i for i in ids if self.tree.exists(i)]
        if moi:
            self.tree.selection_set(moi)
            self.tree.see(moi[0])
            self.tree.focus(moi[0])

    def bulk_update(self) -> None:
        """Sua custom: dan danh sach, khop theo Uid, THAY cac cot da chon.

        Hop thoai y het "Nhap hang loat" (o dan + chon dinh dang + xem truoc)
        nhung khong them acc moi -- chi cap nhat acc co san trong bang.
        """
        result = BulkImportDialog(self, mode="update").show()
        if not result:
            return
        text, separator, fields, _group, _ua = result
        updated, errors = self.store.update_lines(text, separator, fields=fields)
        self.refresh()
        summary = f"Đã cập nhật {updated} acc."
        if errors:
            xuong = chr(10)
            summary += xuong * 2 + "Bỏ qua:" + xuong + xuong.join(errors[:15])
            if len(errors) > 15:
                summary += f"{xuong}... và {len(errors) - 15} dòng nữa."
        messagebox.showinfo("Sửa custom (hàng loạt)", summary, parent=self)

    def delete_accounts(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        names = ", ".join(a.id for a in selected[:5])
        if len(selected) > 5:
            names += f" ... (+{len(selected) - 5})"
        if not messagebox.askyesno(
            "Xoá acc",
            f"Xoá {len(selected)} acc khỏi danh sách?\n{names}",
            parent=self,
        ):
            return
        remove_folder = messagebox.askyesno(
            "Xoá thư mục",
            "Xoá luôn thư mục profile trên ổ đĩa?\n"
            "Chọn 'No' nếu chỉ muốn bỏ khỏi bảng.",
            parent=self,
        )

        self.goi_modun("xoa_acc", selected, done_message=f"Đã xoá {len(selected)} acc.", xoa_thu_muc=remove_folder)

    def create_profiles(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        pending = [a for a in selected if not self.manager.is_installed(a)]
        if not pending:
            messagebox.showinfo("Tạo profile", "Các acc đã chọn đều có profile rồi.", parent=self)
            return
        workers = min(self._so_luong(), len(pending))      # o "Luong" dung chung
        estimate = "" if self.settings.clone_from_template else " (~25 giây mỗi acc)"
        threads = f", chạy {workers} luồng cùng lúc" if workers > 1 else ""
        if not messagebox.askyesno(
            "Tạo profile",
            f"Tạo profile cho {len(pending)} acc{estimate}{threads}?",
            parent=self,
        ):
            return

        # Nghiep vu o mo-dun core/modun/tao_profile (ADR-028); UI chi hoi/xac nhan roi goi.
        self.goi_modun("tao_profile", pending, so_luong=workers,
                       done_message=f"Đã tạo xong {len(pending)} profile.")

    def delete_profiles(self) -> None:
        """Xoa THU MUC profile cua acc dang chon, GIU acc trong bang (khac "Xoa acc")."""
        selected = self._require_selection()
        if not selected:
            return
        co = [a for a in selected if self.manager.is_installed(a)
              or os.path.isdir(self.manager.account_dir(a))]
        if not co:
            messagebox.showinfo("Xoá profile", "Các acc đã chọn chưa có profile.", parent=self)
            return
        dang_mo = [a for a in co if self.manager.is_running(a)]
        ten = ", ".join(a.id for a in co[:6]) + (f" … (+{len(co) - 6})" if len(co) > 6 else "")
        if not messagebox.askyesno(
            "Xoá profile",
            f"Xoá THƯ MỤC PROFILE của {len(co)} acc?" + chr(10) + ten + chr(10) * 2
            + "Acc vẫn GIỮ trong bảng (cookie, mật khẩu, 2FA, proxy còn nguyên). Phiên đăng nhập trong "
            "profile sẽ mất — lần mở sau tool tự tạo profile mới, cần đăng nhập lại."
            + (chr(10) * 2 + f"{len(dang_mo)} acc đang mở trình duyệt sẽ bị đóng." if dang_mo else ""),
            parent=self, icon="warning",
        ):
            return
        self.goi_modun("xoa_profile", co, done_message=f"Đã xoá profile {len(co)} acc.")

    def open_profiles(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        url = self.settings.start_url
        # "Mở profile" CHỈ mở trình duyệt, KHÔNG thao tác gì (yêu cầu người dùng 2026-09-19):
        # không nạp cookie, không theo dõi/ghi đè cookie — người dùng toàn quyền. Acc chưa có
        # profile thì tự tạo (tu_tao_profile). Nghiệp vụ ở mô-đun core/modun/mo_profile (ADR-028).
        self.goi_modun("mo_profile", selected, done_message=f"Đã mở {len(selected)} profile.",
                       tu_tao_profile=True, url=url)

    def _tai_avatar_nen(self, accs) -> None:
        """Tải avatar các acc Facebook ở luồng nền (tên file = id acc)."""
        accs = list(accs or [])
        if not accs:
            return

        def work():
            try:
                from core import avatar
                kq = avatar.tai_nhieu(self.manager, accs, workers=self._so_luong(),
                                      log=lambda m: self._post(lambda t=m: self.set_status(t)))
                # Ve lai bang de cot "Avatar" doi "chua tai" -> "da tai".
                self._post(self.refresh)
                self._post(lambda: self.set_status(
                    f"Avatar: đã tải {kq['ok']}/{kq['tong']} acc vào thư mục avatar/"))
            except Exception as exc:  # noqa: BLE001
                self._post(lambda e=exc: self.set_status(f"Tải avatar lỗi: {e}"))

        threading.Thread(target=work, daemon=True, name="tai_avatar").start()

    def tai_avatar_selected(self) -> None:
        """Chuot phai: TAI AVATAR cho acc dang chon (ten file = id acc) -> cot "Avatar" = đã tải.

        Dung cookie cua acc (khong mo trinh duyet). Acc da co avatar thi bo qua (khong tai lai).
        """
        selected = self._require_selection()
        if not selected:
            return
        self._tai_avatar_nen(selected)

    def login_web_selected(self) -> None:
        """Đăng nhập web bằng id|pass|2fa (chuột phải) cho các acc đã chọn.

        Mở Firefox bình thường, điền form + mã 2FA (TOTP) qua agent, xác minh bằng
        phiên thật. Song song theo ô "Luồng" dùng chung (trần fblogin.MAX_SONG_SONG).
        """
        from core import fblogin
        selected = self._require_selection()
        if not selected:
            return
        # Acc chua co profile -> tu tao (tu_tao_profile); chi can co mat khau.
        usable = [a for a in selected if (a.password or "").strip()]
        thieu = len(selected) - len(usable)
        if not usable:
            messagebox.showinfo("Đăng nhập web",
                                "Các acc đã chọn chưa có mật khẩu.",
                                parent=self)
            return
        # Song song theo o "Luong" dung chung, khong qua tran (moi acc 1 Firefox).
        workers = min(fblogin.MAX_SONG_SONG, self._so_luong(), len(usable))
        # BO hop thoai xac nhan (yeu cau nguoi dung 2026-09-19): bam la chay luon; thieu mat khau
        # thi ghi thanh trang thai thay vi bung hop thoai.
        if thieu:
            self.set_status(f"Đăng nhập web: bỏ qua {thieu} acc thiếu mật khẩu.")

        # Acc chua co profile -> tu tao (tu_tao_profile). Nghiep vu o mo-dun dang_nhap_web (ADR-028).
        self.goi_modun("dang_nhap_web", usable, so_luong=workers, tieu_de="Đăng nhập web",
                       tu_tao_profile=True)

    def relogin_cookie(self) -> None:
        """Nap lai cookie da luu (ke ca khi da dang nhap) roi mo thang Facebook.

        Dung khi phien Facebook het han nhung cookie ``c_user`` cu van con, luc do
        ``open_profiles`` se khong tu nap lai vi tuong da dang nhap.
        """
        selected = self._require_selection()
        if not selected:
            return
        # Acc chua co profile -> tu tao (tu_tao_profile); chi can co cookie da luu.
        usable = [a for a in selected if a.cookie.strip()]
        skipped = len(selected) - len(usable)
        if not usable:
            messagebox.showinfo(
                "Đăng nhập với cookie",
                "Các acc đã chọn chưa lưu cookie.",
                parent=self,
            )
            return

        # Phai vao thang Facebook thi trinh duyet moi bao lai duoc ket qua
        # (xem ProfileManager.verify_cookie_login). Trang khoi dong khac thi bo qua.
        url = self.settings.start_url
        if "facebook.com" not in (url or "").lower():
            url = "https://www.facebook.com/"
        workers = min(self._so_luong(), len(usable))       # o "Luong" dung chung
        # Nghiep vu (giu phien moi hon, nap cookie, xac minh, fallback dang nhap web) o
        # mo-dun core/modun/dang_nhap_cookie (ADR-028) — UI chi loc acc + goi.
        tieu_de = "Đăng nhập với cookie" + (f" (bỏ qua {skipped} acc chưa lưu cookie)" if skipped else "")
        self.goi_modun("dang_nhap_cookie", usable, so_luong=workers, tieu_de=tieu_de,
                       tu_tao_profile=True, url=url)

    def cac_manager(self) -> list:
        """MOI kho profile cua tool: Facebook + X.com + YouTube.

        Nut "Tat het Firefox" truoc day chi quet kho Facebook nen bao "khong co trinh
        duyet nao" trong khi 5 Firefox cua acc X dang mo (loi that 06/10).
        """
        ds = [self.manager]
        for ten in ("x_acc_tab", "yt_acc_tab"):
            tab = getattr(self, ten, None)
            mgr = getattr(tab, "manager", None)
            if mgr is not None and mgr not in ds:
                ds.append(mgr)
        return ds

    def kill_all_browsers(self) -> None:
        """Tat MOI trinh duyet do tool mo, khong can chon dong nao.

        Dung khi mo nhieu qua roi loan, hoac khi mot phien nao do treo. Chi dung
        toi Firefox nam trong thu muc profile cua tool (ca Facebook, X va YouTube)
        -- Firefox binh thuong cua may khong bi anh huong.
        """
        dang_chay = sum(m.running_count() for m in self.cac_manager())
        if not dang_chay:
            self.set_status("Không có trình duyệt nào của tool đang mở.")
            return
        if not messagebox.askyesno(
            "Tắt hết Firefox",
            f"Tắt {dang_chay} tiến trình Firefox do tool mở?" + chr(10) * 2
            + "Việc đang làm dở trên các trình duyệt đó sẽ mất.",
            parent=self,
        ):
            return

        def work():
            so = sum(m.close_all() for m in self.cac_manager())
            self._post(self.refresh)
            self.set_status(f"Đã tắt {so} tiến trình Firefox.")

        self._run_async(work, "Đã tắt hết trình duyệt.", accs=self._rows)

    def close_profiles(self) -> None:
        selected = self._require_selection()
        if not selected:
            return

        self.goi_modun("dong_profile", selected, done_message="Đã đóng profile đã chọn.")

    def open_posts(self) -> None:
        """Chuyen sang tab con "Quet bai" trong tab Auto dang nhom."""
        self.mo_tab_nhom(NHOM_CON_QUET)

    def scan_existing(self) -> None:
        """Tim cac thu muc profile co san tren o dia va them vao bang."""
        root = self.settings.profiles_root
        found = []
        try:
            names = sorted(os.listdir(root))
        except OSError as exc:
            messagebox.showerror("Quét thư mục", str(exc), parent=self)
            return
        for name in names:
            if self.store.get(name) or not os.path.isdir(os.path.join(root, name)):
                continue
            # Nhan ca thu muc bo cuc khong chuan; create() se don ve dung cho.
            if self.manager.find_existing_launcher(Account(id=name)):
                found.append(name)
        if not found:
            messagebox.showinfo(
                "Quét thư mục",
                "Không thấy profile nào chưa có trong bảng.",
                parent=self,
            )
            return
        preview = "\n".join(found[:20])
        if len(found) > 20:
            preview += f"\n... và {len(found) - 20} thư mục nữa."
        if not messagebox.askyesno(
            "Quét thư mục", f"Thêm {len(found)} profile có sẵn vào bảng?\n\n{preview}", parent=self
        ):
            return
        for name in found:
            self.store.add(Account(id=name, note="Thêm từ thư mục có sẵn"))
        self.refresh()
        self.set_status(f"Đã thêm {len(found)} acc từ thư mục có sẵn.")

    def change_proxy(self) -> None:
        """Đổi proxy cho acc đang chọn (chuột phải > Đổi proxy)."""
        selected = self._require_selection()
        if not selected:
            return
        if len(selected) > 1:
            self.bulk_proxy()
            return
        account = selected[0]
        running = self.manager.is_installed(account) and self.manager.is_running(account)
        proxy = ProxyDialog(self, account, running=running).show()
        if proxy is None:
            return
        self._apply_proxy_change([(account, proxy)])

    def bulk_proxy(self) -> None:
        selected = self._require_selection()
        if not selected:
            return
        proxies = BulkProxyDialog(self, len(selected)).show()
        if proxies is None:
            return
        if proxies and len(proxies) not in (1, len(selected)):
            if not messagebox.askyesno(
                "Số lượng lệch",
                f"Có {len(proxies)} proxy cho {len(selected)} acc.\n"
                "Proxy sẽ được dùng lặp vòng. Tiếp tục?",
                parent=self,
            ):
                return
        self._apply_proxy_change([
            (account, proxies[index % len(proxies)] if proxies else Proxy())
            for index, account in enumerate(selected)
        ])

    def match_identities(self, accounts: Optional[list[Account]] = None) -> None:
        """Dò quốc gia thật của proxy rồi đặt múi giờ + ngôn ngữ cho khớp."""
        selected = accounts if accounts is not None else self._require_selection()
        if not selected:
            return
        targets = [a for a in selected if a.get_proxy().enabled]
        skipped = len(selected) - len(targets)
        if not targets:
            messagebox.showinfo(
                "Khớp theo proxy",
                "Các acc đã chọn chưa gán proxy nên không có gì để dò.",
                parent=self,
            )
            return

        note = f" ({skipped} acc chưa có proxy, bỏ qua)" if skipped else ""
        # Nghiep vu o mo-dun core/modun/khop_mui_gio (ADR-028).
        self.goi_modun("khop_mui_gio", targets, tieu_de="Khớp theo proxy",
                       done_message=f"Đã khớp múi giờ + ngôn ngữ theo proxy{note}.")

    def clear_identities(self) -> None:
        """Trả profile về múi giờ và ngôn ngữ mặc định của máy."""
        selected = self._require_selection()
        if not selected:
            return
        self.goi_modun("bo_khop_mui_gio", selected, done_message=f"Đã bỏ khớp múi giờ cho {len(selected)} acc.")

    def _apply_proxy_change(self, pairs: list[tuple[Account, Proxy]]) -> None:
        """Gán proxy rồi dò vị trí — chạy Ở LUỒNG NỀN để KHÔNG treo tool khi thêm nhiều proxy.

        Hai pha (mô-đun doi_proxy, ADR-028): (1) GÁN proxy vào cột cho tất cả acc rồi refresh bảng
        NGAY; (2) DÒ VỊ TRÍ song song theo ô "Luồng" (mặc định 5). Trước đây chạy thẳng trên luồng
        giao diện + dò tuần tự -> thêm 100 proxy là 'Not Responding' (yêu cầu người dùng 2026-09-21).
        Acc đang mở cần mở lại -> hỏi sau khi xong.
        """
        from core import modun as modun_module
        accs = [a for a, _ in pairs]
        proxy_cua = {a.id: p for a, p in pairs}
        luong = self._so_luong()
        nc = modun_module.ngu_canh_tu(self, so_luong=luong)
        self.set_status(f"Đang gán proxy cho {len(pairs)} acc vào cột, sau đó dò vị trí ({luong} luồng)...")

        def work(run_accs):
            # pha 1 (gán proxy) xong -> on_gan_xong refresh cột ngay; pha 2 (dò vị trí) chạy song song.
            kq = modun_module.chay("doi_proxy", nc, run_accs, proxy_cua=proxy_cua,
                                   on_gan_xong=lambda: self._post(self.refresh))

            def xong():
                self.refresh()
                self.set_status(kq.ghi_chu or f"Đã đổi proxy cho {len(run_accs)} acc.")
                if kq.loi:
                    messagebox.showwarning(
                        "Khớp theo proxy",
                        "Đổi proxy xong nhưng không dò được vị trí của:" + chr(10)
                        + chr(10).join(f"{i}: {ly}" for i, ly in kq.loi[:10])
                        + chr(10) * 2 + "Múi giờ và ngôn ngữ vẫn giữ như cũ.", parent=self)
                can = [a for a in run_accs if a.id in set(kq.du_lieu.get("can_mo_lai", []))]
                if not can:
                    return
                names = ", ".join(a.id for a in can[:5]) + (f" ... (+{len(can) - 5})" if len(can) > 5 else "")
                if messagebox.askyesno(
                    "Cần mở lại trình duyệt",
                    f"{len(can)} acc đang mở. Firefox chỉ đọc cấu hình proxy lúc khởi động "
                    f"nên phải mở lại mới ăn proxy mới:" + chr(10) + f"{names}" + chr(10) * 2
                    + "Khởi động lại ngay?", parent=self):
                    self.goi_modun("mo_lai_profile", can, done_message=f"Đã mở lại {len(can)} trình duyệt.")

            self._post(xong)

        # Khóa per-acc (batch): chạy trên acc rảnh, bỏ acc đang bận ở tác vụ khác. Luồng nền -> GUI mượt.
        self._run_async(work, "", accs=accs)

    def _popup_check_menu(self) -> None:
        """Bung menu Check tu nut tren thanh cong cu."""
        m = self._make_menu(self)
        m.add_command(label="Check proxy", command=self.check_proxies)
        m.add_command(label="Check cookie", command=self.check_cookies)
        m.add_command(label="Check tường (live/die)", command=self.check_walls)
        self._apply_theme()
        try:
            m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            m.grab_release()

    def _cookie_header(self, account: Account) -> str:
        """Chuoi cookie 'name=value; ...' cua acc: uu tien cookie thuc trong profile,
        khong thi doc tu chuoi cookie da luu."""
        if self.manager.is_installed(account):
            try:
                from core import fbgroup
                return fbgroup.read_fb_cookies(self.manager.profile_dir(account))
            except Exception:
                pass
        raw = (account.cookie or "").strip()
        if not raw:
            return ""
        try:
            cookies = cookie_module.parse(raw, default_domain=".facebook.com")
            return "; ".join(f"{c.name}={c.value}" for c in cookies if c.name)
        except Exception:
            return ""

    def check_cookies(self) -> None:
        """Check cookie: acc co cookie dang nhap (c_user) hay khong.

        Kiem tra NHANH, khong ra mang: Facebook da khai tu mbasic nen khong con
        endpoint HTTP nao xac nhan cookie con song. Muc nay chi cho biet acc DA CO
        cookie dang nhap chua; muon biet chac song/die thi dung 'Check tường'.
        """
        selected = self._require_selection()
        if not selected:
            return
        co, thieu = [], []
        for account in selected:
            header = self._cookie_header(account)
            if "c_user=" in header:
                co.append(account.id)
                account.cookie_ok = account.cookie_ok or time.strftime("%Y-%m-%d %H:%M")
            else:
                thieu.append(account.id)
        self.store.save()
        self.refresh()
        self.set_status(f"Có cookie đăng nhập: {len(co)}/{len(selected)}.")
        msg = f"Có cookie đăng nhập: {len(co)} acc.\nThiếu cookie: {len(thieu)} acc."
        if thieu:
            msg += "\n\nThiếu cookie:\n" + ", ".join(thieu[:20])
        msg += "\n\n(Cookie có sẵn chưa chắc còn sống — dùng 'Check tường' để biết chắc live/die.)"
        messagebox.showinfo("Check cookie", msg, parent=self)

    def check_walls(self) -> None:
        """Check tường acc FB bằng HTTP — KHÔNG mở trình duyệt (ADR-020).

        Dùng cookie riêng của từng acc gọi mbasic/me: còn phiên -> Live, bị đá về đăng nhập -> Die,
        về checkpoint -> Checkpoint, cookie mất c_user -> Cookie chết. Chạy song song theo ô "Luồng".
        """
        selected = self._require_selection()
        if not selected:
            return
        workers = min(self._so_luong(), len(selected))
        self.set_status(f"Check tường {len(selected)} acc ({workers} luồng, không mở browser)...")
        # Nghiep vu o mo-dun core/modun/check_tuong (ADR-028): HTTP bang cookie tung acc.
        self.goi_modun("check_tuong", selected, so_luong=workers,
                       tieu_de="Kết quả check tường (không mở browser)")

    def enable_professional_selected(self) -> None:
        """Bật chế độ chuyên nghiệp cho các acc đang chọn (menu ... trên profile)."""
        from core import fbcreatepage
        selected = self._require_selection()
        if not selected:
            return
        # Acc chua co profile -> tu tao (tu_tao_profile) truoc khi bat.
        workers = min(self._so_luong(), len(selected))    # o "Luong" dung chung
        if not messagebox.askyesno(
                "Chế độ chuyên nghiệp",
                f"Bật chế độ chuyên nghiệp cho {len(selected)} acc ({workers} luồng cùng lúc)?\n"
                "Acc chưa có profile sẽ tự tạo trước. Tool mở profile từng acc rồi bấm 'Bật'.",
                parent=self):
            return

        # Nghiep vu o mo-dun core/modun/bat_chuyen_nghiep (ADR-028).
        self.goi_modun("bat_chuyen_nghiep", selected, so_luong=workers,
                       tieu_de="Chế độ chuyên nghiệp", tu_tao_profile=True)

    def kiem_nhan_ai_trang(self, trang: list) -> None:
        """Kiểm nhãn AI cho các trang chọn ở tab Auto fanpage (người dùng chốt 18/12).

        ``trang``: [{"job", "acc", "page" ("" = trang cá nhân), "ten"}]. Kết quả ghi vào nhật ký của
        chính từng trang để biết page nào, acc nào.
        """
        def nhat_ky(job_id: str, chu: str, ok: bool) -> None:
            job = self.autoup.get(job_id)
            if job is not None:
                job.note(f"Kiểm nhãn AI: {chu}", ok=ok)

        accs, dung = {}, []
        for t in trang:
            acc = self.store.get(str(t["acc"]))
            if acc is None:
                nhat_ky(t["job"], "chưa chọn acc / acc không còn trong danh sách", False)
                continue
            accs.setdefault(acc.id, acc)
            dung.append(t)
        if not dung:
            return

        def khoa_acc(i: str) -> list:
            # Khoá của job đăng bài (Facebook + X): đang bị giữ thì mô-đun bỏ qua acc.
            return [ql._acc_lock(i) for ql in (getattr(self, "autoup", None), getattr(self, "autoup_x", None))
                    if ql is not None]

        def sau(kq) -> None:
            for job_id, chu in kq.du_lieu.items():
                nhat_ky(job_id, chu, chu.startswith("kiểm") or chu == "0 bài mới")

        self.goi_modun("kiem_nhan_ai", list(accs.values()), so_luong=min(self._so_luong(), len(accs)),
                       tieu_de="Kiểm nhãn AI", khoa_acc=khoa_acc, trang=dung, sau=sau)

    def check_proxies(self) -> None:
        """Test proxy cua cac acc dang chon, ghi Live/Die vao cot "Trang thai".

        Ket qua duoc luu vao acc chu khong chi hien mot lan roi mat, nen tat tool
        mo lai van con thay proxy nao da chet.
        """
        selected = self._require_selection()
        if not selected:
            return
        targets = [a for a in selected if a.get_proxy().enabled]
        if not targets:
            messagebox.showinfo("Test proxy", "Các acc đã chọn chưa gán proxy.", parent=self)
            return

        # Nghiep vu (test_proxy, Live/Die, canh bao trung dai IP) o mo-dun core/modun/check_proxy (ADR-028).
        # Mang thuan, khong dung profile -> accs=None: khong khoa acc.
        self.goi_modun("check_proxy", targets, khoa=False, tieu_de="Kết quả test proxy")

    # ---- thong ke follow + view video fanpage -------------------------
    def _pages_thong_ke(self, job_ids=None) -> list:
        """[(page_id, [acc_id...])] cua cac trang fanpage/dat lich Facebook (khong trung page)."""
        out, da = [], set()
        for job in list(getattr(self.autoup, "jobs", []) or []):
            cfg = job.config
            if getattr(cfg, "is_group", False):
                continue
            if job_ids is not None and job.job_id not in job_ids:
                continue
            pid = str(getattr(cfg, "page_id", "") or "").strip().strip("/").split("/")[-1]
            if not pid or pid in da:
                continue
            da.add(pid)
            accs = list(getattr(cfg, "account_ids", None) or [])
            if not accs and getattr(cfg, "account_id", ""):
                accs = [cfg.account_id]
            out.append((pid, accs))
        return out

    def _hen_thong_ke_page(self) -> None:
        """Moi phut xem toi gio tu cap nhat follow/view chua (lich dat trong hop Thong ke view)."""
        from core import page_thong_ke as _ptk
        from datetime import datetime
        if self.thong_ke_page is None:      # tinh nang da tat -> khong hen lai
            return
        try:
            gio = _ptk.tach_gio(getattr(self.settings, "thong_ke_gio", ""))
            lan_cuoi = None
            if getattr(self.settings, "thong_ke_lan_cuoi", ""):
                try:
                    lan_cuoi = datetime.fromisoformat(self.settings.thong_ke_lan_cuoi)
                except ValueError:
                    lan_cuoi = None
            now = datetime.now()
            if not self._dang_cap_nhat_tk and _ptk.den_luot(now, gio, lan_cuoi):
                self.settings.thong_ke_lan_cuoi = now.isoformat(timespec="seconds")
                try:
                    self.settings.save()
                except Exception:  # noqa: BLE001
                    pass
                self.cap_nhat_thong_ke_page()
        except Exception:  # noqa: BLE001 - lich hong khong duoc lam chet vong lap giao dien
            pass
        self.after(60 * 1000, self._hen_thong_ke_page)

    def cap_nhat_thong_ke_page(self, job_ids=None, bao: bool = False, so_ngay: int = 0) -> None:
        """Cap nhat follow + view video (luong nen). Token chet / chua co -> tu lay token moi."""
        if self.thong_ke_page is None:      # tinh nang da tat -> khong lay token, khong goi Graph
            return
        if self._dang_cap_nhat_tk:
            if bao:
                self.set_status("Đang cập nhật thống kê page, chờ lượt này xong.")
            return
        pages = self._pages_thong_ke(job_ids)
        if not pages:
            return
        self._dang_cap_nhat_tk = True
        from core import page_thong_ke as _ptk
        so_luong_chay = self._so_luong()     # o "Luong" tab Quan ly acc (chot o luong chinh)

        def dang_ban(acc) -> bool:
            try:
                return bool(self.manager.is_running(acc)) or acc.id in self._busy_accs
            except Exception:  # noqa: BLE001
                return True

        def work():
            try:
                kq = _ptk.cap_nhat(pages, self.manager, self.store, self.thong_ke_page,
                                   log=lambda m: self._post(lambda: self.set_status(m[:160])),
                                   dang_ban=dang_ban,
                                   so_ngay=max(int(so_ngay or 0), _ptk.SO_NGAY_MAC_DINH),
                                   so_luong=so_luong_chay)
                ok = sum(1 for v in kq.values() if v == "ok")
                if bao:
                    self._post(lambda: self.set_status(
                        f"Thống kê page: cập nhật {ok}/{len(kq)} page."))
            except Exception as exc:  # noqa: BLE001
                self._post(lambda: self.set_status(f"Thống kê page lỗi: {exc}"[:160]))
            finally:
                self._dang_cap_nhat_tk = False

        threading.Thread(target=work, daemon=True).start()

    def chan_doan_selected(self) -> None:
        """Kiem tung khau (proxy, mang, cau hinh profile) cua MOT acc ngay tren may nay roi noi khau
        nao hong — dung khi cung proxy may khac vao duoc ma may nay trinh duyet trang."""
        selected = self._require_selection(single=True)
        if not selected:
            return
        acc = selected[0]
        from core import chan_doan
        from ui.chan_doan_dialog import ChanDoanDialog
        dlg = ChanDoanDialog(self, f"Chẩn đoán — {acc.id}")

        def work():
            try:
                text = chan_doan.chan_doan(self.manager, acc)["bao_cao"]
            except Exception as exc:  # noqa: BLE001
                text = f"Chẩn đoán lỗi: {exc}"

            def ve():
                try:
                    dlg.dat_chu(text)
                except Exception:  # noqa: BLE001 - hop da dong
                    pass
            self._post(ve)

        threading.Thread(target=work, daemon=True).start()

    def edit_cookie(self) -> None:
        selected = self._require_selection(single=True)
        if not selected:
            return
        account = selected[0]
        current = 0
        if self.manager.is_installed(account):
            current = len(cookie_module.read_from_profile(self.manager.profile_dir(account)))
        result = CookieDialog(self, account, current).show()
        if not result:
            return

        account.cookie = result["text"]
        self.store.save()
        if not result["apply"]:
            self.refresh()
            self.set_status("Đã lưu cookie vào danh sách.")
            return

        if not self.manager.is_installed(account):
            messagebox.showwarning("Chưa có profile", "Hãy tạo profile cho acc này trước.", parent=self)
            return
        if self.manager.is_running(account):
            if not messagebox.askyesno(
                "Profile đang mở",
                "Firefox của acc này đang chạy nên không ghi cookie được.\nĐóng lại rồi nạp?",
                parent=self,
            ):
                return
            self.manager.close(account)
            time.sleep(1.5)

        def work():
            self.manager.initialize(account, on_status=self.set_status)
            written = self._apply_cookie(account, replace=result["replace"], domain=result["domain"])
            self.set_status(f"Đã nạp {written} cookie vào profile {account.id}.")

        self._run_async(work, "Nạp cookie xong.", accs=[account])

    def _apply_cookie(self, account: Account, replace: bool, domain: str = ".facebook.com") -> int:
        """Ghi cookie da luu vao profile — nghiep vu o core.modun.tao_profile.nap_cookie_da_luu."""
        from core.modun.tao_profile import nap_cookie_da_luu
        return nap_cookie_da_luu(self.manager, account, replace=replace, domain=domain)
    def lay_token_selected(self) -> None:
        """Chuot phai: lay token Graph cho acc dang chon (mo-dun "lay_token").

        Thu HTTP business_locations truoc (nhanh), cookie yeu thi mo trinh duyet acc.
        Ghi vao cot "Token" (extra["token"], che bot khi hien).
        """
        selected = self._require_selection()
        if not selected:
            return
        # LUON lay lai token moi cho moi acc dang chon (token cu hay chet — nguoi dung chot 08/10).
        self.goi_modun("lay_token", selected, done_message="Đã lấy token.",
                       tieu_de="Lấy token", tu_tao_profile=True, lam_moi=True)

    def lay_thong_tin_selected(self) -> None:
        """Chuot phai: lay THONG TIN ACC (ten + avatar + ngay sinh + gioi tinh) — mo-dun "lay_thong_tin".

        Ten + avatar lay bang cookie qua proxy cua acc (nhanh); ngay sinh + gioi tinh phai MO
        TRINH DUYET tung acc -> hoi truoc cho nguoi dung biet se mo bao nhieu browser.
        """
        selected = self._require_selection()
        if not selected:
            return
        thieu = tt_module.thieu_ho_so(selected)
        lay_ns = True
        if thieu:
            tra_loi = messagebox.askyesnocancel(
                "Lấy thông tin acc",
                "Tên + avatar lấy bằng cookie qua proxy của acc (nhanh, không mở trình duyệt)."
                + chr(10) * 2
                + f"Ngày sinh + giới tính thì phải MỞ TRÌNH DUYỆT lần lượt {len(thieu)} acc "
                  f"(mỗi acc khoảng 30-60 giây) vì Facebook chỉ hiện trong trang hồ sơ."
                + chr(10) * 2 + "Lấy cả ngày sinh + giới tính?" + chr(10) * 2
                + "• Có — lấy đủ 4 thứ" + chr(10)
                + "• Không — chỉ lấy tên + avatar",
                parent=self)
            if tra_loi is None:
                return
            lay_ns = bool(tra_loi)
        self.goi_modun("lay_thong_tin", selected,
                       done_message="Đã lấy thông tin acc.",
                       tieu_de="Lấy thông tin acc", tu_tao_profile=False,
                       ngay_sinh=lay_ns, avatar=True, lam_moi=False)

    # ---- TU DONG lay thong tin khi trinh duyet cua acc mo len (27/11) ----------------------
    def _tu_thong_tin_khi_mo(self) -> None:
        """Goi moi nhip _running_check. Acc vua MO trinh duyet ma con thieu ten/avatar -> lay
        ngay bang cookie qua proxy cua acc (khong dung toi trinh duyet dang chay). Acc con thieu
        ngay sinh/gioi tinh -> doi trinh duyet do DONG roi moi mo rieng ~30 giay de doc (khong
        chen ngang viec dang bai / nguoi dung dang thao tac)."""
        if not bool(getattr(self.settings, "tu_lay_khi_mo", False)):
            return                          # MAC DINH TAT: nguoi dung bam moi lay (11/12/2026)
        nay = {}
        for a in list(self.store.accounts):
            try:
                if self.manager.is_installed(a) and self.manager.is_running(a):
                    nay[str(a.id)] = a
            except Exception:  # noqa: BLE001
                continue
        truoc = getattr(self, "_tt_chay", {})
        self._tt_chay = nay
        da_http = self.__dict__.setdefault("_tt_da_http", set())
        da_ho_so = self.__dict__.setdefault("_tt_da_ho_so", set())
        from core import avatar as _av
        from core.modun import lay_thong_tin as _ltt

        moi_mo = [a for i, a in nay.items() if i not in truoc and i not in da_http
                  and tt_module.co_c_user(a.cookie or "")
                  and (not tt_module.ten_cua(a) or not _av.co_avatar(i))]
        if moi_mo:
            da_http.update(str(a.id) for a in moi_mo)
            self._tt_chay_modun(moi_mo, ngay_sinh=False)
        vua_dong = [a for i, a in truoc.items() if i not in nay and i not in da_ho_so
                    and tt_module.co_c_user(a.cookie or "")
                    and tt_module.thieu_ho_so([a]) and _ltt.so_lan_thu(a) < _ltt.THU_TOI_DA]
        if vua_dong:
            da_ho_so.update(str(a.id) for a in vua_dong)
            self._tt_xep_ho_so(vua_dong)

    def _tt_chay_modun(self, accs, **tham_so):
        """Chay mo-dun lay_thong_tin o luong nen (khong khoa acc, khong thanh tien trinh)."""
        from core import modun as modun_module
        from core.modun import tat_ca as modun_tat_ca

        def work():
            modun_tat_ca.nap()
            return modun_module.chay("lay_thong_tin", modun_module.ngu_canh_tu(self), accs,
                                     lam_moi=False, **tham_so)

        def xong(kq) -> None:
            self.refresh()
            if kq is not None and getattr(kq, "ghi_chu", ""):
                self.set_status("Tự động: " + kq.ghi_chu)

        self._chay_nen_lay_thong_tin(work, xong)

    def _tt_xep_ho_so(self, accs) -> None:
        """Xep acc vao hang cho doc ngay sinh + gioi tinh; MOT luong lam lan luot tung acc."""
        import threading
        hang = self.__dict__.setdefault("_tt_hang", [])
        hang.extend(accs)
        if getattr(self, "_tt_dang_lam", False):
            return
        self._tt_dang_lam = True

        def chay():
            try:
                while hang:
                    acc = hang.pop(0)
                    try:
                        self._tt_ho_so_mot(acc)
                    except Exception as exc:  # noqa: BLE001
                        self._post(lambda e=exc: self.set_status(f"Tự lấy thông tin acc: lỗi {e}"))
            finally:
                self._tt_dang_lam = False

        threading.Thread(target=chay, daemon=True, name="tu-thong-tin-acc").start()

    def _tt_ho_so_mot(self, acc) -> None:
        """Mo trinh duyet MOT acc doc ngay sinh + gioi tinh. Acc dang ban / dang mo / job dang
        giu -> BO QUA (lan dong trinh duyet sau cua phien khac se thu lai)."""
        import time as _time
        from core import modun as modun_module
        from core.modun import tat_ca as modun_tat_ca
        i = str(acc.id)
        _time.sleep(3)                                  # cho tac vu vua dong trinh duyet don dep xong
        khoa = []
        for ql in (getattr(self, "autoup", None), getattr(self, "autoup_x", None)):
            try:
                k = ql._acc_lock(i)
                if not k.acquire(blocking=False):
                    for d in khoa:
                        d.release()
                    # job dang dung acc nay -> lan dong trinh duyet sau thu lai
                    self.__dict__.setdefault("_tt_da_ho_so", set()).discard(i)
                    return
                khoa.append(k)
            except Exception:  # noqa: BLE001
                pass
        tk = object()
        with self._busy_lock:
            ban = i in self._busy_accs
            if not ban:
                self._busy_accs.add(i)
                self._busy_info[i] = {"ten": "tự lấy thông tin acc", "luc": _time.time(), "tk": tk}
        da_lam = False
        try:
            if ban or self.manager.is_running(acc):
                return
            da_lam = True
            modun_tat_ca.nap()
            kq = modun_module.chay("lay_thong_tin", modun_module.ngu_canh_tu(self), [acc],
                                   ngay_sinh=True, avatar=True, lam_moi=False, tu_dong=True)
            self._post(self.refresh)
            if getattr(kq, "ghi_chu", ""):
                self._post(lambda t=kq.ghi_chu: self.set_status(f"Tự động ({i}): {t}"))
        finally:
            if not ban:
                with self._busy_lock:
                    if (self._busy_info.get(i) or {}).get("tk") is tk:
                        self._busy_info.pop(i, None)
                        self._busy_accs.discard(i)
            for d in khoa:
                d.release()
            # Da lam: trinh duyet minh vua mo/dong khong duoc tinh la "vua dong" lan nua.
            # Chua lam (acc ban / dang mo): bo dau de lan dong trinh duyet sau thu lai.
            dau = self.__dict__.setdefault("_tt_da_ho_so", set())
            (dau.add if da_lam else dau.discard)(i)

    def _tu_lay_thong_tin(self) -> None:
        """Mo tool len thi tu dien hai cot Ten + Ngay sinh cho acc CON THIEU.

        Chi lam phan con thieu (ten/ngay sinh khong doi, lay mot lan la xong) -> mo tool lan
        sau khong goi mang nua. Ngay sinh phai mo trinh duyet nen kep tran MOI LUOT MO TOOL,
        tranh bung mot loat Firefox; acc con lai de lan mo sau hoac bam chuot phai.
        MAC DINH TAT, tich o trong Cai dat moi chay (nguoi dung bao 07/10, 11/12/2026).
        """
        if not bool(getattr(self.settings, "tu_lay_ngay_sinh", False)):
            return
        try:
            # Viec nay tu chay luc mo tool -> acc chua co proxy thi bo qua, khong bat hop hoi.
            from core import hoi_proxy
            accs = [a for a in self.store.accounts if hoi_proxy.da_biet(a)]
        except Exception:  # noqa: BLE001
            return
        thieu_ten = tt_module.thieu_ten(accs)
        # Ngay sinh phai MO TRINH DUYET -> chi lam tren acc DANG RANH. Acc dang mo browser
        # (nguoi dung tu mo, hoac job dang dang bai) thi bo qua: dong browser cua ho giua
        # chung la pha viec dang chay. Acc do de lan mo tool sau / bam chuot phai.
        ranh = []
        for a in tt_module.thieu_ho_so(accs):
            try:
                if self.manager.is_running(a) or str(a.id) in self._busy_accs:
                    continue
            except Exception:  # noqa: BLE001
                continue
            ranh.append(a)
        if not thieu_ten and not ranh:
            return
        from core import modun as modun_module
        from core.modun import tat_ca as modun_tat_ca

        tran = self.TU_LAY_NGAY_SINH_MOI_LUOT

        def work():
            modun_tat_ca.nap()
            nc = modun_module.ngu_canh_tu(self)
            cuoi = None
            # Hai buoc RIENG vi pham vi khac nhau: ten lay cho MOI acc con thieu (HTTP, nhanh),
            # ngay sinh chi cho acc ranh (mo trinh duyet).
            if thieu_ten:
                cuoi = modun_module.chay("lay_thong_tin", nc, thieu_ten,
                                         ngay_sinh=False, lam_moi=False)
                # Ve lai bang NGAY: ten xong sau ~2 giay, dung de nguoi dung nhin cot "—"
                # suot ca buoc ngay sinh (mo trinh duyet, 30 giay moi acc).
                self._post(self.refresh)
            if ranh:
                cuoi = modun_module.chay("lay_thong_tin", nc, ranh,
                                         ngay_sinh=True, lam_moi=False, tu_dong=True,
                                         toi_da_ngay_sinh=tran)
            return cuoi

        def xong(kq) -> None:
            self.refresh()
            if kq is not None and getattr(kq, "ghi_chu", ""):
                self.set_status(kq.ghi_chu)

        self._chay_nen_lay_thong_tin(work, xong)

    def _chay_nen_lay_thong_tin(self, work, xong) -> None:
        """Chay viec lay thong tin o LUONG NEN, ket qua tra ve luong chinh qua _post.

        Khong dung _run_async: viec nay tu dong chay luc mo tool, KHONG duoc khoa acc (nguoi
        dung co the dang muon bam viec khac) va khong duoc bat thanh tien trinh.
        """
        import threading

        def chay():
            kq = None
            try:
                kq = work()
            except Exception as exc:  # noqa: BLE001
                self._post(lambda: self.set_status(f"Lấy tên/ngày sinh: lỗi {exc}"))
                return
            self._post(lambda: xong(kq))

        threading.Thread(target=chay, daemon=True,
                         name="lay-thong-tin-acc").start()

    def open_passkeys(self) -> None:
        """Hop quan ly passkey luu theo profile cua MOT acc."""
        chon = self._require_selection(single=True)
        if not chon:
            return
        from ui.passkey_dialog import PasskeyDialog
        PasskeyDialog(self, self.manager, self.store, chon[0])

    def save_cookie_from_profile(self) -> None:
        """Lay cookie dang song trong profile ghi nguoc vao acc (mo-dun "lay_cookie").

        Dung sau khi dang nhap tay / dang nhap web: phien cu chet thi cookie da luu cung
        chet, phai chep lai cookie moi thi lan sau "Dang nhap voi cookie" moi an.
        Chay SONG SONG theo o "Luong"; acc dang mo trinh duyet se duoc dong truoc cho
        cookies.sqlite ghi day du. Acc chua dang nhap -> GIU NGUYEN cookie cu.
        """
        selected = self._require_selection()
        if not selected:
            return
        dang_mo = [a.id for a in selected if self.manager.is_running(a)]
        if dang_mo and not messagebox.askyesno(
                "Lấy lại cookie",
                f"{len(dang_mo)} acc đang mở trình duyệt. Tool sẽ ĐÓNG trình duyệt của "
                "các acc đó để lấy cookie đầy đủ.\n\nTiếp tục?",
                parent=self):
            return
        self.goi_modun("lay_cookie", selected,
                       done_message="Đã lấy lại cookie mới.",
                       tieu_de="Lấy lại cookie", tu_tao_profile=False)

    def export_cookie(self) -> None:
        selected = self._require_selection(single=True)
        if not selected:
            return
        account = selected[0]
        if not self.manager.is_installed(account):
            messagebox.showinfo("Xuất cookie", "Acc này chưa có profile.", parent=self)
            return
        found = cookie_module.read_from_profile(self.manager.profile_dir(account))
        if not found:
            messagebox.showinfo("Xuất cookie", "Profile chưa có cookie nào.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=".json",
            initialfile=f"{account.folder}_cookies.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(cookie_module.to_json(found))
        self.set_status(f"Đã xuất {len(found)} cookie ra {path}.")

    def copy_2fa(self) -> None:
        selected = self._require_selection(single=True)
        if not selected:
            return
        account = selected[0]
        if not account.twofa.strip():
            messagebox.showinfo("Mã 2FA", "Acc này chưa lưu secret 2FA.", parent=self)
            return
        try:
            code = totp.generate(account.twofa)
        except Exception:
            messagebox.showerror("Mã 2FA", "Secret 2FA không hợp lệ.", parent=self)
            return
        self.clipboard_clear()
        self.clipboard_append(code)
        self.set_status(f"Đã copy mã 2FA của {account.id}: {code} (còn {totp.seconds_remaining()}s)")

    def _copy_field(self, field: str) -> None:
        selected = self._selected_accounts()
        if not selected:
            return
        values = [str(getattr(account, field, "") or "") for account in selected]
        self.clipboard_clear()
        self.clipboard_append("\n".join(values))
        self.set_status(f"Đã copy {field} của {len(values)} acc.")

    def _copy_combo(self, template: str, nhan: str = "") -> None:
        """Copy nhieu truong gep theo mau (moi acc mot dong). Dung {id}|{password}|..."""
        selected = self._selected_accounts()
        if not selected:
            return
        lines = [self._render_template(template, a) for a in selected]
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.set_status(f"Đã copy {nhan or 'gộp'} của {len(lines)} acc.")

    def copy_proxy(self) -> None:
        """Copy proxy dang host:port:user:pass (giong luc dan vao). Acc khong proxy -> dong rong."""
        selected = self._selected_accounts()
        if not selected:
            return
        lines = []
        for account in selected:
            proxy = account.get_proxy()
            if not proxy.enabled:
                lines.append("")
            elif proxy.username or proxy.password:
                lines.append(f"{proxy.host}:{proxy.port}:{proxy.username}:{proxy.password}")
            else:
                lines.append(f"{proxy.host}:{proxy.port}")
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.set_status(f"Đã copy proxy của {len(lines)} acc.")

    def install_extension(self) -> None:
        """Cài file .xpi đã ký vào profile của các acc đã chọn."""
        selected = self._require_selection()
        if not selected:
            return
        usable = [a for a in selected if self.manager.is_installed(a)]
        if not usable:
            messagebox.showinfo("Extension", "Các acc đã chọn chưa có profile.", parent=self)
            return

        xpi = (self.settings.extension_xpi or "").strip()
        if not os.path.isfile(xpi):
            xpi = filedialog.askopenfilename(
                parent=self,
                title="Chọn file extension đã ký (.xpi)",
                filetypes=[("Firefox extension", "*.xpi")],
            )
            if not xpi:
                return

        # Kiem tra chu ky mot lan truoc khi dung toi profile nao.
        try:
            addon_id, version = self.manager.read_extension_info(xpi)
        except ProfileError as exc:
            messagebox.showerror("Extension", str(exc), parent=self)
            return

        running = [a.id for a in usable if self.manager.is_running(a)]
        question = f"Cài {addon_id} v{version} vào {len(usable)} acc?"
        if running:
            question += ("\n\nCác acc sau đang mở, sẽ được đóng trước khi cài "
                         "(Firefox chỉ quét thư mục extension lúc khởi động):\n"
                         + ", ".join(running[:8]))
        if not messagebox.askyesno("Extension", question, parent=self):
            return

        self.settings.extension_xpi = xpi
        self.settings.save()

        self.goi_modun("extension", usable, tieu_de="Extension", hanh_dong="cai", xpi=xpi,
                       done_message=f"Đã cài {addon_id} v{version}. Mở lại trình duyệt để Firefox nhận addon.")

    def remove_extension(self) -> None:
        """Gỡ extension khỏi profile của các acc đã chọn."""
        selected = self._require_selection()
        if not selected:
            return
        found = {}
        for account in selected:
            for name in self.manager.installed_extensions(account):
                found.setdefault(name[:-4], []).append(account)
        if not found:
            messagebox.showinfo(
                "Extension", "Các acc đã chọn chưa cài extension nào.", parent=self
            )
            return

        names = ", ".join(sorted(found))
        if not messagebox.askyesno(
            "Extension",
            f"Gỡ {names} khỏi {len(selected)} acc?\n\nAcc đang mở sẽ được đóng trước.",
            parent=self,
        ):
            return

        self.goi_modun("extension", selected, tieu_de="Extension", hanh_dong="go", done_message="Gỡ extension xong.")

    def clear_cache(self) -> None:
        """Xoá cache trình duyệt của các acc đã chọn, giữ nguyên đăng nhập."""
        selected = self._require_selection()
        if not selected:
            return
        targets = [a for a in selected if self.manager.is_installed(a)]
        if not targets:
            messagebox.showinfo(
                "Xoá cache", "Các acc đã chọn chưa tạo profile.", parent=self
            )
            return

        total = sum(self.manager.cache_size(a) for a in targets)
        if not total:
            messagebox.showinfo("Xoá cache", "Không có cache nào để xoá.", parent=self)
            return

        running = [a for a in targets if self.manager.is_running(a)]
        question = (
            f"Xoá cache của {len(targets)} acc, giải phóng {total / 1024 / 1024:.0f} MB?\n\n"
            "Cookie, đăng nhập và cài đặt được giữ nguyên — chỉ xoá file tạm."
        )
        if running:
            names = ", ".join(a.id for a in running[:5])
            if len(running) > 5:
                names += f" ... (+{len(running) - 5})"
            question += (
                f"\n\n{len(running)} acc đang mở, phải đóng trước khi xoá:\n{names}"
            )
        if not messagebox.askyesno("Xoá cache", question, parent=self):
            return

        self.goi_modun("xoa_cache", targets, tieu_de="Xoá cache")

    def cleanup_installers(self) -> None:
        """Xoá bản sao *.paf.exe còn sót trong thư mục các acc đã chọn."""
        selected = self._require_selection()
        if not selected:
            return
        targets = [a for a in selected if self.manager.is_installed(a)]
        files: list[str] = []
        for account in targets:
            files.extend(self.manager.installer_copies(account))
        if not files:
            messagebox.showinfo(
                "Dọn file cài đặt",
                "Không còn file cài đặt thừa trong các acc đã chọn.",
                parent=self,
            )
            return

        total = 0
        for path in files:
            try:
                total += os.path.getsize(path)
            except OSError:
                pass
        if not messagebox.askyesno(
            "Dọn file cài đặt",
            f"Xoá {len(files)} bản sao installer, giải phóng {total / 1024 / 1024:.0f} MB?\n\n"
            "Profile đã cài xong nên không cần các file này nữa.",
            parent=self,
        ):
            return

        freed = sum(self.manager.cleanup_installer(account) for account in targets)
        self.refresh()
        self.set_status(f"Đã giải phóng {freed / 1024 / 1024:.0f} MB.")

    def open_folder(self) -> None:
        selected = self._require_selection(single=True)
        if not selected:
            return
        target = self.manager.account_dir(selected[0])
        if not os.path.isdir(target):
            messagebox.showinfo("Thư mục", "Thư mục chưa tồn tại.", parent=self)
            return
        subprocess.Popen(["explorer", os.path.normpath(target)])

    def open_settings(self) -> None:
        old_root = self.settings.profiles_root
        if not SettingsDialog(self, self.settings).show():
            return
        self.settings.save()
        self.manager.settings = self.settings
        self._apply_theme()
        self.refresh()
        self.set_status("Đã lưu cài đặt.")

        if os.path.normcase(os.path.abspath(old_root)) != os.path.normcase(
            os.path.abspath(self.settings.profiles_root)
        ):
            self._offer_move(old_root)

    def _offer_move(self, old_root: str) -> None:
        """Thư mục gốc vừa đổi — hỏi có chuyển các profile hiện có sang không."""
        movable = [
            account for account in self.store
            if os.path.isdir(os.path.join(old_root, account.folder))
        ]
        if not movable:
            return
        if not messagebox.askyesno(
            "Chuyển profile",
            f"Thư mục lưu profile đã đổi:\n{old_root}\n→ {self.settings.profiles_root}\n\n"
            f"Chuyển {len(movable)} profile hiện có sang chỗ mới?\n"
            "Trình duyệt nào đang mở sẽ bị đóng trước khi chuyển.\n\n"
            "Chọn 'No' nếu bạn muốn tự chuyển bằng tay.",
            parent=self,
        ):
            return

        def work():
            moved, errors = self.manager.move_to_root(movable, old_root, on_status=self.set_status)
            report = f"Đã chuyển {moved}/{len(movable)} profile."
            if errors:
                report += "\n\nKhông chuyển được:\n" + "\n".join(errors[:10])
            self._post(lambda: messagebox.showinfo("Chuyển profile", report, parent=self))

        self._run_async(work, "Chuyển profile xong.", accs=self._rows)

    # ------------------------------------------------------------------
    def sign_out(self) -> None:
        """Xoa dang nhap da luu roi quay ve man dang nhap.

        Khong dong han tool: an cua so chinh roi mo lai cong dang nhap ngay
        trong tien trinh nay, dang nhap xong thi hien lai. Danh sach acc va
        profile la cua may chu khong phai cua tai khoan LVC nen khong can dung
        lai gi -- chi doi ten hien tren header.
        """
        if not messagebox.askyesno(
                "Đăng xuất",
                "Xoá tài khoản và key tool đã lưu trên máy này?\n"
                "Bạn sẽ quay lại màn hình đăng nhập.",
                parent=self):
            return
        login.sign_out()

        self.withdraw()
        session = login.gate(self)
        if session is None:      # dong luon man dang nhap = thoat tool
            self._on_close()
            return
        self.session = session
        self._update_account_label()
        self._show_after_login()

    def _on_close(self) -> None:
        self._da_dong = True            # cac bo theo doi nen tu thoi
        try:                            # dong tool -> tra trinh duyet dang AN ve cho cu
            if getattr(self, "_an", None) is not None:
                self._an.hien_het()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.autoup.stop()
        except Exception:
            pass
        try:
            self.autoup_x.stop()
        except Exception:
            pass
        try:
            self.autoup_yt.stop()
        except Exception:
            pass

        # Proxy nam trong mozilla.cfg cua tung profile, khong con di qua relay cua
        # tool nua -- dong tool khong con lam trinh duyet mat mang.
        self.relays.stop_all()
        self.destroy()


# Helper test proxy da chuyen ve core/modun/check_proxy (ADR-028); giu ten cu.
from core.modun.check_proxy import (extract_exit_ip as _extract_exit_ip,  # noqa: E402
                                    subnet_key as _subnet_key,
                                    duplicate_subnet_report as _duplicate_subnet_report)


def _thoat_han(ma: int = 0) -> None:
    """THOAT HAN tien trinh sau khi cua so da dong.

    Loi that 29/09 (may khac): dong tool roi ma khong ghi de duoc "LVC Manager Profile.exe" —
    "file is open in LVC Manager Profile.exe". Python CHO moi viec nen cua ThreadPoolExecutor
    (dang bai video toi 23 phut, tao page...) chay xong moi thoat -> tien trinh song ngam, khong
    cua so, giu khoa file exe. _on_close da dung vong lap + relay; du lieu ghi kieu file tam +
    os.replace nen cat ngang khong hong file. Firefox dang mo la tien trinh rieng, khong bi tat.
    """
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(ma)


def run() -> None:
    try:
        app = App()
    except OSError as exc:
        # Vd accounts.json dang bi OneDrive / diet virus khoa: dung lai con hon mo len danh sach rong.
        import traceback
        traceback.print_exc()
        messagebox.showerror("LVC firefox", f"Không mở được dữ liệu:\n{exc}\n\n"
                             "Tắt chương trình đang giữ file rồi mở lại tool.")
        _thoat_han(1)
    if app.session is None:   # nguoi dung dong cong dang nhap
        _thoat_han(0)
    app.mainloop()
    _thoat_han(0)
