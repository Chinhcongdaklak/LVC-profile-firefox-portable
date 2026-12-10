"""Tab "🔗 Kết nối AI": chat với Claude / GPT / Antigravity (Gemini) / DeepSeek để ĐIỀU KHIỂN tool.

Mỗi tab con = một nhà AI: ô API key + model (lưu data/ai_connect.json), khung chat, ô nhập.
AI gọi CÔNG CỤ (core/ai_mcp phơi các mô-đun) -> chạy chức năng tool, báo kết quả. Vòng lặp
tool-calling chạy ở LUỒNG NỀN; cập nhật khung chat qua app._post. Nghiệp vụ ở core/ai_client +
core/ai_mcp; tab này chỉ là giao diện.
"""

from __future__ import annotations

import threading
import webbrowser

import customtkinter as ctk

from core import ai_client, ai_mcp
from core.modun import tat_ca as _modun_tat_ca

_modun_tat_ca.nap()   # nạp registry 1 lần lúc import (luồng chính) — tránh race trong luồng nền

PAD = 10

HE_THONG = (
    "Bạn là trợ lý điều khiển phần mềm 'LVC Manager Profile' — công cụ quản lý và tự động hoá "
    "NHIỀU tài khoản Facebook/X/YouTube bằng các Firefox profile riêng. Bạn có các CÔNG CỤ để "
    "chạy chức năng của tool (check tường live/die, đăng nhập, tạo profile, đổi proxy, đăng bài, "
    "tương tác, lấy thông tin acc...). Khi người dùng ra lệnh bằng lời, hãy CHỌN công cụ phù hợp "
    "và điền tham số 'acc' = 'all' (tất cả) · tên NHÓM · hoặc danh sách UID cách nhau dấu phẩy. "
    "KHÔNG bịa UID hay tên nhóm — nếu chưa chắc, gọi liet_ke_nhom hoặc liet_ke_acc trước. "
    "Nếu người dùng chỉ HỎI thông tin (liệt kê, xem...), ưu tiên công cụ CHỈ ĐỌC "
    "(liet_ke_nhom/liet_ke_acc), đừng chạy mô-đun hành động. "
    "SAU KHI gọi công cụ, BẮT BUỘC trả lời bằng VĂN BẢN tiếng Việt tóm tắt: đã làm gì, trên bao "
    "nhiêu acc, kết quả ra sao — TUYỆT ĐỐI không được chỉ gọi công cụ rồi im lặng. "
    "NẾU công cụ báo có acc lỗi, trình bày TỪNG lỗi theo 3 dòng rõ ràng: "
    "'❌ Lỗi gì' · '🔎 Nguyên nhân có thể' · '🔧 Cách khắc phục đề xuất'. "
    "Thao tác xoá acc/profile/bài viết KHÔNG khả dụng vì an toàn — nếu được yêu cầu, hãy nói "
    "người dùng tự làm trong tool."
)


