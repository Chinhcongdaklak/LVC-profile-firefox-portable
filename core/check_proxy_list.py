"""Check LIST PROXY live / die (tab "🌐 Check proxy") — thuần, không giao diện.

Mỗi dòng một proxy, cùng định dạng ô proxy của acc (``host:port``, ``host:port:user:pass``,
``scheme://user:pass@host:port``…). Check = đi ra Internet THẬT qua proxy (``proxy_relay.test_proxy``)
nên "Live" nghĩa là dùng được, không chỉ là cổng đang mở. Chạy song song theo số luồng người dùng chọn.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Optional

from . import proxy as proxy_module

LUONG_MAC_DINH = 10
LUONG_TOI_DA = 100
LIVE, DIE, SAI = "Live", "Die", "Sai định dạng"
#: Nhà cung cấp trả 429 Too Many Requests: proxy CHƯA CHẾT, chỉ là đang bị bóp số lượt gọi (29/11:
#: cụm 51.79.228.210 — 50 cổng chung MỘT tài khoản, check 10 luồng là dính). Không được báo "Die".
GIOI_HAN = "Bị giới hạn"
#: Mỗi lần thử một đích tối đa bấy nhiêu giây. Đích đầu mà hết giờ thì DỪNG, không thử tiếp hai đích
#: còn lại (trước: 3 đích x 12 giây = 38 giây cho MỘT proxy chết).
TIMEOUT_MAC_DINH = 8.0
#: Số proxy CÙNG MỘT máy chủ được check cùng lúc (cùng nhà cung cấp -> cùng hạn mức).
CUNG_HOST_TOI_DA = 2
#: Dính 429 thì nghỉ rồi thử lại bấy nhiêu lần.
THU_LAI_429 = 2
NGHI_429_GIAY = 4.0

_TACH = re.compile(r"[,;\s]+")
_IP_RE = re.compile(r"IP ra ngoài:\s*([0-9a-fA-F:.]+)")


def kep_luong(so) -> int:
    """Số luồng hợp lệ (1..100); gõ bậy -> mặc định 10."""
    try:
        n = int(str(so).strip())
    except (TypeError, ValueError):
        return LUONG_MAC_DINH
    return max(1, min(LUONG_TOI_DA, n)) if n > 0 else LUONG_MAC_DINH


def tach_list(text: str) -> list:
    """Văn bản -> danh sách dòng proxy: bỏ dòng trống, bỏ dòng ``#`` ghi chú, bỏ TRÙNG (giữ thứ tự).

    Một dòng có thể chứa NHIỀU proxy cách nhau dấu phẩy / chấm phẩy / khoảng trắng.
    """
    ra, thay = [], set()
    for dong in str(text or "").splitlines():
        if dong.strip().startswith("#"):
            continue
        # Nguoi dung hay dan nhieu proxy tren MOT dong, cach nhau dau phay / khoang trang.
        for d in _TACH.split(dong):
            ra_them(d.strip(), ra, thay)
    return ra


def ra_them(d: str, ra: list, thay: set) -> None:
    if d:
        khoa = d.lower()
        if khoa not in thay:
            thay.add(khoa)
            ra.append(d)


def ip_ra(detail: str) -> str:
    m = _IP_RE.search(detail or "")
    return m.group(1).strip() if m else ""


TRACE_URL = "https://www.cloudflare.com/cdn-cgi/trace"


def _qua_cloudflare(px, timeout: float) -> tuple:
    """Đi HTTPS thật qua proxy tới Cloudflare, đọc IP ra. Trả ``(ok, mô_tả)``; không ném.

    Đây là phép thử CHÍNH (29/11): cụm 51.79.228.210 vào Facebook bình thường nhưng ba trang "xem IP"
    kiểu cũ (icanhazip…) trả 429 -> tool báo Die oan. HTTPS qua CONNECT cũng đúng kiểu Facebook dùng.
    """
    import requests

    from . import proxy_acc
    try:
        r = requests.get(TRACE_URL, proxies=proxy_acc.proxies(px), timeout=timeout,
                         headers={"User-Agent": "Mozilla/5.0"})
    except Exception as exc:  # noqa: BLE001
        chu = str(exc)
        if px.password:
            chu = chu.replace(px.password, "***")
        if "407" in chu:
            return False, "407 — sai user/mật khẩu proxy"
        if "timed out" in chu.lower() or "timeout" in type(exc).__name__.lower():
            return False, "timed out"
        return False, f"{type(exc).__name__}: {chu[-110:]}"
    if r.status_code != 200:
        return False, f"Proxy trả về: HTTP {r.status_code}"
    ip = re.search(r"^ip=(\S+)", r.text, re.M)
    loc = re.search(r"^loc=(\S+)", r.text, re.M)
    if not ip:
        return False, "không đọc được IP ra"
    return True, f"Proxy hoạt động. IP ra ngoài: {ip.group(1)}" + (f" ({loc.group(1)})" if loc else "")


def test_nhanh(px, timeout: float = TIMEOUT_MAC_DINH) -> tuple:
    """Check MỘT proxy: HTTPS tới Cloudflare trước; hỏng thì mới hỏi một trang "xem IP" kiểu cũ.

    Dừng sớm khi đã rõ lý do (407 sai mật khẩu, hết giờ, không kết nối được) — thử thêm chỉ tốn giờ.
    """
    kq = _qua_cloudflare(px, timeout)
    chu = str(kq[1]).lower()
    if kq[0] or "407" in chu or "timed out" in chu:
        return kq
    from . import proxy_relay as R
    for host, path in R.IP_CHECK_TARGETS[:1]:
        cu = R._probe(px, host, path, timeout)
        if cu[0]:
            return cu
    return kq


def la_gioi_han(chi_tiet: str) -> bool:
    chu = str(chi_tiet or "").lower()
    return " 429" in chu or "too many requests" in chu


def check_mot(dong: str, *, test: Optional[Callable] = None, timeout: float = TIMEOUT_MAC_DINH) -> dict:
    """Check MỘT dòng. Trả ``{dong, tt, ip, ms, chi_tiet}``; không ném."""
    try:
        px = proxy_module.parse(dong)
    except Exception as exc:  # noqa: BLE001
        return {"dong": dong, "tt": SAI, "ip": "", "ms": 0, "chi_tiet": str(exc)[:120]}
    if not px.enabled:
        return {"dong": dong, "tt": SAI, "ip": "", "ms": 0, "chi_tiet": "thiếu host hoặc cổng"}
    if test is None:
        test = test_nhanh
    bat_dau = time.monotonic()
    try:
        ok, chi_tiet = test(px, timeout)
    except Exception as exc:  # noqa: BLE001
        ok, chi_tiet = False, f"lỗi: {str(exc)[:100]}"
    ms = int((time.monotonic() - bat_dau) * 1000)
    tt = LIVE if ok else (GIOI_HAN if la_gioi_han(chi_tiet) else DIE)
    return {"dong": dong, "tt": tt, "ip": ip_ra(chi_tiet) if ok else "", "host": px.host.lower(),
            "ms": ms, "chi_tiet": str(chi_tiet or "").replace("\n", " ")[:200]}


def check_nhieu(dongs, *, so_luong=LUONG_MAC_DINH, on_row: Optional[Callable] = None,
                nen_dung: Optional[Callable] = None, test: Optional[Callable] = None,
                timeout: float = TIMEOUT_MAC_DINH, nghi_429: float = NGHI_429_GIAY) -> list:
    """Check NHIỀU proxy song song. ``on_row(i, ket_qua)`` gọi ngay khi xong từng dòng (luồng nền).

    ``nen_dung()`` trả True -> các dòng CHƯA bắt đầu bị bỏ (kết quả ``None``); dòng đang chạy chạy nốt.
    Trả danh sách kết quả theo đúng thứ tự vào.
    """
    dongs = list(dongs)
    ket = [None] * len(dongs)
    if not dongs:
        return ket

    # Cung mot may chu (= cung nha cung cap, cung han muc) chi check CUNG_HOST_TOI_DA cai mot luc;
    # so luong con lai danh cho may chu khac -> list tron nhieu cum van nhanh.
    import threading
    cong = {}
    khoa = threading.Lock()

    def cong_cua(dong):
        try:
            host = proxy_module.parse(dong).host.lower()
        except Exception:  # noqa: BLE001
            host = ""
        with khoa:
            return cong.setdefault(host, threading.Semaphore(CUNG_HOST_TOI_DA))

    def dung():
        return nen_dung is not None and nen_dung()

    def mot(i):
        if dung():
            return i, None
        with cong_cua(dongs[i]):
            if dung():
                return i, None
            r = check_mot(dongs[i], test=test, timeout=timeout)
            lan = 0
            while r["tt"] == GIOI_HAN and lan < THU_LAI_429 and not dung():
                lan += 1
                time.sleep(nghi_429 * lan)
                r = check_mot(dongs[i], test=test, timeout=timeout)
            if r["tt"] == GIOI_HAN:
                r["chi_tiet"] = ("nhà cung cấp giới hạn số lượt gọi (429) — proxy chưa chết, "
                                 "giảm luồng hoặc thử lại sau · " + r["chi_tiet"])[:200]
            return i, r

    with ThreadPoolExecutor(max_workers=min(kep_luong(so_luong), len(dongs)),
                            thread_name_prefix="check-proxy") as ex:
        for f in as_completed([ex.submit(mot, i) for i in range(len(dongs))]):
            i, r = f.result()
            ket[i] = r
            if r is not None and on_row is not None:
                on_row(i, r)
    return ket


def dem(ket) -> dict:
    co = [r for r in ket if r]
    return {"tong": len(ket), "xong": len(co),
            "live": sum(1 for r in co if r["tt"] == LIVE),
            "die": sum(1 for r in co if r["tt"] == DIE),
            "gioi_han": sum(1 for r in co if r["tt"] == GIOI_HAN),
            "sai": sum(1 for r in co if r["tt"] == SAI)}
