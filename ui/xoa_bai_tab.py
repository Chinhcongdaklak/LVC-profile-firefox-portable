"""Tab "🗑 Xoá bài viết" — xoá bài đã đăng của fanpage theo KHOẢNG NGÀY + THỂ LOẠI bằng Graph API (token page).

Bảng: STT · acc FB · fanpage · từ ngày · đến ngày · thể loại · trạng thái. Mỗi DÒNG = một fanpage của một acc.
XOÁ BẰNG COOKIE: tool TỰ LẤY token từ cookie/phiên của acc (mở trình duyệt acc 1 lần, derive_token) rồi xoá
qua Graph API đúng như source tham khảo — người dùng KHÔNG dán token. "🔎 Quét fanpage" cũng tự lấy token.
bấm đúp ô fanpage để gõ ID tay; bấm đúp ô ngày/thể loại để sửa. Hàng "Đề xuất" đặt nhanh khoảng ngày:
CẢ NĂM (chọn năm), TRƯỚC NGÀY (xoá sạch bài cũ hơn một ngày mốc), CŨ HƠN N ngày/tháng/năm, và "📊 Đếm theo năm"
đọc hết bài của page rồi báo mỗi năm còn bao nhiêu bài để người dùng biết mà chọn. "🔍 Quét trước" CHỈ ĐẾM; "🗑 Xoá thật" hỏi xác
nhận kèm số bài đã đếm rồi mới xoá. Nghiệp vụ ở core/fbxoabai + mô-đun xoa_bai (ADR-029); tab chỉ vẽ/dịch.
Token là bí mật: lưu data/xoa_bai.json (gitignore), nhật ký chỉ in dạng che.
"""

from __future__ import annotations

import json
import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import fbxoabai as xb
from core import modun
from core.modun import tat_ca
from .dialogs import AccountPickerDialog, SimplePromptDialog

PAD = 8
TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = (("stt", "STT", 44, "center"), ("acc", "Acc FB", 130, "w"),
        ("cookie", "Cookie", 70, "center"), ("ck_tt", "TT cookie", 104, "center"),
        ("token", "Token", 150, "w"), ("page", "Fanpage", 200, "w"),
        ("tu", "Từ ngày", 96, "center"), ("den", "Đến ngày", 96, "center"),
        ("loai", "Thể loại", 84, "center"), ("tt", "Trạng thái", 220, "w"))
NHAN_LOAI = [n for _, n in xb.LOAI]
CD_KHOANG, CD_GAN_DAY, CD_NAM, CD_TRUOC, CD_CU_HON = (
    "📆 Khoảng ngày", "🕘 N ngày gần đây", "📅 Cả năm", "⏮ Trước ngày", "⌛ Cũ hơn N")
CHE_DO = (CD_KHOANG, CD_GAN_DAY, CD_NAM, CD_TRUOC, CD_CU_HON)


def _khoa(acc_id: str, page_id: str) -> str:
    return f"{acc_id}|{page_id}"


