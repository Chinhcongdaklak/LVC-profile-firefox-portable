# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Tự động đăng nhập Hotmail/Outlook để lấy refresh_token.

Dùng Playwright điền email + mật khẩu TRÊN TRANG ĐĂNG NHẬP CHÍNH THỨC của
Microsoft (login.microsoftonline.com / login.live.com), bắt 'code' ở redirect
localhost rồi đổi lấy token. Chỉ dùng cho tài khoản của chính bạn.

Trình duyệt chạy HIỆN (không headless) để nếu gặp 2FA/captcha/xác minh thiết bị,
bạn tự xử lý tay; chương trình vẫn chờ tới khi về được redirect hoặc hết giờ.

Có log từng bước (on_log) và CHỤP MÀN HÌNH khi lỗi (data/login_fail.png) để dễ
dò và sửa. Playwright là tùy chọn: chưa cài -> is_available() = False.

Cài: pip install playwright  &&  python -m playwright install chromium
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import recovery_code
from .get_token import (
    DEFAULT_REDIRECT, SCOPE_OUTLOOK, THUNDERBIRD_CLIENT_ID, TokenError,
    _pkce, build_authorize_url, exchange_code,
)
from .paths import base_dir, chromium_exe as _chromium_exe

_BASE_DIR = base_dir()
_FAIL_SHOT = os.path.join(_BASE_DIR, "data", "login_fail.png")

# Chromium 126 đã để sẵn trong thư mục dự án (không dùng Chrome của máy, không
# cần Playwright tự tải browser).
CHROMIUM_EXE = _chromium_exe() or os.path.join(_BASE_DIR, "chromium_126", "chrome.exe")


def chromium_path() -> str:
    """Đường dẫn chromium_126/chrome.exe nếu có, ngược lại rỗng."""
    return CHROMIUM_EXE if os.path.isfile(CHROMIUM_EXE) else ""


def is_available() -> bool:
    """Chạy được auto-login không: cần thư viện playwright + có chromium_126."""
    if not chromium_path():
        return False
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


# --- Các selector trên trang đăng nhập Microsoft (có nhiều biến thể) ---
SEL_EMAIL = 'input[type="email"], input[name="loginfmt"], #i0116'
SEL_PASS = 'input[type="password"]:not([aria-hidden="true"]), input[name="passwd"], #i0118'
SEL_SUBMIT = '#idSIButton9, button[type="submit"], input[type="submit"]'
# CHỈ nút "Skip for now" thật — KHÔNG lấy #idBtn_Back (nút Back làm quay lại trang email trống).
SEL_SKIP = '#iShowSkip, [data-report-event="Signin_Skip"]'
# "Dùng mật khẩu thay vì…" và "Cách đăng nhập khác" (để ép đi đường MẬT KHẨU,
# không qua mã gửi về email khôi phục / điện thoại).
# "Dùng mật khẩu" — selector HẸP để KHÔNG khớp nhầm "Can't access your account?".
SEL_USE_PASSWORD = '#idA_PWD_SwitchToPassword'
SEL_CRED_PICKER = '#idA_PWD_SwitchToCredPicker'
# Nút KHÔNG được bấm (gửi mã về email khôi phục).
SEL_SEND_CODE = '#iSelectProofTitle, [data-testid="primaryButton"]'
SEL_ERR_USER = '#usernameError, #i0116Error'
SEL_ERR_PASS = '#passwordError, #i0118Error'
# Dấu hiệu đang ở bước 2FA / xác minh (không tự động được) -> chờ người dùng.
SEL_2FA = ('#idDiv_SAOTCS_Title, #idTxtBx_SAOTC_OTC, #idDiv_SAASDS_Title, '
           '#idSpan_SAOTCAS_TD_Desc, [data-bind*="otc"], #idRemoteNGC_DisplaySign')

# ── Màn "Xác minh danh tính" — Microsoft gửi mã về EMAIL KHÔI PHỤC ──────────────
# UI mới ("Almost there" / "Verify your email"): bắt theo CHỮ là chắc nhất, kèm
# vài id/name của UI cũ làm dự phòng.
# Ô nhập ĐẦY ĐỦ email khôi phục (màn "Verify your email").
SEL_PROOF_EMAIL = ('input[type="email"], input[name="Email"], '
                   'input[name="ProofConfirmation"], '
                   '#idTxtBx_SAOTCS_ProofConfirmation')
# Ô nhập MÃ (OTC) gửi về email.
SEL_OTC_INPUT = ('input[autocomplete="one-time-code"], input[name="otc"], '
                 '#idTxtBx_SAOTC_OTC, input[inputmode="numeric"], '
                 'input[type="tel"]')
# Nút tiếp tục/gửi/xác minh trên các màn này (dự phòng khi không khớp theo chữ).
SEL_PROOF_SUBMIT = ('#idSubmit_SAOTCS_Continue, #idSubmit_SAOTC_Continue, '
                    '#idSIButton9, button[type="submit"], input[type="submit"]')


def _visible(page, selector: str):
    """Trả element đầu tiên đang hiển thị khớp selector, hoặc None."""
    try:
        for el in page.query_selector_all(selector):
            if el.is_visible():
                return el
    except Exception:
        pass
    return None


def _text_of(page, selector: str) -> str:
    el = _visible(page, selector)
    try:
        return (el.inner_text() or "").strip() if el else ""
    except Exception:
        return ""


