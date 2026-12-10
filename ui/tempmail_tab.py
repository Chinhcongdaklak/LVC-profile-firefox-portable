"""Các tab con MAIL TẠM của "📧 Hotmail" — Y CHANG tool "LVC Read Hotmail"
(D:\\congcode\\LVC readrehotmail: tempmail/tab.py + inboxes/tab.py), dựng lại bằng customtkinter.

4 nguồn:
  • lvcmail24h.com  -> POP3 (core.rhm.tempmail.mail): nhập mail, tool tự TẠO trên server rồi đọc POP3 mail.<đuôi>.
  • Inboxes/getnada -> REST công khai (core.rhm.inboxes.api).
  • Fviainboxes      -> REST công khai (core.rhm.fvia.api).
  • Moakt            -> REST (core.rhm.moakt.api) — nhập tên@đuôi, tool tự nhận địa chỉ.

Giao diện giống tab "Graph API": bảng hộp thư + khu đọc thư (thẻ thư bên trái, nội dung bên phải),
chọn ĐÚNG 1 dòng là tự đọc, menu chuột phải Đọc/Copy/Xóa. Dữ liệu nằm ở data/rhm (tách Facebook).
MAIL TẠM là dịch vụ công khai, KHÔNG dùng proxy của acc (đúng như tool gốc).
"""

from __future__ import annotations

import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor, as_completed
from tkinter import messagebox

import customtkinter as ctk

from core import hotmail as hm
from ui.hotmail_tab import C, PAD, SoNho, _AVATAR, _short, hoi_nhieu_dong


def _to_dict(m) -> dict:
    """MailMessage (dataclass của engine) -> dict khung thẻ/viewer dùng chung."""
    return {"uid": getattr(m, "uid", ""), "date": getattr(m, "date", ""),
            "from_name": getattr(m, "from_name", ""), "from_addr": getattr(m, "from_addr", ""),
            "subject": getattr(m, "subject", ""), "body_text": getattr(m, "body_text", ""),
            "body_html": getattr(m, "body_html", ""), "code": getattr(m, "code", ""),
            "_msg": m}


