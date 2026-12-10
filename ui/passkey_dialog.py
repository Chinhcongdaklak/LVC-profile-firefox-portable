"""Hộp "🔑 Passkey của acc": xem / xoá / xuất / nhập passkey lưu theo profile.

Nghiệp vụ ở core/passkey. Bảng KHÔNG hiện khoá bí mật.
"""

from __future__ import annotations

import os
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import passkey as pk

COT = (("rp", "Trang web", 200), ("user", "Tài khoản", 260), ("tao", "Tạo lúc", 130),
       ("dung", "Dùng lần cuối", 130), ("lan", "Số lần", 60))


class PasskeyDialog(ctk.CTkToplevel):
    def __init__(self, parent, manager, store, account):
        super().__init__(parent)
        self.manager, self.store, self.account = manager, store, account
        self._ds: list = []
        self.title(f"Passkey của acc {account.id}")
        self.geometry("860x420")
        self.transient(parent.winfo_toplevel())

        ctk.CTkLabel(self, anchor="w", justify="left", wraplength=820, text=(
            "Passkey do tool giữ, lưu trong thư mục profile của acc này và đi theo acc khi chuyển máy. "
            "Trang web nào cho tạo passkey thì cứ bấm tạo trong trình duyệt của tool — không hiện hộp "
            "Windows Hello, passkey tự vào danh sách dưới đây.")).pack(fill="x", padx=12, pady=(10, 6))

        khung = ctk.CTkFrame(self)
        khung.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(khung, columns=[c[0] for c in COT], show="headings",
                                 style="Accounts.Treeview", selectmode="extended")
        for ma, ten, rong in COT:
            self.tree.heading(ma, text=ten)
            self.tree.column(ma, width=rong, anchor="w", stretch=(ma == "user"))
        cuon = ttk.Scrollbar(khung, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=cuon.set)
        cuon.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        hang = ctk.CTkFrame(self, fg_color="transparent")
        hang.pack(fill="x", padx=12, pady=10)
        ctk.CTkButton(hang, text="↻ Làm mới", width=100, command=self.nap).pack(side="left")
        ctk.CTkButton(hang, text="🗑 Xoá đã chọn", width=120, fg_color="#a33", hover_color="#822",
                      command=self._xoa).pack(side="left", padx=6)
        ctk.CTkButton(hang, text="💾 Xuất file…", width=110, command=self._xuat).pack(side="left")
        ctk.CTkButton(hang, text="📂 Nhập file…", width=110, command=self._nhap).pack(side="left", padx=6)
        self.lbl = ctk.CTkLabel(hang, text="", anchor="w")
        self.lbl.pack(side="left", padx=10)
        ctk.CTkButton(hang, text="Đóng", width=80, command=self.destroy).pack(side="right")
        self.nap()

    def _luu(self, doi: bool) -> None:
        if doi and self.store is not None:
            self.store.save()

    def nap(self) -> None:
        try:
            self._ds, doi = pk.dong_bo(self.manager, self.account)
        except pk.KhoHong as exc:
            messagebox.showerror("Passkey", f"{exc}\nFile kho trong profile bị hỏng — tool không ghi đè. "
                                            f"Bản trước đó nằm ở {pk.TEN_KHO}.bak.", parent=self)
            self._ds, doi = pk.cua_acc(self.account), False
        self._luu(doi)
        self.tree.delete(*self.tree.get_children())
        for i, m in enumerate(self._ds):
            self.tree.insert("", "end", iid=str(i), values=pk.dong_hien(m))
        self.lbl.configure(text=f"{len(self._ds)} passkey" if self._ds else "Acc này chưa có passkey nào.")

    def _chon(self) -> list:
        return [self._ds[int(i)] for i in self.tree.selection() if int(i) < len(self._ds)]

    def _dang_mo(self) -> bool:
        try:
            return bool(self.manager.is_running(self.account))
        except Exception:  # noqa: BLE001
            return False

    def _xoa(self) -> None:
        chon = self._chon()
        if not chon:
            self.lbl.configure(text="Chưa chọn passkey nào.")
            return
        if self._dang_mo():
            messagebox.showwarning("Passkey", "Trình duyệt của acc đang mở — đóng lại rồi hãy xoá.", parent=self)
            return
        if not messagebox.askyesno("Xoá passkey", (
                f"Xoá {len(chon)} passkey khỏi tool?\n\nSau khi xoá KHÔNG đăng nhập được bằng passkey này "
                "nữa, và không khôi phục được. Trên trang web, passkey vẫn còn trong danh sách cho tới "
                "khi bạn gỡ nó ở đó."), parent=self):
            return
        try:
            n = pk.xoa(self.manager, self.account, [m["id"] for m in chon])
        except (pk.KhoHong, OSError) as exc:
            messagebox.showerror("Passkey", str(exc), parent=self)
            return
        self._luu(True)
        self.nap()
        self.lbl.configure(text=f"Đã xoá {n} passkey.")

    def _xuat(self) -> None:
        ds = self._chon() or self._ds
        if not ds:
            self.lbl.configure(text="Không có passkey để xuất.")
            return
        duong = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                             initialfile=f"passkey_{self.account.id}.json",
                                             filetypes=[("JSON", "*.json")])
        if not duong:
            return
        try:
            with open(duong, "w", encoding="utf-8") as fh:
                fh.write(pk.xuat(ds, self.account.id))
        except OSError as exc:
            messagebox.showerror("Xuất passkey", str(exc), parent=self)
            return
        self.lbl.configure(text=f"Đã xuất {len(ds)} passkey -> {os.path.basename(duong)} (file chứa khoá bí mật).")

    def _nhap(self) -> None:
        duong = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json"), ("Tất cả", "*.*")])
        if not duong:
            return
        if self._dang_mo():
            messagebox.showwarning("Passkey", "Trình duyệt của acc đang mở — đóng lại rồi hãy nhập.", parent=self)
            return
        try:
            with open(duong, encoding="utf-8-sig") as fh:
                moi = pk.doc_xuat(fh.read())
            n = pk.them(self.manager, self.account, moi)
        except (ValueError, OSError, pk.KhoHong) as exc:
            messagebox.showerror("Nhập passkey", str(exc), parent=self)
            return
        self._luu(True)
        self.nap()
        self.lbl.configure(text=f"Đã nhập {n} passkey mới ({len(moi) - n} cái đã có sẵn).")
