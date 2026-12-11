"""PROXY THEO ACC -- MOT nguon cho moi request HTTP dung cookie / token cua mot acc Facebook.

Quy tac (nguoi dung chot 25/11): da dung phien cua acc (cookie, token, mat khau) thi BAT BUOC di qua
proxy cua CHINH acc do, khong bao gio di bang IP may. Trinh duyet thi autoconfig da khoa proxy
(network.proxy.failover_direct=false). Module nay lo phan con lai: cac lenh goi bang Python.

- ``dat_kho(store...)``: App goi mot lan luc mo -> tra acc theo UID trong cookie (``c_user``).
- ``theo_cookie(cookie)``: tham so ``proxies`` cua ``requests`` cho cookie do (tu tim acc).
- ``cua_acc(account)`` / ``proxies(proxy)``: khi nguoi goi da biet acc / proxy.
- ``url(proxy)``: 'http://user:pass@host:port' / 'socks5h://...' cho yt-dlp, urllib.
Thuan (chi doc thuoc tinh), khong goi mang.
"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import quote

_KHO: list = []          # cac kho acc (AccountStore) de tra acc theo UID
_DANG_KY: dict = {}      # uid -> account, dang ky tay (noi khong co kho)
_C_USER_HDR = re.compile(r"c_user=(\d+)")


def dat_kho(*stores) -> None:
    """Dat cac kho acc dung de tra proxy theo UID. Goi lai = thay danh sach."""
    _KHO[:] = [s for s in stores if s is not None]


def dang_ky(account, cookie=None) -> None:
    """Nho acc nay: theo id, theo c_user trong cookie luu + cookie TUOI vua doc tu profile, theo token."""
    if account is None:
        return
    aid = str(getattr(account, "id", "") or "").strip()
    if aid:
        _DANG_KY[aid] = account
    for ck in (getattr(account, "cookie", "") or "", cookie or ""):
        uid = uid_cua(ck)
        if uid:
            _DANG_KY[uid] = account
    tok = str((getattr(account, "extra", None) or {}).get("token") or "").strip()
    if tok:
        _DANG_KY["tok:" + tok] = account


def uid_cua(cookie_text) -> str:
    """UID (c_user) trong chuoi cookie -- nhan ca dang header lan JSON Cookie-Editor."""
    s = str(cookie_text or "")
    m = _C_USER_HDR.search(s)
    if m:
        return m.group(1)
    m = re.search(r"\"name\"\s*:\s*\"c_user\"[^}]*?\"value\"\s*:\s*\"(\d+)\"", s)
    if m:
        return m.group(1)
    m = re.search(r"\"value\"\s*:\s*\"(\d+)\"[^}]*?\"name\"\s*:\s*\"c_user\"", s)
    return m.group(1) if m else ""


def _cac_acc():
    for kho in _KHO:
        ds = getattr(kho, "accounts", None)
        if callable(ds):
            ds = ds()
        if ds is None and hasattr(kho, "all"):
            ds = kho.all()
        for a in ds or []:
            yield a


def acc_theo_uid(uid: str):
    """Acc co id = uid, hoac cookie luu cua no mang c_user = uid. Khong thay -> None."""
    uid = str(uid or "").strip()
    if not uid:
        return None
    for kho in _KHO:
        try:
            a = kho.get(uid)
        except Exception:  # noqa: BLE001
            a = None
        if a is not None:
            return a
    for a in _cac_acc():
        if uid_cua(getattr(a, "cookie", "") or "") == uid:
            return a
    return _DANG_KY.get(uid)


def url(proxy) -> str:
    """URL proxy day du (ten/mat khau da ma hoa -- mat khau that co '#'). Khong proxy -> ''.

    SOCKS dung socks5h/socks4a de PROXY phan giai ten mien (khong lo DNS ra mang that).
    """
    if proxy is None or not getattr(proxy, "enabled", False):
        return ""
    auth = ""
    if getattr(proxy, "needs_auth", False):
        auth = (f"{quote(str(proxy.username or ''), safe='')}:"
                f"{quote(str(proxy.password or ''), safe='')}@")
    scheme = "http"
    if getattr(proxy, "is_socks", False):
        scheme = "socks4a" if str(getattr(proxy, "scheme", "")).lower() == "socks4" else "socks5h"
    return f"{scheme}://{auth}{proxy.host}:{proxy.port}"


def proxies(proxy) -> Optional[dict]:
    """Proxy -> tham so ``proxies`` cua requests. Khong dat proxy -> None (acc do von di thang)."""
    u = url(proxy)
    return {"http": u, "https": u} if u else None


def proxy_cua(account):
    try:
        return account.get_proxy()
    except Exception:  # noqa: BLE001
        return None


def cua_acc(account) -> Optional[dict]:
    return proxies(proxy_cua(account)) if account is not None else None


#: CHAN: request cua mot acc ma KHONG do ra acc (khong biet proxy nao) -> tro vao cong chet de
#: requests/urllib bao loi mang, KHONG BAO GIO roi ve IP may (nguoi dung chot 25/11: bat buoc qua proxy).
CHAN = {"http": "http://127.0.0.1:9", "https": "http://127.0.0.1:9"}


def bi_chan(px) -> bool:
    return bool(px) and px.get("https") == CHAN["https"]


def chu_cua(cookie_text="", token=""):
    """Acc so huu cookie (theo c_user) hoac token nay. Khong do ra -> None."""
    a = acc_theo_uid(uid_cua(cookie_text))
    if a is not None:
        return a
    t = str(token or "").strip()
    if not t:
        return None
    a = _DANG_KY.get("tok:" + t)
    if a is None:
        for x in _cac_acc():
            if str((getattr(x, "extra", None) or {}).get("token") or "").strip() == t:
                return x
    return a


def cho_request(cookie_text="", token="") -> Optional[dict]:
    """``proxies`` cho MOT request dung phien acc (cookie va/hoac token).

    - Do ra acc -> proxy cua acc do. Acc khong dat proxy -> HOI nguoi dung (core.hoi_proxy): dong y
      -> None (di thang), khong -> ``CHAN``.
    - Co dau hieu cua mot acc (c_user / token) ma KHONG do ra acc -> ``CHAN`` (bao loi mang) chu
      khong di bang IP may -- KE CA khi chua nap kho acc (script goi thang core phai ``dat_kho`` /
      ``dang_ky`` truoc).
    - Khong co cookie dang nhap lan token -> None (request vo danh, khong thuoc acc nao).
    """
    a = chu_cua(cookie_text, token)
    if a is not None:
        from . import hoi_proxy
        return cua_acc(a) if hoi_proxy.xin_phep(a) else dict(CHAN)
    if uid_cua(cookie_text) or str(token or "").strip():
        return dict(CHAN)
    return None


def proxy_theo_cookie(cookie_text):
    """Doi tuong Proxy cua acc so huu cookie nay (None neu khong tim ra acc)."""
    a = acc_theo_uid(uid_cua(cookie_text))
    return proxy_cua(a) if a is not None else None


def theo_cookie(cookie_text) -> Optional[dict]:
    """``proxies`` cho request kem cookie nay (xem ``cho_request``)."""
    return cho_request(cookie_text)


def chon(proxy, cookie_text="") -> Optional[dict]:
    """Nguoi goi DA BIET acc thi truyen proxy cua no. Proxy rong / None -> TU TIM theo cookie:
    khong do ra acc thi CHAN, acc khong co proxy thi HOI (xem ``cho_request``)."""
    if proxy is not None and _la_proxy(proxy) and proxy.enabled:
        return proxies(proxy)
    return cho_request(cookie_text)


def _la_proxy(proxy) -> bool:
    return hasattr(proxy, "enabled") and hasattr(proxy, "host")


def dang_ky_token(token, account) -> None:
    """Nho token nay la cua acc nao (token lay tu phien acc / page token sinh tu no)."""
    t = str(token or "").strip()
    if t and account is not None:
        _DANG_KY["tok:" + t] = account


def ke_thua_token(du_lieu, account, sau: int = 0) -> None:
    """Moi ``access_token`` trong cau tra loi Graph (page token sinh tu token acc) -> thuoc ve acc do."""
    if account is None or sau > 4:
        return
    if isinstance(du_lieu, dict):
        t = du_lieu.get("access_token")
        if isinstance(t, str) and t.strip():
            dang_ky_token(t, account)
        for v in du_lieu.values():
            if isinstance(v, (dict, list)):
                ke_thua_token(v, account, sau + 1)
    elif isinstance(du_lieu, list):
        for v in du_lieu[:500]:
            ke_thua_token(v, account, sau + 1)


def theo_token(token) -> Optional[dict]:
    """``proxies`` cho request CHI co token (xem ``cho_request``)."""
    return cho_request("", token)