class _BangMailTam(ctk.CTkFrame):
    """Khung đọc mail tạm dùng chung. Lớp con khai báo CỘT + cách đọc/thêm."""

    COLS: list = ["#", "Đọc", "Copy", "Email", "Trạng thái", "Mã"]
    MA_COT: list = ["stt", "doc", "copy", "email", "tt", "ma"]
    RONG: dict = {"stt": 44, "doc": 84, "copy": 90, "email": 320, "tt": 220, "ma": 90}
    DOC_MAC_DINH = 10

    def __init__(self, parent, app, store, hint: str):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.store = store
        self._hint = hint
        self._last_messages: dict = {}     # email -> [dict thư]
        self._last_error: dict = {}        # email -> chuỗi lỗi
        self._inflight: set = set()        # id(acc) đang đọc
        self._cards: list = []
        self._cur_index = -1
        self._cur_msg = None
        self._hen_doc = None
        self._build()
        self._reload()
        self._sau_khoi_tao()

    # lớp con có thể ghi đè
    def _sau_khoi_tao(self):
        pass

    # ------------------------------------------------------------------ dựng
    def _build(self):
        ctk.CTkLabel(self, text=self._hint, anchor="w", justify="left", wraplength=1100,
                     text_color=C["muted"]).pack(fill="x", padx=PAD, pady=(PAD, 2))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=PAD, pady=(2, 4))
        ctk.CTkButton(bar, text=self._nhan_nut_them(), width=130, command=self._import).pack(side="left")
        ctk.CTkButton(bar, text="🗑 Xóa dòng chọn", width=120, fg_color="gray40",
                      command=lambda: self._delete(self._selected())).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="Xóa hết", width=70, fg_color="gray40", command=self._clear).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        e = ctk.CTkEntry(bar, textvariable=self.search_var, placeholder_text="🔍 Tìm hộp thư…", width=200)
        e.pack(side="left", padx=(10, 0))
        ctk.CTkLabel(bar, text="Số luồng:").pack(side="left", padx=(14, 4))
        self.threads = SoNho(bar, 1, 20, 5)
        self.threads.pack(side="left")
        ctk.CTkLabel(bar, text="Số mail:").pack(side="left", padx=(14, 4))
        self.count = SoNho(bar, 1, 50, self.DOC_MAC_DINH)
        self.count.pack(side="left")
        ctk.CTkButton(bar, text="📥 Đọc inbox (dòng chọn)", width=170,
                      command=lambda: self._read(self._selected())).pack(side="left", padx=10)

        nen = "gray20" if ctk.get_appearance_mode() == "Dark" else "gray86"
        doc = tk.PanedWindow(self, orient="vertical", sashwidth=6, bd=0, bg=nen)
        doc.pack(fill="both", expand=True, padx=PAD)

        from tkinter import ttk
        tren = ctk.CTkFrame(doc)
        self.tree = ttk.Treeview(tren, columns=self.MA_COT, show="headings", selectmode="extended",
                                 style="Accounts.Treeview")
        for ma, ten in zip(self.MA_COT, self.COLS):
            self.tree.heading(ma, text=ten)
            self.tree.column(ma, width=self.RONG.get(ma, 100), minwidth=40,
                             anchor="center" if ma in ("stt", "doc", "copy") else "w", stretch=(ma == "tt"))
        self.tree.tag_configure("loi", foreground="#d9534f")
        self.tree.tag_configure("ok", foreground="#2e9e5b")
        sy = ttk.Scrollbar(tren, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        sy.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<ButtonRelease-1>", self._on_click)
        self.tree.bind("<Button-3>", self._popup_menu)
        self.tree.bind("<Control-a>", lambda _e: (self.tree.selection_set(self.tree.get_children()), "break")[1])
        doc.add(tren, minsize=150, height=280)

        ngang = tk.PanedWindow(doc, orient="horizontal", sashwidth=6, bd=0, bg=nen)
        doc.add(ngang, minsize=160)
        trai = ctk.CTkFrame(ngang, fg_color="transparent")
        self.msg_list = ctk.CTkScrollableFrame(trai, width=360)
        self.msg_list.pack(fill="both", expand=True)
        ngang.add(trai, minsize=300, width=380)
        phai = ctk.CTkFrame(ngang, fg_color="transparent")
        ngang.add(phai, minsize=300)
        cb = ctk.CTkFrame(phai, fg_color="transparent")
        cb.pack(fill="x", pady=(4, 4))
        ctk.CTkButton(cb, text="📥 Đọc inbox", width=100,
                      command=lambda: self._read(self._selected())).pack(side="left", padx=(4, 4))
        ctk.CTkButton(cb, text="📋 Copy mã", width=90, fg_color="gray40",
                      command=self._copy_code).pack(side="left")
        ctk.CTkButton(cb, text="📋 Copy nội dung", width=120, fg_color="gray40",
                      command=self._copy_body).pack(side="left", padx=4)
        self.code_lbl = ctk.CTkLabel(cb, text="", text_color=C["code"], font=ctk.CTkFont(size=14, weight="bold"))
        self.code_lbl.pack(side="left", padx=12)
        self.viewer = ctk.CTkTextbox(phai, wrap="word")
        self.viewer.pack(fill="both", expand=True, padx=(4, 0))
        self._viet_viewer("")

        self.status_lbl = ctk.CTkLabel(self, text="Sẵn sàng", anchor="w", text_color=C["muted"])
        self.status_lbl.pack(fill="x", padx=PAD, pady=(2, 4))

    # ------------------------------------------------------------------ bảng
    def _reload(self):
        chon = {self._key(a) for a in self._selected()}
        self.tree.delete(*self.tree.get_children())
        for i, acc in enumerate(self.store.accounts):
            tag = "loi" if ("lỗi" in (acc.status or "").lower()) else ("ok" if acc.status.startswith("OK") else "")
            self.tree.insert("", "end", iid=str(i), values=self._row_values(i, acc), tags=(tag,) if tag else ())
        for i, acc in enumerate(self.store.accounts):
            if self._key(acc) in chon:
                self.tree.selection_add(str(i))
        self._apply_filter()
        self._show_body()

    def _cap_nhat_dong(self, acc):
        for i, a in enumerate(self.store.accounts):
            if a is acc:
                tag = "loi" if ("lỗi" in (acc.status or "").lower()) else ("ok" if acc.status.startswith("OK") else "")
                if self.tree.exists(str(i)):
                    self.tree.item(str(i), values=self._row_values(i, acc), tags=(tag,) if tag else ())
                return

    def _row_values(self, i: int, acc) -> tuple:   # lớp con ghi đè nếu khác cột
        return (i + 1, "📥 Đọc", "📋 Copy", acc.email, acc.status, acc.code)

    @staticmethod
    def _key(acc) -> str:
        return getattr(acc, "email", "") or str(id(acc))

    def _selected(self) -> list:
        rows = sorted(int(x) for x in self.tree.selection() if x.isdigit())
        return [self.store.accounts[r] for r in rows if r < len(self.store.accounts)]

    def _apply_filter(self):
        q = self.search_var.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        for i, acc in enumerate(self.store.accounts):
            if q and q not in acc.email.lower():
                continue
            tag = "loi" if ("lỗi" in (acc.status or "").lower()) else ("ok" if acc.status.startswith("OK") else "")
            self.tree.insert("", "end", iid=str(i), values=self._row_values(i, acc), tags=(tag,) if tag else ())

    def _status(self, chu: str):
        self.status_lbl.configure(text=chu)
        ham = getattr(self.app, "set_status", None)
        if callable(ham):
            try:
                ham("Mail tạm: " + chu)
            except Exception:  # noqa: BLE001
                pass

    def _post(self, fn):
        self.app._post(fn)

    # ------------------------------------------------------------------ chọn / click
    def _on_select(self, _e=None):
        self._show_body()
        if self._hen_doc:
            try:
                self.after_cancel(self._hen_doc)
            except Exception:  # noqa: BLE001
                pass
        self._hen_doc = self.after(250, self._auto_read)

    def _auto_read(self):
        sel = self._selected()
        if len(sel) == 1:
            self._read(sel)

    def _on_click(self, e):
        if self.tree.identify_region(e.x, e.y) in ("heading", "separator"):
            return
        row = self.tree.identify_row(e.y)
        col = self.tree.identify_column(e.x)
        if not row or not row.isdigit():
            return
        i = int(row)
        if i >= len(self.store.accounts):
            return
        if col == "#2":        # Đọc
            self.tree.selection_set(row)
            self._read([self.store.accounts[i]])
        elif col == "#3":      # Copy
            self._clip(self.store.accounts[i].email)
            self._status(f"Đã copy: {self.store.accounts[i].email}")

    # ------------------------------------------------------------------ đọc thư
    def _read(self, accs: list):
        if not accs:
            self._status("Chưa chọn hộp thư nào.")
            return
        accs = [a for a in accs if id(a) not in self._inflight]
        if not accs:
            return
        so_mail, n = self.count.get(), self.threads.get()
        for acc in accs:
            self._inflight.add(id(acc))
            acc.status = "Đang đọc…"
            self._cap_nhat_dong(acc)
        self._status(f"Đang đọc {len(accs)} hộp thư…")
        threading.Thread(target=self._worker, args=(accs, so_mail, n), daemon=True,
                         name="mailtam-read").start()

    def _worker(self, accs: list, so_mail: int, n: int):
        def one(acc):
            try:
                return acc, [_to_dict(m) for m in self._doc_mot(acc, so_mail)], ""
            except Exception as e:  # noqa: BLE001  (MailError/InboxError/… -> hiện lỗi)
                return acc, [], str(e)

        try:
            with ThreadPoolExecutor(max(1, n)) as ex:
                for f in as_completed([ex.submit(one, a) for a in accs]):
                    acc, msgs, err = f.result()
                    self._post(lambda a=acc, m=msgs, e=err: self._on_done(a, m, e))
        finally:
            self._post(lambda: self._sau_doc_xong())

    def _on_done(self, acc, msgs: list, err: str):
        self._inflight.discard(id(acc))
        self._last_messages[self._key(acc)] = msgs
        self._last_error[self._key(acc)] = err
        if err:
            acc.status = f"Lỗi: {_short(err, 40)}"
        else:
            acc.status = f"OK ({len(msgs)} mail)"
            code = next((m["code"] for m in msgs if m.get("code")), "")
            if code:
                acc.code = code
        self._cap_nhat_dong(acc)
        sel = self._selected()
        if sel and sel[0] is acc:
            self._show_body(ep=True)

    def _sau_doc_xong(self):
        try:
            self.store.save()
        except Exception:  # noqa: BLE001
            pass
        if not self._inflight:
            self._status("Đã đọc xong.")

    def _doc_mot(self, acc, so_mail: int) -> list:   # lớp con override
        raise NotImplementedError

    # ------------------------------------------------------------------ khu đọc thư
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
        sel = self._selected()
        return sel[0] if sel else None

    def _show_body(self, ep: bool = False):
        acc = self._acc_dang_xem()
        self._xoa_the()
        self._cur_msg, self._cur_index = None, -1
        self.code_lbl.configure(text="")
        if acc is None:
            self._viet_viewer("")
            return
        err = self._last_error.get(self._key(acc))
        if err:
            self._viet_viewer("LỖI (toàn văn — copy gửi lại nếu cần):\n\n" + err)
            return
        msgs = self._last_messages.get(self._key(acc))
        if not msgs:
            self._viet_viewer("(Chưa đọc hoặc không có thư. Bấm 📥 Đọc.)")
            return
        for i, m in enumerate(msgs):
            self._cards.append(self._make_card(i, m))
        self._viet_viewer("← Bấm vào một thư bên trái để xem nội dung.")

    def _make_card(self, i: int, m: dict):
        ten = m.get("from_name") or m.get("from_addr") or "?"
        dia_chi = m.get("from_addr") or ""
        chu_dau = (ten.strip()[:1] or "?").upper()
        mau = _AVATAR[sum(ord(c) for c in (dia_chi or ten)) % len(_AVATAR)]
        card = ctk.CTkFrame(self.msg_list, fg_color=C["card_sel"] if i == self._cur_index else C["card"],
                            corner_radius=8)
        card.pack(fill="x", padx=4, pady=3)
        card.grid_columnconfigure(1, weight=1)
        av = ctk.CTkLabel(card, text=chu_dau, width=38, height=38, corner_radius=19, fg_color=mau,
                          text_color="#ffffff", font=ctk.CTkFont(size=16, weight="bold"))
        av.grid(row=0, column=0, rowspan=3, padx=(10, 10), pady=8, sticky="n")
        dong1 = ctk.CTkFrame(card, fg_color="transparent")
        dong1.grid(row=0, column=1, sticky="w", pady=(8, 0))
        ctk.CTkLabel(dong1, text=ten, font=ctk.CTkFont(weight="bold"), text_color=C["title"], anchor="w").pack(side="left")
        ctk.CTkLabel(dong1, text=f"  ·  {m.get('date') or ''}", text_color=C["muted"]).pack(side="left")
        ctk.CTkLabel(card, text=m.get("subject") or "(không tiêu đề)", font=ctk.CTkFont(weight="bold"),
                     text_color=C["title"], anchor="w", justify="left", wraplength=300).grid(row=1, column=1, sticky="w")
        dong3 = ctk.CTkFrame(card, fg_color="transparent")
        dong3.grid(row=2, column=1, sticky="w", pady=(0, 8))
        ctk.CTkLabel(dong3, text=dia_chi, text_color=C["muted"], font=ctk.CTkFont(size=12)).pack(side="left")
        if m.get("code"):
            ctk.CTkLabel(dong3, text=f" Mã {m['code']} ", fg_color=C["code_bg"], text_color=C["code"],
                         corner_radius=9, font=ctk.CTkFont(size=12, weight="bold"), height=18).pack(side="left", padx=8)

        def gan(w):
            w.bind("<Button-1>", lambda _e, i=i: self._show_message(i))
            for c in w.winfo_children():
                gan(c)

        gan(card)
        return card

    def _show_message(self, index: int):
        acc = self._acc_dang_xem()
        if acc is None:
            return
        msgs = self._last_messages.get(self._key(acc)) or []
        if not (0 <= index < len(msgs)):
            return
        m = msgs[index]
        cu = self._cur_index
        self._cur_msg, self._cur_index = m, index
        for j in {cu, index}:
            if 0 <= j < len(self._cards):
                try:
                    self._cards[j].configure(fg_color=C["card_sel"] if j == index else C["card"])
                except Exception:  # noqa: BLE001
                    pass
        # thư REST chỉ có xem nhanh -> tải nội dung đầy đủ khi bấm
        if not m.get("body_html") and not m.get("body_text") and m.get("uid"):
            self._tai_day_du(acc, m, index)
        self._render(m)

    def _tai_day_du(self, acc, m: dict, index: int):
        lay = getattr(self, "_get_message", None)
        if not callable(lay):
            return

        def chay():
            try:
                full = _to_dict(lay(m["uid"]))
            except Exception as e:  # noqa: BLE001
                self._post(lambda: self._status(f"Lỗi tải thư: {e}"))
                return
            self._post(lambda: self._nhan_day_du(acc, index, full))

        threading.Thread(target=chay, daemon=True, name="mailtam-full").start()

    def _nhan_day_du(self, acc, index: int, full: dict):
        msgs = self._last_messages.get(self._key(acc)) or []
        if not (0 <= index < len(msgs)):
            return
        m = msgs[index]
        m["body_html"], m["body_text"] = full.get("body_html"), full.get("body_text")
        m["from_addr"] = full.get("from_addr") or m.get("from_addr")
        if full.get("code") and not m.get("code"):
            m["code"] = full["code"]
        if self._cur_msg is m:
            self._render(m)

    def _render(self, m: dict):
        self.code_lbl.configure(text=f"Mã: {m['code']}" if m.get("code") else "")
        dau = f"{m.get('subject') or '(không tiêu đề)'}\nTừ: {hm.nguoi_gui(m)} · {m.get('date') or ''}"
        if m.get("code"):
            dau += f" · Mã: {m['code']}"
        than = m.get("body_text") or hm.bo_html(m.get("body_html") or "") or "(không có nội dung)"
        self._viet_viewer(dau + "\n" + "─" * 60 + "\n\n" + than)

    def _copy_code(self):
        m = self._cur_msg
        if m and m.get("code"):
            self._clip(m["code"])
            self._status(f"Đã copy mã: {m['code']}")
        else:
            self._status("Thư này không có mã để copy.")

    def _copy_body(self):
        m = self._cur_msg
        if not m:
            self._status("Chưa chọn thư nào để copy.")
            return
        than = m.get("body_text") or hm.bo_html(m.get("body_html") or "")
        self._clip(than)
        self._status("Đã copy nội dung thư.")

    def _clip(self, text: str):
        try:
            self.clipboard_clear()
            self.clipboard_append(text or "")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ menu chuột phải
    def _popup_menu(self, e):
        row = self.tree.identify_row(e.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        accs = self._selected()
        if not accs:
            return
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="📥 Đọc inbox", command=lambda: self._read(accs))
        self._them_menu_rieng(menu, accs)
        menu.add_separator()
        menu.add_command(label="Copy email",
                         command=lambda: self._copy_lines([a.email for a in accs]))
        self._them_copy_rieng(menu, accs)
        menu.add_command(label="Copy mã",
                         command=lambda: self._copy_lines([a.code for a in accs]))
        menu.add_separator()
        menu.add_command(label="🗑 Xóa dòng chọn", command=lambda: self._delete(accs))
        menu.tk_popup(e.x_root, e.y_root)

    def _them_menu_rieng(self, menu, accs):
        pass

    def _them_copy_rieng(self, menu, accs):
        pass

    def _copy_lines(self, lines: list):
        self._clip("\n".join(x for x in lines if x))
        self._status(f"Đã copy {len([x for x in lines if x])} dòng.")

    def _delete(self, accs: list):
        if not accs:
            return
        if not messagebox.askyesno("Xác nhận", f"Xóa {len(accs)} hộp thư khỏi bảng?", parent=self):
            return
        self.store.remove(accs)
        self._reload()
        self._status(f"Đã xóa {len(accs)} hộp thư.")

    def _clear(self):
        if self.store.accounts and messagebox.askyesno("Xác nhận", "Xóa HẾT hộp thư trong bảng?", parent=self):
            self.store.remove(list(self.store.accounts))
            self._reload()

    # ------------------------------------------------------------------ nhập (lớp con override)
    def _nhan_nut_them(self) -> str:
        return "＋ Thêm hộp thư"

    def _import(self):
        raise NotImplementedError

    # ---------- gọi từ tab Graph API: tạo cùng tên / đọc email khôi phục ----------
    def provider_default_domain(self) -> str:
        return ""

    def open_addresses(self, emails: list):
        want = {e.strip().lower() for e in emails if e and "@" in e}
        if not want:
            return
        self._them_dia_chi(list(want))
        self._reload()
        targets = [a for a in self.store.accounts if a.email in want]
        self.tree.selection_set([str(i) for i, a in enumerate(self.store.accounts) if a in targets])
        self._tao_neu_can(targets)
        self._read(targets)

    def create_same_name(self, emails: list):
        dom = self.provider_default_domain()
        addrs = [f"{(e or '').split('@')[0].strip().lower()}@{dom}"
                 for e in emails if (e or "").split("@")[0].strip()]
        self.open_addresses(addrs)

    def _them_dia_chi(self, emails: list):   # lớp con override (POP3 kèm mật khẩu)
        self.store.add(emails)

    def _tao_neu_can(self, accs: list):
        pass


# ====================================================================== lvcmail24h (POP3)
class TempMailTab(_BangMailTam):
    COLS = ["#", "Đọc", "Copy", "Email", "Mật khẩu", "Mail server", "Trạng thái", "Mã"]
    MA_COT = ["stt", "doc", "copy", "email", "pass", "srv", "tt", "ma"]
    RONG = {"stt": 44, "doc": 84, "copy": 90, "email": 260, "pass": 110, "srv": 170, "tt": 210, "ma": 90}
    DOC_MAC_DINH = 5

    def __init__(self, parent, app):
        from core.rhm.tempmail import mail, store
        self._mail = mail
        self._store_mod = store
        self.domains: list = []
        hint = ("Nhập mail → tool tự tạo mail trên server theo đuôi sau @ và đọc thư qua POP3 "
                f"mail.<đuôi>.  (Mail tạm quá {store.RETENTION_DAYS} ngày sẽ tự xóa khỏi bảng.)")
        super().__init__(parent, app, store.AccountStore(), hint)

    def _sau_khoi_tao(self):
        if self.store.last_purged:
            self._status(f"Đã tự xóa {self.store.last_purged} mail tạm quá "
                         f"{self._store_mod.RETENTION_DAYS} ngày.")
        self._load_domains()

    def _nhan_nut_them(self) -> str:
        return "＋ Nhập mail"

    def _row_values(self, i: int, acc) -> tuple:
        return (i + 1, "📥 Đọc", "📋 Copy", acc.email, acc.password,
                f"mail.{acc.domain}", acc.status, acc.code)

    def _doc_mot(self, acc, so_mail: int) -> list:
        return self._mail.read_inbox(acc.email, acc.password, so_mail)

    def _load_domains(self):
        def chay():
            try:
                doms = self._mail.fetch_domains()
            except Exception as e:  # noqa: BLE001
                self._post(lambda: self._status(f"Không tải được danh sách đuôi mail: {e}"))
                return
            self._post(lambda: self._dat_domains(doms))

        threading.Thread(target=chay, daemon=True, name="mailtam-domains").start()

    def _dat_domains(self, doms: list):
        self.domains = doms
        self._status(f"Server hỗ trợ {len(doms)} đuôi: {', '.join(doms)}")

    DEFAULT_DOMAIN = "lvcmail24h.com"

    def provider_default_domain(self) -> str:
        if self.domains:
            return self.DEFAULT_DOMAIN if self.DEFAULT_DOMAIN in self.domains else self.domains[0]
        return self.DEFAULT_DOMAIN

    # ---- nhập: tên hoặc email, mỗi dòng 1 ----
    def _import(self):
        from core.rhm.tempmail.mail import DEFAULT_PASS
        dom = self.provider_default_domain()
        txt = hoi_nhieu_dong(self, "Nhập mail tạm",
                             f"Mỗi dòng một mail (tên trống thì thêm @{dom}; "
                             f"có thể 'tên@đuôi' hoặc 'tên@đuôi|mật khẩu'):")
        if not txt:
            return
        pairs = []
        for dong in txt.splitlines():
            dong = dong.strip()
            if not dong:
                continue
            em, _, pw = dong.partition("|")
            em = em.strip().lower()
            if "@" not in em:
                em = f"{em}@{dom}"
            pairs.append((em, pw.strip() or DEFAULT_PASS))
        if not pairs:
            return
        new = self.store.add(pairs)
        self._reload()
        bo = len(pairs) - len(new)
        self._status(f"Đã thêm {len(new)} mail" + (f", bỏ {bo} trùng" if bo else ""))
        if new:
            self._tao_neu_can(new)

    def _tao_neu_can(self, accs: list):
        todo = []
        for acc in accs:
            if self.domains and acc.domain not in self.domains:
                acc.status = f"Lỗi: đuôi {acc.domain} chưa có trên server"
            else:
                acc.status = "Đang tạo mail…"
                todo.append(acc)
            self._cap_nhat_dong(acc)
        if not todo:
            return
        n = self.threads.get()

        def chay():
            with ThreadPoolExecutor(max(1, n)) as ex:
                futs = {ex.submit(self._mail.ensure_email, a.email, a.password): a for a in todo}
                for f in as_completed(futs):
                    acc, res = futs[f], f.result()
                    self._post(lambda a=acc, r=res: self._tao_xong(a, r))
            self._post(lambda: self._status("Đã tạo xong."))

        self._status(f"Đang tạo {len(todo)} mail…")
        threading.Thread(target=chay, daemon=True, name="mailtam-create").start()

    def _tao_xong(self, acc, res: str):
        acc.status = {"created": "Đã tạo mail ✓", "exists": "Đã có sẵn ✓"}.get(res, "Lỗi: không tạo được mail")
        self._cap_nhat_dong(acc)

    def _them_dia_chi(self, emails: list):
        from core.rhm.tempmail.mail import DEFAULT_PASS
        self.store.add([(e, DEFAULT_PASS) for e in emails])

    def _them_menu_rieng(self, menu, accs):
        menu.add_command(label="➕ Tạo lại trên server", command=lambda: self._tao_neu_can(accs))

    def _them_copy_rieng(self, menu, accs):
        menu.add_command(label="Copy email|mật khẩu",
                         command=lambda: self._copy_lines([f"{a.email}|{a.password}" for a in accs]))


# ====================================================================== getnada / fvia / moakt (REST)
class InboxesTab(_BangMailTam):
    def __init__(self, parent, app, api, store_path: str = "", hint: str = ""):
        from core.rhm.inboxes.store import AccountStore
        self.api = api
        self._get_message = api.get_message
        st = AccountStore(store_path) if store_path else AccountStore()
        super().__init__(parent, app, st, hint or "Đọc mail tạm qua API công khai (không cần key).")

    def _doc_mot(self, acc, so_mail: int) -> list:
        return self.api.list_messages(acc.email, so_mail)

    def provider_default_domain(self) -> str:
        return getattr(self.api, "DEFAULT_DOMAIN", "")

    def _import(self):
        doms = list(getattr(self.api, "DOMAINS", []))
        dom = self.provider_default_domain()
        txt = hoi_nhieu_dong(self, "Thêm hộp thư",
                             f"Mỗi dòng một hộp thư (tên trống thì thêm @{dom}; đuôi hỗ trợ: "
                             f"{', '.join(doms[:6])}):")
        if not txt:
            return
        emails = []
        for dong in txt.splitlines():
            em = dong.strip().lower()
            if not em:
                continue
            if "@" not in em:
                em = f"{em}@{dom}"
            emails.append(em)
        if not emails:
            return
        new = self.store.add(emails)
        self._reload()
        bo = len(emails) - len(new)
        self._status(f"Đã thêm {len(new)} hộp thư" + (f", bỏ {bo} trùng" if bo else ""))
        if new:
            self._read(new)
