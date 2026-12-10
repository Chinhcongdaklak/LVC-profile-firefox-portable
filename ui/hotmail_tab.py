"""Tab "📧 Hotmail" — Y CHANG tool "LVC Read Hotmail" (D:\\congcode\\LVC readrehotmail, ui/main_window.py
+ ui/account_table.py + ui/import_dialog.py), dựng lại bằng customtkinter.

Tab con "Graph API": thanh nút (Nhập / Xóa dòng chọn / Xóa hết / Tìm kiếm / Hiện tất cả / Nhóm / Số luồng /
Tenant / Số mail / Đọc inbox / Lấy OTP) · bảng 14 cột (# · Đọc · Copy · ID · Email · Mật khẩu · Email khôi phục
· Email khôi phục 2 · Refresh token · Client ID · Proxy · Nhóm · Trạng thái · Mã) · chọn ĐÚNG 1 dòng là tự đọc
inbox · danh sách thẻ thư (trái) + nội dung thư (phải) · menu chuột phải Đọc/OTP/Sửa/Copy/Chuyển nhóm.

Nghiệp vụ: core/hotmail (đọc Graph -> IMAP, lưu refresh_token MS xoay vòng), core/hotmail_acc (kho acc),
core/hotmail_fmt (tự nhận diện cột khi nhập), core/hotmail_seen (thư đã đọc).
PROXY: tùy chọn — acc có proxy thì đi qua proxy đó, không có thì đi thẳng (IPv6 proxy không dùng cho Hotmail).
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import hotmail as hm
from core import hotmail_acc as ha
from core import hotmail_fmt as hf
from core import hotmail_seen as seen

PAD = 8
HINT_GRAPH = "Tự chạy qua Microsoft Graph API — GET /me/messages."
COLS = ["#", "Đọc", "Copy", "ID", "Email", "Mật khẩu", "Email khôi phục", "Email khôi phục 2",
        "Refresh token", "Client ID", "Proxy", "Nhóm", "Trạng thái", "Mã"]
MA_COT = ["stt", "doc", "copy", "uid", "email", "pass", "kp", "kp2", "rt", "cid", "proxy", "nhom", "tt", "ma"]
RONG = {"stt": 44, "doc": 84, "copy": 90, "uid": 120, "email": 210, "pass": 110, "kp": 170, "kp2": 150,
        "rt": 170, "cid": 130, "proxy": 130, "nhom": 90, "tt": 210, "ma": 80}
TAT_CA = "Tất cả"
CHUA_NHOM = "(chưa nhóm)"
DOC_SONG_SONG = 20          # tối đa số acc đọc cùng lúc (tránh mở hàng trăm kết nối)

# Bảng màu (sáng, tối) — giống thẻ thư của tool.
C = {"title": ("gray10", "gray92"), "muted": ("gray45", "gray60"), "accent": "#2f6fb0",
     "dot": "#2f81f7", "code_bg": ("#fff3cd", "#4d3b00"), "code": ("#8a5a00", "#ffd166"),
     "card": ("gray95", "gray20"), "card_sel": ("#bcd7ee", "#1f4e6e")}
_AVATAR = ["#4a86c5", "#c77d4a", "#4aae8c", "#a86fd1", "#c55a7a", "#5a9e5a", "#c7a94a"]


def _short(s: str, n: int) -> str:
    s = str(s or "")
    return s if len(s) <= n else s[:n] + "…"


# ====================================================================== hộp hỏi nhỏ
def hoi_mot_dong(parent, tieu_de: str, nhan: str, ban_dau: str = ""):
    """Hỏi một dòng chữ (cho phép để TRỐNG). Huỷ -> None."""
    kq = {"v": None}
    dlg = ctk.CTkToplevel(parent)
    dlg.title(tieu_de)
    dlg.geometry("520x170")
    dlg.transient(parent.winfo_toplevel())
    ctk.CTkLabel(dlg, text=nhan, anchor="w", justify="left", wraplength=490).pack(fill="x", padx=14, pady=(14, 6))
    o = ctk.CTkEntry(dlg)
    o.pack(fill="x", padx=14)
    o.insert(0, ban_dau or "")

    def ok(_e=None):
        kq["v"] = o.get()
        dlg.destroy()

    o.bind("<Return>", ok)
    o.bind("<Escape>", lambda _e: dlg.destroy())
    h = ctk.CTkFrame(dlg, fg_color="transparent")
    h.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(h, text="OK", width=90, command=ok).pack(side="right")
    ctk.CTkButton(h, text="Huỷ", width=80, fg_color="gray40", command=dlg.destroy).pack(side="right", padx=6)
    dlg.after(80, lambda: (dlg.grab_set(), o.focus_set(), o.select_range(0, "end")))
    parent.wait_window(dlg)
    return kq["v"]


def hoi_nhieu_dong(parent, tieu_de: str, nhan: str, ban_dau: str = ""):
    """Hỏi nhiều dòng chữ. Huỷ -> None."""
    kq = {"v": None}
    dlg = ctk.CTkToplevel(parent)
    dlg.title(tieu_de)
    dlg.geometry("560x380")
    dlg.transient(parent.winfo_toplevel())
    ctk.CTkLabel(dlg, text=nhan, anchor="w", justify="left", wraplength=530).pack(fill="x", padx=14, pady=(14, 6))
    box = ctk.CTkTextbox(dlg, wrap="none")
    box.pack(fill="both", expand=True, padx=14)
    if ban_dau:
        box.insert("1.0", ban_dau)

    def ok():
        kq["v"] = box.get("1.0", "end").rstrip("\n")
        dlg.destroy()

    h = ctk.CTkFrame(dlg, fg_color="transparent")
    h.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(h, text="OK", width=90, command=ok).pack(side="right")
    ctk.CTkButton(h, text="Huỷ", width=80, fg_color="gray40", command=dlg.destroy).pack(side="right", padx=6)
    dlg.after(80, lambda: (dlg.grab_set(), box.focus_set()))
    parent.wait_window(dlg)
    return kq["v"]


def hoi_chon(parent, tieu_de: str, nhan: str, lua_chon: list):
    """Chọn một mục trong danh sách. Huỷ -> None."""
    kq = {"v": None}
    dlg = ctk.CTkToplevel(parent)
    dlg.title(tieu_de)
    dlg.geometry("420x160")
    dlg.transient(parent.winfo_toplevel())
    ctk.CTkLabel(dlg, text=nhan, anchor="w").pack(fill="x", padx=14, pady=(14, 6))
    var = tk.StringVar(value=lua_chon[0] if lua_chon else "")
    ctk.CTkOptionMenu(dlg, variable=var, values=lua_chon or [""]).pack(fill="x", padx=14)

    def ok():
        kq["v"] = var.get()
        dlg.destroy()

    h = ctk.CTkFrame(dlg, fg_color="transparent")
    h.pack(fill="x", padx=14, pady=12)
    ctk.CTkButton(h, text="OK", width=90, command=ok).pack(side="right")
    ctk.CTkButton(h, text="Huỷ", width=80, fg_color="gray40", command=dlg.destroy).pack(side="right", padx=6)
    dlg.after(80, dlg.grab_set)
    parent.wait_window(dlg)
    return kq["v"]


class SoNho(ctk.CTkFrame):
    """Ô số có nút ▲▼ (thay QSpinBox của tool)."""

    def __init__(self, parent, tu: int, den: int, mac_dinh: int):
        super().__init__(parent, fg_color="transparent")
        self.tu, self.den = tu, den
        self.o = ctk.CTkEntry(self, width=44, justify="center")
        self.o.pack(side="left")
        self.o.insert(0, str(mac_dinh))
        cot = ctk.CTkFrame(self, fg_color="transparent")
        cot.pack(side="left", padx=(2, 0))
        ctk.CTkButton(cot, text="▲", width=18, height=13, font=ctk.CTkFont(size=8),
                      command=lambda: self.dat(self.get() + 1)).pack()
        ctk.CTkButton(cot, text="▼", width=18, height=13, font=ctk.CTkFont(size=8),
                      command=lambda: self.dat(self.get() - 1)).pack(pady=(1, 0))

    def get(self) -> int:
        try:
            v = int(str(self.o.get()).strip())
        except ValueError:
            v = self.tu
        return max(self.tu, min(self.den, v))

    def dat(self, v: int) -> None:
        v = max(self.tu, min(self.den, int(v)))
        self.o.delete(0, "end")
        self.o.insert(0, str(v))


# ====================================================================== hộp NHẬP TÀI KHOẢN
_NHAN_COT = [lbl for _k, lbl in hf.FIELD_LABELS]
_KHOA_CUA = {lbl: k for k, lbl in hf.FIELD_LABELS}
_NHAN_CUA = {k: lbl for k, lbl in hf.FIELD_LABELS}
_SEP = [("|", "|"), (",", ","), (";", ";"), ("\t", "Tab")]
_SEP_KHOA = {lbl: k for k, lbl in _SEP}
_SEP_NHAN = {k: lbl for k, lbl in _SEP}
HINT_NHAP = ("Dán danh sách acc (mỗi dòng một acc). Tool tự đoán mỗi cột là gì — cột nào sai thì tự chọn lại "
             "ở hàng “Định dạng cột”. Cột để “(bỏ qua)” sẽ không nhập.")


class NhapHotmailDialog(ctk.CTkToplevel):
    """Y chang ImportDialog của tool: tự đề xuất cột, chỉnh tay, xem trước, thêm/thay thế, chọn nhóm."""

    def __init__(self, parent, groups: list):
        super().__init__(parent)
        self.title("Nhập tài khoản")
        self.geometry("860x640")
        self.transient(parent.winfo_toplevel())
        self._groups = list(groups or [])
        self._touched = False
        self._hen = None
        self.ket_qua = None          # (accounts, thay_the: bool, nhom: str)
        self._build()
        self.after(80, lambda: (self.grab_set(), self.box.focus_set()))

    def _build(self):
        ctk.CTkLabel(self, text=HINT_NHAP, anchor="w", justify="left", wraplength=820,
                     text_color=C["muted"]).pack(fill="x", padx=12, pady=(12, 4))
        self.box = ctk.CTkTextbox(self, height=140, wrap="none")
        self.box.pack(fill="x", padx=12)
        self.box.bind("<KeyRelease>", lambda _e: self._hen_lam_moi())
        self.box.bind("<<Paste>>", lambda _e: self.after(50, self._hen_lam_moi))

        h = ctk.CTkFrame(self, fg_color="transparent")
        h.pack(fill="x", padx=12, pady=8)
        ctk.CTkButton(h, text="🔍 Tự đề xuất", width=110, fg_color="gray40",
                      command=self._tu_de_xuat).pack(side="left")
        ctk.CTkLabel(h, text="Dấu phân cách:").pack(side="left", padx=(12, 4))
        self.sep_var = tk.StringVar(value="|")
        ctk.CTkOptionMenu(h, variable=self.sep_var, values=[lbl for _k, lbl in _SEP], width=70,
                          command=lambda _v: self._xem_truoc()).pack(side="left")
        ctk.CTkLabel(h, text="  Nhập vào nhóm:").pack(side="left", padx=(8, 4))
        self.nhom = ctk.CTkComboBox(h, values=[CHUA_NHOM] + self._groups, width=170)
        self.nhom.set(CHUA_NHOM)
        self.nhom.pack(side="left")
        ctk.CTkButton(h, text="➕ Nhóm mới", width=100, fg_color="gray40",
                      command=self._nhom_moi).pack(side="left", padx=6)

        ctk.CTkLabel(self, text="Định dạng cột (trái → phải):", anchor="w",
                     text_color=C["muted"]).pack(fill="x", padx=12)
        luoi = ctk.CTkFrame(self, fg_color="transparent")
        luoi.pack(fill="x", padx=12, pady=(2, 6))
        self.cot_vars = []
        for i in range(hf.MAX_COLUMNS):
            v = tk.StringVar(value=_NHAN_COT[0])
            ctk.CTkOptionMenu(luoi, variable=v, values=_NHAN_COT, width=130,
                              command=lambda _v: self._doi_cot()).grid(row=i // 6, column=i % 6, padx=2, pady=2)
            self.cot_vars.append(v)

        ctk.CTkLabel(self, text="Xem trước:", anchor="w", text_color=C["muted"]).pack(fill="x", padx=12)
        khung = ctk.CTkFrame(self)
        khung.pack(fill="both", expand=True, padx=12)
        self.preview = ttk.Treeview(khung, show="headings", style="Accounts.Treeview", height=8)
        sb = ttk.Scrollbar(khung, orient="vertical", command=self.preview.yview)
        self.preview.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.preview.pack(fill="both", expand=True)

        d = ctk.CTkFrame(self, fg_color="transparent")
        d.pack(fill="x", padx=12, pady=8)
        ctk.CTkButton(d, text="Nạp từ file .txt…", width=130, fg_color="gray40",
                      command=self._nap_file).pack(side="left")
        self.che_do = tk.StringVar(value="them")
        ctk.CTkRadioButton(d, text="Thay thế danh sách", variable=self.che_do, value="thay").pack(side="left", padx=10)
        ctk.CTkRadioButton(d, text="Thêm vào (bỏ trùng email)", variable=self.che_do, value="them").pack(side="left")
        self.dem = ctk.CTkLabel(d, text="0 dòng", text_color=C["muted"])
        self.dem.pack(side="right")

        b = ctk.CTkFrame(self, fg_color="transparent")
        b.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkButton(b, text="OK", width=100, command=self._ok).pack(side="right")
        ctk.CTkButton(b, text="Cancel", width=90, fg_color="gray40", command=self.destroy).pack(side="right", padx=6)

    # ---------- định dạng / xem trước ----------
    def _text(self) -> str:
        return self.box.get("1.0", "end")

    def _sep(self) -> str:
        return _SEP_KHOA.get(self.sep_var.get(), "|")

    def _fields(self) -> list:
        return [_KHOA_CUA.get(v.get(), "") for v in self.cot_vars]

    def _dat_fields(self, fields: list) -> None:
        for v, k in zip(self.cot_vars, fields):
            v.set(_NHAN_CUA.get(k, _NHAN_COT[0]))

    def _hen_lam_moi(self):
        if self._hen:
            try:
                self.after_cancel(self._hen)
            except Exception:  # noqa: BLE001
                pass
        self._hen = self.after(300, self._sau_go)

    def _sau_go(self):
        self._hen = None
        if not self._touched:
            self._tu_de_xuat(giu_touched=True)
        else:
            self._xem_truoc()

    def _tu_de_xuat(self, giu_touched: bool = False):
        sep, fields = hf.detect(self._text())
        self.sep_var.set(_SEP_NHAN.get(sep, "|"))
        self._dat_fields(fields)
        if not giu_touched:
            self._touched = False
        self._xem_truoc()

    def _doi_cot(self):
        self._touched = True
        self._xem_truoc()

    def _xem_truoc(self):
        fields = self._fields()
        cot = [_NHAN_CUA[k] for k in fields if k]
        rows = hf.parse_rows(self._text(), self._sep(), fields)
        self.preview.delete(*self.preview.get_children())
        self.preview.configure(columns=[str(i) for i in range(len(cot))])
        for i, ten in enumerate(cot):
            self.preview.heading(str(i), text=ten)
            self.preview.column(str(i), width=140, anchor="w")
        for r in rows:
            self.preview.insert("", "end", values=r)
        total = len(hf.clean_lines(self._text()))
        warn = "" if "email" in fields else " — ⚠ chưa có cột Email"
        self.dem.configure(text=f"{total} dòng{warn}")

    def _nhom_moi(self):
        ten = hoi_mot_dong(self, "Nhóm mới", "Tên nhóm:")
        if ten and ten.strip():
            ten = ten.strip()
            if ten not in self._groups:
                self._groups.append(ten)
                self.nhom.configure(values=[CHUA_NHOM] + self._groups)
            self.nhom.set(ten)

    def _nap_file(self):
        duong = filedialog.askopenfilename(parent=self, filetypes=[("Text", "*.txt"), ("Tất cả", "*.*")])
        if not duong:
            return
        try:
            with open(duong, encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            self.dem.configure(text=f"Không đọc được file: {exc}")
            return
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self._touched = False
        self._tu_de_xuat()

    def _ok(self):
        g = self.nhom.get().strip()
        nhom = "" if g in ("", CHUA_NHOM) else g
        accs = hf.build_accounts(self._text(), self._sep(), self._fields(), group=nhom)
        if not accs:
            messagebox.showinfo("Nhập tài khoản", "Không có dòng nào nhập được (kiểm tra cột Email).", parent=self)
            return
        self.ket_qua = (accs, self.che_do.get() == "thay", nhom)
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.ket_qua


# ====================================================================== bảng acc (tab Graph API)
class BangHotmail(ctk.CTkFrame):
    """Y chang AccountTable của tool (backend Graph API)."""

    def __init__(self, parent, app, store: ha.HotmailStore, hint: str = HINT_GRAPH):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.store = store
        self._hint = hint
        self._group_filter = ""
        self._filter_terms = None
        self._last_messages: dict = {}     # email -> [thư]
        self._last_error: dict = {}        # email -> chuỗi lỗi
        self._inflight: set = set()        # email đang đọc
        self._cards: list = []
        self._the_hien = None              # khoá nội dung đang hiện ở khung thư
        self._cur_msg = None
        self._cur_index = -1
        self._hen_doc = None
        self._sem = threading.Semaphore(DOC_SONG_SONG)
        # Móc cho các lệnh cần trình duyệt / tab mail tạm (HotmailTab gắn vào).
        self.on_same_name = None           # (khoa_nguon, [email])
        self.on_recovery = None            # ([email khôi phục])
        self.trinh_duyet = None            # đối tượng có mo_hotmail / lay_token / mo_khoa
        self._build()
        self._reload()

    # ------------------------------------------------------------------ dựng
    def _build(self):
        ctk.CTkLabel(self, text=self._hint, anchor="w", text_color=C["muted"]).pack(fill="x", padx=PAD, pady=(PAD, 2))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=PAD, pady=(2, 2))
        ctk.CTkButton(bar, text="＋ Nhập tài khoản", width=130, command=self._import).pack(side="left")
        ctk.CTkButton(bar, text="🗑 Xóa dòng chọn", width=120, fg_color="gray40",
                      command=self._delete_selected).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="Xóa hết", width=70, fg_color="gray40", command=self._clear).pack(side="left")
        ctk.CTkButton(bar, text="🔍 Tìm kiếm", width=100, fg_color="gray40",
                      command=self._search).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="Hiện tất cả", width=95, fg_color="gray40",
                      command=self._clear_filter).pack(side="left")
        ctk.CTkLabel(bar, text="Nhóm:").pack(side="left", padx=(14, 4))
        self.group_var = tk.StringVar(value=TAT_CA)
        self.group_menu = ctk.CTkOptionMenu(bar, variable=self.group_var, values=[TAT_CA, CHUA_NHOM],
                                            width=140, command=lambda _v: self._on_group_filter())
        self.group_menu.pack(side="left")
        ctk.CTkButton(bar, text="＋", width=30, fg_color="gray40", command=self._new_group).pack(side="left", padx=(4, 2))
        ctk.CTkButton(bar, text="🗑", width=30, fg_color="gray40", command=self._delete_group).pack(side="left")

        bar2 = ctk.CTkFrame(self, fg_color="transparent")
        bar2.pack(fill="x", padx=PAD, pady=(2, 4))
        ctk.CTkLabel(bar2, text="Số luồng:").pack(side="left")
        self.threads = SoNho(bar2, 1, 20, 5)
        self.threads.pack(side="left", padx=(4, 14))
        ctk.CTkLabel(bar2, text="Tenant:").pack(side="left")
        self.tenant_var = tk.StringVar(value=hm.TENANTS[0])
        ctk.CTkOptionMenu(bar2, variable=self.tenant_var, values=list(hm.TENANTS),
                          width=130).pack(side="left", padx=(4, 14))
        ctk.CTkLabel(bar2, text="Số mail:").pack(side="left")
        self.count = SoNho(bar2, 1, 50, 5)
        self.count.pack(side="left", padx=(4, 14))
        ctk.CTkButton(bar2, text="Đọc inbox (dòng chọn)", width=160,
                      command=lambda: self._run_selected(False)).pack(side="left")
        ctk.CTkButton(bar2, text="Lấy OTP (dòng chọn)", width=150,
                      command=lambda: self._run_selected(True)).pack(side="left", padx=6)

        nen = "gray20" if ctk.get_appearance_mode() == "Dark" else "gray86"
        doc = tk.PanedWindow(self, orient="vertical", sashwidth=6, bd=0, bg=nen)
        doc.pack(fill="both", expand=True, padx=PAD)

        # --- bảng
        tren = ctk.CTkFrame(doc)
        self.tree = ttk.Treeview(tren, columns=MA_COT, show="headings", selectmode="extended",
                                 style="Accounts.Treeview")
        for ma, ten in zip(MA_COT, COLS):
            self.tree.heading(ma, text=ten)
            self.tree.column(ma, width=RONG[ma], minwidth=40,
                             anchor="center" if ma in ("stt", "doc", "copy") else "w", stretch=(ma == "tt"))
        self.tree.tag_configure("loi", foreground="#d9534f")
        self.tree.tag_configure("ok", foreground="#2e9e5b")
        sy = ttk.Scrollbar(tren, orient="vertical", command=self.tree.yview)
        sx = ttk.Scrollbar(tren, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Button-3>", self._popup_menu)
        self.tree.bind("<Control-a>", lambda _e: (self.tree.selection_set(self.tree.get_children()), "break")[1])
        doc.add(tren, minsize=160, height=300)

        # --- khu đọc thư: danh sách thẻ (trái) + nội dung (phải)
        ngang = tk.PanedWindow(doc, orient="horizontal", sashwidth=6, bd=0, bg=nen)
        doc.add(ngang, minsize=160)
        trai = ctk.CTkFrame(ngang, fg_color="transparent")       # PanedWindow không nhận thẳng ScrollableFrame
        self.msg_list = ctk.CTkScrollableFrame(trai, width=360)
        self.msg_list.pack(fill="both", expand=True)
        ngang.add(trai, minsize=300, width=380)
        phai = ctk.CTkFrame(ngang, fg_color="transparent")
        ngang.add(phai, minsize=300)
        cb = ctk.CTkFrame(phai, fg_color="transparent")
        cb.pack(fill="x", pady=(4, 4))
        ctk.CTkButton(cb, text="📥 Đọc inbox", width=100,
                      command=lambda: self._run_selected(False)).pack(side="left", padx=(4, 4))
        ctk.CTkButton(cb, text="📋 Copy mã", width=90, fg_color="gray40",
                      command=self._copy_current_code).pack(side="left")
        ctk.CTkButton(cb, text="📋 Copy nội dung", width=120, fg_color="gray40",
                      command=self._copy_current_body).pack(side="left", padx=4)
        ctk.CTkButton(cb, text="✓ Đã đọc hết", width=100, fg_color="gray40",
                      command=self._mark_all_read).pack(side="left")
        self.code_lbl = ctk.CTkLabel(cb, text="", text_color=C["code"], font=ctk.CTkFont(size=14, weight="bold"))
        self.code_lbl.pack(side="left", padx=12)
        self.viewer = ctk.CTkTextbox(phai, wrap="word")
        self.viewer.pack(fill="both", expand=True, padx=(4, 0))
        self._viet_viewer("")

        self.status_lbl = ctk.CTkLabel(self, text="", anchor="w", text_color=C["muted"])
        self.status_lbl.pack(fill="x", padx=PAD, pady=(2, 4))

    # ------------------------------------------------------------------ dữ liệu / bảng
    def _row_values(self, i: int, a) -> tuple:
        return (i + 1, "📥 Đọc", "📋 Copy", a.uid, a.email, a.password, a.recovery, a.recovery2,
                _short(a.refresh_token, 20), a.client_id, a.proxy, a.group, a.status, a.code)

    def _an(self, a) -> bool:
        if self._group_filter == CHUA_NHOM:
            if a.group != "":
                return True
        elif self._group_filter and a.group != self._group_filter:
            return True
        if self._filter_terms is not None:
            return not (a.uid.strip().lower() in self._filter_terms or a.email.strip().lower() in self._filter_terms)
        return False

    def _reload(self):
        chon = set(self.tree.selection())
        cuon = self.tree.yview()[0] if self.tree.get_children() else 0.0
        self.tree.delete(*self.tree.get_children())
        for i, a in enumerate(self.store.accounts):
            if self._an(a):
                continue
            st = (a.status or "").lower()
            the = ("loi",) if ("lỗi" in st or "thiếu" in st) else (("ok",) if st.startswith("ok") else ())
            self.tree.insert("", "end", iid=str(i), values=self._row_values(i, a), tags=the)
        giu = [i for i in chon if self.tree.exists(i)]
        if giu:
            self.tree.selection_set(giu)
        self.tree.yview_moveto(cuon)
        self._refresh_group_combo()

    def _cap_nhat_dong(self, a):
        """Vẽ lại MỘT dòng (trạng thái đổi liên tục lúc đăng nhập) — không dựng lại cả bảng."""
        try:
            i = self.store.accounts.index(a)
        except ValueError:
            return
        iid = str(i)
        if not self.tree.exists(iid):
            return
        st = (a.status or "").lower()
        the = ("loi",) if ("lỗi" in st or "thiếu" in st) else (("ok",) if st.startswith("ok") or "✓" in st else ())
        self.tree.item(iid, values=self._row_values(i, a), tags=the)

    def _refresh_group_combo(self):
        items = [TAT_CA] + self.store.all_groups() + [CHUA_NHOM]
        self.group_menu.configure(values=items)
        want = TAT_CA if not self._group_filter else self._group_filter
        self.group_var.set(want if want in items else TAT_CA)

    def _selected_rows(self) -> list:
        return sorted(int(i) for i in self.tree.selection() if int(i) < len(self.store.accounts))

    @staticmethod
    def _key(a) -> str:
        return (a.email or "").strip().lower()

    def _status(self, chu: str):
        self.status_lbl.configure(text=chu)

    # ------------------------------------------------------------------ chọn / bấm ô
    def _on_select(self, _e=None):
        if self._hen_doc:
            try:
                self.after_cancel(self._hen_doc)
            except Exception:  # noqa: BLE001
                pass
        self._hen_doc = self.after(250, self._auto_read)
        self._show_body()

    def _auto_read(self):
        """Chọn ĐÚNG 1 dòng -> tự đọc inbox dòng đó (bỏ qua nếu đang đọc / đã có kết quả / thiếu token)."""
        self._hen_doc = None
        rows = self._selected_rows()
        if len(rows) != 1:
            return
        a = self.store.accounts[rows[0]]
        k = self._key(a)
        if k in self._inflight or k in self._last_messages or k in self._last_error or a.thieu():
            return
        self._run_rows(rows, otp=False)

    def _on_click(self, e):
        if self.tree.identify_region(e.x, e.y) in ("heading", "separator"):
            return
        iid = self.tree.identify_row(e.y)
        col = self.tree.identify_column(e.x)
        if not iid or not col:
            return
        try:
            ma = MA_COT[int(col[1:]) - 1]
        except (ValueError, IndexError):
            return
        r = int(iid)
        if ma == "doc":
            self._read_row(r)
        elif ma == "copy":
            self._copy_email_row(r)

    def _read_row(self, row: int):
        if row >= len(self.store.accounts):
            return
        self.tree.selection_set(str(row))
        self._run_rows([row], otp=False)

    def _copy_email_row(self, row: int):
        if row >= len(self.store.accounts):
            return
        email = self.store.accounts[row].email
        self._clip(email)
        self._status(f"Đã copy: {email}")

    # ------------------------------------------------------------------ đọc inbox / OTP
    def _run_selected(self, otp: bool):
        rows = self._selected_rows()
        if not rows:
            self._status("Chưa chọn dòng nào.")
            return
        self._run_rows(rows, otp)

    def _run_rows(self, rows: list, otp: bool):
        tenant = self.tenant_var.get() or hm.TENANT_MAC_DINH
        so_mail = self.count.get()
        started = 0
        for r in rows:
            if r >= len(self.store.accounts):
                continue
            acc = self.store.accounts[r]
            miss = acc.thieu()
            if miss:
                acc.status = "Thiếu: " + ", ".join(miss)
                continue
            k = self._key(acc)
            if k in self._inflight:
                continue
            self._inflight.add(k)
            acc.status = "Đang xử lý…"
            threading.Thread(target=self._worker, args=(acc, otp, so_mail, tenant), daemon=True,
                             name="hotmail-doc").start()
            started += 1
        self._reload()
        self._status(f"Đang chạy {started} tài khoản…")

    def _worker(self, acc, otp: bool, so_mail: int, tenant: str):
        with self._sem:
            try:
                tk_, px = hm._tk_px(acc)
                kq = hm.otp_ket_qua(tk_, px, tenant) if otp else hm.doc_ket_qua(tk_, px, so_mail, tenant)
            except Exception as exc:  # noqa: BLE001
                kq = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300], "messages": [], "code": "",
                      "new_refresh_token": ""}
        self.app._post(lambda: self._on_done(acc, kq))

    @staticmethod
    def _ok_status(acc, msgs) -> str:
        new = seen.shared().unread_count(acc.email, msgs)
        return f"OK ({len(msgs)} mail, {new} mới)" if new else f"OK ({len(msgs)} mail)"

    def _on_done(self, acc, kq: dict):
        k = self._key(acc)
        self._inflight.discard(k)
        if acc not in self.store.accounts:
            return
        luu = False
        nrt = kq.get("new_refresh_token") or ""
        if nrt and nrt != acc.refresh_token:
            acc.refresh_token = nrt        # MS xoay vòng -> lưu bản mới, acc sống lâu (tránh AADSTS70000)
            luu = True
        msgs = kq.get("messages") or []
        if not kq.get("ok"):
            acc.status = f"Lỗi: {str(kq.get('error') or '')[:60]}"
            self._last_messages[k] = msgs
            self._last_error[k] = str(kq.get("error") or "")
        else:
            acc.status = self._ok_status(acc, msgs)
            code = kq.get("code") or (msgs[0].get("code") if msgs else "")
            if code:
                acc.code = code
                luu = True
            self._last_messages[k] = msgs
            self._last_error.pop(k, None)
        if luu:
            self.store.save()
        self._the_hien = None
        self._reload()
        i = str(self.store.accounts.index(acc))
        if self.tree.exists(i):
            self.tree.selection_set(i)
            self.tree.see(i)
        self._show_body()

    # ------------------------------------------------------------------ khung thư
    def _viet_viewer(self, chu: str):
        self.viewer.configure(state="normal")
        self.viewer.delete("1.0", "end")
        self.viewer.insert("1.0", chu)
        self.viewer.configure(state="disabled")

    def _xoa_the(self):
        for w in self.msg_list.winfo_children():
            w.destroy()
        self._cards = []

    def _acc_dang_xem(self):
        rows = self._selected_rows()
        return self.store.accounts[rows[0]] if rows else None

    def _show_body(self, ep: bool = False):
        """Khi chọn 1 acc: đổ DANH SÁCH thư của acc đó sang khung trái."""
        acc = self._acc_dang_xem()
        k = self._key(acc) if acc else ""
        msgs = self._last_messages.get(k) if acc else None
        khoa = (k, id(msgs), self._last_error.get(k))
        if not ep and khoa == self._the_hien:
            return
        self._the_hien = khoa
        self._xoa_the()
        self._cur_msg, self._cur_index = None, -1
        self.code_lbl.configure(text="")
        if acc is None:
            self._viet_viewer("")
            return
        err = self._last_error.get(k)
        if err:
            self._viet_viewer("LỖI (toàn văn — copy gửi lại nếu cần):\n\n" + err)
            return
        if not msgs:
            self._viet_viewer("(Chưa đọc hoặc không có mail. Chuột phải → Đọc inbox.)")
            return
        st = seen.shared()
        for i, m in enumerate(msgs):
            self._cards.append(self._make_card(i, m, not st.is_read(acc.email, m)))
        self._viet_viewer("← Bấm vào một thư bên trái để xem nội dung.")

    def _make_card(self, i: int, m: dict, unread: bool, truoc=None):
        """Một thẻ thư: chấm (thư mới) · avatar · người gửi + giờ · tiêu đề · địa chỉ + Mã."""
        ten = m.get("from_name") or m.get("from_addr") or "?"
        dia_chi = m.get("from_addr") or ""
        chu_dau = (ten.strip()[:1] or "?").upper()
        mau = _AVATAR[sum(ord(c) for c in (dia_chi or ten)) % len(_AVATAR)]
        dam = ctk.CTkFont(weight="bold") if unread else ctk.CTkFont(weight="normal")
        mau_chu = C["title"] if unread else C["muted"]

        card = ctk.CTkFrame(self.msg_list, fg_color=C["card_sel"] if i == self._cur_index else C["card"],
                            corner_radius=8)
        if truoc is not None:
            card.pack(fill="x", padx=4, pady=3, before=truoc)
        else:
            card.pack(fill="x", padx=4, pady=3)
        card.grid_columnconfigure(2, weight=1)
        dot = ctk.CTkFrame(card, width=8, height=8, corner_radius=4,
                           fg_color=C["dot"] if unread else "transparent")
        dot.grid(row=0, column=0, rowspan=3, padx=(8, 6))
        av = ctk.CTkLabel(card, text=chu_dau, width=38, height=38, corner_radius=19, fg_color=mau,
                          text_color="#ffffff", font=ctk.CTkFont(size=16, weight="bold"))
        av.grid(row=0, column=1, rowspan=3, padx=(0, 10), pady=8, sticky="n")
        dong1 = ctk.CTkFrame(card, fg_color="transparent")
        dong1.grid(row=0, column=2, sticky="w", pady=(8, 0))
        if unread:
            ctk.CTkLabel(dong1, text=" MỚI ", fg_color=C["accent"], text_color="#ffffff", corner_radius=8,
                         font=ctk.CTkFont(size=11, weight="bold"), height=18).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(dong1, text=ten, font=dam, text_color=mau_chu, anchor="w").pack(side="left")
        ctk.CTkLabel(dong1, text=f"  ·  {m.get('date') or ''}", text_color=C["muted"]).pack(side="left")
        ctk.CTkLabel(card, text=m.get("subject") or "(không tiêu đề)", font=dam, text_color=mau_chu,
                     anchor="w", justify="left", wraplength=300).grid(row=1, column=2, sticky="w")
        dong3 = ctk.CTkFrame(card, fg_color="transparent")
        dong3.grid(row=2, column=2, sticky="w", pady=(0, 8))
        ctk.CTkLabel(dong3, text=dia_chi, text_color=C["muted"], font=ctk.CTkFont(size=12)).pack(side="left")
        if m.get("code"):
            ctk.CTkLabel(dong3, text=f" Mã {m['code']} ", fg_color=C["code_bg"], text_color=C["code"],
                         corner_radius=9, font=ctk.CTkFont(size=12, weight="bold"),
                         height=18).pack(side="left", padx=8)

        def gan(w):
            w.bind("<Button-1>", lambda _e, i=i: self._show_message(i))
            w.bind("<Button-3>", lambda e, i=i: self._mail_list_menu(e, i))
            for c in w.winfo_children():
                gan(c)

        gan(card)
        return card

    def _ve_lai_the(self, i: int, unread: bool):
        acc = self._acc_dang_xem()
        msgs = self._last_messages.get(self._key(acc)) if acc else None
        if not msgs or not (0 <= i < len(self._cards)):
            return
        cu = self._cards[i]
        self._cards[i] = self._make_card(i, msgs[i], unread, truoc=cu)
        cu.destroy()

    def _show_message(self, index: int):
        """Bấm 1 thư -> hiện nội dung bên phải + đánh dấu đã đọc."""
        acc = self._acc_dang_xem()
        if acc is None:
            return
        msgs = self._last_messages.get(self._key(acc)) or []
        if not (0 <= index < len(msgs)):
            return
        m = msgs[index]
        cu = self._cur_index
        self._cur_msg, self._cur_index = m, index
        self._set_read([index], True)
        for j in {cu, index}:
            if 0 <= j < len(self._cards):
                self._cards[j].configure(fg_color=C["card_sel"] if j == index else C["card"])
        self.code_lbl.configure(text=f"Mã: {m['code']}" if m.get("code") else "")
        dau = f"{m.get('subject') or '(không tiêu đề)'}\nTừ: {hm.nguoi_gui(m)} · {m.get('date') or ''}"
        if m.get("code"):
            dau += f" · Mã: {m['code']}"
        than = m.get("body_text") or hm.bo_html(m.get("body_html") or "") or "(không có nội dung)"
        self._viet_viewer(dau + "\n" + "─" * 60 + "\n\n" + than)

    def _set_read(self, indexes: list, read: bool):
        acc = self._acc_dang_xem()
        if acc is None:
            return
        msgs = self._last_messages.get(self._key(acc)) or []
        picked = [msgs[i] for i in indexes if 0 <= i < len(msgs)]
        if not picked:
            return
        st = seen.shared()
        doi = [i for i in indexes if 0 <= i < len(msgs) and st.is_read(acc.email, msgs[i]) != read]
        if read:
            st.mark_read(acc.email, picked)
        else:
            st.mark_unread(acc.email, picked)
        for i in doi:
            self._ve_lai_the(i, not read)
        if acc.status.startswith("OK"):
            acc.status = self._ok_status(acc, msgs)
            i = str(self.store.accounts.index(acc))
            if self.tree.exists(i):
                self.tree.set(i, "tt", acc.status)

    def _mark_all_read(self):
        acc = self._acc_dang_xem()
        if acc is None:
            return
        n = len(self._last_messages.get(self._key(acc)) or [])
        self._set_read(list(range(n)), True)
        self._status("Đã đánh dấu mọi thư là đã đọc.")

    def _mail_list_menu(self, e, idx: int):
        acc = self._acc_dang_xem()
        if acc is None:
            return
        msgs = self._last_messages.get(self._key(acc)) or []
        if not (0 <= idx < len(msgs)):
            return
        da_doc = seen.shared().is_read(acc.email, msgs[idx])
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="✉ Đánh dấu chưa đọc" if da_doc else "✓ Đánh dấu đã đọc",
                         command=lambda: self._set_read([idx], not da_doc))
        menu.add_command(label="✓ Đánh dấu tất cả đã đọc", command=self._mark_all_read)
        menu.tk_popup(e.x_root, e.y_root)

    def _copy_current_code(self):
        m = self._cur_msg
        if m and m.get("code"):
            self._clip(m["code"])
            self._status(f"Đã copy mã: {m['code']}")
        else:
            self._status("Thư đang xem không có mã.")

    def _copy_current_body(self):
        m = self._cur_msg
        if not m:
            self._status("Chưa chọn thư nào.")
            return
        self._clip(m.get("body_text") or hm.bo_html(m.get("body_html") or ""))
        self._status("Đã copy nội dung thư.")

    # ------------------------------------------------------------------ menu chuột phải
    def _popup_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        rows = self._selected_rows()
        self._menu = self._dung_menu(rows)
        self._menu.tk_popup(e.x_root, e.y_root)

    def _dung_menu(self, rows: list) -> tk.Menu:
        has, one = bool(rows), len(rows) == 1

        def on(b):
            return "normal" if b else "disabled"

        m = tk.Menu(self, tearoff=0)
        m.add_command(label="📥 Đọc inbox", state=on(has), command=lambda: self._run_rows(rows, False))
        m.add_command(label="🔑 Lấy OTP (Graph API)", state=on(has), command=lambda: self._run_rows(rows, True))
        m.add_separator()
        m.add_command(label="🔓 Đăng nhập Hotmail lấy token", state=on(has), command=lambda: self._login_rows(rows))
        m.add_command(label="🔒 Mở khóa Press and Hold", state=on(has), command=lambda: self._unlock_rows(rows))
        m.add_command(label="🦊 Mở Firefox vào hotmail.com", state=on(one),
                      command=lambda: self._open_browser(rows[0]))
        same = tk.Menu(m, tearoff=0)
        for nhan, khoa in (("Tạo lvcmail24h cùng tên", "lvc"), ("Tạo getnada cùng tên", "getnada"),
                           ("Tạo fviainbox cùng tên", "fvia"), ("Tạo moakt cùng tên", "moakt")):
            same.add_command(label=nhan, command=lambda k=khoa: self._same_name(k, rows))
        m.add_cascade(label="✉ Tạo cùng tên (đổi đuôi)", menu=same, state=on(has))
        m.add_command(label="📩 Đọc email khôi phục", state=on(has), command=lambda: self._read_recovery(rows))
        m.add_separator()

        sua = tk.Menu(m, tearoff=0)
        for nhan, thuoc in (("ID", "uid"), ("Email", "email"), ("Mật khẩu", "password"),
                            ("Email khôi phục", "recovery"), ("Email khôi phục 2", "recovery2"), ("2FA", "twofa")):
            sua.add_command(label=nhan, state=on(one),
                            command=lambda t=thuoc, n=nhan: self._edit_field(rows[0], t, n))
        sua.add_command(label="Proxy (1 proxy cho mọi dòng chọn)", state=on(has),
                        command=lambda: self._edit_proxy(rows))
        sua.add_command(label="Proxy hàng loạt (mỗi dòng 1 proxy)…", state=on(has),
                        command=lambda: self._edit_proxy_bulk(rows))
        m.add_cascade(label="✏️ Sửa", menu=sua, state=on(has))

        cp = tk.Menu(m, tearoff=0)
        A = self.store.accounts
        for nhan, thuoc in (("ID", "uid"), ("Email", "email"), ("Mật khẩu", "password"),
                            ("Email khôi phục", "recovery"), ("Email khôi phục 2", "recovery2"), ("2FA", "twofa"),
                            ("Proxy", "proxy"), ("Mã OTP", "code"), ("Cả dòng gốc", "raw")):
            cp.add_command(label=nhan, command=lambda t=thuoc: self._copy([getattr(A[r], t) for r in rows]))
        cp.add_separator()
        for nhan, kieu in (("mail|pass", 1), ("mail|pass|mail khôi phục", 2),
                           ("mail|pass|mail khôi phục|token|client id", 3)):
            cp.add_command(label=nhan, command=lambda k=kieu: self._copy([ha.dong_dinh_dang(A[r], k) for r in rows]))
        m.add_cascade(label="📋 Copy", menu=cp, state=on(has))

        gm = tk.Menu(m, tearoff=0)
        for g in self.store.all_groups():
            gm.add_command(label=g, command=lambda g=g: self._move_to_group(rows, g))
        gm.add_separator()
        gm.add_command(label="(Bỏ nhóm)", command=lambda: self._move_to_group(rows, ""))
        gm.add_command(label="➕ Nhóm mới…", command=lambda: self._move_new_group(rows))
        m.add_cascade(label="📁 Chuyển nhóm", menu=gm, state=on(has))
        m.add_separator()
        m.add_command(label="Chọn tất cả", command=lambda: self.tree.selection_set(self.tree.get_children()))
        m.add_command(label="🗑 Xóa dòng chọn", state=on(has), command=self._delete_selected)
        return m

    # ------------------------------------------------------------------ lệnh cần trình duyệt / tab mail tạm
    def _accs(self, rows: list) -> list:
        return [self.store.accounts[r] for r in rows if r < len(self.store.accounts)]

    def _login_rows(self, rows: list):
        if self.trinh_duyet is None:
            self._status("Chưa nối được trình duyệt (cần Chromium 126 + playwright).")
            return
        self.trinh_duyet.lay_token(self, self._accs(rows))

    def _unlock_rows(self, rows: list):
        if self.trinh_duyet is None:
            self._status("Chưa nối được trình duyệt (cần Chromium 126 + playwright).")
            return
        self.trinh_duyet.mo_khoa(self, self._accs(rows))

    def _open_browser(self, row: int):
        if row >= len(self.store.accounts):
            return
        if self.trinh_duyet is None:
            self._status("Chưa nối được trình duyệt (cần Chromium 126).")
            return
        self.trinh_duyet.mo_hotmail(self, self.store.accounts[row])

    def _same_name(self, khoa: str, rows: list):
        emails = [a.email for a in self._accs(rows) if a.email]
        if emails and self.on_same_name:
            self.on_same_name(khoa, emails)

    def _read_recovery(self, rows: list):
        recs = []
        for a in self._accs(rows):
            if a.recovery:
                recs.append(a.recovery)
            if a.recovery2:
                recs.append(a.recovery2)
        if not recs:
            self._status("Dòng chọn không có email khôi phục.")
            return
        if self.on_recovery:
            self.on_recovery(recs)

    # ------------------------------------------------------------------ sửa / copy / nhóm
    def _copy(self, values: list):
        vals = [v for v in values if v]
        self._clip("\n".join(vals))
        self._status(f"Đã copy {len(vals)} dòng.")

    def _clip(self, text: str):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except tk.TclError:
            pass

    def _edit_field(self, row: int, attr: str, label: str):
        acc = self.store.accounts[row]
        moi = hoi_mot_dong(self, f"Sửa {label}", f"{label}:", getattr(acc, attr, ""))
        if moi is None:
            return
        setattr(acc, attr, moi.strip())
        self.store.save()
        self._reload()
        if self.tree.exists(str(row)):
            self.tree.selection_set(str(row))
        self._status(f"Đã cập nhật {label} cho {acc.label}.")

    def _edit_proxy(self, rows: list):
        cur = self.store.accounts[rows[0]].proxy if len(rows) == 1 else ""
        moi = hoi_mot_dong(self, "Đổi proxy", "Nhập proxy (vd 1.2.3.4:8080, 1.2.3.4:8080:user:pass hoặc "
                                             "user:pass@1.2.3.4:8080). Để trống để bỏ proxy.", cur)
        if moi is None:
            return
        moi = moi.strip()
        for r in rows:
            self.store.accounts[r].proxy = moi
        self.store.save()
        self._reload()
        self.tree.selection_set([str(r) for r in rows if self.tree.exists(str(r))])
        self._status(f"Đã bỏ proxy cho {len(rows)} dòng." if not moi else f"Đã đặt proxy cho {len(rows)} dòng: {moi}")

    def _edit_proxy_bulk(self, rows: list):
        tip = (f"Dán proxy cho {len(rows)} dòng đang chọn — MỖI DÒNG 1 PROXY, gán lần lượt theo thứ tự.\n"
               "Ít proxy hơn số dòng thì lặp lại vòng; để trống hết = bỏ proxy.")
        cur = "\n".join(self.store.accounts[r].proxy for r in rows)
        text = hoi_nhieu_dong(self, "Proxy hàng loạt", tip, cur)
        if text is None:
            return
        ds = [x.strip() for x in text.splitlines() if x.strip()]
        for n, r in enumerate(rows):
            self.store.accounts[r].proxy = ds[n % len(ds)] if ds else ""
        self.store.save()
        self._reload()
        self._status(f"Đã gán proxy cho {len(rows)} dòng ({len(ds)} proxy)." if ds
                     else f"Đã bỏ proxy cho {len(rows)} dòng.")

    def _move_to_group(self, rows: list, group: str):
        for r in rows:
            if r < len(self.store.accounts):
                self.store.accounts[r].group = group
        if group:
            self.store.add_group(group)
        self.store.save()
        self._reload()
        self._status(f"Đã chuyển {len(rows)} acc sang nhóm '{group or CHUA_NHOM}'.")

    def _move_new_group(self, rows: list):
        ten = hoi_mot_dong(self, "Nhóm mới", "Tên nhóm:")
        if ten and ten.strip():
            self._move_to_group(rows, ten.strip())

    def _on_group_filter(self):
        t = self.group_var.get()
        self._group_filter = "" if t == TAT_CA else t
        self._reload()

    def _new_group(self):
        ten = hoi_mot_dong(self, "Nhóm mới", "Tên nhóm:")
        if ten and ten.strip():
            self.store.add_group(ten.strip())
            self._group_filter = ten.strip()
            self._reload()

    def _delete_group(self):
        g = self._group_filter
        if not g or g == CHUA_NHOM:
            messagebox.showinfo("Xóa nhóm", "Hãy chọn một nhóm cụ thể ở ô Nhóm rồi mới xóa.", parent=self)
            return
        others = [x for x in self.store.all_groups() if x != g]
        target = hoi_chon(self, f"Xóa nhóm '{g}'", "Chuyển các tài khoản của nhóm này sang:", [CHUA_NHOM] + others)
        if target is None:
            return
        tgt = "" if target == CHUA_NHOM else target
        n = 0
        for a in self.store.accounts:
            if a.group == g:
                a.group = tgt
                n += 1
        self.store.remove_group(g)
        self.store.save()
        self._group_filter = ""
        self._reload()
        self._status(f"Đã xóa nhóm '{g}', chuyển {n} acc sang '{target}'.")

    # ------------------------------------------------------------------ nhập / xóa / tìm
    def _import(self):
        kq = NhapHotmailDialog(self, self.store.all_groups()).show()
        if not kq:
            return
        accs, thay, nhom = kq
        if thay:
            n = self.store.set_accounts(accs)
            self._last_messages.clear()
            self._last_error.clear()
            self._status(f"Đã nạp {n} tài khoản (thay thế).")
        else:
            n = self.store.add_accounts(accs)
            self._status(f"Đã thêm {n} tài khoản mới.")
        if nhom:
            self.store.add_group(nhom)
        self._reload()

    def _delete_selected(self):
        rows = self._selected_rows()
        if rows:
            self.store.remove_indexes(rows)
            self.tree.selection_set([])
            self._reload()
            self._show_body(ep=True)

    def _clear(self):
        if not self.store.accounts:
            return
        if messagebox.askyesno("Xóa hết", "Xóa toàn bộ tài khoản?", parent=self):
            self.store.clear()
            self._last_messages.clear()
            self._last_error.clear()
            self._reload()
            self._show_body(ep=True)

    def _search(self):
        text = hoi_nhieu_dong(self, "Tìm kiếm tài khoản",
                              "Nhập ID hoặc hotmail để tìm — MỖI DÒNG MỘT (để trống = hiện tất cả):")
        if text is None:
            return
        terms = {t.strip().lower() for t in text.splitlines() if t.strip()}
        if not terms:
            self._clear_filter()
            return
        self._filter_terms = terms
        self._reload()
        found = sum(1 for a in self.store.accounts
                    if a.uid.strip().lower() in terms or a.email.strip().lower() in terms)
        self._status(f"Lọc: hiện {found}/{len(self.store.accounts)} tài khoản khớp ({len(terms)} từ khóa). "
                     "Bấm 'Hiện tất cả' để bỏ lọc.")

    def _clear_filter(self):
        self._filter_terms = None
        self._reload()
        self._status("Đã hiện tất cả tài khoản.")


# ====================================================================== tab chính
class HotmailTab(ctk.CTkFrame):
    """Tab "📧 Hotmail" = cửa sổ tool LVC Read Hotmail: tab con "Graph API" (+ các nguồn mail tạm)."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.store = ha.HotmailStore()
        self.tabs = ctk.CTkTabview(self, anchor="w")
        self.tabs.pack(fill="both", expand=True, padx=4, pady=4)
        t = self.tabs.add("Graph API")
        self.graph = BangHotmail(t, app, self.store)
        self.graph.pack(fill="both", expand=True)
        self.graph.on_same_name = self._make_same_name
        self.graph.on_recovery = self._read_recovery
        try:
            from .hotmail_trinh_duyet import TrinhDuyetHotmail
            self.graph.trinh_duyet = TrinhDuyetHotmail(app)
        except Exception:  # noqa: BLE001  (thiếu playwright -> 3 lệnh trình duyệt báo rõ, phần đọc mã vẫn chạy)
            self.graph.trinh_duyet = None
        self._dung_mail_tam()

    # ------------------------------------------------------------- các nguồn mail tạm
    def _dung_mail_tam(self):
        """4 tab con mail tạm — y chang tool: lvcmail24h (POP3) + getnada/fvia/moakt (REST)."""
        self.providers = {}          # khoá nguồn -> tab
        self._domain_provider = {}   # đuôi (chữ thường) -> khoá nguồn
        try:
            import os
            from core.rhm.paths import base_dir
            from core.rhm.inboxes import api as inboxes_api
            from core.rhm.fvia import api as fvia_api
            from core.rhm.moakt import api as moakt_api
            from .tempmail_tab import InboxesTab, TempMailTab
        except Exception as e:  # noqa: BLE001  (thiếu requests/… -> chỉ có tab Graph API)
            self.graph.on_same_name = lambda khoa, emails: self.graph._status(
                f"Không dựng được tab mail tạm: {e}")
            self.graph.on_recovery = lambda emails: self.graph._status(
                f"Không dựng được tab mail tạm: {e}")
            return

        t = self.tabs.add("lvcmail24h.com")
        lvc = TempMailTab(t, self.app)
        lvc.pack(fill="both", expand=True)
        t = self.tabs.add("Inboxes/getnada")
        getnada = InboxesTab(t, self.app, inboxes_api,
                             hint="Đọc mail tạm inboxes.com / getnada.com (API công khai, không cần key). "
                                  "Mỗi tên@đuôi là một hộp thư catch-all; thư bị xóa sau 7 ngày.")
        getnada.pack(fill="both", expand=True)
        t = self.tabs.add("Fviainboxes")
        fvia = InboxesTab(t, self.app, fvia_api,
                          os.path.join(base_dir(), "data", "fviainboxes_accounts.json"),
                          "Đọc mail tạm fviainboxes.com (API công khai, không cần key).")
        fvia.pack(fill="both", expand=True)
        t = self.tabs.add("Moakt")
        moakt = InboxesTab(t, self.app, moakt_api,
                           os.path.join(base_dir(), "data", "moakt_accounts.json"),
                           "Đọc mail tạm moakt.com — nhập tên@đuôi, tool tự tạo (nhận) địa chỉ.")
        moakt.pack(fill="both", expand=True)

        self.providers = {"lvc": (lvc, ["lvcmail24h.com"]),
                          "getnada": (getnada, list(inboxes_api.DOMAINS)),
                          "fvia": (fvia, list(fvia_api.DOMAINS)),
                          "moakt": (moakt, list(moakt_api.DOMAINS))}
        for khoa, (_tab, doms) in self.providers.items():
            for d in doms:
                self._domain_provider.setdefault(d.lower(), khoa)

    def _make_same_name(self, khoa_nguon: str, emails: list):
        """Chuyển sang tab nguồn đã chọn và tạo hộp thư cùng tên (đổi sang đuôi của nguồn)."""
        ent = self.providers.get(khoa_nguon)
        if not ent:
            self.graph._status("Chưa dựng được tab mail tạm.")
            return
        tab = ent[0]
        try:
            self.tabs.set(self._ten_tab(tab))
        except Exception:  # noqa: BLE001
            pass
        tab.create_same_name(list(emails))

    def _read_recovery(self, emails: list):
        """Gom email khôi phục theo đuôi -> nhảy tới tab nguồn tương ứng và đọc."""
        if not self.providers:
            self.graph._status("Chưa dựng được tab mail tạm.")
            return
        groups: dict = {}
        la = []
        for em in emails:
            em = (em or "").strip().lower()
            if "@" not in em:
                continue
            khoa = self._domain_provider.get(em.rsplit("@", 1)[1])
            (groups.setdefault(khoa, []).append(em) if khoa else la.append(em))
        tab_dau = None
        for khoa, addrs in groups.items():
            tab = self.providers[khoa][0]
            tab_dau = tab_dau or tab
            tab.open_addresses(addrs)
        if tab_dau is not None:
            try:
                self.tabs.set(self._ten_tab(tab_dau))
            except Exception:  # noqa: BLE001
                pass
        if la and not groups:
            self.graph._status("Email khôi phục không thuộc nguồn nào trong tool: " + ", ".join(la[:3]))

    def _ten_tab(self, tab):
        for khoa, (t, _d) in self.providers.items():
            if t is tab:
                return {"lvc": "lvcmail24h.com", "getnada": "Inboxes/getnada",
                        "fvia": "Fviainboxes", "moakt": "Moakt"}[khoa]
        return "Graph API"
