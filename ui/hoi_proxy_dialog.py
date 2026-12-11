"""Hop hoi: acc Facebook chua co proxy, co muon chay khong. Xem ``core.hoi_proxy``."""

from __future__ import annotations

import threading

import customtkinter as ctk


class HopHoiProxy(ctk.CTkToplevel):
    def __init__(self, parent, account, xong, con_cho):
        super().__init__(parent)
        self._xong, self._con_cho = xong, con_cho
        self.title("Acc chưa có proxy")
        self.resizable(False, False)
        self.attributes("-topmost", True)      # lich dang chay luc cua so chinh dang thu nho
        self.protocol("WM_DELETE_WINDOW", lambda: self._tra(False))
        self.bind("<Escape>", lambda _e: self._tra(False))

        ctk.CTkLabel(self, text=f"⚠ Acc {account.id} chưa có proxy",
                     font=ctk.CTkFont(size=16, weight="bold")).pack(padx=24, pady=(20, 6))
        ctk.CTkLabel(self, justify="left", wraplength=400, text=(
            "Chạy tiếp thì Facebook sẽ thấy IP máy của bạn. Nhiều acc cùng một IP "
            "dễ bị checkpoint hàng loạt.\n\nBạn có muốn chạy không?")).pack(padx=24)
        self._tat_ca = ctk.CTkCheckBox(self, text="Áp dụng cho mọi acc chưa có proxy (10 phút)")
        self._tat_ca.pack(padx=24, pady=(14, 4), anchor="w")
        hang = ctk.CTkFrame(self, fg_color="transparent")
        hang.pack(fill="x", padx=24, pady=(10, 20))
        self._khong = ctk.CTkButton(hang, text="Không chạy", command=lambda: self._tra(False))
        self._khong.pack(side="right")
        ctk.CTkButton(hang, text="Vẫn chạy", fg_color="#b5651d", hover_color="#95501a",
                      command=lambda: self._tra(True)).pack(side="right", padx=(0, 10))

        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_reqwidth()) // 2
        y = (self.winfo_screenheight() - self.winfo_reqheight()) // 3
        self.geometry(f"+{x}+{y}")
        self._khong.focus_set()
        self._hen = self.after(500, self._canh)

    def _tra(self, dong_y: bool) -> None:
        self._xong(dong_y, bool(self._tat_ca.get()))
        self.after_cancel(self._hen)
        self.destroy()

    def _canh(self) -> None:
        """Het gio cho -> tu dong."""
        if self._con_cho():
            self._hen = self.after(500, self._canh)
        else:
            self.destroy()


def tao_hop_hoi(parent, post):
    """Ham ``hien`` cho ``core.hoi_proxy.dat_hop_hoi``. ``post`` xep viec ve luong giao dien."""
    def ve(account, xong, con_cho):
        if not con_cho():
            return None
        try:
            return HopHoiProxy(parent, account, xong, con_cho)
        except Exception:  # noqa: BLE001  (khong ve duoc -> khong chay; loi lot ra se giet vong su kien)
            xong(False, False)
            return None

    def hien(account, xong, con_cho):
        if threading.current_thread() is threading.main_thread():
            hop = ve(account, xong, con_cho)
            if hop is not None:
                parent.wait_window(hop)
                xong(False, False)             # da tra loi roi thi lenh nay vo hieu
        else:
            post(lambda: ve(account, xong, con_cho))
    return hien
