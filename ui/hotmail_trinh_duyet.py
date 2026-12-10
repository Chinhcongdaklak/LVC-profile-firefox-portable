"""3 lệnh cần trình duyệt của tab "📧 Hotmail" — y chang ui/account_table.py của tool LVC Read Hotmail.

* 🦊 Mở Firefox vào hotmail.com  : mở Chromium 126 với PROFILE RIÊNG của acc (giữ phiên), copy email +
  mật khẩu vào clipboard; acc có proxy -> đi qua relay 127.0.0.1 (khỏi hỏi mật khẩu proxy).
* 🔓 Đăng nhập Hotmail lấy token : xếp hàng, chạy song song tối đa "Số luồng"; Chromium điều khiển tự điền
  email + mật khẩu, MS bắt xác minh thì tự đọc mã ở EMAIL KHÔI PHỤC (mail tạm) -> lưu refresh_token + client_id.
* 🔒 Mở khóa Press and Hold      : lần lượt từng cửa sổ giữ nút "Nhấn & Giữ"; có NordVPN thì chạy phiên dùng chung.

Lõi chép nguyên từ tool ở core/rhm (auto_login, profiles, proxy_relay, nordvpn_*). Profile Hotmail nằm ở
data/rhm/data/profiles/<email>, quá 3 ngày không dùng thì tự xoá (profiles.cleanup theo config).
PROXY: tùy chọn — acc có proxy thì trình duyệt đi qua proxy đó, không có thì đi thẳng.
"""

from __future__ import annotations

import subprocess
import threading
import webbrowser
from tkinter import messagebox

from core.rhm import auto_login as al
from core.rhm import config, nordvpn_ext, profiles
from core.rhm.get_token import SCOPE_GRAPH, THUNDERBIRD_CLIENT_ID, TokenError
from core.rhm.proxy_relay import relay_port

CHUA_CO = "Không thấy chromium_126 hoặc chưa cài playwright (pip install playwright)."