def _click_by_text(page, wants, avoid=()) -> bool:
    """Bấm phần tử clickable có text chứa 'wants' và KHÔNG chứa 'avoid'.

    Quét rộng cả span/[role] vì trên login.live.com link 'Use your password'
    thường là <span role="button"> (div[role] không bắt được).
    """
    wants = [w.lower() for w in wants]
    avoid = [a.lower() for a in avoid]
    try:
        els = page.query_selector_all(
            'a, button, input[type="submit"], [role="button"], [role="link"], '
            'span[role], div[role], [data-testid], [data-value]')
    except Exception:
        return False
    for el in els:
        try:
            if not el.is_visible():
                continue
            t = (el.inner_text() or "").strip().lower()
            if not t or any(a in t for a in avoid):
                continue
            if any(w in t for w in wants):
                el.click()
                return True
        except Exception:
            continue
    return False


def _switch_to_password(page, log) -> bool:
    """Ép sang đăng nhập bằng MẬT KHẨU (không qua mã email khôi phục/điện thoại).

    Trên login.live.com link là "Use your password" (không phải id
    #idA_PWD_SwitchToPassword của microsoftonline) -> bắt theo CHỮ cho chắc.
    """
    # 1) id trực tiếp (login.microsoftonline.com)
    if _loc_click(page, [SEL_USE_PASSWORD]):
        log("Chọn 'Dùng mật khẩu'…")
        return True
    # 2) bắt theo chữ (login.live.com + mọi biến thể)
    for txt in ("Use your password", "Dùng mật khẩu", "use your password"):
        try:
            loc = page.get_by_text(txt, exact=False).first
            if loc.count() > 0 and loc.is_visible():
                loc.click()
                log("Chọn 'Dùng mật khẩu' (theo chữ)…")
                return True
        except Exception:
            continue
    # 3) mở "Cách đăng nhập khác" rồi chọn mật khẩu (dự phòng)
    if _loc_click(page, [SEL_CRED_PICKER]):
        page.wait_for_timeout(800)
    if _click_by_text(page,
                      wants=["use your password", "dùng mật khẩu", "your password"],
                      avoid=["code", "mã", "email", "e-mail", "phone",
                             "điện thoại", "authenticator", "text", "call",
                             "forgot", "quên", "can't access", "reset"]):
        log("Chọn phương thức: mật khẩu.")
        return True
    return False


# Selector cụ thể (ưu tiên name=... vì chắc nhất trên trang MS).
EMAIL_SELS = ['input[name="loginfmt"]', '#i0116', 'input[type="email"]']
PASS_SELS = ['input[name="passwd"]', '#i0118',
             'input[type="password"]:not([aria-hidden="true"])']
SUBMIT_SELS = ['#idSIButton9', 'button[type="submit"]', 'input[type="submit"]']


def _loc_visible(page, sel: str) -> bool:
    try:
        return page.locator(sel).first.is_visible()
    except Exception:
        return False


def _any_visible(page, sels) -> bool:
    return any(_loc_visible(page, s) for s in sels)


def _loc_fill(page, sels, value: str) -> bool:
    """Điền value vào ô đầu tiên hiển thị (dùng page.locator, Playwright tự chờ)."""
    if not value:
        return False
    for sel in sels:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=1500)
            loc.fill(value)
            return True
        except Exception:
            continue
    return False


def _loc_click(page, sels) -> bool:
    for sel in sels:
        try:
            loc = page.locator(sel).first
            if loc.is_visible():
                loc.click()
                return True
        except Exception:
            continue
    return False


class _CatchServer(HTTPServer):
    """HTTPServer lưu KẾT QUẢ riêng trên từng instance (đa luồng không lẫn)."""
    result: dict = None


class _CatchHandler(BaseHTTPRequestHandler):
    """Server cục bộ bắt 'code' ở redirect -> không ERR_CONNECTION_REFUSED."""

    def do_GET(self):  # noqa: N802
        qs = urllib.parse.urlparse(self.path).query
        got = {k: v[0] for k, v in urllib.parse.parse_qs(qs).items()}
        if got:
            self.server.result = got
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            "<html><body style='font-family:sans-serif'><h3>Đã đăng nhập xong. "
            "Quay lại ứng dụng LVC Read Hotmail.</h3></body></html>"
            .encode("utf-8"))

    def log_message(self, *args):
        pass


def _start_catch_server(redirect_uri: str):
    """Mở server nền bắt code. Mỗi luồng 1 PORT riêng (nếu port yêu cầu bận thì
    lấy port trống ngẫu nhiên). Trả (server, thread, redirect_uri_thực_tế)."""
    want_port = urllib.parse.urlparse(redirect_uri).port or 80
    server = None
    for p in (want_port, 0):     # thử port yêu cầu, rồi port trống bất kỳ
        try:
            server = _CatchServer(("127.0.0.1", p), _CatchHandler)
            break
        except OSError:
            continue
    if server is None:
        return None, None, redirect_uri
    server.result = None
    actual_port = server.server_address[1]
    actual_redirect = f"http://localhost:{actual_port}/"
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, t, actual_redirect


def _noop(_msg: str) -> None:
    pass


