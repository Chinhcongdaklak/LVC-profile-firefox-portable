"""Tai AVATAR acc Facebook ve thu muc ``avatar/`` (nguoi dung 23/10).

Khi mo profile acc Facebook -> tu tai anh dai dien, ten file = <id acc>.<duoi>.

PROBE THAT (27/10): ``graph.facebook.com/{id}/picture`` kem COOKIE tra ve DUNG MOT anh mac dinh
(silhouette xam, cung md5 cho MOI acc) vi endpoint do can ACCESS TOKEN, cookie vo hieu. Avatar
THAT nam o ``og:image`` cua trang ca nhan -> lay bang DUNG duong HTTP + cookie dang dung cho ten
(``fbthongtin._get_that(/me)``). Acc chua dat avatar thi Facebook tra anh mac dinh -> KHONG luu.
KHONG mo trinh duyet.
"""

from __future__ import annotations

import hashlib
import os
from typing import Callable, Optional

#: Thu muc luu avatar (canh thu muc lam viec cua tool, giong ``data/``).
TEN_THU_MUC = "avatar"
#: Anh nho hon nguong nay (byte) coi la rong/hong -> khong luu de.
TOI_THIEU_BYTE = 500


def thu_muc() -> str:
    """Duong dan tuyet doi thu muc avatar; TU TAO neu chua co."""
    d = os.path.abspath(TEN_THU_MUC)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


def _duoi_tu_kieu(content_type: str, data: bytes) -> str:
    ct = (content_type or "").lower()
    if "png" in ct:
        return ".png"
    if "webp" in ct:
        return ".webp"
    if "gif" in ct:
        return ".gif"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".jpg"


#: Cac duoi anh thu khi tim avatar da luu.
_DUOI_ANH = (".jpg", ".png", ".webp", ".gif", ".jpeg")


def duong_dan_co_san(acc_id: str) -> str:
    """File avatar da ton tai cua acc (bat ky duoi nao), rong neu chua co. THUAN."""
    base = thu_muc()
    for duoi in _DUOI_ANH:
        p = os.path.join(base, f"{acc_id}{duoi}")
        if os.path.isfile(p):
            return p
    return ""


def co_avatar(acc_id: str) -> bool:
    """Acc da co file avatar trong thu muc avatar/ chua. Dung cho cot "Avatar" (đã tải/chưa tải)."""
    return bool(str(acc_id or "").strip()) and bool(duong_dan_co_san(str(acc_id)))


import re  # noqa: E402

#: PROBE THẬT (27/10): ``graph.facebook.com/{id}/picture`` kèm COOKIE trả về ĐÚNG MỘT ảnh mặc định
#: (cùng md5 cho MỌI acc — silhouette ``84628273``) vì endpoint đó cần ACCESS TOKEN, cookie vô hiệu.
#: Avatar THẬT nằm ở ``og:image`` của trang cá nhân (``/me`` -> ``/people/<tên>/...``), lấy bằng
#: ĐÚNG đường HTTP + cookie đang dùng cho tên (``fbthongtin``). Ảnh thật ở ``t39.30808``; acc CHƯA
#: có avatar thì Facebook trả ảnh mặc định ở ``t1.30497`` / id dưới đây -> coi như "chưa có avatar".
_MAC_DINH_DAU_HIEU = ("/t1.30497-", "84628273", "453178253_471506465671661",
                      "10354686_10150004552801856")


def _og_image(html: str) -> str:
    """URL ảnh đại diện (og:image) trong HTML trang cá nhân; rỗng nếu không thấy. THUẦN."""
    h = html or ""
    m = (re.search(r'property="og:image"[^>]+content="([^"]+)"', h)
         or re.search(r'content="([^"]+)"[^>]+property="og:image"', h)
         or re.search(r'"og:image"\s*:\s*"([^"]+)"', h))
    if not m:
        return ""
    return m.group(1).replace("&amp;", "&").replace("\\/", "/")


def la_avatar_mac_dinh(url: str) -> bool:
    """URL avatar là ảnh MẶC ĐỊNH của Facebook (acc chưa đặt avatar). THUẦN."""
    return any(x in (url or "") for x in _MAC_DINH_DAU_HIEU)


#: md5 ảnh MẶC ĐỊNH mà BẢN CŨ (graph/{id}/picture) lỡ lưu cho MỌI acc (silhouette xám 7620 byte).
#: File avatar đã lưu mà trùng md5 này -> coi như CHƯA có, tải lại avatar thật.
_MD5_MAC_DINH = {"cf7f09124027ab84dcd7685880e7da68"}


def _la_file_mac_dinh(path: str) -> bool:
    """File avatar đã lưu có phải ảnh mặc định (do bản cũ lưu nhầm) không."""
    try:
        with open(path, "rb") as fh:
            return hashlib.md5(fh.read()).hexdigest() in _MD5_MAC_DINH
    except OSError:
        return False


