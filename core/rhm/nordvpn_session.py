# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Phiên mở khóa dùng CHUNG một trình duyệt Chromium có extension NordVPN.

Luồng (theo yêu cầu người dùng):
  1. Mở 1 Chromium dùng chung (profile dùng chung) đã nạp extension NordVPN.
  2. CHỜ NGƯỜI DÙNG tự đăng nhập NordVPN và bấm Kết nối trong cửa sổ. Tool KHÔNG
     tự điền user/pass — chỉ chờ tới khi NordVPN báo "đã kết nối" mới chạy tiếp.
  3. Với từng acc: đổi thành phố (IP mới) -> xóa cookie -> tự đăng nhập Hotmail
     -> CHỈ khi hiện chữ "Press and Hold" mới nhấn giữ để mở khóa. Bị chặn thì
     đổi IP và thử lại.
  4. Sau mỗi N acc (Cài đặt) tự xóa profile dùng chung và tạo lại — khi đó CHỜ
     người dùng đăng nhập NordVPN lại từ đầu.

LƯU Ý: phần đăng nhập NordVPN do NGƯỜI DÙNG làm tay (popup NordVPN là React không
có selector ổn định). Đổi thành phố là best-effort — không được thì đổi tay trên
cửa sổ. Phần đăng nhập Hotmail + Press-and-Hold tái dùng core/auto_login.
"""

from __future__ import annotations

import time

from . import auto_login as al
from . import nordvpn_ext
from .get_token import TokenError

# Chữ cho biết NordVPN ĐANG kết nối (nút ngắt kết nối / tạm dừng xuất hiện).
_CONNECTED_WORDS = ["disconnect", "pause", "ngắt kết nối", "connected",
                    "đã kết nối", "tạm dừng"]
# Chữ cho biết Hotmail/Microsoft CHẶN (khóa, tạm khóa, nghi ngờ…).
_BLOCKED_WORDS = ["account has been locked", "account is locked", "tài khoản đã bị khóa",
                  "temporarily suspended", "unusual activity", "bị tạm khóa",
                  "help us keep your account safe", "verify it's you"]


def _noop(_m: str) -> None:
    pass


def _ext_id(context, timeout: float = 15.0) -> str:
    """Lấy ID extension NordVPN từ service worker đang chạy."""
    end = time.time() + timeout
    while time.time() < end:
        for sw in context.service_workers:
            if sw.url.startswith("chrome-extension://"):
                return sw.url.split("/")[2]
        try:
            context.wait_for_event("serviceworker", timeout=2000)
        except Exception:
            time.sleep(0.5)
    # Dự phòng: dò qua background pages (bản MV2) hoặc trang bất kỳ.
    for pg in context.pages:
        if pg.url.startswith("chrome-extension://"):
            return pg.url.split("/")[2]
    return ""


def _page_text(page) -> str:
    try:
        return (page.inner_text("body") or "").lower()
    except Exception:
        return ""


def _is_connected(page) -> bool:
    txt = _page_text(page)
    return any(w in txt for w in _CONNECTED_WORDS)


def _open_popup(context, ext_id: str):
    """Mở trang popup của extension (index.html) và trả page."""
    page = context.new_page()
    page.goto(f"chrome-extension://{ext_id}/index.html",
              wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    return page


def _wait_user_nord_ready(context, log, known_id: str = "",
                          timeout: float = 900) -> str:
    """CHỜ người dùng tự đăng nhập NordVPN + bấm Kết nối trong cửa sổ.

    Tool KHÔNG điền user/pass. Phát hiện extension bằng cách MỞ THẲNG popup
    chrome-extension://<id>/index.html (đánh thức service worker MV3 lười),
    rồi chờ NordVPN báo "đã kết nối". Trả ext_id nếu kết nối, "" nếu hết giờ.
    """
    end = time.time() + timeout
    eid = known_id or nordvpn_ext.CHROME_EXT_ID
    said_install = said_login = False
    popup = None
    while time.time() < end:
        # Mở/làm mới popup extension. Lỗi goto -> extension chưa nạp.
        try:
            if popup is None or popup.is_closed():
                popup = context.new_page()
            popup.goto(f"chrome-extension://{eid}/index.html",
                       wait_until="domcontentloaded", timeout=8000)
            present = True
        except Exception:
            present = False
        if not present:
            # Dự phòng: dò ID từ service worker đang chạy (nếu ID khác).
            disc = _ext_id(context, timeout=2)
            if disc and disc != eid:
                eid = disc
                continue
            if not said_install:
                log("⚠ Chưa nạp được extension NordVPN. KHÔNG cài qua Chrome Web "
                    "Store (cửa sổ do tool điều khiển bị chặn 'Installation is not "
                    "enabled'). Cách đúng: mở trực tiếp "
                    "Profile\\GoogleChromePortable\\GoogleChromePortable.exe, cài "
                    "NordVPN + đăng nhập 1 lần, rồi chạy lại. "
                    f"Đang chờ (tối đa {int(timeout/60)} phút)…")
                said_install = True
            time.sleep(3)
            continue
        if not said_login:
            log("👉 Hãy ĐĂNG NHẬP NordVPN trong cửa sổ rồi bấm KẾT NỐI. "
                "Tool sẽ tự chạy ngay khi NordVPN đã kết nối…")
            said_login = True
        try:
            if _is_connected(popup):
                log("✅ NordVPN đã kết nối — bắt đầu mở khóa.")
                return eid
        except Exception:
            pass
        time.sleep(2)
    log("⏳ Hết thời gian chờ NordVPN kết nối.")
    return ""


def _wait_connected(context, ext_id: str, log, timeout: float = 120) -> bool:
    """Chờ NordVPN báo đã kết nối lại (dùng sau khi đổi thành phố)."""
    end = time.time() + timeout
    warned = False
    while time.time() < end:
        popup = _open_popup(context, ext_id)
        if _is_connected(popup):
            try:
                popup.close()
            except Exception:
                pass
            log("NordVPN đã kết nối.")
            return True
        popup.close()
        if not warned:
            log("Chờ NordVPN kết nối — nếu cần, bấm kết nối trên cửa sổ…")
            warned = True
        time.sleep(4)
    return False


def _nord_connect_city(context, ext_id: str, country: str, city: str, log) -> None:
    """Best-effort: đổi sang thành phố/quốc gia để lấy IP mới."""
    want = city or country
    if not want:
        return
    popup = _open_popup(context, ext_id)
    try:
        # Mở ô tìm kiếm (icon kính lúp) rồi gõ tên thành phố/quốc gia, Enter.
        al._click_by_text(popup, wants=["search", "tìm"]) or None
        popup.wait_for_timeout(500)
        box = None
        for sel in ['input[type="search"]', 'input[placeholder*="earch"]',
                    'input[placeholder*="ìm"]', 'input[type="text"]']:
            try:
                loc = popup.locator(sel).first
                if loc.is_visible():
                    loc.fill(want)
                    box = loc
                    break
            except Exception:
                continue
        if box is not None:
            popup.wait_for_timeout(1200)
            try:
                box.press("Enter")
            except Exception:
                pass
            popup.wait_for_timeout(500)
            al._click_by_text(popup, wants=[want.lower()])
        else:
            al._click_by_text(popup, wants=[want.lower()])
        popup.wait_for_timeout(2500)
        log(f"Đổi NordVPN sang: {want}")
    except Exception as e:
        log(f"Đổi thành phố NordVPN chưa chắc thành công ({e}).")
    finally:
        try:
            popup.close()
        except Exception:
            pass
    _wait_connected(context, ext_id, log, timeout=60)


def _solve_hotmail(context, email: str, password: str, log,
                   hold_seconds: float = 11.0, timeout: float = 160) -> tuple[bool, int]:
    """Đăng nhập Hotmail + giải Press-and-Hold trên 1 tab mới. Trả (ok, số_lượt)."""
    page = context.new_page()
    rounds = 0
    solved = False
    try:
        page.goto("https://login.live.com/", wait_until="domcontentloaded")
        filled_email = filled_pass = False
        clear_since = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            # Microsoft chặn (khóa/nghi ngờ) -> coi như bị chặn, dừng sớm.
            txt = _page_text(page)
            if any(w in txt for w in _BLOCKED_WORDS) and not al._find_press_hold(page)[1]:
                # vẫn có thể là màn press-hold -> chỉ chặn khi không thấy nút giữ
                if filled_pass:
                    log("Microsoft chặn/nghi ngờ — cần đổi IP thử lại.")
                    break

            fr, el = al._find_press_hold(page)
            if el is not None:
                rounds += 1
                clear_since = None
                log(f"Nhấn & Giữ (lượt {rounds})…")
                if al._do_press_hold(page, el, hold_seconds, log):
                    solved = True
                    page.wait_for_timeout(2500)
                else:
                    page.wait_for_timeout(1500)
                continue

            et = al._text_of(page, al.SEL_ERR_USER)
            if et:
                log(f"Email lỗi: {et}")
                break
            pt = al._text_of(page, al.SEL_ERR_PASS)
            if pt:
                log(f"Sai mật khẩu: {pt}")
                break

            if not filled_email and not al._any_visible(page, al.PASS_SELS):
                if al._loc_fill(page, al.EMAIL_SELS, email):
                    filled_email = True
                    page.wait_for_timeout(500)
                    al._loc_click(page, al.SUBMIT_SELS)
                    page.wait_for_timeout(1500)
                    continue

            if filled_email and not filled_pass and not al._any_visible(page, al.PASS_SELS):
                if al._switch_to_password(page, log):
                    page.wait_for_timeout(1200)
                    continue

            if not filled_pass and password and al._any_visible(page, al.PASS_SELS):
                if al._loc_fill(page, al.PASS_SELS, password):
                    filled_pass = True
                    page.wait_for_timeout(500)
                    al._loc_click(page, al.SUBMIT_SELS)
                    page.wait_for_timeout(1500)
                    continue

            if filled_pass:
                skip = al._visible(page, al.SEL_SKIP)
                if skip:
                    skip.click()
                    page.wait_for_timeout(1000)
                    continue

            url = (page.url or "").lower()
            if any(h.lower() in url for h in al.UNLOCK_DONE_HOSTS):
                if clear_since is None:
                    clear_since = time.time()
                elif time.time() - clear_since >= 4:
                    solved = True
                    break
            page.wait_for_timeout(800)
    except Exception as e:
        log(f"Lỗi khi mở khóa {email}: {e}")
    finally:
        try:
            page.close()
        except Exception:
            pass
    return solved, rounds


def run_session(accounts, on_status=None, on_log=None, should_stop=None,
                max_ip_per_acc: int = 3):
    """Chạy phiên mở khóa dùng chung cho danh sách acc.

    accounts: list đối tượng có .email, .password (và tùy chọn .uid).
    on_status(acc, ok, note): báo kết quả từng acc.
    on_log(msg): log tiến trình.
    should_stop(): trả True để dừng sớm.
    """
    log = on_log or _noop
    status = on_status or (lambda *a: None)
    stop = should_stop or (lambda: False)

    if not al.is_available():
        raise TokenError("Chưa cài playwright.")
    # Ưu tiên Chrome THẬT (Chrome Portable trong Profile/) để qua Cloudflare khi
    # đăng nhập NordVPN; không có thì dùng chromium_126 kèm extension giải nén.
    chrome = nordvpn_ext.chrome_exe()
    ext = nordvpn_ext.ext_dir()
    if chrome:
        exe = chrome
        log(f"Dùng Chrome thật (Portable): {chrome}")
    else:
        exe = al.chromium_path()
        if not exe:
            raise TokenError("Thiếu chromium_126 và chưa có Chrome Portable trong Profile/.")
        if not ext:
            raise TokenError("Chưa có extension NordVPN (vào Cài đặt để tải) "
                             "và cũng chưa có Chrome Portable trong Profile/.")
        log("Dùng chromium_126 + extension giải nén (có thể bị Cloudflare chặn khi "
            "đăng nhập NordVPN — nên bỏ Chrome Portable vào Profile/).")

    s = nordvpn_ext.settings()
    recycle = nordvpn_ext.recycle_count()
    country = s["country"]
    city = s["city"]

    from playwright.sync_api import sync_playwright

    def _launch(p):
        profile = nordvpn_ext.shared_profile()
        # Giảm dấu hiệu tự động hóa để qua Cloudflare dễ hơn.
        args = ["--no-first-run", "--no-default-browser-check",
                "--disable-blink-features=AutomationControlled"]
        # Nếu profile đã có sẵn NordVPN (chép từ Chrome Portable) thì dùng extension
        # trong profile; ngược lại nạp extension giải nén.
        if ext and not nordvpn_ext.profile_has_nordvpn():
            nordvpn_ext.ensure_manifest_key(log)   # chèn key -> giữ ID chính thức
            args += [f"--load-extension={ext}", f"--disable-extensions-except={ext}"]
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=profile, executable_path=exe, headless=False, args=args,
            ignore_default_args=["--disable-extensions",
                                 "--enable-automation"])
        # ID chính thức: unpacked đã chèn key, hoặc profile có sẵn bản Web Store.
        eid = _ext_id(ctx, timeout=3) or nordvpn_ext.CHROME_EXT_ID
        return ctx, eid

    processed = 0
    with sync_playwright() as p:
        context, ext_id = _launch(p)
        try:
            ext_id = _wait_user_nord_ready(context, log, known_id=ext_id)
            if not ext_id:
                log("Bỏ qua: NordVPN chưa kết nối.")
                return processed
            for acc in accounts:
                if stop():
                    log("Đã dừng theo yêu cầu.")
                    break
                # Làm mới profile sau mỗi N acc.
                if processed and processed % recycle == 0:
                    log(f"Đã chạy {processed} acc — làm mới profile dùng chung…")
                    try:
                        context.close()
                    except Exception:
                        pass
                    nordvpn_ext.delete_shared_profile()
                    context, ext_id = _launch(p)
                    ext_id = _wait_user_nord_ready(context, log, known_id=ext_id)
                    if not ext_id:
                        log("Dừng: NordVPN chưa kết nối sau khi làm mới profile.")
                        break

                ok = False
                note = ""
                for attempt in range(1, max_ip_per_acc + 1):
                    if stop():
                        break
                    # Đổi IP (thành phố mới) + xóa cookie Microsoft cho phiên sạch.
                    if ext_id:
                        city = nordvpn_ext.next_city(country, city)
                        _nord_connect_city(context, ext_id, country, city, log)
                    try:
                        context.clear_cookies()
                    except Exception:
                        pass
                    log(f"[{acc.email}] Thử mở khóa (IP lần {attempt})…")
                    solved, rounds = _solve_hotmail(context, acc.email, acc.password, log)
                    if solved:
                        ok = True
                        note = f"Đã mở khóa ({rounds} lượt giữ, IP lần {attempt})."
                        break
                    note = f"Chưa qua sau {attempt} IP."
                status(acc, ok, note)
                processed += 1
        finally:
            try:
                context.close()
            except Exception:
                pass
    return processed