def _proxy_dict(proxy: str) -> dict | None:
    """Chuỗi proxy -> dict cho Playwright (dùng bộ phân tích chung).

    Hỗ trợ host:port, host:port:user:pass, user:pass@host:port, có/không scheme.
    """
    from .proxyutil import playwright
    return playwright(proxy)


def _proxy_for_playwright(proxy: str, account_id: str = "") -> dict | None:
    """Proxy cho Playwright ĐI QUA RELAY nội bộ 127.0.0.1 (relay tự đính kèm
    user/pass lên upstream). Nhờ vậy Chromium KHÔNG bao giờ bị hỏi 'Sign in'
    proxy, kể cả proxy có mật khẩu hay SOCKS. Hỏng relay -> rơi về proxy trực tiếp.
    """
    if not (proxy or "").strip():
        return None
    try:
        from .proxy_relay import relay_port
        port = relay_port(account_id or proxy, proxy)
        if port:
            return {"server": f"http://127.0.0.1:{port}"}
    except Exception:
        pass
    return _proxy_dict(proxy)


# ---------- Mở khóa 'Press and Hold' (Arkose / FunCaptcha) ----------
# Microsoft khóa tài khoản đáng ngờ bằng thử thách "Nhấn và giữ" (Arkose Labs).
# Nút nằm trong iframe lồng nhau; bắt theo aria-label/chữ cho mọi biến thể ngôn ngữ.
PRESS_HOLD_WORDS = [
    "press and hold", "press & hold", "press and hold to verify",
    "nhấn và giữ", "nhấn giữ", "nhan va giu", "giữ nút",
    "presiona y mantén", "mantén presionado", "halten", "gedrückt halten",
    "appuyez et maintenez", "maintenez", "지그시 누르", "길게 누르", "按住",
]
# Dấu hiệu KHÔNG còn khóa (đã qua xác minh): về trang tài khoản / inbox.
UNLOCK_DONE_HOSTS = ("account.microsoft.com", "account.live.com/Account",
                     "outlook.live.com", "outlook.office.com")


def _find_press_hold(page):
    """Tìm nút 'Nhấn và giữ' trong MỌI frame của trang.

    Trả (frame, element_handle) hoặc (None, None). Quét cả iframe lồng nhau của
    Arkose; bắt theo aria-label trước (chắc nhất), rồi tới chữ hiển thị.
    """
    for fr in list(page.frames):
        try:
            els = fr.query_selector_all(
                'button, [role="button"], [aria-label], [id*="game"], '
                '[class*="button"], [class*="hold"]')
        except Exception:
            continue
        for el in els:
            try:
                if not el.is_visible():
                    continue
                label = ((el.get_attribute("aria-label") or "") + " "
                         + (el.inner_text() or "")).strip().lower()
                if label and any(w in label for w in PRESS_HOLD_WORDS):
                    return fr, el
            except Exception:
                continue
    return None, None


def _do_press_hold(page, el, seconds: float, log) -> bool:
    """Nhấn giữ chuột tại tâm nút trong `seconds` giây rồi thả (mô phỏng người)."""
    try:
        box = el.bounding_box()
    except Exception:
        box = None
    if not box:
        return False
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    try:
        page.mouse.move(cx, cy)
        page.mouse.down()
        end = time.time() + seconds
        while time.time() < end:
            page.mouse.move(cx, cy)      # giữ con trỏ đứng yên tại nút
            page.wait_for_timeout(250)
        page.mouse.up()
        return True
    except Exception:
        try:
            page.mouse.up()
        except Exception:
            pass
        return False