class TrinhDuyetHotmail:
    def __init__(self, app):
        self.app = app
        self._login_queue: list = []
        self._login_active = 0
        self._unlock_queue: list = []
        self._unlock_dang = False
        self._nv_dang = False

    # ------------------------------------------------------------------ tiện ích
    def _post(self, fn):
        self.app._post(fn)

    def _log(self, bang, msg: str):
        bang._status(msg)
        ham = getattr(self.app, "set_status", None)
        if callable(ham):
            try:
                ham("Hotmail: " + msg)
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _don_profile():
        profiles.cleanup(config.get("profile_keep_days"))      # dọn profile quá hạn (mặc định 3 ngày)

    # ------------------------------------------------------------------ 🦊 mở hotmail.com
    def mo_hotmail(self, bang, acc):
        self._don_profile()
        if acc.email:
            bang._clip("\n".join([acc.email] + ([acc.password] if acc.password else [])))
        exe = al.chromium_path()
        if exe and acc.email:
            prof = profiles.ensure(acc.email)
            args = [exe, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check"]
            ghi = ""
            if acc.proxy.strip():
                port = relay_port(acc.email or acc.uid or acc.proxy, acc.proxy)
                if port:
                    args.append(f"--proxy-server=127.0.0.1:{port}")
                    ghi = f" (proxy {acc.proxy.split(':')[0]} qua relay 127.0.0.1:{port})"
                else:
                    px = al._proxy_dict(acc.proxy)
                    if px:
                        args.append(f"--proxy-server={px['server']}")
                        ghi = f" (proxy {px['server']})"
            args.append("https://hotmail.com")
            try:
                subprocess.Popen(args)
                self._log(bang, f"Đã mở chromium_126 (profile riêng) vào hotmail.com cho {acc.email}{ghi}. "
                                "Email+mật khẩu đã copy — Ctrl+V để dán.")
                return
            except OSError:
                pass
        webbrowser.open("https://hotmail.com")
        self._log(bang, "Đã mở trình duyệt mặc định vào hotmail.com.")

    # ------------------------------------------------------------------ 🔓 đăng nhập lấy token
    def lay_token(self, bang, accs: list):
        if not accs:
            return
        self._don_profile()
        da = {id(a) for a in self._login_queue}
        them = 0
        for a in accs:
            if id(a) in da:
                continue
            self._login_queue.append(a)
            a.status = "Chờ đăng nhập…"
            them += 1
        bang._reload()
        self._log(bang, f"Xếp hàng đăng nhập {them} acc — tối đa {bang.threads.get()} luồng song song.")
        self._pump_logins(bang)

    def _pump_logins(self, bang):
        limit = bang.threads.get()
        tenant = bang.tenant_var.get() or "common"
        while self._login_active < limit and self._login_queue:
            acc = self._login_queue.pop(0)
            if acc not in bang.store.accounts:
                continue                                   # acc đã bị xoá
            if acc.email and not profiles.acquire(acc.email):
                acc.status = "Bỏ qua (đang mở ở nơi khác)"
                bang._cap_nhat_dong(acc)
                continue
            prof = profiles.ensure(acc.email) if acc.email else ""
            acc.status = "Đang đăng nhập…"
            bang._cap_nhat_dong(acc)
            self._login_active += 1
            threading.Thread(target=self._login_worker, args=(bang, acc, tenant, prof), daemon=True,
                             name="hotmail-login").start()

    def _login_worker(self, bang, acc, tenant: str, prof: str):
        try:
            if not al.is_available():
                raise TokenError(CHUA_CO)
            tok = al.auto_login(acc.email, acc.password, client_id=THUNDERBIRD_CLIENT_ID, tenant=tenant,
                                scope=SCOPE_GRAPH, user_data_dir=prof, proxy=acc.proxy,
                                recovery_email=acc.recovery, recovery_email2=acc.recovery2,
                                on_log=lambda m: self._post(lambda: self._on_login_log(bang, acc, m)))
            self._post(lambda: self._on_login_done(bang, acc, True, tok))
        except TokenError as e:
            self._post(lambda e=e: self._on_login_done(bang, acc, False, str(e)))
        except Exception as e:  # noqa: BLE001
            self._post(lambda e=e: self._on_login_done(bang, acc, False, f"Lỗi không mong đợi: {e}"))

    def _on_login_log(self, bang, acc, msg: str):
        acc.status = msg[:40]
        bang._cap_nhat_dong(acc)
        self._log(bang, msg)

    def _on_login_done(self, bang, acc, ok: bool, payload):
        if not ok:
            acc.status = f"Lỗi đăng nhập: {str(payload)[:50]}"
            self._log(bang, str(payload))
        elif not (payload or {}).get("refresh_token", ""):
            acc.status = "Không nhận được refresh_token"
            self._log(bang, f"[{acc.email}] Không nhận được refresh_token.")
        else:
            acc.refresh_token = payload["refresh_token"]
            acc.client_id = THUNDERBIRD_CLIENT_ID
            acc.status = "Đã lấy token ✓"
            bang.store.save()                                  # để lần sau đọc mã thẳng
            self._log(bang, f"Đã lấy token cho {acc.email or '(acc)'} và điền vào dòng.")
        if acc.email:
            profiles.release(acc.email)                        # trả chỗ profile
        bang._cap_nhat_dong(acc)
        self._login_active = max(0, self._login_active - 1)
        self._pump_logins(bang)
        if self._login_active == 0 and not self._login_queue:
            self._log(bang, "Đã xong tất cả đăng nhập trong hàng đợi.")

    # ------------------------------------------------------------------ 🔒 mở khóa Press and Hold
    def mo_khoa(self, bang, accs: list):
        if not accs:
            return
        if not al.is_available():
            messagebox.showwarning("Mở khóa Press and Hold",
                                   "Chưa chạy được: cần chromium_126 và cài playwright (pip install playwright).",
                                   parent=bang)
            return
        if nordvpn_ext.is_ready():
            self._mo_khoa_nordvpn(bang, accs)
            return
        self._don_profile()
        tenant = bang.tenant_var.get() or "common"
        self._unlock_queue = [a for a in accs if a.email]
        for a in self._unlock_queue:
            a.status = "Chờ mở khóa…"
        bang._reload()
        self._log(bang, f"Mở khóa Press and Hold cho {len(self._unlock_queue)} acc (lần lượt từng cửa sổ).")
        self._pump_unlock(bang, tenant)

    def _pump_unlock(self, bang, tenant: str):
        if self._unlock_dang:
            return                                             # đang chạy một cửa sổ rồi
        while self._unlock_queue:
            acc = self._unlock_queue.pop(0)
            if acc not in bang.store.accounts:
                continue
            if acc.email and not profiles.acquire(acc.email):
                acc.status = "Bỏ qua (đang mở ở nơi khác)"
                bang._cap_nhat_dong(acc)
                continue
            prof = profiles.ensure(acc.email) if acc.email else ""
            acc.status = "Đang mở khóa…"
            bang._cap_nhat_dong(acc)
            self._unlock_dang = True
            threading.Thread(target=self._unlock_worker, args=(bang, acc, tenant, prof), daemon=True,
                             name="hotmail-unlock").start()
            return

    def _unlock_worker(self, bang, acc, tenant: str, prof: str):
        try:
            if not al.is_available():
                raise TokenError(CHUA_CO)
            res = al.unlock_press_hold(acc.email, acc.password, tenant=tenant, user_data_dir=prof, proxy=acc.proxy,
                                       on_log=lambda m: self._post(lambda: self._on_login_log(bang, acc, m)))
            self._post(lambda: self._on_unlock_done(bang, acc, bool(res.get("ok")), res, tenant))
        except TokenError as e:
            self._post(lambda e=e: self._on_unlock_done(bang, acc, False, str(e), tenant))
        except Exception as e:  # noqa: BLE001
            self._post(lambda e=e: self._on_unlock_done(bang, acc, False, f"Lỗi không mong đợi: {e}", tenant))

    def _on_unlock_done(self, bang, acc, ok: bool, payload, tenant: str):
        note = payload.get("note", "") if isinstance(payload, dict) else str(payload)
        if ok:
            acc.status = "Đã mở khóa ✓"
            self._log(bang, f"[{acc.email}] Mở khóa xong. {note}")
        else:
            acc.status = f"Mở khóa chưa xong: {note[:40]}"
            self._log(bang, f"[{acc.email}] {note}")
        if acc.email:
            profiles.release(acc.email)
        bang._cap_nhat_dong(acc)
        self._unlock_dang = False
        self._pump_unlock(bang, tenant)                       # sang acc kế tiếp (nếu còn)

    def _mo_khoa_nordvpn(self, bang, accs: list):
        accs = [a for a in accs if a.email]
        if not accs:
            return
        if self._nv_dang:
            self._log(bang, "Phiên NordVPN đang chạy — chờ xong rồi thử tiếp.")
            return
        for a in accs:
            a.status = "Chờ mở khóa (NordVPN)…"
        bang._reload()
        self._log(bang, f"Mở khóa {len(accs)} acc qua NordVPN (trình duyệt dùng chung, làm mới profile mỗi "
                        f"{nordvpn_ext.recycle_count()} acc).")
        self._nv_dang = True

        def chay():
            n = 0
            try:
                from core.rhm import nordvpn_session
                n = nordvpn_session.run_session(
                    accs,
                    on_status=lambda a, ok, note: self._post(lambda: self._on_nv_status(bang, a, ok, note)),
                    on_log=lambda m: self._post(lambda: self._log(bang, m)),
                    should_stop=lambda: False)
            except Exception as e:  # noqa: BLE001
                self._post(lambda e=e: self._log(bang, f"Lỗi phiên NordVPN: {e}"))
            self._post(lambda: self._on_nv_done(bang, n))

        threading.Thread(target=chay, daemon=True, name="hotmail-nordvpn").start()

    def _on_nv_status(self, bang, acc, ok: bool, note: str):
        acc.status = ("Đã mở khóa ✓ " if ok else "Chưa qua: ") + note
        bang._cap_nhat_dong(acc)

    def _on_nv_done(self, bang, n: int):
        self._nv_dang = False
        self._log(bang, f"Xong phiên NordVPN: đã chạy {n} acc.")
