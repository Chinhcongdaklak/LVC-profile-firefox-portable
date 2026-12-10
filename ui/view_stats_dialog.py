"""Bảng "📈 Thống kê view": follow + lượt xem video từng fanpage.

Mặc định: hôm nay so với hôm qua. Người dùng chọn được 7 ngày / 1 tháng / khoảng tùy chọn: khi đó
follow = cuối kỳ so với đầu kỳ, view = TỔNG view trong kỳ so với kỳ trước cùng độ dài.
Số đọc từ kho App.thong_ke_page (core/page_thong_ke). Nút "Cập nhật" gọi App.cap_nhat_thong_ke_page
(luồng nền, tự lấy token; khoảng dài thì lấy thêm đủ ngày). Bảng tự vẽ lại mỗi 3 giây.
Hàng "⏰ Tự cập nhật hằng ngày lúc": các giờ khung 24h (vd 8h, 20h), lưu vào Cài đặt.
"""

from __future__ import annotations

import tkinter as tk
from datetime import timedelta
from tkinter import ttk

import customtkinter as ctk

from core import page_thong_ke as ptk

PAD = 8
COLS = (("ten", "Fanpage", 190, "w"),
        ("so_video", "Tổng video", 85, "center"),
        ("follow_nay", "", 110, "center"),
        ("follow_qua", "", 110, "center"),
        ("follow_tg", "Tăng/giảm", 80, "center"),
        ("view_nay", "", 115, "center"),
        ("view_qua", "", 115, "center"),
        ("view_tg", "Tăng/giảm", 80, "center"),
        ("luc", "Cập nhật", 90, "center"),
        ("loi", "Ghi chú", 200, "w"))
NHAN_CD = {"Hôm nay": ptk.CD_HOM_NAY, "7 ngày": ptk.CD_7, "1 tháng": ptk.CD_30, "Tùy chọn": ptk.CD_TUY}
TIEU_DE_HOM_NAY = {"follow_nay": "Follow hôm nay", "follow_qua": "Follow hôm qua",
                   "view_nay": "View hôm nay", "view_qua": "View hôm qua"}
TIEU_DE_KHOANG = {"follow_nay": "Follow cuối kỳ", "follow_qua": "Follow đầu kỳ",
                  "view_nay": "View trong kỳ", "view_qua": "View kỳ trước"}


def page_id_cua(job) -> str:
    return str(getattr(job.config, "page_id", "") or "").strip().strip("/").split("/")[-1]


def dong_bang(job, kho, khoang=None) -> tuple:
    """Gia tri mot dong (THUAN theo kho). khoang=None -> hom nay/hom qua; (tu, den) -> theo ky."""
    pid = page_id_cua(job)
    if khoang is None:
        tt = kho.tom_tat(pid) if pid else {}
        o = ptk.o_bang(tt)
        ghi_chu = o["loi"] or ("" if tt else "chưa có số liệu")
        if tt.get("view_cho"):
            ghi_chu = (ghi_chu + " · " if ghi_chu else "") + "FB chưa cập nhật view hôm nay"
        luc = o["luc"]
    else:
        kq = kho.khoang(pid, *khoang) if pid else {}
        o = ptk.o_khoang(kq)
        ghi_chu = kq.get("loi", "") or ("" if kq else "chưa có số liệu")
        if kq and kq.get("thieu_ngay"):
            ghi_chu = (ghi_chu + " · " if ghi_chu else "") + f"thiếu số {kq['thieu_ngay']} ngày — bấm Cập nhật"
        luc = kq.get("luc", "")
    return (job.name, o["so_video"], o["follow_nay"], o["follow_qua"], o["follow_tg"], o["view_nay"],
            o["view_qua"], o["view_tg"], luc, ghi_chu)