def unlock_press_hold(email: str, password: str,
                      tenant: str = "common",
                      user_data_dir: str = "",
                      proxy: str = "",
                      timeout: int = 220,
                      hold_seconds: float = 11.0,
                      on_log=None) -> dict:
    """Mở trình duyệt điều khiển, đăng nhập và TỰ giải thử thách 'Press and Hold'.

    Dùng cho tài khoản Hotmail/Outlook của chính bạn bị Microsoft khóa bằng thử
    thách Nhấn & Giữ (Arkose). Trình duyệt chạy HIỆN để nếu còn 2FA/xác minh khác
    thì bạn xử lý tay. Trả {"ok": bool, "rounds": int, "note": str}.
    """
    log = on_log or _noop
    proxy_cfg = _proxy_for_playwright(proxy, email)
    if not email:
        raise TokenError("Cần có email để mở khóa.")

    from playwright.sync_api import sync_playwright

    exe = chromium_path()
    if not exe:
        raise TokenError(f"Không thấy chromium_126/chrome.exe (tại {CHROMIUM_EXE}).")

    if user_data_dir:
        profile_dir = user_data_dir
        os.makedirs(profile_dir, exist_ok=True)
        temp_profile = False
        log(f"Dùng profile: {profile_dir}")
    else:
        profile_dir = tempfile.mkdtemp(prefix="lvc_hm_unlock_")
        temp_profile = True
        log(f"Tạo profile tạm: {profile_dir}")

    page = None
    context = None
    rounds = 0
    solved = False
    try:
        with sync_playwright() as p:
            launch_kw = dict(user_data_dir=profile_dir, executable_path=exe,
                             headless=False)
            if proxy_cfg:
                launch_kw["proxy"] = proxy_cfg
                log(f"Dùng proxy: {proxy_cfg['server']}")
            context = p.chromium.launch_persistent_context(**launch_kw)
            page = context.pages[0] if context.pages else context.new_page()
            log("Mở trang đăng nhập Microsoft…")
            page.goto("https://login.live.com/", wait_until="domcontentloaded")

            filled_email = filled_pass = False
            clear_since = None           # thời điểm bắt đầu KHÔNG còn thử thách
            deadline = time.time() + timeout

            while time.time() < deadline:
                # 1) Có thử thách Nhấn & Giữ -> giải ngay (ưu tiên cao nhất).
                fr, el = _find_press_hold(page)
                if el is not None:
                    rounds += 1
                    clear_since = None
                    log(f"Gặp thử thách Nhấn & Giữ — đang giữ ~{int(hold_seconds)}s "
                        f"(lượt {rounds})…")
                    if _do_press_hold(page, el, hold_seconds, log):
                        solved = True
                        page.wait_for_timeout(2500)
                    else:
                        log("Không nhấn được nút — hãy thử giữ tay trên trình duyệt.")
                        page.wait_for_timeout(1500)
                    continue

                # 2) Lỗi email/mật khẩu -> báo rõ, dừng.
                et = _text_of(page, SEL_ERR_USER)
                if et:
                    raise TokenError(f"Email không dùng được: {et}")
                pt = _text_of(page, SEL_ERR_PASS)
                if pt:
                    raise TokenError(f"Sai mật khẩu: {pt}")

                # 3) Điền email -> Next.
                if not filled_email and not _any_visible(page, PASS_SELS):
                    if _loc_fill(page, EMAIL_SELS, email):
                        log("Đã điền email, bấm Next…")
                        filled_email = True
                        page.wait_for_timeout(500)
                        _loc_click(page, SUBMIT_SELS)
                        page.wait_for_timeout(1500)
                        continue

                # 4) Ép sang đăng nhập bằng mật khẩu nếu bị hỏi phương thức khác.
                if filled_email and not filled_pass and not _any_visible(page, PASS_SELS):
                    if _switch_to_password(page, log):
                        page.wait_for_timeout(1200)
                        continue

                # 5) Điền mật khẩu -> Đăng nhập (nếu có mật khẩu).
                if not filled_pass and password and _any_visible(page, PASS_SELS):
                    if _loc_fill(page, PASS_SELS, password):
                        log("Đã điền mật khẩu, bấm Đăng nhập…")
                        filled_pass = True
                        page.wait_for_timeout(500)
                        _loc_click(page, SUBMIT_SELS)
                        page.wait_for_timeout(1500)
                        continue

                # 6) "Giữ đăng nhập?" / trang trung gian -> bấm nút chính.
                if filled_pass:
                    skip = _visible(page, SEL_SKIP)
                    if skip:
                        skip.click()
                        page.wait_for_timeout(1000)
                        continue

                # 7) Đã qua: về trang tài khoản/inbox và không còn thử thách
                #    trong một khoảng -> coi như mở khóa xong.
                url = (page.url or "").lower()
                if any(h.lower() in url for h in UNLOCK_DONE_HOSTS):
                    if clear_since is None:
                        clear_since = time.time()
                    elif time.time() - clear_since >= 4:
                        solved = True
                        log("Đã qua xác minh — không còn thử thách.")
                        break
                page.wait_for_timeout(800)

            if page is not None and not solved:
                _save_shot(page, log)
    except TokenError:
        if page is not None:
            _save_shot(page, log)
        raise
    except Exception as e:
        if page is not None:
            _save_shot(page, log)
        raise TokenError(f"Lỗi Playwright: {e}") from e
    finally:
        try:
            if context is not None:
                context.close()
        except Exception:
            pass
        if temp_profile:
            shutil.rmtree(profile_dir, ignore_errors=True)
            log("Đã xóa profile tạm.")

    if solved:
        note = (f"Đã giải {rounds} lượt Nhấn & Giữ." if rounds
                else "Không thấy thử thách (tài khoản có thể đã mở khóa sẵn).")
        return {"ok": True, "rounds": rounds, "note": note}
    if rounds:
        return {"ok": False, "rounds": rounds,
                "note": f"Đã giải {rounds} lượt nhưng chưa chắc qua — kiểm tra trình duyệt."}
    raise TokenError("Hết giờ: không thấy nút 'Nhấn & Giữ' và chưa qua được "
                     "(xem data/login_fail.png).")


def _save_named_shot(page, name: str, log) -> None:
    """Chụp màn hình vào data/<name>.png (để dò selector khi màn MS đổi)."""
    try:
        path = os.path.join(_BASE_DIR, "data", f"{name}.png")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        page.screenshot(path=path, full_page=True)
        log(f"Đã lưu ảnh màn hình: {path}")
    except Exception:
        pass


def _on_verify_screen(page) -> bool:
    """Đang ở màn xác minh danh tính (chọn phương thức / nhập email / nhập mã)?"""
    for sel in (SEL_PROOF_EMAIL, SEL_OTC_INPUT):
        if _any_visible(page, [sel]):
            return True
    try:
        body = (page.inner_text("body") or "").lower()
    except Exception:
        body = ""
    keys = ("almost there", "verify your email", "verify it's you",
            "verify your identity", "send a code to", "help us protect",
            "protect your account", "we need to verify", "enter the code",
            "security code", "xác minh", "bảo vệ tài khoản", "nhập mã")
    return any(k in body for k in keys)