class XoaBaiTab(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        #: Dòng bảng: {khoa: {acc_id, page_id, page_ten, token, tu, den, loai, tt}} — giữ thứ tự.
        self._dong: dict = {}
        self._acc_token: dict = {}          # id acc -> token LẤY TỪ COOKIE (cache phiên, bí mật)
        self._ck_tt: dict = {}              # id acc -> trạng thái cookie lần kiểm gần nhất
        self._running = False
        self._stopped = False
        self._restoring = False
        self._build()
        self._restore_cfg()

    # ------------------------------------------------------------------ dựng
    @staticmethod
    def _cfg_path() -> str:
        return os.path.join(TOOL_DIR, "data", "xoa_bai.json")

    def _build(self) -> None:
        dam = ctk.CTkFont(weight="bold")
        # Hàng 1: acc + token + quét page
        r1 = ctk.CTkFrame(self)
        r1.pack(fill="x", padx=PAD, pady=(PAD, 4))
        ctk.CTkButton(r1, text="👤 Chọn acc", width=110, command=self._pick_accounts).pack(side="left", padx=(8, 4), pady=6)
        ctk.CTkButton(r1, text="🔎 Quét fanpage", width=120, fg_color="#2f6f9f",
                      command=self._quet_page).pack(side="left", padx=4, pady=6)
        ctk.CTkButton(r1, text="➕ Nhập ID page", width=120, command=self._them_page_tay).pack(side="left", padx=4, pady=6)
        ctk.CTkButton(r1, text="🗑 Xoá dòng", width=100, fg_color="gray40",
                      command=self._xoa_dong).pack(side="left", padx=4, pady=6)
        self.ck_btn = ctk.CTkButton(r1, text="🔍 Kiểm cookie", width=120, fg_color="#2f7f5f",
                                    command=self._kiem_cookie)
        self.ck_btn.pack(side="left", padx=4, pady=6)
        self.token_btn = ctk.CTkButton(r1, text="🔑 Lấy token", width=112, fg_color="#2f7f5f",
                                       command=self._lay_token_chon)
        self.token_btn.pack(side="left", padx=4, pady=6)
        self.lbl_token = ctk.CTkLabel(r1, text="", text_color="gray60")
        self.lbl_token.pack(side="right", padx=8)

        # Khối "⏱ Thời điểm xoá": chọn CÁCH tính khoảng ngày -> chỉ hiện ô của cách đó -> xem trước
        # -> MỘT nút "Áp dụng thời gian xoá vào acc" (dòng đang chọn; không chọn = mọi dòng).
        khoi = ctk.CTkFrame(self, border_width=2, border_color=("gray60", "gray35"))
        khoi.pack(fill="x", padx=PAD, pady=4)
        ra = ctk.CTkFrame(khoi, fg_color="transparent")
        ra.pack(fill="x", padx=6, pady=(6, 2))
        ctk.CTkLabel(ra, text="⏱ Thời điểm xoá", font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=(4, 10))
        self.che_do_seg = ctk.CTkSegmentedButton(ra, values=list(CHE_DO), command=self._doi_che_do)
        self.che_do_seg.pack(side="left", pady=2)
        ctk.CTkLabel(ra, text="Thể loại", font=dam).pack(side="left", padx=(16, 4))
        self.loai_menu = ctk.CTkOptionMenu(ra, width=100, values=NHAN_LOAI, command=lambda _v: self._xem_truoc())
        self.loai_menu.set(xb.NHAN_LOAI["video"])   # mặc định xoá VIDEO fanpage
        self.loai_menu.pack(side="left", pady=2)

        # Hàng ô nhập: mỗi cách một khung con, chỉ khung của cách đang chọn được hiện.
        self._o_nhap = ctk.CTkFrame(khoi, fg_color="transparent")
        self._o_nhap.pack(fill="x", padx=6, pady=2)
        self._khung_cd: dict = {}

        f = self._khung_cd[CD_KHOANG] = ctk.CTkFrame(self._o_nhap, fg_color="transparent")
        ctk.CTkLabel(f, text="Từ ngày", font=dam).pack(side="left", padx=(4, 4))
        self.tu_entry = ctk.CTkEntry(f, width=100, placeholder_text="dd/mm/yyyy (trống = từ đầu)")
        self.tu_entry.pack(side="left", pady=4)
        ctk.CTkLabel(f, text="Đến ngày", font=dam).pack(side="left", padx=(10, 4))
        self.den_entry = ctk.CTkEntry(f, width=100, placeholder_text="dd/mm/yyyy")
        self.den_entry.pack(side="left", pady=4)
        ctk.CTkLabel(f, text="(để trống Đến = tới hôm nay)", text_color="gray55").pack(side="left", padx=8)

        f = self._khung_cd[CD_GAN_DAY] = ctk.CTkFrame(self._o_nhap, fg_color="transparent")
        ctk.CTkLabel(f, text="Bài đăng trong", font=dam).pack(side="left", padx=(4, 4))
        self.so_ngay_entry = ctk.CTkEntry(f, width=56)
        self.so_ngay_entry.insert(0, "30")
        self.so_ngay_entry.pack(side="left", pady=4)
        ctk.CTkLabel(f, text="ngày gần đây").pack(side="left", padx=(4, 10))
        for nhan, ngay in (("7", 7), ("30", 30), ("90", 90), ("365", 365)):
            ctk.CTkButton(f, text=nhan, width=44, fg_color="gray40",
                          command=lambda n=ngay: self._dat_so_ngay(n)).pack(side="left", padx=2, pady=4)

        f = self._khung_cd[CD_NAM] = ctk.CTkFrame(self._o_nhap, fg_color="transparent")
        ctk.CTkLabel(f, text="Mọi bài trong năm", font=dam).pack(side="left", padx=(4, 4))
        self.nam_menu = ctk.CTkOptionMenu(f, width=86, values=[str(n) for n in xb.cac_nam()],
                                          command=lambda _v: self._xem_truoc())
        self.nam_menu.set(str(xb.nam_hien_tai()))
        self.nam_menu.pack(side="left", pady=4)

        f = self._khung_cd[CD_TRUOC] = ctk.CTkFrame(self._o_nhap, fg_color="transparent")
        ctk.CTkLabel(f, text="Mọi bài TRƯỚC ngày", font=dam).pack(side="left", padx=(4, 4))
        self.truoc_entry = ctk.CTkEntry(f, width=100, placeholder_text="dd/mm/yyyy")
        self.truoc_entry.pack(side="left", pady=4)
        ctk.CTkLabel(f, text="(không gồm chính ngày đó)", text_color="gray55").pack(side="left", padx=8)

        f = self._khung_cd[CD_CU_HON] = ctk.CTkFrame(self._o_nhap, fg_color="transparent")
        ctk.CTkLabel(f, text="Bài CŨ HƠN", font=dam).pack(side="left", padx=(4, 4))
        self.cu_hon_entry = ctk.CTkEntry(f, width=46)
        self.cu_hon_entry.insert(0, "6")
        self.cu_hon_entry.pack(side="left", pady=4)
        self.don_vi_menu = ctk.CTkOptionMenu(f, width=84, values=[n for _, n in xb.DON_VI],
                                             command=lambda _v: self._xem_truoc())
        self.don_vi_menu.set(xb.NHAN_DON_VI["thang"])
        self.don_vi_menu.pack(side="left", padx=(4, 0), pady=4)
        ctk.CTkLabel(f, text="tính từ hôm nay").pack(side="left", padx=6)

        for e in (self.tu_entry, self.den_entry, self.so_ngay_entry, self.truoc_entry, self.cu_hon_entry):
            e.bind("<KeyRelease>", lambda _e: self._xem_truoc(), add="+")

        # Hàng cuối khối: xem trước + nút áp dụng + đếm theo năm
        rc = ctk.CTkFrame(khoi, fg_color="transparent")
        rc.pack(fill="x", padx=6, pady=(2, 6))
        self.ap_btn = ctk.CTkButton(rc, text="✓ Áp dụng thời gian xoá vào acc", width=230, height=32,
                                    fg_color="#2f7f3f", hover_color="#286b35",
                                    font=ctk.CTkFont(size=13, weight="bold"), command=self._ap_dong)
        self.ap_btn.pack(side="left", padx=(4, 8))
        self.dem_nam_btn = ctk.CTkButton(rc, text="📊 Đếm theo năm", width=130, fg_color="#6a4fa5",
                                         command=self._dem_nam)
        self.dem_nam_btn.pack(side="left", padx=4)
        self.xem_lbl = ctk.CTkLabel(rc, text="", anchor="w")
        self.xem_lbl.pack(side="left", padx=10, fill="x", expand=True)
        self.che_do_seg.set(CD_KHOANG)
        self._doi_che_do(CD_KHOANG)

        # Hàng 3: bảng
        box = ctk.CTkFrame(self)
        box.pack(fill="both", expand=True, padx=PAD, pady=4)
        self.tree = ttk.Treeview(box, columns=[c[0] for c in COLS], show="headings",
                                 selectmode="extended", style="Accounts.Treeview", height=10)
        for k, t, w, a in COLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor=a, stretch=(k in ("page", "tt")))
        self.tree.bind("<Double-1>", self._sua_o)
        self.tree.bind("<Button-3>", self._menu_chuot_phai)
        # Kéo chuột chọn nhiều dòng (Ctrl/Shift vẫn như Treeview thường) + Ctrl+A chọn hết.
        self._drag_anchor = None
        self.tree.bind("<Button-1>", self._drag_start, add="+")
        self.tree.bind("<B1-Motion>", self._drag_select, add="+")
        self.tree.bind("<Control-a>", self._chon_het)
        self.tree.bind("<Control-A>", self._chon_het)
        self._menu = tk.Menu(self.tree, tearoff=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Hàng 4: chạy
        r4 = ctk.CTkFrame(self)
        r4.pack(fill="x", padx=PAD, pady=4)
        self.quet_btn = ctk.CTkButton(r4, text="🔍 Quét trước (chỉ đếm)", width=170, fg_color="#2f6f9f",
                                      command=lambda: self._run(dry=True))
        self.quet_btn.pack(side="left", padx=(8, 4), pady=6)
        self.xoa_btn = ctk.CTkButton(r4, text="🗑 Xoá thật", width=110, fg_color="#a33",
                                     command=lambda: self._run(dry=False))
        self.xoa_btn.pack(side="left", padx=4, pady=6)
        self.stop_btn = ctk.CTkButton(r4, text="⏹ Dừng", width=80, fg_color="gray40",
                                      command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=4, pady=6)
        ctk.CTkLabel(r4, text="Số bài muốn xoá (0=hết)").pack(side="left", padx=(12, 2))
        self.gioi_han_entry = ctk.CTkEntry(r4, width=56)
        self.gioi_han_entry.insert(0, "0")
        self.gioi_han_entry.pack(side="left")
        ctk.CTkLabel(r4, text="Luồng xoá").pack(side="left", padx=(12, 2))
        self.luong_xoa_entry = ctk.CTkEntry(r4, width=44)
        self.luong_xoa_entry.insert(0, "10")           # mac dinh 10 luong xoa bai
        self.luong_xoa_entry.pack(side="left")
        ctk.CTkLabel(r4, text="Luồng page").pack(side="left", padx=(12, 2))
        self.luong_entry = ctk.CTkEntry(r4, width=44)
        self.luong_entry.insert(0, "2")
        self.luong_entry.pack(side="left")
        ctk.CTkLabel(r4, text="Cách nhau (giây)").pack(side="left", padx=(12, 2))
        self.cach_entry = ctk.CTkEntry(r4, width=50)
        self.cach_entry.insert(0, "0")                 # song song thi khoi cach nhau
        self.cach_entry.pack(side="left")
        ctk.CTkLabel(r4, text="TXT").pack(side="left", padx=(12, 2))
        self.txt_entry = ctk.CTkEntry(r4, width=180, placeholder_text="ghi bài đã xoá")
        self.txt_entry.pack(side="left")
        ctk.CTkButton(r4, text="…", width=30, command=self._pick_txt).pack(side="left", padx=(2, 8))

        # Hàng 5: nhật ký
        self.log_box = ctk.CTkTextbox(self, height=120)
        self.log_box.pack(fill="both", expand=True, padx=PAD, pady=(0, PAD))
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------------ tiện ích
    def _log(self, text: str) -> None:
        def ghi():
            try:
                self.log_box.configure(state="normal")
                self.log_box.insert("end", time.strftime("%H:%M:%S ") + text + "\n")
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
            except tk.TclError:
                pass
        self.app._post(ghi)

    def _int(self, entry, mac: int) -> int:
        try:
            return max(0, int(entry.get().strip() or mac))
        except ValueError:
            return mac

    def _chon(self) -> list:
        return [k for k in self.tree.selection() if k in self._dong]

    def _cookie_acc(self, acc_id: str) -> str:
        """Cookie TEXT của acc — kèm mỗi request Graph.

        Lấy THẲNG cookie trong bảng Quản lý acc (người dùng chốt 07/10: "cookie lấy từ bảng
        quản lý acc có sẵn") — đó cũng là cookie hiện ở cột "Cookie" của tab này, nhìn sao
        thì chạy vậy. Ô cookie trong bảng rỗng thì mới đọc tạm cookie tươi trong profile;
        muốn cập nhật ô đó thì bấm chuột phải acc > "🍪 Lấy lại cookie mới (từ profile)".
        """
        acc = self.app.store.get(acc_id) if hasattr(self.app, "store") else None
        if acc is None:
            return ""
        xb.dang_ky_proxy(acc)
        ck = (getattr(acc, "cookie", "") or "").strip()
        if ck:
            return ck
        try:
            from core.modun.check_tuong import cookie_cua_acc
            return cookie_cua_acc(self.app.manager, acc)
        except Exception:  # noqa: BLE001
            return ""

    def _co_cookie(self, acc_id: str) -> bool:
        """Acc có cookie để gửi kèm request không (cookie đã lưu, hoặc có profile Firefox để lấy tươi).
        Kiểm nhẹ (không đọc sqlite mỗi lần vẽ)."""
        acc = self.app.store.get(acc_id) if hasattr(self.app, "store") else None
        if acc is None:
            return False
        if (getattr(acc, "cookie", "") or "").strip():
            return True
        try:
            return bool(self.app.manager.is_installed(acc))
        except Exception:  # noqa: BLE001
            return False

    def _o_cookie(self, acc_id: str) -> str:
        """Cot "Cookie": so cookie facebook acc dang co. Dem NHE (khong doc sqlite moi lan ve)."""
        acc = self.app.store.get(acc_id) if hasattr(self.app, "store") else None
        if acc is None:
            return "—"
        so = 0
        try:
            from core import cookies as _ck
            so = len([c for c in _ck.parse(getattr(acc, "cookie", "") or "",
                                           default_domain=".facebook.com")])
        except Exception:  # noqa: BLE001
            so = 0
        if so:
            return str(so)
        return "profile" if self._co_cookie(acc_id) else "—"

    def _o_ck_tt(self, acc_id: str) -> str:
        """Cot "TT cookie": ket qua kiem cookie gan nhat (nut 🔍 Kiểm cookie / truoc khi xoa)."""
        return self._ck_tt.get(acc_id, "chưa kiểm")

    def _token_acc(self, acc_id: str) -> str:
        """Token da luu cua acc (cot "Token" bang Quan ly acc = extra["token"]); fallback cache phien."""
        acc = self.app.store.get(acc_id) if hasattr(self.app, "store") else None
        tok = str((getattr(acc, "extra", None) or {}).get("token") or "").strip() if acc else ""
        tok = tok or (self._acc_token.get(acc_id) or "").strip()
        self._nho_token(acc_id, tok)
        return tok

    def _nho_token(self, acc_id: str, tok: str) -> None:
        """Token nay la cua acc nao -> moi lenh Graph dung no di qua proxy cua acc do."""
        if not tok:
            return
        try:
            from core import proxy_acc
            acc = self.app.store.get(acc_id) if hasattr(self.app, "store") else None
            if acc is not None:
                proxy_acc.dang_ky_token(tok, acc)
        except Exception:  # noqa: BLE001
            pass

    def _o_token(self, d: dict) -> str:
        """Cot "Token": token cua dong, da CHE bot + noi ro tu dau ra."""
        tok = (d.get("token") or "").strip()
        if tok:
            return f"{xb.che_token(tok)} (nhập tay)"
        tok = self._token_acc(d["acc_id"])
        if tok:
            return f"{xb.che_token(tok)} (tự lấy)"
        return "— bấm đúp để nhập"

    def _ve(self) -> None:
        tree = getattr(self, "tree", None)
        if tree is None:
            return
        chon_cu = [k for k in tree.selection() if k in self._dong]   # vẽ lại KHÔNG làm mất dòng đang chọn
        tree.delete(*tree.get_children())
        for i, (k, d) in enumerate(self._dong.items(), start=1):
            page = d.get("page_ten") or d["page_id"]
            if d.get("page_ten") and d["page_ten"] != d["page_id"]:
                page = f"{d['page_ten']} ({d['page_id']})"
            o = {"stt": i, "acc": d["acc_id"], "page": page,
                 "cookie": self._o_cookie(d["acc_id"]), "ck_tt": self._o_ck_tt(d["acc_id"]),
                 "token": self._o_token(d),
                 "tu": d.get("tu", ""), "den": d.get("den", ""),
                 "loai": xb.NHAN_LOAI.get(d.get("loai", "tat_ca"), "Tất cả"),
                 "tt": d.get("tt", "") or "chờ"}
            tree.insert("", "end", iid=k, values=tuple(o[c[0]] for c in COLS))
        if chon_cu:
            tree.selection_set(chon_cu)
        accs = {d["acc_id"] for d in self._dong.values()}
        ck_co = sum(1 for a in accs if self._co_cookie(a))
        self.lbl_token.configure(
            text=(f"{ck_co}/{len(accs)} acc có cookie — tự lấy token khi xoá" if accs
                  else "xoá bằng cookie (tự lấy token)"))

    def _them_dong(self, acc_id: str, page_id: str, page_ten: str = "", token: str = "") -> str:
        k = _khoa(acc_id, page_id)
        if k not in self._dong:
            self._dong[k] = {"acc_id": acc_id, "page_id": page_id, "page_ten": page_ten or "",
                             "token": token or "", "tu": self.tu_entry.get().strip(),
                             "den": self.den_entry.get().strip(),
                             "loai": xb.MA_THEO_NHAN.get(self.loai_menu.get(), "tat_ca"), "tt": ""}
        elif page_ten:
            self._dong[k]["page_ten"] = page_ten
            if token:
                self._dong[k]["token"] = token
        return k

    # ------------------------------------------------------------------ acc / token / page
    def _acc_dang_chon(self) -> list:
        ids = []
        for k in self._chon():
            a = self._dong[k]["acc_id"]
            if a not in ids:
                ids.append(a)
        return ids

    def _pick_accounts(self) -> None:
        da = sorted({d["acc_id"] for d in self._dong.values()})
        chon = AccountPickerDialog(self.app, self.app.store.accounts, da).show()
        if chon is None:
            return
        for a in chon:
            if a and not any(d["acc_id"] == a for d in self._dong.values()):
                # Chưa có page: thêm dòng "chờ quét/nhập page" để người dùng thấy acc trong bảng.
                self._them_dong(a, "", "")
        self._ve()
        self._persist_cfg()
        self.app.set_status("Bấm 🔎 Quét fanpage, hoặc ➕ Nhập ID page cho acc vừa chọn (token tự lấy từ cookie).")

    def _token_cookie(self, acc_id: str, lam_moi: bool = False) -> str:
        """Lấy token của acc (HTTP business_locations trước, cookie yếu thì mở trình duyệt).

        ``lam_moi=True`` (bấm "Lấy token"): LUÔN lấy lại token mới, kể cả khi đã có — token cũ hay
        chết (người dùng chốt 08/10). ``lam_moi=False`` (quét/xoá tự dùng): có token sẵn thì dùng luôn.
        GHI vào cột "Token" của bảng Quản lý acc (extra["token"]) để hai tab đồng bộ. Chạy ở LUỒNG NỀN.
        """
        if not lam_moi:
            san = self._token_acc(acc_id)
            if san:
                self._acc_token[acc_id] = san
                return san
        acc = self.app.store.get(acc_id)
        if acc is None:
            self._log(f"[{acc_id}] không thấy acc để lấy token")
            return ""
        self._log(f"[{acc_id}] lấy token (business_locations)...")
        tok, loi = xb.token_tu_cookie(self.app.manager, acc, log=self._log)
        self._acc_token[acc_id] = tok
        if tok:
            if not isinstance(getattr(acc, "extra", None), dict):
                acc.extra = {}
            acc.extra["token"] = tok                      # ghi vao cot Token bang Quan ly acc
            if lam_moi:
                # Bấm LẤY LẠI token: token cũ GẮN TRÊN DÒNG (quét page / nhập tay) thường đã chết và
                # được ưu tiên hơn token acc -> phải bỏ đi, không thì vẫn xoá bằng token cũ (lỗi 190).
                self.app._post(lambda a=acc_id: self._bo_token_dong(a))
            try:
                self.app.store.save()
                self.app._post(self.app.refresh)
            except Exception:  # noqa: BLE001
                pass
            self._log(f"[{acc_id}] đã lấy token: {xb.che_token(tok)}")
        else:
            self._log(f"[{acc_id}] KHÔNG lấy được token: {loi}")
        return tok

    def _bo_token_dong(self, acc_id: str) -> None:
        """Xoá token cũ gắn trên các dòng của acc -> dòng dùng token MỚI của acc (luồng chính)."""
        doi = 0
        for d in self._dong.values():
            if d["acc_id"] == acc_id and d.get("token"):
                d["token"] = ""
                doi += 1
        if doi:
            self._log(f"[{acc_id}] thay token cũ trên {doi} dòng bằng token mới")
        self._ve()
        self._persist_cfg()

    def _quet_page(self) -> None:
        accs = self._acc_dang_chon() or sorted({d["acc_id"] for d in self._dong.values()})
        if not accs:
            messagebox.showinfo("Quét fanpage", "Chọn acc trước.", parent=self.app)
            return
        self._log(f"=== QUÉT FANPAGE {len(accs)} acc (tự lấy token từ cookie) ===")

        def work():
            for a in accs:
                tok = self._token_cookie(a)                       # mở trình duyệt acc, lấy token
                if not tok:
                    self._log(f"[{a}] bỏ qua — không lấy được token từ cookie")
                    continue
                ck = self._cookie_acc(a)
                ds, loi = xb.cac_page_cua_token(tok, cookie=ck)
                if loi:
                    self._log(f"[{a}] quét fanpage lỗi: {loi}")
                    continue
                self._log(f"[{a}] {len(ds)} fanpage: " + ", ".join(p["name"] for p in ds[:6]))

                def cap_nhat(a=a, ds=ds):
                    # Bỏ dòng "chờ page" (page_id rỗng) của acc rồi thêm từng page.
                    for k in [k for k, d in self._dong.items() if d["acc_id"] == a and not d["page_id"]]:
                        self._dong.pop(k, None)
                    for p in ds:
                        self._them_dong(a, p["id"], p["name"], p.get("access_token") or "")
                    self._ve()
                    self._persist_cfg()
                self.app._post(cap_nhat)
        threading.Thread(target=work, daemon=True, name="xoabai-quetpage").start()

    def _them_page_tay(self) -> None:
        accs = self._acc_dang_chon() or sorted({d["acc_id"] for d in self._dong.values()})
        if not accs:
            messagebox.showinfo("Nhập ID page", "Chọn acc trước.", parent=self.app)
            return
        pid = SimplePromptDialog(self.app, "Nhập ID fanpage", f"ID fanpage của acc {accs[0]}:", "").show()
        if not pid or not pid.strip():
            return
        pid = pid.strip()
        for k in [k for k, d in self._dong.items() if d["acc_id"] == accs[0] and not d["page_id"]]:
            self._dong.pop(k, None)
        acc_id = accs[0]
        self._them_dong(acc_id, pid, "", "")
        self._ve()
        self._persist_cfg()
        # Đọc tên page (tự lấy token từ cookie, luồng nền) nếu acc có cookie.
        if self._co_cookie(acc_id):
            self._doc_ten_page(acc_id, pid)

    def _doc_ten_page(self, acc_id: str, page_id: str) -> None:
        """Đọc tên fanpage vừa gõ ID (luồng nền) để dòng không trơ trọi một dãy số.
        Token lấy từ cookie acc."""
        def work():
            tok = self._token_cookie(acc_id)
            if not tok:
                return
            ten, loi = xb.ten_page(page_id, tok, cookie=self._cookie_acc(acc_id))
            if loi:
                self._log(f"[{page_id}] {loi}")
                return
            self._log(f"[{page_id}] tên fanpage: {ten}")

            def cap_nhat():
                k = _khoa(acc_id, page_id)
                if k in self._dong:
                    self._dong[k]["page_ten"] = ten
                    self._ve()
                    self._persist_cfg()
            self.app._post(cap_nhat)
        threading.Thread(target=work, daemon=True, name="xoabai-tenpage").start()

    def _xoa_dong(self) -> None:
        chon = self._chon()
        if not chon:
            self.app.set_status("Chọn dòng trong bảng rồi bấm Xoá dòng.")
            return
        for k in chon:
            self._dong.pop(k, None)
        self._ve()
        self._persist_cfg()

    # ------------------------------------------------------------------ ngày / thể loại
    def _doi_che_do(self, che_do: str) -> None:
        """Chỉ hiện ô nhập của cách tính đang chọn."""
        for k, f in self._khung_cd.items():
            if k == che_do:
                f.pack(fill="x")
            else:
                f.pack_forget()
        self._xem_truoc()

    def _tinh_khoang(self) -> tuple:
        """(tu, den, loi, mo_ta) theo cách tính đang chọn — dùng core, KHÔNG đụng dòng nào."""
        cd = self.che_do_seg.get() or CD_KHOANG
        if cd == CD_GAN_DAY:
            so = self.so_ngay_entry.get().strip()
            if not so.isdigit() or int(so) <= 0:
                return "", "", "Số ngày phải là số nguyên dương.", ""
            tu, den, loi = xb.khoang_n_ngay(int(so))
            return tu, den, loi, f"bài đăng trong {so} ngày gần đây"
        if cd == CD_NAM:
            nam = self.nam_menu.get().strip()
            tu, den, loi = xb.khoang_nam(nam)
            return tu, den, loi, f"cả năm {nam}"
        if cd == CD_TRUOC:
            ngay = self.truoc_entry.get().strip()
            if not ngay:
                return "", "", "Gõ ngày mốc (dd/mm/yyyy) đã.", ""
            tu, den, loi = xb.khoang_truoc_ngay(ngay)
            return tu, den, loi, f"mọi bài trước ngày {ngay}"
        if cd == CD_CU_HON:
            so = self.cu_hon_entry.get().strip()
            dv = xb.MA_DON_VI.get(self.don_vi_menu.get(), "thang")
            tu, den, loi = xb.khoang_cu_hon(so, dv)
            return tu, den, loi, f"bài cũ hơn {so} {xb.NHAN_DON_VI.get(dv, dv)}"
        tu, den = self.tu_entry.get().strip(), self.den_entry.get().strip()
        _s, _u, loi = xb.khoang_ngay(tu, den)
        return tu, den, loi, "khoảng ngày tự chọn"

    def _xem_truoc(self) -> None:
        """Dòng xem trước: sẽ xoá bài từ đâu đến đâu, thể loại gì."""
        lbl = getattr(self, "xem_lbl", None)
        if lbl is None:
            return
        tu, den, loi, _mt = self._tinh_khoang()
        if loi:
            lbl.configure(text="⚠ " + loi, text_color="#d9822b")
            return
        lbl.configure(text=f"→ Sẽ xoá: {tu or 'từ bài đầu tiên'} → {den or 'hôm nay'} · {self.loai_menu.get()}",
                      text_color=("gray20", "gray80"))

    def _ap_dong(self) -> None:
        """NÚT "Áp dụng thời gian xoá vào acc": tính khoảng theo cách đang chọn, đổ vào ô Từ/Đến rồi
        áp (cùng thể loại) cho các dòng đang chọn — không chọn dòng nào thì áp cho mọi dòng."""
        tu, den, loi, mo_ta = self._tinh_khoang()
        if loi:
            canh = messagebox.showinfo if "Gõ ngày mốc" in loi else messagebox.showwarning
            canh("Thời điểm xoá", loi, parent=self.app)
            return
        if self.che_do_seg.get() != CD_KHOANG:
            for e, v in ((self.tu_entry, tu), (self.den_entry, den)):
                e.delete(0, "end")
                if v:
                    e.insert(0, v)
        loai = xb.MA_THEO_NHAN.get(self.loai_menu.get(), "tat_ca")
        chon = self._chon()
        muc = chon or list(self._dong)
        for k in muc:
            self._dong[k].update({"tu": tu, "den": den, "loai": loai})
        self._ve()
        self._persist_cfg()
        pham_vi = f"{len(muc)} dòng đã chọn" if chon else f"TẤT CẢ {len(muc)} dòng (chưa chọn dòng nào)"
        self.app.set_status(f"Đã áp {tu or '…'} → {den or 'hôm nay'} · {xb.NHAN_LOAI[loai]} cho {pham_vi}.")
        self._log(f"áp thời gian xoá ({mo_ta}): {tu or '…'} → {den or 'hôm nay'} · "
                  f"{xb.NHAN_LOAI[loai]} cho {pham_vi}")
        self._xem_truoc()

    def _dat_so_ngay(self, ngay: int) -> None:
        self.so_ngay_entry.delete(0, "end")
        self.so_ngay_entry.insert(0, str(ngay))
        self._xem_truoc()

    def _dat_che_do_va_ap(self, che_do: str) -> None:
        self.che_do_seg.set(che_do)
        self._doi_che_do(che_do)
        self._ap_dong()
        self._persist_cfg()

    def _dat_nhanh(self, ngay: int) -> None:
        """N ngày gần đây: đổ khoảng vào ô Từ/Đến (chưa áp)."""
        self.che_do_seg.set(CD_GAN_DAY)
        self._doi_che_do(CD_GAN_DAY)
        self._dat_so_ngay(ngay)
        tu, den, _loi = xb.khoang_n_ngay(ngay)
        for e, v in ((self.tu_entry, tu), (self.den_entry, den)):
            e.delete(0, "end")
            if v:
                e.insert(0, v)

    def _dat_nam(self) -> None:
        self._dat_che_do_va_ap(CD_NAM)

    def _dat_truoc_ngay(self) -> None:
        self._dat_che_do_va_ap(CD_TRUOC)

    def _dat_cu_hon(self) -> None:
        self._dat_che_do_va_ap(CD_CU_HON)

    def _dem_nam(self) -> None:
        """Đọc HẾT bài của các fanpage đang chọn rồi báo mỗi năm còn bao nhiêu bài (chỉ đọc, không xoá)."""
        dong = self._dong_chay()
        if not dong:
            messagebox.showinfo("Đếm theo năm", "Chưa có dòng nào có fanpage.", parent=self.app)
            return
        self.dem_nam_btn.configure(state="disabled")
        self._stopped = False
        self._log(f"=== ĐẾM THEO NĂM {len(dong)} fanpage (chỉ đọc) ===")

        def work():
            try:
                for d in dong:
                    if self._stopped:
                        break
                    nhan = d.get("page_ten") or d["page_id"]
                    self._on_row(d["acc_id"], d["page_id"], {"tt": "đang lấy token / đếm…"})
                    tok = self._token_cookie(d["acc_id"])
                    if not tok:
                        self._on_row(d["acc_id"], d["page_id"], {"tt": "✖ không lấy được token từ cookie"})
                        continue
                    d_nam, loi = xb.thong_ke_nam(d["page_id"], tok, cookie=self._cookie_acc(d["acc_id"]),
                                                 log=self._log, nen_dung=lambda: self._stopped)
                    if loi:
                        self._log(f"[{nhan}] lỗi: {loi}")
                        self._on_row(d["acc_id"], d["page_id"], {"tt": "✖ " + loi[:60]})
                        continue
                    tong = sum(o["tong"] for o in d_nam.values())
                    self._log(f"[{nhan}] tổng {tong} bài:")
                    for dong_chu in xb.dong_dem_nam(d_nam):
                        self._log("   " + dong_chu)
                    nam_ds = [str(n) for n in d_nam if n]
                    self._on_row(d["acc_id"], d["page_id"],
                                 {"tt": f"📊 {tong} bài · năm: " + ", ".join(nam_ds[:6])})
            except Exception as exc:  # noqa: BLE001
                self._log(f"LỖI: {exc}")
            finally:
                self.app._post(lambda: self.dem_nam_btn.configure(state="normal"))
        threading.Thread(target=work, daemon=True, name="xoabai-demnam").start()

    def _acc_cua_dong_chon(self) -> list:
        """Acc cua cac DONG dang chon trong bang; khong chon dong nao -> het acc trong bang."""
        chon = [k for k in self.tree.selection() if k in self._dong]
        ds = [self._dong[k]["acc_id"] for k in chon] or [d["acc_id"] for d in self._dong.values()]
        thay, ra = set(), []
        for a in ds:
            if a not in thay:
                thay.add(a)
                ra.append(a)
        return ra

    def _kiem_cookie(self) -> None:
        """Cot "TT cookie": goi HTTP bang cookie tung acc (core.checkwall) — KHONG mo trinh duyet.

        Cookie chet thi lay token tu cookie cung chet -> biet truoc de khoi mo browser vo ich.
        """
        accs = self._acc_cua_dong_chon()
        if not accs:
            messagebox.showinfo("Kiểm cookie", "Chưa có dòng nào trong bảng.", parent=self.app)
            return
        self._log(f"Kiểm cookie {len(accs)} acc (HTTP, không mở trình duyệt)...")
        for a in accs:
            self._ck_tt[a] = "đang kiểm…"
        self._ve()
        # CHOT o nhap + cookie ngay o LUONG CHINH: doc widget tk tu luong nen -> RuntimeError
        # "main thread is not in main loop" (da do that 07/10).
        luong = max(1, self._int(self.luong_entry, 2))
        def px(aid):
            acc = self.app.store.get(aid) if hasattr(self.app, "store") else None
            return acc.get_proxy() if acc is not None and hasattr(acc, "get_proxy") else None
        items = [(a, self._cookie_acc(a), px(a)) for a in accs]   # qua proxy của chính acc

        def work():
            from core import checkwall

            def on_row(r):
                nhan = {checkwall.LIVE: "✅ Live", checkwall.DIE: "❌ Die",
                        checkwall.CHECKPOINT: "⛔ Checkpoint",
                        checkwall.COOKIE_CHET: "✖ chưa đăng nhập"}.get(r["trang_thai"],
                                                                        r["trang_thai"])
                self._ck_tt[r["id"]] = nhan
                self._log(f"[{r['id']}] cookie: {nhan} — {r.get('chi_tiet', '')}")
                self.app._post(self._ve)

            checkwall.check_nhieu(items, workers=luong, on_row=on_row)
            self.app._post(lambda: self._log("Kiểm cookie xong."))

        threading.Thread(target=work, daemon=True, name="xoabai-kiemcookie").start()

    def _lay_token_chon(self) -> None:
        """Nut "Lay token": tu lay token TU COOKIE cho acc cua cac dong dang chon.

        Mo trinh duyet tung acc nen hoi truoc va chay TUAN TU (derive_token dung mot cong BiDi).
        """
        # LUÔN lấy lại cho MỌI acc đang chọn, kể cả acc đã có token (token cũ hay chết).
        accs = self._acc_cua_dong_chon()
        if not accs:
            messagebox.showinfo("Lấy token", "Chưa có dòng nào trong bảng.", parent=self.app)
            return
        if not messagebox.askyesno(
                "Lấy token",
                f"Lấy lại token MỚI cho {len(accs)} acc (kể cả acc đã có — token cũ có thể chết)."
                + chr(10) * 2
                + "Tool có thể phải MỞ TRÌNH DUYỆT nếu cookie yếu. Acc nào không lấy được thì "
                  "dán token tay vào cột Token (bấm đúp)."
                + chr(10) * 2 + "Tiếp tục?", parent=self.app):
            return

        def work():
            for a in accs:
                self._token_cookie(a, lam_moi=True)
                self.app._post(self._ve)
            self.app._post(lambda: self._log("Lấy token xong."))

        threading.Thread(target=work, daemon=True, name="xoabai-laytoken").start()

    def _menu_chuot_phai(self, event) -> None:
        """Chuot phai tren bang: mo profile / copy UID / lay lai cookie cho acc cua dong do."""
        k = self.tree.identify_row(event.y)
        if k and k in self._dong and k not in self.tree.selection():
            self.tree.selection_set(k)          # chuot phai vao dong chua chon -> chon dong do
        accs = self._acc_cua_dong_chon()
        if not accs:
            return
        m = self._menu
        m.delete(0, "end")
        duoi = f" ({len(accs)} acc)" if len(accs) > 1 else f" ({accs[0]})"
        m.add_command(label="▶ Mở profile" + duoi, command=lambda: self._mo_profile(accs))
        m.add_separator()
        m.add_command(label="🔎 Quét page" + duoi, command=self._quet_page)
        so_page = len(self._page_da_chon())
        m.add_command(label=f"🗑 Xoá bài viết thật ({so_page} page)" if so_page else "🗑 Xoá bài viết thật",
                      command=lambda: self._run(dry=False))
        m.add_separator()
        m.add_command(label="📋 Copy UID" + duoi, command=lambda: self._copy_uid(accs))
        m.add_command(label="🍪 Copy cookie" + duoi, command=lambda: self._copy_cookie(accs))
        m.add_command(label="🔑 Copy token" + duoi, command=lambda: self._copy_token(accs))
        m.add_separator()
        m.add_command(label="🍪 Lấy lại cookie (từ profile)" + duoi,
                      command=lambda: self._lay_cookie(accs))
        m.add_separator()
        m.add_command(label="🔍 Kiểm cookie" + duoi, command=self._kiem_cookie)
        m.add_command(label="🔑 Lấy token" + duoi, command=self._lay_token_chon)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    # ---- kéo chuột chọn nhiều dòng (giống tab Quản lý acc) -------------
    SHIFT_HELD = 0x0001
    CTRL_HELD = 0x0004

    def _drag_start(self, event) -> None:
        """Ghi lại dòng bấm xuống làm mốc kéo chọn (giữ Ctrl/Shift thì để Treeview tự xử lý)."""
        if self.tree.identify_region(event.x, event.y) in ("heading", "separator") or                 event.state & (self.SHIFT_HELD | self.CTRL_HELD):
            self._drag_anchor = None
            return
        self._drag_anchor = self.tree.identify_row(event.y)

    def _drag_select(self, event) -> None:
        """Kéo chuột: chọn mọi dòng từ mốc tới dòng dưới con trỏ."""
        if not self._drag_anchor:
            return
        cur = self.tree.identify_row(event.y)
        items = self.tree.get_children("")
        if not cur or cur not in items or self._drag_anchor not in items:
            return
        lo, hi = sorted((items.index(self._drag_anchor), items.index(cur)))
        self.tree.selection_set(items[lo:hi + 1])
        self.tree.see(cur)

    def _chon_het(self, _event=None):
        self.tree.selection_set(self.tree.get_children(""))
        return "break"

    def _acc_doi_tuong(self, accs: list) -> list:
        """id acc -> doi tuong Account (bo id khong con trong bang Quan ly acc)."""
        kho = getattr(self.app, "store", None)
        if kho is None:
            return []
        ra = []
        for ma in accs:
            a = kho.get(ma)
            if a is not None:
                ra.append(a)
        return ra

    def _mo_profile(self, accs: list) -> None:
        """Mo trinh duyet cua acc (mo-dun "mo_profile": CHI mo, tool khong thao tac gi)."""
        doi = self._acc_doi_tuong(accs)
        if not doi:
            messagebox.showinfo("Mở profile", "Không thấy acc trong bảng Quản lý acc.",
                                parent=self.app)
            return
        self._log(f"Mở profile: {', '.join(a.id for a in doi)}")
        self.app.goi_modun("mo_profile", doi, done_message="Đã mở profile.",
                           tieu_de="Mở profile", tu_tao_profile=True)

    def _copy_uid(self, accs: list) -> None:
        """Copy UID cac acc dang chon vao clipboard (moi dong mot UID)."""
        chu = chr(10).join(accs)
        try:
            self.app.clipboard_clear()
            self.app.clipboard_append(chu)
        except tk.TclError:
            return
        self._log(f"Đã copy {len(accs)} UID.")
        self.app.set_status(f"Đã copy {len(accs)} UID vào clipboard.")

    def _dat_clipboard(self, chu: str) -> bool:
        try:
            self.app.clipboard_clear()
            self.app.clipboard_append(chu)
            return True
        except tk.TclError:
            return False

    def _copy_cookie(self, accs: list) -> None:
        """Copy cookie THẬT (đầy đủ) của acc vào clipboard — mỗi acc một dòng.

        Khác cột "Cookie" (chỉ đếm số) — cái này copy chuỗi cookie để dán sang nơi khác.
        """
        dong = [self._cookie_acc(a) for a in accs]
        co = [c for c in dong if c]
        if not co:
            messagebox.showinfo("Copy cookie", "Các acc này chưa có cookie.", parent=self.app)
            return
        if self._dat_clipboard(chr(10).join(dong)):
            self._log(f"Đã copy cookie {len(co)}/{len(accs)} acc.")
            self.app.set_status(f"Đã copy cookie {len(co)} acc vào clipboard.")

    def _copy_token(self, accs: list) -> None:
        """Copy token THẬT (đầy đủ) của acc vào clipboard — mỗi acc một dòng.

        Lấy token đã lưu (cột Token = extra["token"]); acc chưa có token thì để trống dòng đó.
        """
        dong = [self._token_acc(a) for a in accs]
        co = [t for t in dong if t]
        if not co:
            messagebox.showinfo(
                "Copy token",
                "Các acc này chưa có token. Bấm '🔑 Lấy token' hoặc nhập tay trước.",
                parent=self.app)
            return
        if self._dat_clipboard(chr(10).join(dong)):
            self._log(f"Đã copy token {len(co)}/{len(accs)} acc.")
            self.app.set_status(f"Đã copy token {len(co)} acc vào clipboard.")

    def _lay_cookie(self, accs: list) -> None:
        """Lay lai cookie MOI tu profile roi ghi vao acc (mo-dun "lay_cookie").

        Cot "Cookie" cua tab nay doc thang account.cookie nen lay xong la cot do tuoi ngay.
        """
        doi = self._acc_doi_tuong(accs)
        if not doi:
            return
        dang_mo = [a.id for a in doi if self._dang_chay(a)]
        if dang_mo and not messagebox.askyesno(
                "Lấy lại cookie",
                f"{len(dang_mo)} acc đang mở trình duyệt. Tool sẽ ĐÓNG trình duyệt của các acc "
                "đó để lấy cookie đầy đủ." + chr(10) * 2 + "Tiếp tục?", parent=self.app):
            return
        self.app.goi_modun("lay_cookie", doi, done_message="Đã lấy lại cookie mới.",
                           tieu_de="Lấy lại cookie", tu_tao_profile=False)
        # Cookie moi -> ve lai cot Cookie; trang thai cu khong con dung nua.
        for a in doi:
            self._ck_tt.pop(a.id, None)
        self.app._post(self._ve)

    def _dang_chay(self, account) -> bool:
        try:
            return bool(self.app.manager.is_running(account))
        except Exception:  # noqa: BLE001
            return False

    def _sua_o(self, event) -> None:
        """Bấm đúp ô fanpage / từ ngày / đến ngày / thể loại -> sửa tay ngay trong bảng."""
        k = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)
        if not k or k not in self._dong:
            return
        idx = int(col.replace("#", "")) - 1
        key = COLS[idx][0] if 0 <= idx < len(COLS) else ""
        d = self._dong[k]
        if key == "loai":
            hien = [n for _, n in xb.LOAI]
            cur = xb.NHAN_LOAI.get(d.get("loai", "tat_ca"))
            d["loai"] = xb.LOAI[(hien.index(cur) + 1) % len(hien)][0]     # bấm đúp = xoay vòng
            self._ve()
            self._persist_cfg()
            return
        if key == "token":
            cu = (d.get("token") or "").strip()
            moi_tok = SimplePromptDialog(
                self.app, "Token",
                f"Token cho acc {d['acc_id']} (để TRỐNG = tool tự lấy từ cookie):", cu).show()
            if moi_tok is None:
                return
            d["token"] = moi_tok.strip()
            self._ve()
            self._persist_cfg()
            return
        if key in ("acc", "cookie", "ck_tt"):
            # Ba cot nay khong sua tay -> bam dup = MO PROFILE cua acc cho nhanh.
            self._mo_profile([d["acc_id"]])
            return
        if key not in ("page", "tu", "den"):
            return
        tieu_de = {"page": "ID fanpage", "tu": "Từ ngày (dd/mm/yyyy)", "den": "Đến ngày (dd/mm/yyyy)"}[key]
        cu = d["page_id"] if key == "page" else d.get(key, "")
        moi = SimplePromptDialog(self.app, "Sửa", tieu_de + ":", cu).show()
        if moi is None:
            return
        moi = moi.strip()
        if key == "page":
            if not moi:
                return
            self._dong.pop(k, None)
            self._them_dong(d["acc_id"], moi, "", d.get("token") or "")
        else:
            if moi and xb.ngay_tu_chuoi(moi) is None:
                messagebox.showwarning("Ngày", "Sai định dạng dd/mm/yyyy.", parent=self.app)
                return
            d[key] = moi
        self._ve()
        self._persist_cfg()

    def _pick_txt(self) -> None:
        p = filedialog.asksaveasfilename(parent=self.app, defaultextension=".txt",
                                         filetypes=[("Text", "*.txt")], title="File ghi bài đã xoá")
        if p:
            self.txt_entry.delete(0, "end")
            self.txt_entry.insert(0, p)
            self._persist_cfg()

    # ------------------------------------------------------------------ chạy
    def _dong_chay(self) -> list:
        muc = self._chon() or list(self._dong)
        return [dict(self._dong[k]) for k in muc if self._dong[k]["page_id"]]

    def _page_da_chon(self) -> list:
        """CHỈ các dòng ĐANG CHỌN có fanpage (xoá thật bắt buộc chọn, không ngầm hiểu là tất cả)."""
        return [dict(self._dong[k]) for k in self._chon() if k in self._dong and self._dong[k]["page_id"]]

    def _gan_token(self, dong: list) -> list:
        """Dòng không có token riêng -> dùng token ĐÃ LƯU của acc (cột Token / lần Lấy token gần nhất)."""
        for d in dong:
            if not (d.get("token") or "").strip():
                d["token"] = self._token_acc(d["acc_id"])
        return dong

    def _run(self, dry: bool = True, xac_nhan: bool = True) -> None:
        if self._running:
            messagebox.showinfo("Xoá bài", "Đang chạy, chờ xong đã.", parent=self.app)
            return
        if dry:
            dong = self._dong_chay()
            if not dong:
                messagebox.showinfo("Xoá bài", "Chưa có dòng nào có fanpage. Quét fanpage hoặc nhập ID page.",
                                    parent=self.app)
                return
        else:
            dong = self._page_da_chon()
            if not dong:
                messagebox.showwarning("Xoá bài", "Bạn chưa chọn page để xoá.\n\nBấm chọn dòng có fanpage trong "
                                       "bảng (giữ Ctrl / Shift hoặc kéo chuột để chọn nhiều page) rồi bấm Xoá thật.",
                                       parent=self.app)
                return
        self._gan_token(dong)
        for d in dong:
            _s, _u, loi = xb.khoang_ngay(d.get("tu", ""), d.get("den", ""))
            if loi:
                messagebox.showwarning("Khoảng ngày", f"Dòng {d['page_id']}: {loi}", parent=self.app)
                return
        if not dry and xac_nhan:
            da_dem = sum(int((self._dong[_khoa(d['acc_id'], d['page_id'])].get("kq") or {}).get("khop") or 0)
                         for d in dong)
            goi_y = f"Lần quét trước đếm được {da_dem} bài khớp." if da_dem else "Chưa quét trước — nên bấm Quét trước."
            ds = "\n".join(f"  • {d.get('page_ten') or d['page_id']} ({d['page_id']}): "
                           f"{d.get('tu') or '…'} → {d.get('den') or 'hôm nay'} · "
                           f"{xb.NHAN_LOAI.get(d.get('loai', 'tat_ca'), 'Tất cả')}" for d in dong[:8])
            if len(dong) > 8:
                ds += f"\n  … và {len(dong) - 8} page nữa"
            if not messagebox.askyesno("XOÁ THẬT", f"XOÁ bài trên {len(dong)} fanpage đã chọn:\n{ds}\n\n"
                                       f"{goi_y}\n\nXoá là KHÔNG hoàn tác được. Chắc chưa?",
                                       parent=self.app):
                return
        self._running, self._stopped = True, False
        self.quet_btn.configure(state="disabled")
        self.xoa_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._persist_cfg()
        tham = {"dong": dong, "dry": dry, "gioi_han": self._int(self.gioi_han_entry, 0),
                "cach_giay": float(self._int(self.cach_entry, 0)),
                "luong_xoa": max(1, self._int(self.luong_xoa_entry, 10)),
                "so_luong": max(1, self._int(self.luong_entry, 2)),
                "txt": self.txt_entry.get().strip(), "nen_dung": lambda: self._stopped,
                "on_row": self._on_row}
        self._log(f"=== {'QUÉT TRƯỚC' if dry else 'XOÁ THẬT'} {len(dong)} fanpage, luồng {tham['so_luong']} ===")
        # Ghi RO khoang ngay THAT cua tung dong: dong "Se xoa: ..." o khoi Thoi diem xoa chi la XEM
        # TRUOC, chua bam "Ap dung" thi dong van giu khoang cu (nguoi dung tuong khoang moi -> 0 bai).
        tu_xt, den_xt, loi_xt, _mt = self._tinh_khoang()
        for d in dong:
            ten = d.get("page_ten") or d["page_id"]
            self._log(f"  • {ten}: khoảng {d.get('tu') or 'từ bài đầu tiên'} → {d.get('den') or 'hôm nay'}")
            if not loi_xt and ((d.get("tu") or "") != (tu_xt or "") or (d.get("den") or "") != (den_xt or "")):
                self._log(f"    ⚠ khác khoảng đang chọn ở 'Thời điểm xoá' ({tu_xt or 'từ đầu'} → {den_xt or 'hôm nay'}) "
                          f"— muốn dùng khoảng đó thì bấm “✓ Áp dụng thời gian xoá vào acc” trước.")

        def chay():
            try:
                tat_ca.nap()
                nc = modun.ngu_canh_tu(self.app) if hasattr(modun, "ngu_canh_tu") else modun.NguCanh(
                    manager=self.app.manager, store=self.app.store)
                nc.log = self._log
                nc.so_luong = tham["so_luong"]
                kq = modun.chay("xoa_bai", nc, [], **tham)
                self._log("XONG: " + kq.tom_tat())
                for a, ly_do in kq.loi:
                    self._log(f"  ✖ {a}: {ly_do}")
            except Exception as exc:  # noqa: BLE001
                self._log(f"LỖI: {exc}")
            finally:
                self.app._post(self._done)
        threading.Thread(target=chay, daemon=True, name="xoabai").start()

    def _on_row(self, acc_id: str, page_id: str, d: dict) -> None:
        def cap_nhat():
            k = _khoa(acc_id, page_id)
            if k in self._dong:
                self._dong[k]["tt"] = d.get("tt", "")
                if "kq" in d:
                    self._dong[k]["kq"] = {"khop": d["kq"].get("khop"), "xoa": d["kq"].get("xoa"),
                                           "quet": d["kq"].get("quet")}
                self._ve()
        self.app._post(cap_nhat)

    def _stop(self) -> None:
        self._stopped = True
        self._log("đang dừng sau bài hiện tại…")

    def _done(self) -> None:
        self._running = False
        self.quet_btn.configure(state="normal")
        self.xoa_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._persist_cfg()

    # ------------------------------------------------------------------ lưu / khôi phục
    def _persist_cfg(self) -> None:
        if self._restoring:
            return
        data = {"dong": [{k2: v for k2, v in d.items() if k2 in ("acc_id", "page_id", "page_ten", "token", "tu", "den", "loai")}
                         for d in self._dong.values()],
                "tu": self.tu_entry.get().strip(), "den": self.den_entry.get().strip(),
                "loai": xb.MA_THEO_NHAN.get(self.loai_menu.get(), "tat_ca"),
                "luong": self._int(self.luong_entry, 2), "luong_xoa": self._int(self.luong_xoa_entry, 10),
                "gioi_han": self._int(self.gioi_han_entry, 0),
                "cach_giay": self._int(self.cach_entry, 2), "txt": self.txt_entry.get().strip(),
                "nam": self.nam_menu.get().strip(), "truoc_ngay": self.truoc_entry.get().strip(),
                "cu_hon": self.cu_hon_entry.get().strip(),
                "don_vi": xb.MA_DON_VI.get(self.don_vi_menu.get(), "thang"),
                "che_do": self.che_do_seg.get(), "so_ngay": self.so_ngay_entry.get().strip()}
        try:
            os.makedirs(os.path.dirname(self._cfg_path()), exist_ok=True)
            with open(self._cfg_path(), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
        except (OSError, tk.TclError):
            pass

    def _restore_cfg(self) -> None:
        try:
            with open(self._cfg_path(), encoding="utf-8") as fh:
                c = json.load(fh) or {}
        except (OSError, ValueError):
            self._ve()
            return
        self._restoring = True
        try:
            self._acc_token = {}   # token lấy lại từ cookie mỗi phiên, không lưu
            if c.get("nam") and str(c["nam"]) in self.nam_menu.cget("values"):
                self.nam_menu.set(str(c["nam"]))
            if c.get("don_vi") in xb.NHAN_DON_VI:
                self.don_vi_menu.set(xb.NHAN_DON_VI[c["don_vi"]])
            if c.get("cu_hon"):
                self.cu_hon_entry.delete(0, "end")
                self.cu_hon_entry.insert(0, str(c["cu_hon"]))
            for e, key in ((self.tu_entry, "tu"), (self.den_entry, "den"), (self.txt_entry, "txt"),
                           (self.truoc_entry, "truoc_ngay")):
                if c.get(key):
                    e.delete(0, "end")
                    e.insert(0, str(c[key]))
            if c.get("loai") in xb.NHAN_LOAI:
                self.loai_menu.set(xb.NHAN_LOAI[c["loai"]])
            if c.get("so_ngay"):
                self.so_ngay_entry.delete(0, "end")
                self.so_ngay_entry.insert(0, str(c["so_ngay"]))
            if c.get("che_do") in CHE_DO:
                self.che_do_seg.set(c["che_do"])
                self._doi_che_do(c["che_do"])
            for e, key, mac in ((self.luong_entry, "luong", 2),
                                (self.luong_xoa_entry, "luong_xoa", 10),
                                (self.gioi_han_entry, "gioi_han", 0),
                                (self.cach_entry, "cach_giay", 0)):
                e.delete(0, "end")
                e.insert(0, str(c.get(key, mac)))
            for d in c.get("dong") or []:
                if not isinstance(d, dict) or not d.get("acc_id"):
                    continue
                k = _khoa(str(d["acc_id"]), str(d.get("page_id") or ""))
                self._dong[k] = {"acc_id": str(d["acc_id"]), "page_id": str(d.get("page_id") or ""),
                                 "page_ten": str(d.get("page_ten") or ""), "token": str(d.get("token") or ""),
                                 "tu": str(d.get("tu") or ""), "den": str(d.get("den") or ""),
                                 "loai": d.get("loai") if d.get("loai") in xb.NHAN_LOAI else "tat_ca", "tt": ""}
        finally:
            self._restoring = False
        self._ve()