def url_avatar_that(cookie_text: str, *, get_html: Optional[Callable] = None,
                    proxy=None) -> tuple:
    """Lấy URL avatar THẬT từ trang cá nhân bằng cookie. Trả ``(url, la_mac_dinh, loi)``; không ném.

    ``get_html()`` tiêm cho thước, trả ``(final_url, html, status)`` y như ``fbthongtin._get_that``.
    """
    from core import fbthongtin
    if not fbthongtin.co_c_user(cookie_text):
        return "", False, "cookie chưa đăng nhập (thiếu c_user)"
    lay = get_html or (lambda: fbthongtin._get_that(fbthongtin.ME_URL, cookie_text, proxy))
    try:
        _final, html, status = lay()
    except Exception as exc:  # noqa: BLE001
        return "", False, f"lỗi mạng: {str(exc)[:60]}"
    if int(status or 0) != 200:
        return "", False, f"Facebook từ chối phiên (HTTP {status})"
    url = _og_image(html)
    if not url:
        return "", False, "không đọc được avatar (phiên có thể đã chết)"
    return url, la_avatar_mac_dinh(url), ""


def _tai_anh(url: str, cookie_text: str, proxy=None):
    """GET anh nhi phan. Tra (status, data_bytes, content_type, final_url)."""
    import requests

    from core import fbthongtin
    headers = dict(fbthongtin.HEADERS)
    headers["Cookie"] = fbthongtin.header_cookie(cookie_text)
    headers["Accept"] = "image/avif,image/webp,image/png,image/*,*/*;q=0.8"
    from . import proxy_acc
    proxies = proxy_acc.chon(proxy, cookie_text)
    r = requests.get(url, headers=headers, timeout=20, allow_redirects=True, proxies=proxies)
    return r.status_code, r.content, r.headers.get("Content-Type", ""), r.url


def tai_mot(manager, account, *, force: bool = False,
            lay_url: Optional[Callable] = None,
            lay_anh: Optional[Callable] = None,
            log: Optional[Callable[[str], None]] = None) -> dict:
    """Tai avatar THAT cho MOT acc Facebook. Tra {ok, path, detail}. KHONG nem.

    Lay URL avatar tu og:image trang ca nhan (KHONG dung graph/{id}/picture — cai do tra anh mac
    dinh cho moi acc). Da co file (va khong ``force``) -> bo qua. ``lay_url(cookie, proxy)`` tra
    ``(url, la_mac_dinh, loi)``; ``lay_anh(url, cookie, proxy)`` tra ``(status, data, ct, final)`` —
    hai hooks tiem cho thuoc."""
    noi = log or (lambda _m: None)
    acc_id = str(getattr(account, "id", "") or "")
    if not acc_id:
        return {"ok": False, "path": "", "detail": "acc không có id"}
    san = duong_dan_co_san(acc_id)
    if san and not force:
        if _la_file_mac_dinh(san):            # bản cũ lưu nhầm ảnh mặc định -> tải lại avatar thật
            try:
                os.remove(san)
            except OSError:
                pass
            san = ""
        else:
            return {"ok": True, "path": san, "detail": "đã có avatar"}
    try:
        from core.modun.check_tuong import cookie_cua_acc
        cookie = cookie_cua_acc(manager, account)
    except Exception:  # noqa: BLE001
        cookie = getattr(account, "cookie", "") or ""
    proxy = account.get_proxy() if hasattr(account, "get_proxy") else None
    lay_u = lay_url or (lambda ck, px: url_avatar_that(ck, proxy=px))
    url, la_md, loi = lay_u(cookie, proxy)
    if loi:
        noi(f"[{acc_id}] không lấy được avatar: {loi}")
        return {"ok": False, "path": "", "detail": loi}
    if la_md or not url:
        return {"ok": False, "path": "", "detail": "acc chưa có avatar (Facebook trả ảnh mặc định)"}
    tai = lay_anh or _tai_anh
    try:
        status, data, ct, _final = tai(url, cookie, proxy)
    except Exception as exc:  # noqa: BLE001
        noi(f"[{acc_id}] tải avatar lỗi: {str(exc)[:60]}")
        return {"ok": False, "path": "", "detail": f"lỗi mạng: {str(exc)[:60]}"}
    if status != 200 or not data or len(data) < TOI_THIEU_BYTE:
        return {"ok": False, "path": "",
                "detail": f"không tải được avatar (HTTP {status}, {len(data or b'')} byte)"}
    path = os.path.join(thu_muc(), f"{acc_id}{_duoi_tu_kieu(ct, data)}")
    try:
        if san and os.path.abspath(san) != os.path.abspath(path):
            os.remove(san)                       # doi duoi -> xoa ban cu
    except OSError:
        pass
    try:
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError as exc:
        return {"ok": False, "path": "", "detail": f"ghi file lỗi: {exc}"}
    noi(f"[{acc_id}] đã tải avatar ({len(data)//1024 or 1} KB) -> {os.path.basename(path)}")
    return {"ok": True, "path": path, "detail": "đã tải avatar"}


def tai_nhieu(manager, accounts, *, force: bool = False, workers: int = 4,
              lay_url: Optional[Callable] = None, lay_anh: Optional[Callable] = None,
              log: Optional[Callable[[str], None]] = None) -> dict:
    """Tai avatar NHIEU acc (song song). Tra {ok: so tai duoc, tong}."""
    from concurrent.futures import ThreadPoolExecutor
    accs = [a for a in accounts if getattr(a, "id", "")]
    if not accs:
        return {"ok": 0, "tong": 0}
    n = max(1, min(int(workers or 1), len(accs)))
    dem = {"ok": 0}
    with ThreadPoolExecutor(max_workers=n) as ex:
        for r in ex.map(lambda a: tai_mot(manager, a, force=force, lay_url=lay_url,
                                          lay_anh=lay_anh, log=log), accs):
            if r.get("ok"):
                dem["ok"] += 1
    return {"ok": dem["ok"], "tong": len(accs)}
