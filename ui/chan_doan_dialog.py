"""Hop hien bao cao chan doan "trinh duyet trang" (core/chan_doan) + nut Copy de gui lai."""

from __future__ import annotations

import customtkinter as ctk

from ui.dialogs import BaseDialog


class ChanDoanDialog(BaseDialog):
    def __init__(self, parent, tieu_de: str):
        super().__init__(parent, tieu_de, width=760, height=560)
        self.box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(family="Consolas", size=13))
        self.box.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        hang = ctk.CTkFrame(self, fg_color="transparent")
        hang.pack(fill="x", padx=12, pady=(0, 12))
        self.lbl = ctk.CTkLabel(hang, text="")
        self.lbl.pack(side="left")
        ctk.CTkButton(hang, text="Đóng", width=90, command=self.destroy).pack(side="right")
        ctk.CTkButton(hang, text="📋 Copy báo cáo", width=140, command=self._copy).pack(side="right", padx=8)
        self.dat_chu("⏳ Đang kiểm tra từng khâu (proxy, mạng, cấu hình profile)... mất khoảng 10–40 giây.")

    def dat_chu(self, text: str) -> None:
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self.box.configure(state="disabled")

    def _copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.box.get("1.0", "end").strip())
        self.lbl.configure(text="Đã copy — dán gửi lại để xem.")