def _click_send_code(page) -> bool:
    """Bấm nút 'Send code' / 'Gửi mã' / 'Next' (tránh link 'Already…')."""
    if _click_by_text(page,
                      wants=["send code", "gửi mã", "get code", "next", "tiếp tục"],
                      avoid=["already", "đã có", "don't", "recognize", "resend"]):
        return True
    return _loc_click(page, [SEL_PROOF_SUBMIT])


def _recovery_email_box(page):
    """Tìm Ô NHẬP EMAIL KHÔI PHỤC trên màn 'Verify your email'.

    Ưu tiên selector cụ thể; nếu Microsoft đổi name/type thì dự phòng: lấy ô
    input đang hiển thị, KHÔNG phải ô mã (số/one-time-code), không phải mật khẩu.
    """
    el = _visible(page, SEL_PROOF_EMAIL)
    if el:
        return el
    try:
        els = page.query_selector_all("input")
    except Exception:
        return None
    for el in els:
        try:
            if not el.is_visible():
                continue
            typ = (el.get_attribute("type") or "text").lower()
            if typ in ("password", "hidden", "checkbox", "radio", "submit",
                       "button", "tel"):
                continue
            if (el.get_attribute("inputmode") or "").lower() == "numeric":
                continue        # đó là ô MÃ, không phải ô email
            if (el.get_attribute("autocomplete") or "").lower() == "one-time-code":
                continue
            return el
        except Exception:
            continue
    return None


# Email bị Microsoft che bớt, vd "ke*****@fviainboxes.com" (giữ vài ký tự đầu + đuôi).
_MASKED_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+\-]*\*+[A-Za-z0-9._%+\-]*@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def _choose_recovery(page, candidates) -> str:
    """Chọn ĐÚNG email khôi phục mà Microsoft đang hỏi, khi acc có 2 email.

    - 1 email -> dùng luôn.
    - 2 email -> đọc gợi ý trên màn (đầy đủ hoặc dạng ẩn 'ke*****@…') rồi khớp:
      khớp đầy đủ trước; nếu ẩn thì khớp phần đầu + đuôi tên miền. Không khớp
      được thì lấy email đầu tiên.
    """
    cands = [c for c in candidates if c]
    if len(cands) <= 1:
        return cands[0] if cands else ""
    try:
        body = (page.inner_text("body") or "").lower()
    except Exception:
        body = ""
    # 1) Microsoft hiện ĐẦY ĐỦ email (vd màn 'Enter the code') -> khớp trực tiếp.
    for c in cands:
        if c.lower() in body:
            return c
    # 2) Microsoft hiện email ẨN -> khớp phần đầu (trước dấu *) + tên miền.
    for mask in _MASKED_EMAIL_RE.findall(body):
        prefix = mask.split("*", 1)[0]
        domain = mask.split("@", 1)[1] if "@" in mask else ""
        for c in cands:
            cl = c.lower()
            cdom = cl.split("@", 1)[1] if "@" in cl else ""
            if domain and cdom == domain and cl.startswith(prefix):
                return c
    return cands[0]


def _fill_otc(page, code: str) -> bool:
    """Điền mã OTP — xử lý CẢ ô đơn LẪN kiểu 6 ô tách (mỗi ô 1 số).

    Màn 'Enter the code' mới của Microsoft tách 6 ô, mỗi ô maxlength=1 nên
    fill() cả chuỗi vào ô đầu chỉ giữ 1 số. Cách chắc nhất: bấm ô đầu rồi GÕ
    BÀN PHÍM từng ký tự — ô tự nhảy sang ô kế. Có dự phòng điền từng ô.
    """
    code = "".join(ch for ch in str(code) if ch.isalnum())
    if not code:
        return False
    boxes = []
    try:
        boxes = [el for el in page.query_selector_all(SEL_OTC_INPUT)
                 if el.is_visible()]
    except Exception:
        boxes = []
    # 1) Gõ bàn phím vào ô đầu (hợp cả ô tách tự nhảy lẫn ô đơn).
    if boxes:
        try:
            boxes[0].click()
            boxes[0].fill("")
        except Exception:
            pass
    try:
        page.keyboard.type(code, delay=90)
        return True
    except Exception:
        pass
    # 2) Dự phòng: điền TỪNG ô (kiểu 6 ô) hoặc cả chuỗi (ô đơn).
    if len(boxes) >= 2:
        for el, ch in zip(boxes, code):
            try:
                el.fill(ch)
            except Exception:
                pass
        return True
    return _loc_fill(page, [SEL_OTC_INPUT], code)


