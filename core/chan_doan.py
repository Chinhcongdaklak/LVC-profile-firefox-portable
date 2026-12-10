"""Chan doan "trinh duyet trang / khong vao duoc" cho MOT acc, chay tren CHINH may dang dung tool.

Cung mot proxy may nay vao duoc, may kia trang trang (22/11) -> khong the doan tu xa. Ham nay kiem
tung khau theo dung thu tu ma Firefox di qua, roi ket luan khau nao hong:

  1. ban tool              2. acc co proxy khong        3. ket noi TCP toi proxy
  4. HTTP qua proxy (user/pass, IP ra ngoai)            5. HTTPS facebook.com qua proxy
  6. IP that cua may (de bao nha cung cap proxy mo)     7. cau hinh trong profile (mozilla.cfg
     co dung proxy + ban seed moi) va nhat ky nap mat khau proxy-autoconfig.log

Cac ham mang TIEM duoc (tcp/http/https/ip_may) de thuoc chay khong can mang.
"""

from __future__ import annotations

import os
import socket
import time
import urllib.parse

from core import phien_ban
from core.proxy_relay import test_proxy

OK, LOI, CANH_BAO, TIN = "ok", "loi", "canh_bao", "tin"
DAU = {OK: "✅", LOI: "❌", CANH_BAO: "⚠", TIN: "•"}

#: Dau hieu ban seed mat khau proxy MOI (21/11): nap them login realm = origin moz-proxy://host:port.
DAU_SEED_MOI = "REALMS.concat([ORIGIN])"
FB_URL = "https://www.facebook.com/"
IP_URL = "https://api.ipify.org"


def _tcp(host: str, port: int, timeout: float = 8.0) -> tuple[bool, str]:
    bat_dau = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError as exc:
        return False, str(exc)
    return True, f"{(time.monotonic() - bat_dau) * 1000:.0f} ms"


def url_proxy(proxy) -> str:
    """URL proxy cho requests; user/pass phai quote (mat khau co '#' lam requests nem loi)."""
    sch = "socks5h" if getattr(proxy, "is_socks", False) else "http"
    auth = ""
    if proxy.username or proxy.password:
        auth = (urllib.parse.quote(proxy.username or "", safe="") + ":"
                + urllib.parse.quote(proxy.password or "", safe="") + "@")
    return f"{sch}://{auth}{proxy.host}:{proxy.port}"


def _https(proxy, url: str = FB_URL, timeout: float = 25.0) -> tuple[int, str]:
    import requests
    u = url_proxy(proxy)
    try:
        r = requests.get(url, proxies={"http": u, "https": u}, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)[:220]
    return r.status_code, f"{len(r.content)} byte"


def _ip_may(timeout: float = 8.0) -> str:
    import requests
    try:
        return requests.get(IP_URL, timeout=timeout).text.strip()[:60]
    except Exception:  # noqa: BLE001
        return ""


def doc_cau_hinh(app_dir: str, profile_dir: str) -> dict:
    """Doc mozilla.cfg + proxy-autoconfig.log + ban Firefox trong profile (khong mo gi)."""
    kq = {"cfg": "", "cfg_host": "", "cfg_port": "", "seed_moi": False, "log": [], "log_luc": "",
          "firefox": ""}
    for ff in ("Firefox64", "Firefox"):
        thu_muc = os.path.join(app_dir, "App", ff)
        cfg = os.path.join(thu_muc, "mozilla.cfg")
        if os.path.isfile(cfg):
            kq["cfg"] = cfg
            try:
                text = open(cfg, encoding="utf-8", errors="replace").read()
            except OSError:
                text = ""
            for dong in text.splitlines():
                s = dong.strip()
                if s.startswith("var PROXY_HOST"):
                    kq["cfg_host"] = s.split("=", 1)[1].strip(' ;"')
                elif s.startswith("var PROXY_PORT"):
                    kq["cfg_port"] = s.split("=", 1)[1].strip(" ;")
            kq["seed_moi"] = DAU_SEED_MOI in text
        ini = os.path.join(thu_muc, "application.ini")
        if os.path.isfile(ini) and not kq["firefox"]:
            try:
                for dong in open(ini, encoding="utf-8", errors="replace"):
                    if dong.startswith("Version="):
                        kq["firefox"] = dong.split("=", 1)[1].strip()
                        break
            except OSError:
                pass
        if kq["cfg"]:
            break
    log = os.path.join(profile_dir, "proxy-autoconfig.log")
    if os.path.isfile(log):
        try:
            kq["log"] = [d.rstrip() for d in open(log, encoding="utf-8", errors="replace")
                         if d.strip()][-8:]
            kq["log_luc"] = time.strftime("%d/%m %H:%M", time.localtime(os.path.getmtime(log)))
        except OSError:
            pass
    return kq