class ViewStatsDialog(ctk.CTkToplevel):
    def __init__(self, app, jobs_fn, tieu_de="Thống kê follow / view video fanpage", parent=None):
        super().__init__(parent or app)
        self.app = app
        self._jobs_fn = jobs_fn
        self._job_theo_dong: dict = {}
        self.che_do = ptk.CD_HOM_NAY
        self.khoang = None                       # (tu, den) khi khong phai che do hom nay
        self.title(tieu_de)
        self.geometry("1290x520")
        self.transient(parent or app)
        self.after(150, self._grab)
        self._build()
        self._dat_tieu_de()
        self.refresh()
        self._tick()

    def _grab(self):
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _build(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=PAD, pady=(PAD, 4))
        ctk.CTkLabel(bar, text="Xem theo:").pack(side="left")
        self.cd_btn = ctk.CTkSegmentedButton(bar, values=list(NHAN_CD), command=self._doi_che_do)
        self.cd_btn.set("Hôm nay")
        self.cd_btn.pack(side="left", padx=(6, 10))
        self.tuy = ctk.CTkFrame(bar, fg_color="transparent")
        ctk.CTkLabel(self.tuy, text="Từ").pack(side="left")
        self.e_tu = ctk.CTkEntry(self.tuy, width=100, placeholder_text="dd/mm/yyyy")
        self.e_tu.pack(side="left", padx=4)
        ctk.CTkLabel(self.tuy, text="đến").pack(side="left")
        self.e_den = ctk.CTkEntry(self.tuy, width=100, placeholder_text="dd/mm/yyyy")
        self.e_den.pack(side="left", padx=4)
        ctk.CTkButton(self.tuy, text="Áp dụng", width=80, command=self._ap_tuy_chon).pack(side="left")
        nay = ptk.hom_nay_pt()
        self.e_tu.insert(0, (nay - timedelta(days=13)).strftime("%d/%m/%Y"))
        self.e_den.insert(0, nay.strftime("%d/%m/%Y"))

        bar2 = ctk.CTkFrame(self, fg_color="transparent")
        bar2.pack(fill="x", padx=PAD, pady=(0, 4))
        ctk.CTkButton(bar2, text="↻ Cập nhật tất cả", width=140, fg_color="#2f7d4f",
                      command=lambda: self.cap_nhat(False)).pack(side="left")
        ctk.CTkButton(bar2, text="↻ Cập nhật dòng đã chọn", width=170,
                      command=lambda: self.cap_nhat(True)).pack(side="left", padx=6)
        self.tong_lbl = ctk.CTkLabel(bar2, text="", text_color="gray60")
        self.tong_lbl.pack(side="left", padx=12)
        # Lich tu cap nhat (luu Settings.thong_ke_*; App._hen_thong_ke_page xem moi phut).
        bar3 = ctk.CTkFrame(self, fg_color="transparent")
        bar3.pack(fill="x", padx=PAD, pady=(0, 4))
        ctk.CTkLabel(bar3, text="⏰ Tự cập nhật hằng ngày lúc").pack(side="left")
        self.e_gio = ctk.CTkEntry(bar3, width=200, placeholder_text="vd 8h, 20h")
        self.e_gio.pack(side="left", padx=4)
        ctk.CTkLabel(bar3, text="(giờ 24h, nhiều giờ cách nhau dấu phẩy)",
                     text_color="gray55").pack(side="left")
        ctk.CTkButton(bar3, text="💾 Lưu lịch", width=90, command=self.luu_lich).pack(side="left", padx=4)
        self.lich_lbl = ctk.CTkLabel(bar3, text="", text_color="gray55", anchor="w")
        self.lich_lbl.pack(side="left", padx=8)
        st = getattr(self.app, "settings", None)
        if getattr(st, "thong_ke_gio", ""):
            self.e_gio.insert(0, st.thong_ke_gio)
        self._ve_lich()

        self.mo_ta = ctk.CTkLabel(self, text="", text_color="gray55", anchor="w")
        self.mo_ta.pack(fill="x", padx=PAD)

        wrap = ctk.CTkFrame(self)
        wrap.pack(fill="both", expand=True, padx=PAD, pady=(4, PAD))
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in COLS], show="headings",
                                 selectmode="extended")
        for k, t, w, a in COLS:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, anchor=a, stretch=(k in ("ten", "loi")))
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

    # ---- lich tu cap nhat ---------------------------------------------
    def luu_lich(self) -> None:
        st = getattr(self.app, "settings", None)
        if st is None:
            return
        chu = self.e_gio.get().strip()
        gio = ptk.tach_gio(chu)
        if chu and not gio:
            self.lich_lbl.configure(text="⚠ Gõ giờ 0–23, vd: 8h hoặc 8h, 20h30.")
            return
        st.thong_ke_gio = ", ".join(gio)
        try:
            st.save()
        except Exception:  # noqa: BLE001
            pass
        self.e_gio.delete(0, "end")
        if gio:
            self.e_gio.insert(0, st.thong_ke_gio)
        self._ve_lich(da_luu=True)

    def _ve_lich(self, da_luu: bool = False) -> None:
        from datetime import datetime
        st = getattr(self.app, "settings", None)
        if st is None:
            return
        gio = ptk.tach_gio(getattr(st, "thong_ke_gio", ""))
        ke = ptk.lan_ke(datetime.now(), gio)
        chu = ("Đã lưu — " if da_luu else "Đang: ") + ptk.mo_ta_lich(gio)
        if ke:
            chu += f" · lần kế {ke:%H:%M %d/%m}"
        self.lich_lbl.configure(text=chu)

    # ---- che do xem --------------------------------------------------
    def _doi_che_do(self, nhan: str) -> None:
        self.che_do = NHAN_CD.get(nhan, ptk.CD_HOM_NAY)
        if self.che_do == ptk.CD_TUY:
            self.tuy.pack(side="left")
            self._ap_tuy_chon()
            return
        self.tuy.pack_forget()
        self.khoang = None if self.che_do == ptk.CD_HOM_NAY else ptk.khoang_cua(self.che_do)
        self._dat_tieu_de()
        self.refresh()

    def _ap_tuy_chon(self) -> None:
        try:
            self.khoang = ptk.khoang_cua(ptk.CD_TUY, self.e_tu.get(), self.e_den.get())
        except ValueError as exc:
            self.tong_lbl.configure(text=f"⚠ {exc}")
            return
        self._dat_tieu_de()
        self.refresh()

    def _dat_tieu_de(self) -> None:
        tieu = TIEU_DE_HOM_NAY if self.khoang is None else TIEU_DE_KHOANG
        for k, t in tieu.items():
            self.tree.heading(k, text=t)
        if self.khoang is None:
            self.mo_ta.configure(text="Hôm nay so với hôm qua. View = lượt xem video (>3 giây) theo ngày giờ Mỹ "
                                      "của Facebook; số hôm nay Facebook thường cập nhật trễ.")
        else:
            tu, den = self.khoang
            so = (den - tu).days + 1
            truoc_tu, truoc_den = tu - timedelta(days=so), tu - timedelta(days=1)
            self.mo_ta.configure(text=(
                f"Kỳ {tu:%d/%m/%Y} – {den:%d/%m/%Y} ({so} ngày). Follow: cuối kỳ so với đầu kỳ. "
                f"View: tổng trong kỳ so với kỳ trước {truoc_tu:%d/%m} – {truoc_den:%d/%m}."))

    # ---- ve bang -------------------------------------------------------
    def refresh(self):
        try:
            jobs = list(self._jobs_fn() or [])
        except Exception:  # noqa: BLE001
            jobs = []
        kho = getattr(self.app, "thong_ke_page", None)
        if kho is None:
            return
        chon = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        self._job_theo_dong = {}
        for i, j in enumerate(jobs):
            ma = f"{i}:{getattr(j, 'job_id', '')}"
            self._job_theo_dong[ma] = j
            self.tree.insert("", "end", iid=ma, values=dong_bang(j, kho, self.khoang))
        giu = [m for m in chon if self.tree.exists(m)]
        if giu:
            self.tree.selection_set(giu)
        if not str(self.tong_lbl.cget("text")).startswith(("⚠", "Đang")):
            self.tong_lbl.configure(text=f"{len(jobs)} page")

    def _so_ngay_can(self) -> int:
        """Khoang dai / xa thi phai lay them Insights cho du (ca ky truoc de so sanh)."""
        if self.khoang is None:
            return 0
        tu, den = self.khoang
        so = (den - tu).days + 1
        return (ptk.hom_nay_pt() - tu).days + so + 2

    def cap_nhat(self, chi_chon: bool):
        if chi_chon:
            ids = {self._job_theo_dong[m].job_id for m in self.tree.selection()
                   if m in self._job_theo_dong}
            if not ids:
                self.tong_lbl.configure(text="⚠ Chọn dòng trước đã.")
                return
        else:
            ids = {j.job_id for j in self._job_theo_dong.values()}
        if hasattr(self.app, "cap_nhat_thong_ke_page"):
            self.app.cap_nhat_thong_ke_page(ids, bao=True, so_ngay=self._so_ngay_can())
            self.tong_lbl.configure(text=f"Đang cập nhật {len(ids)} page (có thể mở trình duyệt lấy token)...")
            self.after(8000, lambda: self.tong_lbl.configure(text=""))

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            self.refresh()
        except tk.TclError:
            return
        self.after(3000, self._tick)