def _handle_recovery(page, recovery_emails, log, state: dict) -> bool:
    """Tự xác minh bằng EMAIL KHÔI PHỤC (UI mới của Microsoft):

      Màn 1 "Almost there"    -> bấm dòng 'Send a code to …@<đuôi>'.
      Màn 2 "Verify your email" -> nhập ĐẦY ĐỦ email khôi phục -> 'Send code'.
      Màn 3 nhập mã            -> đọc mã từ mail tạm -> điền -> Tiếp tục.

    recovery_emails: 1 hoặc 2 email khôi phục. Có 2 thì tự chọn đúng cái MS hỏi.
    Trả True nếu vừa thao tác (nên `continue` vòng lặp). `state` giữ cờ qua các
    vòng lặp (done/seen/email_sent/code_filled/shot/email).
    """
    if isinstance(recovery_emails, str):
        recovery_emails = [recovery_emails]
    if state.get("done"):
        return False
    if not _on_verify_screen(page):
        return False

    # Ảnh màn đầu tiên (giúp bạn gửi lại nếu selector chưa khớp).
    if not state.get("shot"):
        _save_named_shot(page, "recovery_step", log)
        state["shot"] = True
    # Chọn 1 email khôi phục (khớp gợi ý ẩn của MS khi có 2) — chọn 1 lần rồi giữ.
    recovery_email = state.get("email")
    if not recovery_email:
        recovery_email = _choose_recovery(page, recovery_emails)
        state["email"] = recovery_email
        if len([e for e in recovery_emails if e]) > 1:
            log(f"Acc có 2 email khôi phục — chọn theo gợi ý của MS: {recovery_email}")
    if not recovery_email:
        return False
    # TẠO/MỞ hộp thư khôi phục TRƯỚC + ghi nhớ thư ĐÃ có (để nhận ra thư MỚI
    # chứa mã). fviainboxes không cần đăng ký, chỉ cần đọc 1 lần là "mở" hộp thư.
    if "seen" not in state:
        log(f"Mở/tạo hộp thư khôi phục {recovery_email} để sẵn sàng nhận mã…")
        state["seen"] = recovery_code.snapshot_uids(recovery_email)

    otc_visible = _any_visible(page, [SEL_OTC_INPUT])
    email_box = None if otc_visible else _recovery_email_box(page)
    email_visible = email_box is not None
    domain = recovery_email.split("@")[-1].lower() if "@" in recovery_email else ""

    # Màn 3) Ô nhập MÃ -> đọc mã từ mail tạm rồi điền (ưu tiên cao nhất).
    if otc_visible and not state.get("code_filled"):
        code = recovery_code.wait_for_code(recovery_email, state.get("seen"),
                                           timeout=130, on_log=log)
        if not code:
            log("Chưa đọc được mã — bạn có thể nhập tay trên trình duyệt.")
            return True        # vẫn đang ở màn mã, chờ tiếp
        _save_named_shot(page, "recovery_code", log)
        if _fill_otc(page, code):
            log(f"Đã điền mã khôi phục ({code}), bấm Tiếp tục…")
            state["code_filled"] = True
            state["done"] = True
            page.wait_for_timeout(400)
            if not _click_by_text(page, wants=["verify", "next", "tiếp tục",
                                               "submit", "sign in", "xác minh"],
                                  avoid=["resend", "gửi lại"]):
                _loc_click(page, [SEL_PROOF_SUBMIT])
            page.wait_for_timeout(2000)
            return True

    # Màn 2) "Verify your email": có ô email -> nhập ĐẦY ĐỦ email khôi phục -> Send code.
    if email_visible and not state.get("email_sent"):
        ok = False
        try:
            email_box.fill("")
            email_box.fill(recovery_email)
            ok = True
        except Exception:
            ok = _loc_fill(page, [SEL_PROOF_EMAIL], recovery_email)
        if ok:
            log(f"Đã dán email khôi phục ({recovery_email}) rồi bấm 'Send code'…")
            state["email_sent"] = True
            page.wait_for_timeout(400)
            _click_send_code(page)
            page.wait_for_timeout(2500)
            return True

    # Màn 1) "Almost there": chọn dòng 'Send a code to …@<đuôi email khôi phục>'.
    if not email_visible and not otc_visible:
        wants = [w for w in ("send a code to", domain, "gửi mã") if w]
        if _click_by_text(page, wants=wants,
                          avoid=["don't recognize", "already", "đã có", "phone",
                                 "text message", "call", "số điện thoại", "sms",
                                 "authenticator", "ứng dụng"]):
            log("Chọn: gửi mã về email khôi phục.")
            page.wait_for_timeout(2000)
            return True
        # Dự phòng: dòng có thể là <div> thường (không role) -> bắt theo chữ.
        for txt in ("Send a code to", "Gửi mã", "send a code to"):
            try:
                loc = page.get_by_text(txt, exact=False).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    log("Chọn: gửi mã về email khôi phục (theo chữ).")
                    page.wait_for_timeout(2000)
                    return True
            except Exception:
                continue

    return False