def ket_luan(b: dict) -> list[str]:
    """Tu ket qua tung buoc -> cau ket luan + cach xu ly (THUAN, thuoc goi thang)."""
    if not b.get("co_proxy"):
        return ["Acc CHƯA gán proxy -> trang trắng không phải do proxy. Kiểm tra mạng máy này "
                "(mở facebook.com bằng trình duyệt thường xem có vào không)."]
    ip = b.get("ip_may") or "(không đọc được)"
    if not b.get("tcp_ok"):
        return ["Máy này KHÔNG KẾT NỐI ĐƯỢC tới proxy (cổng bị chặn hoặc proxy đã chết).",
                "-> Kiểm tra tường lửa / phần mềm diệt virus / mạng công ty của máy này; "
                "hoặc hỏi bên bán proxy proxy còn sống không."]
    http = b.get("http_chi_tiet") or ""
    if not b.get("http_ok") and "407" in http:
        return [f"Proxy TỪ CHỐI user/pass khi gọi TỪ MÁY NÀY (IP máy: {ip}).",
                "-> Nếu máy khác cùng proxy vẫn vào được: bên bán proxy đang CHẶN IP máy này hoặc "
                "giới hạn số máy dùng cùng lúc. Gửi IP trên cho họ để mở; tắt Firefox dùng proxy này ở "
                "máy kia rồi thử lại.",
                "-> Nếu không máy nào vào được: user/pass proxy sai, sửa lại proxy của acc."]
    if not b.get("http_ok"):
        return ["Kết nối được tới proxy nhưng proxy KHÔNG ra được Internet: " + http,
                "-> Proxy lỗi / hết hạn, hoặc bên bán proxy chặn máy này (IP máy: " + ip + ")."]
    if not b.get("fb_ok"):
        return ["Proxy chạy nhưng KHÔNG vào được facebook.com qua proxy: " + (b.get("fb_chi_tiet") or ""),
                "-> Proxy chặn Facebook/HTTPS, hoặc IP proxy bị Facebook chặn. Đổi proxy khác."]
    out = []
    if not b.get("cfg"):
        out.append("Profile CHƯA được tool cấu hình (chưa có mozilla.cfg) -> mở profile bằng tool một lần.")
    else:
        if b.get("cfg_lech"):
            out.append("Cấu hình proxy trong profile KHÁC proxy của acc (đổi proxy mà chưa mở lại "
                       "trình duyệt) -> ĐÓNG trình duyệt acc rồi mở lại bằng tool.")
        if not b.get("seed_moi"):
            out.append("Profile đang dùng cách nạp mật khẩu proxy CŨ (trước bản sửa 21/11) -> "
                       "CẬP NHẬT tool lên bản mới nhất, đóng rồi mở lại trình duyệt acc.")
        if not b.get("log_co_login"):
            out.append("Nhật ký proxy-autoconfig.log không có dòng nạp mật khẩu proxy -> Firefox không "
                       "biết user/pass. Đóng hết trình duyệt acc, mở lại bằng tool rồi chẩn đoán lại.")
    if out:
        return out
    return ["Proxy, mạng và cấu hình trên máy này đều ỔN (Python vào được Facebook qua proxy).",
            "-> Đóng hẳn trình duyệt acc rồi mở lại. Vẫn trắng thì bấm Copy báo cáo này gửi lại để xem tiếp."]


