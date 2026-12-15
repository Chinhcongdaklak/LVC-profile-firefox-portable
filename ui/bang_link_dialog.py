"""Hộp "🔗 Link bài web" của một trang fanpage: dán bảng mã | link, xem trước video nào ăn link nào.

Logic ghép nằm ở core/link_bai.py (có test); hộp này chỉ hiển thị và trả cấu hình về JobPanel.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from core import fbupload, link_bai

from .dialogs import BaseDialog, SimplePromptDialog

PAD = 10
NHAN_CACH = {"ma": "✅ theo mã", "ten": "✅ theo tên", "ten_file": "✅ sửa tay",
             "txt": "✅ trong file txt", "trung": "⚠️ trùng khoá", "": "❌ chưa có"}


CACH_CTA = {"ngau_nhien": "Ngẫu nhiên", "thu_tu": "Theo thứ tự"}


class BangLinkDialog(BaseDialog):
    """Trả ``result`` = dict các trường link của AutoUpConfig + ``"cta"`` (cài đặt CTA của NHÓM
    trang, AutoUpManager.dat_cta), hoặc None khi Hủy."""

    def __init__(self, parent, cfg, cta=None, nhom: str = "", so_trang: int = 1):
        super().__init__(parent, "🔗 Link bài web — " + cfg.label(), 1000, 780)
        self.minsize(820, 620)
        self.cfg = cfg
        cta = dict(cta or {"ds": link_bai.MAU_MAC_DINH, "cach": "ngau_nhien", "tag": False})

        # --- Bật / tắt ---
        tren = ctk.CTkFrame(self)
        tren.pack(fill="x", padx=PAD, pady=(PAD, 4))
        self.caption_var = tk.BooleanVar(value=bool(cfg.link_caption))
        self.comment_var = tk.BooleanVar(value=bool(cfg.link_comment))
        ctk.CTkCheckBox(tren, text="Gắn link lên dòng đầu caption",
                        variable=self.caption_var).grid(row=0, column=0, sticky="w", padx=8, pady=6)
        ten = "acc" if getattr(cfg, "is_canhan", False) else "Page"
        ctk.CTkCheckBox(tren, text=f"Comment link dưới bài (đứng tên {ten})",
                        variable=self.comment_var).grid(row=0, column=1, sticky="w", padx=8, pady=6)

        # --- Câu CTA của NHÓM (người dùng chốt 13/12): mỗi bài một câu, dùng cho caption + comment ---
        khung_cta = ctk.CTkFrame(self)
        khung_cta.pack(fill="x", padx=PAD, pady=4)
        khung_cta.grid_columnconfigure(0, weight=1)
        ai = f"nhóm “{nhom}”" if nhom else "các trang chưa phân nhóm"
        ctk.CTkLabel(khung_cta, anchor="w", justify="left",
                     text=f"Câu CTA (chữ đứng trước link) — dùng chung cho {ai} ({so_trang} trang). "
                          "Mỗi dòng một câu; {link} là chỗ đặt link, không ghi thì link đứng sau câu."
                     ).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 2))
        self.o_cta = ctk.CTkTextbox(khung_cta, height=84, wrap="none")
        self.o_cta.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        self.o_cta.insert("1.0", cta.get("ds") or "")
        phai = ctk.CTkFrame(khung_cta, fg_color="transparent")
        phai.grid(row=1, column=1, sticky="n", padx=8)
        self.cach_cta = ctk.CTkSegmentedButton(phai, values=list(CACH_CTA.values()))
        self.cach_cta.set(CACH_CTA.get(cta.get("cach"), CACH_CTA["ngau_nhien"]))
        self.cach_cta.pack(anchor="w")
        self.tag_var = tk.BooleanVar(value=bool(cta.get("tag")))
        ctk.CTkCheckBox(phai, text="Tag @followers trước câu CTA trong comment",
                        variable=self.tag_var).pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(phai, text="Facebook không cho tag (không hiện gợi ý) thì tự bỏ tag.",
                     text_color="gray60").pack(anchor="w")

        # --- Ô dán (trái) + xem trước (phải) ---
        giua = ctk.CTkFrame(self, fg_color="transparent")
        giua.pack(fill="both", expand=True, padx=PAD, pady=4)
        giua.grid_columnconfigure(0, weight=2, uniform="c")
        giua.grid_columnconfigure(1, weight=3, uniform="c")
        giua.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(giua, justify="left", anchor="w", wraplength=360,
                     text="Dán bảng: mỗi dòng  mã | link  (copy 2 cột từ Excel cũng được). "
                          "Mã là phần đầu tên file video (H121201 khớp H121201_01, H121201_02…); "
                          "video không có mã thì dán một đoạn tên video. Hoặc ghi link thẳng vào file .txt "
                          "của video: tool lấy link đó trước bảng.").grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        self.o_dan = ctk.CTkTextbox(giua, wrap="none")
        self.o_dan.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        self.o_dan.insert("1.0", cfg.bang_link or "")

        dau_phai = ctk.CTkFrame(giua, fg_color="transparent")
        dau_phai.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(dau_phai, text="🔄 Ghép thử", width=110,
                      command=self._ghep_thu).pack(side="left")
        ctk.CTkLabel(dau_phai, text="Bấm đúp một video để sửa tay link của nó.",
                     text_color="gray60").pack(side="left", padx=10)

        khung = ctk.CTkFrame(giua)
        khung.grid(row=1, column=1, sticky="nsew")
        self.cay = ttk.Treeview(khung, columns=("video", "link", "cach"), show="headings",
                                style="Accounts.Treeview")
        for cot, chu, rong in (("video", "Video", 200), ("link", "Link", 200), ("cach", "Ghép", 105)):
            self.cay.heading(cot, text=chu)
            self.cay.column(cot, width=rong, anchor="w", stretch=cot != "cach")
        cuon = ttk.Scrollbar(khung, orient="vertical", command=self.cay.yview)
        self.cay.configure(yscrollcommand=cuon.set)
        self.cay.pack(side="left", fill="both", expand=True)
        cuon.pack(side="right", fill="y")
        self.cay.bind("<Double-1>", self._sua_tay)
        self._duong: dict = {}

        self.tom_tat = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=960)
        self.tom_tat.pack(fill="x", padx=PAD, pady=(4, 0))

        nut = ctk.CTkFrame(self, fg_color="transparent")
        nut.pack(fill="x", padx=PAD, pady=PAD)
        ctk.CTkButton(nut, text="Hủy", width=90, fg_color="gray35",
                      command=self._cancel).pack(side="right")
        ctk.CTkButton(nut, text="💾 Lưu", width=110, command=self._luu).pack(side="right", padx=6)
        self._ghep_thu()

    # -------------------------------------------------------------- xem trước
    def _bang(self) -> str:
        return self.o_dan.get("1.0", "end").strip()

    def _videos(self) -> list:
        thu_muc = (self.cfg.folder or "").strip()
        if not thu_muc:
            return []
        try:
            return fbupload.find_by_kind(thu_muc, self.cfg.post_kind or "video")
        except OSError:
            return []

    def _ghep_thu(self) -> None:
        videos = self._videos()
        xt = link_bai.xem_truoc(videos, self._bang())
        self.cay.delete(*self.cay.get_children())
        self._duong = {}
        for p, g in xt.hang:
            iid = self.cay.insert("", "end", values=(os.path.basename(p), g.link or g.khoa,
                                                     NHAN_CACH.get(g.cach, g.cach)))
            self._duong[iid] = p
        chu = xt.tom_tat() if videos else "Thư mục video của trang chưa có video nào để ghép thử."
        if xt.bo:
            chu += "  Bỏ: " + "; ".join(f"“{d[:50]}” ({ly_do})" for d, ly_do in xt.bo[:5])
            if len(xt.bo) > 5:
                chu += " …"
        self.tom_tat.configure(text=chu)

    def _sua_tay(self, _e=None) -> None:
        chon = self.cay.focus()
        p = self._duong.get(chon)
        if not p:
            return
        link = SimplePromptDialog(self, "Sửa tay link", f"Link cho {os.path.basename(p)}:").show()
        if not link:
            return
        try:
            moi = link_bai.them_dong_tay(self._bang(), p, link)
        except ValueError as exc:
            messagebox.showwarning("Sửa tay link", str(exc), parent=self)
            return
        self.o_dan.delete("1.0", "end")
        self.o_dan.insert("1.0", moi)
        self._ghep_thu()

    # -------------------------------------------------------------- lưu
    def _luu(self) -> None:
        bat = self.caption_var.get() or self.comment_var.get()
        # Bảng trống vẫn có thể có link ghi sẵn trong file .txt (kiểu 1) -> chỉ hỏi khi KHÔNG video
        # nào trong thư mục có link.
        if bat and not link_bai.doc_bang(self._bang()).dong \
                and not link_bai.xem_truoc(self._videos(), self._bang()).co:
            if not messagebox.askyesno(
                    "Link bài web", "Chưa video nào có link (bảng trống, file .txt cũng không có link) — "
                                    "mọi video sẽ đăng KHÔNG link. Vẫn lưu?", parent=self):
                return
        cach = next((k for k, v in CACH_CTA.items() if v == self.cach_cta.get()), "ngau_nhien")
        self.result = {"bang_link": self._bang(), "link_caption": bool(self.caption_var.get()),
                       "link_comment": bool(self.comment_var.get()),
                       "cta": {"ds": self.o_cta.get("1.0", "end").strip(), "cach": cach,
                               "tag": bool(self.tag_var.get())}}
        self.destroy()