def auto_login(email: str, password: str,
               client_id: str = THUNDERBIRD_CLIENT_ID,
               tenant: str = "common",
               redirect_uri: str = DEFAULT_REDIRECT,
               scope: str = SCOPE_OUTLOOK,
               timeout: int = 240,
               user_data_dir: str = "",
               proxy: str = "",
               recovery_email: str = "",
               recovery_email2: str = "",
               on_log=None) -> dict:
    """Tự đăng nhập và trả JSON token (có refresh_token). Ném TokenError.

    recovery_email / recovery_email2: nếu Microsoft bắt xác minh danh tính và acc
    CÓ email khôi phục (mail tạm đọc được) thì tool tự nhập email + đọc mã + điền.
    Có 2 email khôi phục thì tự chọn đúng cái MS đang hỏi (theo gợi ý trên màn).
    Acc KHÔNG có email khôi phục -> dừng ở bước xác minh, CHỜ người dùng thao tác tay.
    """
    log = on_log or _noop
    proxy_cfg = _proxy_for_playwright(proxy, email)
    if not email or not password:
        raise TokenError("Cần có email và mật khẩu để tự đăng nhập.")

    from playwright.sync_api import sync_playwright

    exe = chromium_path()
    if not exe:
        raise TokenError(f"Không thấy chromium_126/chrome.exe (tại {CHROMIUM_EXE}).")

    # Mở server bắt code TRƯỚC để biết PORT thực tế (đa luồng mỗi acc 1 port).
    catch_server, _catch_t, redirect_uri = _start_catch_server(redirect_uri)

    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(16)
    # KHÔNG dùng login_hint: trên endpoint consumer nó hay gây 'server_error'.
    auth_url = build_authorize_url(client_id, tenant, redirect_uri, scope,
                                   state, challenge)

    # Có profile riêng của acc -> DÙNG LẠI (giữ phiên, không xóa sau khi chạy).
    # Không có thì tạo profile TẠM và xóa khi xong.
    if user_data_dir:
        profile_dir = user_data_dir
        os.makedirs(profile_dir, exist_ok=True)
        temp_profile = False
        log(f"Dùng profile: {profile_dir}")
    else:
        profile_dir = tempfile.mkdtemp(prefix="lvc_hm_profile_")
        temp_profile = True
        log(f"Tạo profile tạm: {profile_dir}")

    captured: dict = {}
    page = None
    context = None
    try:
        with sync_playwright() as p:
            # Mở Chromium 126 ĐIỀU KHIỂN (không dùng Chrome của máy) với profile tạm.
            launch_kw = dict(
                user_data_dir=profile_dir,
                executable_path=exe,
                headless=False,
            )
            if proxy_cfg:
                launch_kw["proxy"] = proxy_cfg
                log(f"Dùng proxy: {proxy_cfg['server']}")
            context = p.chromium.launch_persistent_context(**launch_kw)
            page = context.pages[0] if context.pages else context.new_page()
            log("Mở trang đăng nhập Microsoft…")
            page.goto(auth_url, wait_until="domcontentloaded")

            filled_email = filled_pass = False
            warned_2fa = False
            recovery_state: dict = {}     # cờ cho luồng xác minh email khôi phục
            # Gom các email khôi phục có thể ĐỌC ĐƯỢC mã (bỏ cái rỗng/không đọc được).
            recovery_given = [e for e in (recovery_email, recovery_email2) if e]
            recovery_candidates = [e for e in recovery_given
                                   if recovery_code.can_read(e)]
            can_recover = bool(recovery_candidates)
            if not recovery_given:
                log("Acc này CHƯA có email khôi phục trong tool (cột 'Email khôi "
                    "phục' trống) — nếu MS bắt xác minh sẽ CHỜ bạn nhập tay.")
            elif not can_recover:
                log("Email khôi phục (" + ", ".join(recovery_given) + ") không "
                    "thuộc dịch vụ mail tạm đọc được — sẽ chờ bạn xử lý tay nếu bị hỏi.")
            else:
                log("Sẵn sàng tự xác minh bằng email khôi phục: "
                    + ", ".join(recovery_candidates))
            deadline = time.time() + timeout

            while time.time() < deadline:
                url = page.url

                # 0a) Server cục bộ đã bắt được code (chắc nhất).
                if catch_server is not None and catch_server.result:
                    captured = dict(catch_server.result)
                    log("Đã nhận code (server cục bộ).")
                    break
                # 0b) Dự phòng: đọc code từ thanh địa chỉ.
                if url.startswith(redirect_uri) or "code=" in url or "error=" in url:
                    qs = urllib.parse.urlparse(url).query
                    captured = {k: v[0] for k, v in
                                urllib.parse.parse_qs(qs).items()}
                    log("Đã nhận chuyển hướng về redirect.")
                    break

                # 1) Lỗi email / mật khẩu -> dừng sớm, báo rõ.
                et = _text_of(page, SEL_ERR_USER)
                if et:
                    raise TokenError(f"Email không dùng được: {et}")
                pt = _text_of(page, SEL_ERR_PASS)
                if pt:
                    raise TokenError(f"Sai mật khẩu: {pt}")

                # 2) Lỗi cấu hình OAuth (vd redirect không hợp lệ) hiện trên trang.
                body = ""
                try:
                    body = page.inner_text("body")[:500]
                except Exception:
                    pass
                if "AADSTS" in body:
                    line = next((ln for ln in body.splitlines() if "AADSTS" in ln),
                                body[:200])
                    raise TokenError(f"Microsoft từ chối: {line.strip()}")

                # 3) Điền email -> Next (chỉ khi chưa thấy ô mật khẩu).
                if not filled_email and not _any_visible(page, PASS_SELS):
                    if _loc_fill(page, EMAIL_SELS, email):
                        log("Đã điền email, bấm Next…")
                        filled_email = True
                        page.wait_for_timeout(500)
                        _loc_click(page, SUBMIT_SELS)
                        page.wait_for_timeout(1500)
                        continue

                # 4) ĐÃ điền email nhưng chưa thấy ô mật khẩu -> màn verify/chọn
                #    phương thức: ép "Use your password".
                if filled_email and not filled_pass and not _any_visible(page, PASS_SELS):
                    if _switch_to_password(page, log):
                        page.wait_for_timeout(1200)
                        continue

                # 5) Điền mật khẩu -> Đăng nhập.
                if not filled_pass:
                    if _loc_fill(page, PASS_SELS, password):
                        log("Đã điền mật khẩu, bấm Đăng nhập…")
                        filled_pass = True
                        page.wait_for_timeout(500)
                        _loc_click(page, SUBMIT_SELS)
                        page.wait_for_timeout(1500)
                        continue

                # 5b) Trang ĐỒNG Ý QUYỀN (Consent) -> bấm Accept (không bấm Deny).
                #     CHỈ sau khi đã nhập mật khẩu + đúng trang Consent, để không
                #     bấm nhầm nút "Accept" (vd accept cookies) ở trang khác.
                on_consent = "consent" in url.lower()
                if filled_pass and on_consent:
                    if _loc_click(page, ['#idBtn_Accept', 'input[name="ucaccept"]',
                                         'button[name="ucaccept"]',
                                         'input[value="Accept"]', 'input[value="Yes"]']):
                        log("Bấm Accept (đồng ý quyền)…")
                        page.wait_for_timeout(1500)
                        continue
                    try:
                        acc_btn = page.get_by_role("button", name="Accept").first
                        if acc_btn.count() > 0 and acc_btn.is_visible():
                            acc_btn.click()
                            log("Bấm Accept (đồng ý quyền)…")
                            page.wait_for_timeout(1500)
                            continue
                    except Exception:
                        pass

                # 5c) Xác minh danh tính bằng EMAIL KHÔI PHỤC. Microsoft có thể
                #     bắt xác minh NGAY SAU EMAIL (trước cả mật khẩu) với acc bị
                #     gắn cờ, nên chỉ cần đã nhập email + acc có email khôi phục
                #     đọc được là xử lý. Các bước điền mật khẩu (4,5) nằm TRƯỚC
                #     nên vẫn "ưu tiên mật khẩu" khi có ô mật khẩu. Acc KHÔNG có
                #     email khôi phục -> bỏ qua, rơi xuống bước 6 CHỜ người dùng.
                if filled_email and can_recover:
                    if _handle_recovery(page, recovery_candidates, log,
                                        recovery_state):
                        continue

                # 6) Đang ở bước 2FA / màn xác minh -> chờ người dùng xử lý tay.
                #    (Bao gồm cả màn UI mới; nếu acc có email khôi phục đọc được
                #    thì bước 5c đã xử lý trước và 'continue', không tới đây.)
                if _visible(page, SEL_2FA) or _on_verify_screen(page):
                    if not warned_2fa:
                        log("Gặp bước xác minh/2FA — hãy xử lý trên trình duyệt. "
                            "Chương trình vẫn đang chờ…")
                        warned_2fa = True
                    page.wait_for_timeout(1500)
                    continue

                # 6) Trang "Bỏ qua bây giờ" (thêm thông tin bảo mật…) — CHỈ sau khi
                #    đã nhập mật khẩu, để không đụng trang email ban đầu.
                if filled_pass:
                    skip = _visible(page, SEL_SKIP)
                    if skip:
                        log("Bỏ qua trang thêm thông tin…")
                        skip.click()
                        page.wait_for_timeout(1000)
                        continue

                # 7) Trang trung gian SAU khi đã nhập mật khẩu (Đồng ý /
                #    "Giữ đăng nhập?") -> bấm nút chính. CHỈ chạy khi đã điền
                #    mật khẩu, để KHÔNG lỡ bấm "Send code" ở các trang trước đó.
                if filled_pass:
                    btn = _visible(page, SEL_SUBMIT)
                    if btn:
                        btn.click()
                        page.wait_for_timeout(1000)
                    continue

                page.wait_for_timeout(800)

            # Hết vòng lặp: nếu chưa có gì, chụp màn hình để dò.
            if not captured and page is not None:
                _save_shot(page, log)
            context.close()
    except TokenError:
        if page is not None:
            _save_shot(page, log)
        raise
    except Exception as e:
        if page is not None:
            _save_shot(page, log)
        raise TokenError(f"Lỗi Playwright: {e}") from e
    finally:
        try:
            if context is not None:
                context.close()
        except Exception:
            pass
        # Tắt server cục bộ bắt code.
        try:
            if catch_server is not None:
                catch_server.shutdown()
                catch_server.server_close()
        except Exception:
            pass
        # Chỉ xóa nếu là profile TẠM; profile riêng của acc giữ lại (xóa theo hạn ngày).
        if temp_profile:
            shutil.rmtree(profile_dir, ignore_errors=True)
            log("Đã xóa profile tạm.")

    if not captured:
        raise TokenError("Hết giờ hoặc không về được redirect (xem data/login_fail.png).")
    if "error" in captured:
        raise TokenError("Microsoft trả lỗi: "
                         + (captured.get("error_description") or captured["error"]))
    if captured.get("state") and captured.get("state") != state:
        raise TokenError("State không khớp — hủy để an toàn.")
    code = captured.get("code")
    if not code:
        raise TokenError("Không tìm thấy 'code' sau khi đăng nhập.")

    log("Đổi code lấy token…")
    return exchange_code(code, client_id, tenant, redirect_uri, scope, verifier)


def _save_shot(page, log) -> None:
    try:
        os.makedirs(os.path.dirname(_FAIL_SHOT), exist_ok=True)
        page.screenshot(path=_FAIL_SHOT, full_page=True)
        log(f"Đã lưu ảnh màn hình lúc dừng: {_FAIL_SHOT}")
    except Exception:
        pass