class AiChatPanel(ctk.CTkFrame):
    """Khung chat cho MỘT nhà AI."""

    def __init__(self, parent, app, provider: str):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.provider = provider
        self.meta = ai_client.NHA[provider]
        self.lich_su: list[dict] = []
        self._dang_chay = False
        self._build()
        self._nap_cfg()

    # ---------------------------------------------------------------- dựng
    def _build(self) -> None:
        dam = ctk.CTkFont(weight="bold")
        tren = ctk.CTkFrame(self, fg_color="transparent")
        tren.pack(fill="x", padx=PAD, pady=(PAD, 4))
        ctk.CTkLabel(tren, text="API key:", font=dam).pack(side="left")
        self.o_key = ctk.CTkEntry(tren, width=300, show="•")
        self.o_key.pack(side="left", padx=(6, 10))
        ctk.CTkLabel(tren, text="Model:").pack(side="left")
        self.o_model = ctk.CTkEntry(tren, width=200)
        self.o_model.pack(side="left", padx=6)
        ctk.CTkButton(tren, text="💾 Lưu", width=70, command=self._luu_cfg).pack(side="left", padx=6)
        ctk.CTkButton(tren, text="🔗 Lấy API key", width=110,
                      command=self._lay_key).pack(side="left", padx=(0, 6))
        if self.provider == "claude":
            ctk.CTkButton(tren, text="🔐 Đăng nhập Claude", width=150,
                          command=self._oauth_login).pack(side="left", padx=(0, 6))
        self.lbl_tt = ctk.CTkLabel(tren, text="", text_color=("gray40", "gray70"))
        self.lbl_tt.pack(side="left", padx=8)

        self.box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=15), height=420)
        self.box.pack(fill="both", expand=True, padx=PAD, pady=4)
        self.box.configure(state="disabled")

        duoi = ctk.CTkFrame(self, fg_color="transparent")
        duoi.pack(fill="x", padx=PAD, pady=(0, PAD))
        ctk.CTkLabel(duoi, text="Ra lệnh cho AI (Enter gửi · Shift+Enter xuống dòng):",
                     text_color=("gray40", "gray70"), anchor="w").pack(fill="x")
        hang = ctk.CTkFrame(duoi, fg_color="transparent")
        hang.pack(fill="x")
        self.o_nhap = ctk.CTkTextbox(hang, height=110, wrap="word", font=ctk.CTkFont(size=15))
        self.o_nhap.pack(side="left", fill="both", expand=True)
        self.o_nhap.bind("<Return>", self._phim_enter)
        self.o_nhap.bind("<Shift-Return>", lambda _e: None)   # Shift+Enter = xuống dòng
        cot = ctk.CTkFrame(hang, fg_color="transparent")
        cot.pack(side="left", fill="y", padx=(6, 0))
        self.nut_gui = ctk.CTkButton(cot, text="Gửi", width=90, height=70,
                                     font=ctk.CTkFont(size=15, weight="bold"), command=self._gui)
        self.nut_gui.pack(fill="x")
        ctk.CTkButton(cot, text="🗑 Xoá", width=90, height=34, fg_color="gray40",
                      command=self._xoa_chat).pack(fill="x", pady=(6, 0))

        self._chen("hệ thống", f"Đã kết nối {self.meta['ten']}. Dán API key rồi ra lệnh bằng lời. "
                   "Ví dụ: “check live acc nhóm A”, “liệt kê nhóm”, “đăng nhập cookie 5 acc nhóm B”.")

    # ---------------------------------------------------------------- cfg
    def _nap_cfg(self) -> None:
        cfg = ai_client.nap_cau_hinh()[self.provider]
        self.o_key.delete(0, "end")
        self.o_key.insert(0, cfg["api_key"])
        self.o_model.delete(0, "end")
        self.o_model.insert(0, cfg["model"])
        self._cap_nhat_tt()

    def _luu_cfg(self) -> None:
        ai_client.luu_cau_hinh(self.provider, self.o_key.get().strip(), self.o_model.get().strip())
        self._cap_nhat_tt()
        self.app.set_status(f"Đã lưu API key {self.meta['ten']}.")

    def _cap_nhat_tt(self) -> None:
        oauth = self.provider == "claude" and ai_client.co_oauth("claude")
        co = bool(self.o_key.get().strip())
        if oauth:
            self.lbl_tt.configure(text="🔐 đã liên kết tài khoản Claude",
                                  text_color=("#2a7", "#2a7"))
        else:
            self.lbl_tt.configure(text="● đã có key" if co else "○ chưa có key",
                                  text_color=("#2a7", "#2a7") if co else ("#a00", "#e77"))

    def _lay_key(self) -> None:
        webbrowser.open(self.meta.get("key_url", ""))
        self._chen("hệ thống", f"Đã mở trang lấy API key của {self.meta['ten']}. "
                   "Tạo/sao chép key rồi dán vào ô API key và bấm 💾 Lưu.")

    # ---- Đăng nhập OAuth kiểu Claude Code (KHÔNG chính thống — có thể bị từ chối) ----
    def _oauth_login(self) -> None:
        from core import claude_oauth
        url, verifier = claude_oauth.url_dang_nhap()
        webbrowser.open(url)
        self._chen("hệ thống", "Đã mở trình duyệt đăng nhập Claude. Sau khi DUYỆT, Anthropic hiện "
                   "một MÃ — sao chép rồi dán vào ô bên dưới.")
        hop = ctk.CTkInputDialog(text="Dán MÃ sau khi duyệt (dạng 'code' hoặc 'code#state'):",
                                 title="Đăng nhập tài khoản Claude")
        ma = hop.get_input()
        if not ma or not ma.strip():
            self._chen("hệ thống", "Đã huỷ đăng nhập (không có mã).")
            return
        self._chen("hệ thống", "Đang đổi mã lấy token...")

        def lam():
            try:
                oauth = claude_oauth.doi_ma(ma.strip(), verifier)
                if not oauth.get("access_token"):
                    raise RuntimeError("không nhận được access_token")
                ai_client.luu_oauth("claude", oauth)
                self.app._post(lambda: (self._cap_nhat_tt(),
                               self._chen("hệ thống", "✅ Đã liên kết tài khoản Claude. "
                                          "Lưu ý: credential kiểu Claude Code có thể bị Anthropic từ "
                                          "chối khi dùng ngoài Claude Code — nếu lỗi, hãy dùng API key.")))
            except Exception as e:  # noqa: BLE001
                self.app._post(lambda: self._chen("lỗi", f"Đăng nhập Claude thất bại: {e}"))

        threading.Thread(target=lam, daemon=True).start()

    # ---------------------------------------------------------------- chat
    def _chen(self, ai: str, noi_dung: str) -> None:
        self.box.configure(state="normal")
        self.box.insert("end", f"{ai}: {noi_dung}\n\n")
        self.box.see("end")
        self.box.configure(state="disabled")

    def _xoa_chat(self) -> None:
        self.lich_su = []
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.configure(state="disabled")
        self._chen("hệ thống", "Đã xoá hội thoại.")

    def _phim_enter(self, _e):
        """Enter = gửi (chặn xuống dòng); Shift+Enter đã bind riêng để xuống dòng."""
        self._gui()
        return "break"

    def _gui(self) -> None:
        if self._dang_chay:
            return
        cau = self.o_nhap.get("1.0", "end").strip()
        if not cau:
            return
        key = self.o_key.get().strip()
        model = self.o_model.get().strip() or self.meta["model"]
        # Tab Claude: ưu tiên token OAuth (đã liên kết tài khoản) nếu chưa dán key.
        oauth_token = ""
        if self.provider == "claude" and not key:
            try:
                oauth_token = ai_client.access_token_moi("claude")
            except Exception:  # noqa: BLE001
                oauth_token = ""
        if not key and not oauth_token:
            self.app.set_status(f"{self.meta['ten']}: hãy dán API key (hoặc đăng nhập tài khoản Claude).")
            self._chen("hệ thống", "Chưa có API key — dán key vào ô trên rồi 💾 Lưu, "
                       + ("hoặc bấm 🔐 Đăng nhập Claude." if self.provider == "claude" else "."))
            return
        self.o_nhap.delete("1.0", "end")
        self._chen("Bạn", cau)
        self.lich_su.append({"role": "user", "text": cau})
        self._dang_chay = True
        self.nut_gui.configure(state="disabled", text="...")
        cfg = ai_client.CauHinh(provider=self.provider, api_key=key, model=model,
                                base_url=self.meta.get("base", ""), kieu=self.meta["kieu"],
                                he_thong=HE_THONG, oauth_token=oauth_token)
        threading.Thread(target=self._chay, args=(cfg,), daemon=True).start()

    def _chay(self, cfg: ai_client.CauHinh) -> None:
        # Luồng nền: dựng NguCanh + công cụ, gọi vòng lặp AI, vẽ qua app._post.
        try:
            from core import modun
            nc = modun.ngu_canh_tu(self.app)
            tools, chay_cc = ai_mcp.chuan_bi(nc)

            def su_kien(loai: str, noi_dung: str) -> None:
                nhan = {"assistant": self.meta["ten"], "tool_call": "⚙ gọi",
                        "tool_result": "↳ kết quả"}.get(loai, loai)
                self.app._post(lambda: self._chen(nhan, noi_dung))

            _, self.lich_su = ai_client.tra_loi(cfg, self.lich_su, tools, chay_cc, on_su_kien=su_kien)
        except Exception as e:  # noqa: BLE001
            self.app._post(lambda: self._chen("lỗi", str(e)))
        finally:
            self.app._post(self._xong)

    def _xong(self) -> None:
        self._dang_chay = False
        self.nut_gui.configure(state="normal", text="Gửi")


class AiKetNoiTab(ctk.CTkFrame):
    """Tab cha: CTkTabview với 4 tab con (claude / gpt / antigravity / deepseek)."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.tabs = ctk.CTkTabview(self, anchor="w")
        self.tabs.pack(fill="both", expand=True)
        self.panels: dict = {}
        for pv in ai_client.THU_TU:
            khung = self.tabs.add(ai_client.NHA[pv]["ten"])
            panel = AiChatPanel(khung, app, pv)
            panel.pack(fill="both", expand=True)
            self.panels[pv] = panel
        try:
            from .autoup_tab import nhan_manh_tab_con
            nhan_manh_tab_con(self.tabs)
        except Exception:  # noqa: BLE001
            pass
        self.tabs.set(ai_client.NHA["claude"]["ten"])