def chan_doan(manager, account, *, tcp=None, http=None, https=None, ip_may=None) -> dict:
    """Chay du cac buoc cho MOT acc. Tra {"buoc": [(ten, trang_thai, chi_tiet)], "ket_luan": [...],
    "bao_cao": str}. Khong mo trinh duyet, khong sua gi."""
    tcp = tcp or _tcp
    http = http or test_proxy
    https = https or _https
    ip_may = ip_may or _ip_may
    buoc: list = []
    b: dict = {}

    buoc.append(("Bản tool", TIN, f"{phien_ban.PHIEN_BAN}"))
    try:
        p = account.get_proxy()
    except Exception:  # noqa: BLE001
        p = None
    b["co_proxy"] = bool(p and p.enabled)
    if b["co_proxy"]:
        co_auth = "có user/pass" if (p.username or p.password) else "không user/pass"
        buoc.append(("Proxy của acc", OK, f"{p.scheme}://{p.host}:{p.port} ({co_auth})"))
    else:
        buoc.append(("Proxy của acc", CANH_BAO, "chưa gán proxy"))

    b["ip_may"] = ip_may()
    buoc.append(("IP thật của máy này", TIN, b["ip_may"] or "không đọc được (máy có mạng không?)"))

    if b["co_proxy"]:
        ok, chi_tiet = tcp(p.host, int(p.port))
        b["tcp_ok"] = ok
        buoc.append(("Kết nối tới proxy", OK if ok else LOI, chi_tiet))
        if ok:
            ok, chi_tiet = http(p)
            b["http_ok"], b["http_chi_tiet"] = ok, chi_tiet
            buoc.append(("Đi Internet qua proxy", OK if ok else LOI, chi_tiet))
            if ok:
                ma, chi_tiet = https(p)
                # Facebook TRA LOI bat ky ma nao = duong qua proxy toi Facebook da thong (ma 4xx la do
                # header cua phep thu, trinh duyet that van vao duoc); 0 = khong toi duoc.
                b["fb_ok"] = ma > 0
                b["fb_chi_tiet"] = f"HTTP {ma} — {chi_tiet}" if ma else chi_tiet
                buoc.append(("Vào facebook.com qua proxy", OK if b["fb_ok"] else LOI, b["fb_chi_tiet"]))

    app_dir = manager.app_dir(account)
    cfg = doc_cau_hinh(app_dir, manager.profile_dir(account))
    b["cfg"] = cfg["cfg"]
    b["seed_moi"] = cfg["seed_moi"]
    b["log_co_login"] = any("login" in d for d in cfg["log"])
    if b["co_proxy"] and cfg["cfg"]:
        b["cfg_lech"] = (cfg["cfg_host"].lower() != (p.host or "").strip().lower()
                         or str(cfg["cfg_port"]) != str(p.port))
    try:
        dang_mo = bool(manager.is_running(account))
    except Exception:  # noqa: BLE001
        dang_mo = False
    buoc.append(("Firefox của acc", TIN, (cfg["firefox"] or "?") + (" · đang mở" if dang_mo else " · đang tắt")))
    if not cfg["cfg"]:
        buoc.append(("Cấu hình trong profile", CANH_BAO, "chưa có mozilla.cfg (profile chưa mở qua tool)"))
    else:
        tt_cfg = LOI if b.get("cfg_lech") or not b["seed_moi"] else OK
        buoc.append(("Cấu hình trong profile", tt_cfg,
                     f"proxy {cfg['cfg_host'] or '(không có)'}:{cfg['cfg_port'] or '-'} · "
                     + ("nạp mật khẩu kiểu MỚI" if b["seed_moi"] else "nạp mật khẩu kiểu CŨ")))
    if cfg["log"]:
        buoc.append(("Nhật ký nạp mật khẩu proxy", OK if b["log_co_login"] else CANH_BAO,
                     f"lần ghi cuối {cfg['log_luc']}\n      " + "\n      ".join(cfg["log"])))
    elif b["co_proxy"]:
        buoc.append(("Nhật ký nạp mật khẩu proxy", CANH_BAO, "chưa có (trình duyệt chưa mở lần nào với cấu hình này)"))

    kl = ket_luan(b)
    dong = [f"CHẨN ĐOÁN acc {account.id} — {time.strftime('%d/%m/%Y %H:%M:%S')}", ""]
    for ten, trang, chi in buoc:
        dong.append(f"{DAU[trang]} {ten}: {chi}")
    dong += ["", "KẾT LUẬN:"] + [f"  {x}" for x in kl]
    return {"buoc": buoc, "ket_luan": kl, "bao_cao": "\n".join(dong), "b": b}
