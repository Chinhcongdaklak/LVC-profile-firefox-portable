"""Tab "🌐 Check proxy": dán list proxy -> check Live / Die song song theo số luồng (mặc định 10).

Nghiệp vụ ở core/check_proxy_list; tab này chỉ là giao diện. Kết quả vẽ dần từng dòng qua app._post.
"""

from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import check_proxy_list as cpl

PAD = 10
TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = (("stt", "#", 50, "center"), ("proxy", "Proxy", 380, "w"), ("tt", "Trạng thái", 110, "center"),
        ("ip", "IP ra ngoài", 240, "w"), ("ms", "Thời gian", 90, "center"),
        ("chi_tiet", "Chi tiết", 420, "w"))
NHAN_TT = {cpl.LIVE: "✅ Live", cpl.DIE: "❌ Die", cpl.SAI: "⚠ Sai định dạng",
           cpl.GIOI_HAN: "⏳ Bị giới hạn"}


class CheckProxyTab(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._dongs: list = []
        self._ket: list = []
        self._dang_chay = False
        self._dung = threading.Event()
        self._build()
        self._restore_cfg()

    @staticmethod
    def _cfg_path() -> str:
        return os.path.join(TOOL_DIR, "data", "check_proxy.json")

    # ------------------------------------------------------------------ dựng
    def _build(self) -> None:
        dam = ctk.CTkFont(weight="bold")
        tren = ctk.CTkFrame(self, fg_color="transparent")
        tren.pack(fill="x", padx=PAD, pady=(PAD, 4))
        ctk.CTkLabel(tren, text="List proxy (mỗi dòng một proxy — host:port hoặc host:port:user:pass):",
                     font=dam).pack(side="left")
        ctk.CTkButton(tren, text="📂 Mở file TXT", width=110, command=self._mo_file).pack(side="right")
        ctk.CTkButton(tren, text="📋 Dán", width=70, command=self._dan).pack(side="right", padx=6)
        ctk.CTkButton(tren, text="👤 Lấy proxy từ acc", width=140,
                      command=self._lay_tu_acc).pack(side="right")

        self.o_list = ctk.CTkTextbox(self, height=130, wrap="none")
        self.o_list.pack(fill="x", padx=PAD)

        hang = ctk.CTkFrame(self, fg_color="transparent")
        hang.pack(fill="x", padx=PAD, pady=8)
        ctk.CTkLabel(hang, text="Luồng:").pack(side="left")
        self.o_luong = ctk.CTkEntry(hang, width=60, justify="center")
        self.o_luong.insert(0, str(cpl.LUONG_MAC_DINH))
        self.o_luong.pack(side="left", padx=(6, 14))
        self.nut_chay = ctk.CTkButton(hang, text="▶ Check proxy", width=140, font=dam,
                                      fg_color="#2e8b57", hover_color="#256f46", command=self._chay)
        self.nut_chay.pack(side="left")
        self.nut_dung = ctk.CTkButton(hang, text="■ Dừng", width=80, fg_color="#a33", hover_color="#822",
                                      state="disabled", command=self._bam_dung)
        self.nut_dung.pack(side="left", padx=6)
        self.lbl = ctk.CTkLabel(hang, text="Chưa check.", anchor="w")
        self.lbl.pack(side="left", padx=12)
        ctk.CTkButton(hang, text="💾 Xuất TXT", width=100, command=self._xuat).pack(side="right")
        ctk.CTkButton(hang, text="📋 Copy Die", width=100,
                      command=lambda: self._copy(cpl.DIE)).pack(side="right", padx=6)
        ctk.CTkButton(hang, text="📋 Copy Live", width=100,
                      command=lambda: self._copy(cpl.LIVE)).pack(side="right")

        khung = ctk.CTkFrame(self)
        khung.pack(fill="both", expand=True, padx=PAD, pady=(0, PAD))
        self.tree = ttk.Treeview(khung, columns=[c[0] for c in COLS], show="headings",
                                 style="Accounts.Treeview", selectmode="extended")
        for ma, ten, rong, canh in COLS:
            self.tree.heading(ma, text=ten)
            self.tree.column(ma, width=rong, anchor=canh, stretch=(ma == "chi_tiet"))
        self.tree.tag_configure("live", foreground="#2e9e5b")
        self.tree.tag_configure("die", foreground="#d9534f")
        self.tree.tag_configure("sai", foreground="#c88a00")
        cuon = ttk.Scrollbar(khung, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=cuon.set)
        cuon.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ nhập
    def _text(self) -> str:
        return self.o_list.get("1.0", "end")

    def _dat_text(self, text: str) -> None:
        self.o_list.delete("1.0", "end")
        self.o_list.insert("1.0", text)

    def _dan(self) -> None:
        try:
            self.o_list.insert("end", self.clipboard_get().strip() + chr(10))
        except tk.TclError:
            pass

    def _mo_file(self) -> None:
        duong = filedialog.askopenfilename(parent=self, filetypes=[("Text", "*.txt"), ("Tất cả", "*.*")])
        if not duong:
            return
        try:
            with open(duong, encoding="utf-8-sig", errors="replace") as fh:
                self._dat_text(fh.read())
        except OSError as exc:
            messagebox.showerror("Mở file", str(exc), parent=self)

    def _lay_tu_acc(self) -> None:
        """Gom proxy đang gán cho acc Facebook (bỏ trùng) vào ô list."""
        dongs = []
        for a in list(getattr(getattr(self.app, "store", None), "accounts", []) or []):
            try:
                px = a.get_proxy()
            except Exception:  # noqa: BLE001
                continue
            if px.enabled:
                dongs.append(px.as_text())
        dongs = cpl.tach_list(chr(10).join(dongs))
        if not dongs:
            messagebox.showinfo("Check proxy", "Chưa acc nào có proxy.", parent=self)
            return
        self._dat_text(chr(10).join(dongs) + chr(10))
        self.lbl.configure(text=f"Đã lấy {len(dongs)} proxy từ acc.")

    # ------------------------------------------------------------------ chạy
    def _chay(self) -> None:
        if self._dang_chay:
            return
        dongs = cpl.tach_list(self._text())
        if not dongs:
            messagebox.showinfo("Check proxy", "Chưa có proxy nào trong list.", parent=self)
            return
        luong = cpl.kep_luong(self.o_luong.get())          # chốt ở LUỒNG CHÍNH
        self.o_luong.delete(0, "end")
        self.o_luong.insert(0, str(luong))
        self._dongs, self._ket = dongs, [None] * len(dongs)
        self.tree.delete(*self.tree.get_children())
        for i, d in enumerate(dongs):
            self.tree.insert("", "end", iid=str(i), values=(i + 1, d, "… đang chờ", "", "", ""))
        self._dang_chay = True
        self._dung.clear()
        self.nut_chay.configure(state="disabled")
        self.nut_dung.configure(state="normal")
        self._ve_dem()
        self._save_cfg()

        def work():
            try:
                cpl.check_nhieu(dongs, so_luong=luong, nen_dung=self._dung.is_set,
                                on_row=lambda i, r: self.app._post(lambda: self._ve_dong(i, r)))
            finally:
                self.app._post(self._xong)

        threading.Thread(target=work, daemon=True, name="check-proxy-list").start()

    def _bam_dung(self) -> None:
        self._dung.set()
        self.lbl.configure(text="Đang dừng — chờ các proxy đang check chạy nốt…")

    def _ve_dong(self, i: int, r: dict) -> None:
        if i >= len(self._ket) or not self.tree.exists(str(i)):
            return
        self._ket[i] = r
        the = {cpl.LIVE: "live", cpl.DIE: "die"}.get(r["tt"], "sai")       # giới hạn / sai: màu vàng
        self.tree.item(str(i), tags=(the,), values=(
            i + 1, r["dong"], NHAN_TT.get(r["tt"], r["tt"]), r["ip"],
            f"{r['ms']} ms" if r["ms"] else "", r["chi_tiet"]))
        self._ve_dem()

    def _ve_dem(self) -> None:
        d = cpl.dem(self._ket)
        self.lbl.configure(text=f"{d['xong']}/{d['tong']} · ✅ Live {d['live']} · ❌ Die {d['die']}"
                                + (f" · ⏳ bị giới hạn {d['gioi_han']}" if d["gioi_han"] else "")
                                + (f" · ⚠ sai {d['sai']}" if d["sai"] else ""))

    def _xong(self) -> None:
        self._dang_chay = False
        self.nut_chay.configure(state="normal")
        self.nut_dung.configure(state="disabled")
        for i, r in enumerate(self._ket):
            if r is None and self.tree.exists(str(i)):
                self.tree.set(str(i), "tt", "— đã dừng")
        self._ve_dem()
        d = cpl.dem(self._ket)
        self.lbl.configure(text=self.lbl.cget("text") + ("  (đã dừng)" if d["xong"] < d["tong"] else "  — xong"))

    # ------------------------------------------------------------------ xuất
    def _theo_tt(self, tt: str) -> list:
        return [r["dong"] for r in self._ket if r and r["tt"] == tt]

    def _copy(self, tt: str) -> None:
        dongs = self._theo_tt(tt)
        if not dongs:
            self.lbl.configure(text=f"Không có proxy {tt} để copy.")
            return
        self.clipboard_clear()
        self.clipboard_append(chr(10).join(dongs))
        self.lbl.configure(text=f"Đã copy {len(dongs)} proxy {tt}.")

    def _xuat(self) -> None:
        if not any(self._ket):
            messagebox.showinfo("Check proxy", "Chưa có kết quả để xuất.", parent=self)
            return
        duong = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                             initialfile="proxy_live.txt", filetypes=[("Text", "*.txt")])
        if not duong:
            return
        goc = os.path.splitext(duong)[0]
        try:
            with open(duong, "w", encoding="utf-8") as fh:
                fh.write(chr(10).join(self._theo_tt(cpl.LIVE)) + chr(10))
            with open(goc + "_die.txt", "w", encoding="utf-8") as fh:
                fh.write(chr(10).join(self._theo_tt(cpl.DIE)) + chr(10))
        except OSError as exc:
            messagebox.showerror("Xuất TXT", str(exc), parent=self)
            return
        self.lbl.configure(text=f"Đã xuất Live -> {os.path.basename(duong)}, Die -> "
                                f"{os.path.basename(goc)}_die.txt")

    # ------------------------------------------------------------------ cấu hình
    def _save_cfg(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._cfg_path()), exist_ok=True)
            with open(self._cfg_path(), "w", encoding="utf-8") as fh:
                json.dump({"luong": cpl.kep_luong(self.o_luong.get()), "list": self._text().strip()},
                          fh, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def _restore_cfg(self) -> None:
        try:
            with open(self._cfg_path(), encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            return
        self.o_luong.delete(0, "end")
        self.o_luong.insert(0, str(cpl.kep_luong(cfg.get("luong"))))
        if cfg.get("list"):
            self._dat_text(str(cfg["list"]) + chr(10))
