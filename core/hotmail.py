"""Đọc mã xác minh từ hộp Hotmail/Outlook của acc (nối từ tool "LVC Read Hotmail").

Hai việc:

* **đọc mã** khi acc đã có ``refresh_token`` + ``client_id``: đổi refresh_token lấy access_token
  rồi đọc inbox — thử Graph API (HTTPS) trước, hỏng thì IMAP XOAUTH2. Lọc mã trong mail mới nhất.
* **tự lấy token** khi acc chỉ có ``email | mật khẩu | mail khôi phục``: xem ``core/hotmail_token.py``
  (đăng nhập Microsoft trong Firefox của acc rồi đổi code lấy refresh_token, lưu lại để lần sau đọc thẳng).

LUẬT PROXY (bắt buộc, không được rò): mọi kết nối ra Internet — đổi token, gọi Graph, mở IMAP — đều đi
qua proxy của CHÍNH acc. Cột proxy trống thì đi IP máy. Proxy lỗi -> KHÔNG có kết nối (ném lỗi), KHÔNG
bao giờ tự rơi về IP máy. HTTPS đi qua ``requests(proxies=...)``; IMAP đi qua tunnel PySocks.

Khoá bí mật (refresh_token) để dạng thường như cookie/mật khẩu acc trong tool; không in ra log/giao diện.
"""

from __future__ import annotations

import html
import re
import socket
import ssl
from dataclasses import dataclass
from typing import Optional

import requests

from . import proxy_acc

# Client công khai của Thunderbird (có sẵn quyền IMAP/POP, không cần secret) — dùng khi acc có
# refresh_token mà thiếu client_id, và cho luồng tự lấy token.
THUNDERBIRD_CLIENT_ID = "9e5f94bc-e8a4-4e73-b8be-63364c29d753"
#: Tenant mặc định y chang tool LVC Read Hotmail (ô Tenant chọn "common" đầu tiên).
TENANT_MAC_DINH = "common"
TENANTS = ["common", "consumers", "organizations"]
SCOPE_GRAPH = "https://graph.microsoft.com/Mail.Read offline_access"
SCOPE_IMAP = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"
GRAPH = "https://graph.microsoft.com/v1.0"
IMAP_HOST, IMAP_PORT = "outlook.office365.com", 993

#: Khoá lưu trong account.extra.
K_EMAIL, K_PASS, K_RECOVERY = "hotmail", "hotmail_pass", "hotmail_recovery"
K_TOKEN, K_CLIENT, K_TENANT = "hotmail_token", "hotmail_client_id", "hotmail_tenant"
K_2FA = "hotmail_2fa"

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_HOTMAIL = re.compile(r"@(?:hotmail|outlook|live|msn)\.", re.I)


class HotmailError(RuntimeError):
    """Lỗi đọc mail / lấy token Hotmail (đã che bí mật)."""


# --------------------------------------------------------------------------- tài khoản
@dataclass
class TaiKhoanHotmail:
    email: str = ""
    password: str = ""
    recovery: str = ""
    refresh_token: str = ""
    client_id: str = ""
    tenant: str = ""
    twofa: str = ""

    def co_token(self) -> bool:
        return bool(self.refresh_token and (self.client_id or True))

    def du_lay_token(self) -> bool:
        return bool(self.email and self.password)

    def client(self) -> str:
        return self.client_id or THUNDERBIRD_CLIENT_ID

    def ten_tenant(self) -> str:
        return self.tenant or TENANT_MAC_DINH


def tu_account(account) -> TaiKhoanHotmail:
    """Đọc thông tin Hotmail của acc từ ``extra`` (và mail khôi phục của acc nếu là hotmail)."""
    e = account.extra if isinstance(getattr(account, "extra", None), dict) else {}

    def g(*keys) -> str:
        for k in keys:
            v = str(e.get(k) or "").strip()
            if v:
                return v
        return ""

    email = g(K_EMAIL)
    recovery_fb = str(getattr(account, "recovery_mail", "") or "").strip()
    # Nếu chưa khai hotmail riêng mà mail khôi phục của acc LÀ hotmail -> dùng nó.
    if not email and _HOTMAIL.search(recovery_fb):
        email = recovery_fb
        return TaiKhoanHotmail(
            email=email, password=str(getattr(account, "recovery_mail_password", "") or "").strip(),
            recovery=str(getattr(account, "recovery_mail_backup", "") or "").strip(),
            refresh_token=g(K_TOKEN), client_id=g(K_CLIENT), tenant=g(K_TENANT), twofa=g(K_2FA))
    return TaiKhoanHotmail(email=email, password=g(K_PASS), recovery=g(K_RECOVERY),
                           refresh_token=g(K_TOKEN), client_id=g(K_CLIENT), tenant=g(K_TENANT),
                           twofa=g(K_2FA))


def luu_token(account, refresh_token: str, client_id: str) -> None:
    """Lưu token mới lấy được vào acc (để lần sau đọc thẳng)."""
    if not isinstance(getattr(account, "extra", None), dict):
        account.extra = {}
    account.extra[K_TOKEN] = refresh_token
    account.extra[K_CLIENT] = client_id or THUNDERBIRD_CLIENT_ID


def tach_dong(dong: str) -> dict:
    """Tách một dòng ``email|pass|recovery|refresh_token|client_id`` (nhận diện theo nội dung).

    Trả dict các khoá extra (hotmail, hotmail_pass, ...). Dùng khi nhập hàng loạt.
    """
    phan = [p.strip() for p in re.split(r"[|\t]", str(dong or "")) if p.strip()]
    if not phan:
        return {}
    i = next((k for k, p in enumerate(phan) if _HOTMAIL.search(p)), 0)
    ra = {K_EMAIL: phan[i]}
    for p in phan[i + 1:]:
        if _UUID.match(p):
            ra[K_CLIENT] = p
        elif "@" in p:
            ra.setdefault(K_RECOVERY, p)
        elif p.startswith(("M.", "0.", "1.", "EwA", "EwB")) or len(p) >= 40:
            ra.setdefault(K_TOKEN, p)
        elif K_PASS not in ra:
            ra[K_PASS] = p
    return ra


# --------------------------------------------------------------------------- lọc mã
_TAG = re.compile(r"<[^>]+>")
_DIGIT = re.compile(r"\b(\d{4,8})\b")
_ALNUM = re.compile(r"\b([A-Z0-9]{5,8})\b")
_HINT = re.compile(r"(code|m[aã]|otp|verification|confirm|x[aá]c\s*minh|x[aá]c\s*nh[aậ]n|pin)", re.I)


def bo_html(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = _TAG.sub(" ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def tach_ma(text: str, yeu_cau_dau_hieu: bool = False) -> str:
    """Tìm mã xác minh trong nội dung mail; rỗng nếu không thấy.

    ``yeu_cau_dau_hieu=True``: CHỈ trả mã khi gần có từ khoá (code/mã/verification/xác minh…), không
    lấy bừa dãy số đầu tiên — tránh bắt nhầm năm (2026), số tài khoản… trong mail quảng cáo.
    """
    plain = bo_html(text)
    if not plain:
        return ""
    for m in _HINT.finditer(plain):
        d = _DIGIT.search(plain[m.start(): m.start() + 60])
        if d:
            return d.group(1)
    if yeu_cau_dau_hieu:
        return ""
    d = _DIGIT.search(plain)
    if d:
        return d.group(1)
    for m in _ALNUM.finditer(plain):
        if any(c.isdigit() for c in m.group(1)):
            return m.group(1)
    return ""


# --------------------------------------------------------------------------- mạng (qua proxy acc)
def _proxies(account) -> Optional[dict]:
    """Proxy dạng dict cho requests. Có proxy -> bắt buộc; trống -> None (đi IP máy)."""
    return proxy_acc.cua_acc(account) if account is not None else None


def _che(chu: str, px) -> str:
    """Che mật khẩu proxy trong thông báo lỗi."""
    try:
        if px is not None and getattr(px, "password", ""):
            chu = chu.replace(px.password, "***")
    except Exception:  # noqa: BLE001
        pass
    return chu


def lam_moi_token(tk: TaiKhoanHotmail, scope: str, proxies, timeout=30) -> dict:
    """Đổi refresh_token lấy access_token. Trả dict JSON của Microsoft; ném HotmailError."""
    if not tk.refresh_token:
        raise HotmailError("Thiếu refresh_token.")
    url = f"https://login.microsoftonline.com/{tk.ten_tenant()}/oauth2/v2.0/token"
    data = {"client_id": tk.client(), "grant_type": "refresh_token",
            "refresh_token": tk.refresh_token, "scope": scope}
    try:
        r = requests.post(url, data=data, timeout=timeout, proxies=proxies)
        js = r.json()
    except requests.RequestException as exc:
        raise HotmailError("Lỗi mạng khi lấy token (proxy?): " + type(exc).__name__) from exc
    except ValueError as exc:
        raise HotmailError("Phản hồi token không phải JSON.") from exc
    if r.status_code != 200 or "access_token" not in js:
        raise HotmailError("Lấy token thất bại: "
                           + str(js.get("error_description") or js.get("error") or r.status_code)[:160])
    return js


def _thu(uid="", date="", from_name="", from_addr="", subject="", body_text="", body_html="") -> dict:
    """Một thư đã chuẩn hoá (y chang MailMessage của tool) + khoá cũ from/text/ma cho code cũ."""
    code = tach_ma(body_text or subject)
    return {"uid": uid, "date": date, "from_name": from_name, "from_addr": from_addr,
            "subject": subject, "body_text": body_text, "body_html": body_html, "code": code,
            # khoá cũ (thước hm01/hm03, ma_tu_mails)
            "from": from_addr or from_name, "text": body_text, "ma": code}


def nguoi_gui(m: dict) -> str:
    n, a = m.get("from_name") or "", m.get("from_addr") or ""
    return f"{n} <{a}>" if n and a else (a or n)


def _doc_graph(tk: TaiKhoanHotmail, access: str, limit: int, proxies) -> list:
    url = (f"{GRAPH}/me/messages?$top={int(limit)}"
           "&$select=id,receivedDateTime,from,subject,bodyPreview,body&$orderby=receivedDateTime desc")
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {access}"}, timeout=30, proxies=proxies)
    except requests.RequestException as exc:
        raise HotmailError("Lỗi mạng Graph: " + type(exc).__name__) from exc
    if r.status_code != 200:
        raise HotmailError(f"Graph HTTP {r.status_code}: {r.text[:160]}")
    ra = []
    for it in (r.json().get("value") or []):
        frm = (it.get("from") or {}).get("emailAddress") or {}
        body = it.get("body") or {}
        noi = body.get("content") or ""
        la_html = (body.get("contentType") or "").lower() == "html"
        text = bo_html(noi) if la_html else noi
        ra.append(_thu(uid=str(it.get("id", "")), date=it.get("receivedDateTime", ""),
                       from_name=frm.get("name", ""), from_addr=frm.get("address", ""),
                       subject=it.get("subject", ""), body_text=text or it.get("bodyPreview", ""),
                       body_html=noi if la_html else ""))
    return ra


def _mo_imap(px, timeout: float):
    """imaplib.IMAP4_SSL đi qua proxy của acc (PySocks). Proxy lỗi -> ném ngay, KHÔNG đi IP máy."""
    import imaplib

    class _M(imaplib.IMAP4_SSL):
        def _create_socket(self, _timeout=None):
            raw = _socket_qua_proxy(IMAP_HOST, IMAP_PORT, px, timeout)
            return self.ssl_context.wrap_socket(raw, server_hostname=IMAP_HOST)

    return _M(IMAP_HOST, IMAP_PORT)


def _socket_qua_proxy(host: str, port: int, px, timeout: float):
    """Socket TCP tới host:port, đi qua proxy acc nếu có; proxy lỗi -> OSError (không rơi IP máy)."""
    if px is None or not getattr(px, "enabled", False):
        return socket.create_connection((host, port), timeout)
    import socks

    ptype = socks.SOCKS5
    if getattr(px, "is_socks", False):
        ptype = socks.SOCKS4 if str(px.scheme).lower() == "socks4" else socks.SOCKS5
    else:
        ptype = socks.HTTP
    return socks.create_connection(
        (host, port), timeout=timeout, proxy_type=ptype, proxy_addr=px.host, proxy_port=px.port,
        proxy_username=(px.username or None), proxy_password=(px.password or None), proxy_rdns=True)


def _doc_imap(tk: TaiKhoanHotmail, access: str, limit: int, px) -> list:
    import imaplib

    s = f"user={tk.email}\x01auth=Bearer {access}\x01\x01".encode()
    M = _mo_imap(px, 30)
    try:
        M.authenticate("XOAUTH2", lambda _x: s)
        M.select("INBOX")
        typ, data = M.search(None, "ALL")
        if typ != "OK":
            raise HotmailError("IMAP search lỗi")
        ra = []
        for num in data[0].split()[-int(limit):][::-1]:
            typ, raw = M.fetch(num, "(RFC822)")
            if typ != "OK" or not raw or not raw[0]:
                continue
            ra.append(_imap_mail(raw[0][1], num.decode() if isinstance(num, bytes) else str(num)))
        return ra
    except imaplib.IMAP4.error as exc:
        raise HotmailError("IMAP đăng nhập/đọc lỗi: " + str(exc)[:120]) from exc
    finally:
        try:
            M.logout()
        except Exception:  # noqa: BLE001
            pass


def _imap_mail(raw: bytes, uid: str = "") -> dict:
    import email
    from email.header import decode_header, make_header
    from email.utils import parseaddr

    msg = email.message_from_bytes(raw)

    def dec(x):
        try:
            return str(make_header(decode_header(x))) if x else ""
        except Exception:  # noqa: BLE001
            return str(x or "")

    text, html_ = "", ""
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_maintype() == "multipart":
            continue
        if str(part.get("Content-Disposition", "")).startswith("attachment"):
            continue
        try:
            chunk = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8",
                                                                  "replace")
        except Exception:  # noqa: BLE001
            continue
        if part.get_content_type() == "text/plain" and not text:
            text = chunk
        elif part.get_content_type() == "text/html" and not html_:
            html_ = chunk
    if not text and html_:
        text = bo_html(html_)
    name, addr = parseaddr(dec(msg.get("From", "")))
    return _thu(uid=uid, date=dec(msg.get("Date")), from_name=name, from_addr=addr,
                subject=dec(msg.get("Subject")), body_text=text, body_html=html_)


def doc_ket_qua(tk: TaiKhoanHotmail, px=None, limit: int = 15, tenant: str = "") -> dict:
    """Đọc hộp thư MỘT tài khoản -> {ok, error, code, messages, new_refresh_token, source} (như ReadResult).

    Thử Graph (HTTPS) trước, hỏng (token chỉ có quyền IMAP…) thì IMAP. ``px`` = Proxy -> đi qua proxy đó;
    None -> đi thẳng. Proxy lỗi -> lỗi (KHÔNG tự đi IP máy). MS xoay vòng refresh_token sau mỗi lần làm mới
    -> trả ``new_refresh_token`` để người gọi LƯU LẠI (không thì về sau lỗi AADSTS70000 grant expired).
    """
    kq = {"ok": False, "error": "", "code": "", "messages": [], "new_refresh_token": "", "source": ""}
    if not tk.refresh_token:
        kq["error"] = "Chưa có refresh_token Hotmail (chưa lấy token)."
        return kq
    if tenant:
        tk = TaiKhoanHotmail(**{**tk.__dict__, "tenant": tenant})
    proxies = proxy_acc.proxies(px) if px is not None else None
    loi = []
    for scope, doc in ((SCOPE_GRAPH, "Graph API"), (SCOPE_IMAP, "IMAP")):
        try:
            js = lam_moi_token(tk, scope, proxies)
            nrt = js.get("refresh_token") or ""
            if nrt and nrt != tk.refresh_token:
                kq["new_refresh_token"] = nrt
                tk = TaiKhoanHotmail(**{**tk.__dict__, "refresh_token": nrt})
            access = js["access_token"]
            mails = (_doc_graph(tk, access, limit, proxies) if doc == "Graph API"
                     else _doc_imap(tk, access, limit, px))
            kq.update(ok=True, messages=mails, source=doc, error="")
            return kq
        except HotmailError as exc:
            loi.append(f"{doc}: {_che(str(exc), px)}")
    kq["error"] = " · ".join(loi)
    return kq


def otp_ket_qua(tk: TaiKhoanHotmail, px=None, tenant: str = "") -> dict:
    """Lấy OTP (y chang get_otp của tool): đọc 15 thư mới nhất, lấy mã của thư mới nhất có mã."""
    kq = doc_ket_qua(tk, px, 15, tenant)
    if kq["ok"]:
        kq["code"] = next((m["code"] for m in kq["messages"] if m.get("code")), "")
    return kq


def doc_tk(tk: TaiKhoanHotmail, px=None, limit: int = 15) -> list:
    """API cũ: danh sách thư (mới -> cũ); lỗi -> ném HotmailError."""
    kq = doc_ket_qua(tk, px, limit)
    if not kq["ok"]:
        raise HotmailError(kq["error"])
    return kq["messages"]


def _tk_px(account):
    """Từ một acc (LVC Account hoặc HotmailAccount) -> (tk, px). Proxy có thì đi qua, không thì thôi."""
    if hasattr(account, "refresh_token") and hasattr(account, "email"):   # HotmailAccount
        from .proxy import parse as _parse
        tk = TaiKhoanHotmail(email=account.email, password=getattr(account, "password", ""),
                             recovery=getattr(account, "recovery", ""), refresh_token=account.refresh_token,
                             client_id=account.client_id, tenant=getattr(account, "tenant", ""),
                             twofa=getattr(account, "twofa", ""))
        pxs = str(getattr(account, "proxy", "") or "").strip()
        px = _parse(pxs) if pxs else None
        return tk, (px if px and px.enabled else None)
    tk = tu_account(account)                                             # LVC Account
    px = account.get_proxy() if hasattr(account, "get_proxy") else None
    return tk, (px if px and getattr(px, "enabled", False) else None)


def doc_hop_thu(account, limit: int = 15, *, tk: Optional[TaiKhoanHotmail] = None) -> list:
    """Như ``doc_tk`` nhưng nhận một acc (tự lấy tk + proxy từ nó)."""
    if tk is not None:
        px = _tk_px(account)[1] if account is not None else None
        return doc_tk(tk, px, limit)
    t, px = _tk_px(account)
    return doc_tk(t, px, limit)


def lay_ma(account, *, dich_vu: str = "", chi_dau_hieu: bool = True,
           tk: Optional[TaiKhoanHotmail] = None, limit: int = 15) -> str:
    """Mã xác minh mới nhất trong hộp thư của acc. Rỗng nếu không thấy.

    ``dich_vu``: chỉ nhận mail có chữ này ở người gửi / tiêu đề / nội dung (vd "facebook", "microsoft")
    -> không lấy nhầm mã của dịch vụ khác. ``chi_dau_hieu=True``: mail phải có từ khoá xác minh (tránh
    bắt nhầm năm / số lạ trong mail quảng cáo). Dùng khi tự điền lúc đăng nhập.
    """
    return ma_tu_mails(doc_hop_thu(account, limit, tk=tk), dich_vu, chi_dau_hieu)


def ma_tu_mails(mails: list, dich_vu: str = "", chi_dau_hieu: bool = True) -> str:
    """Mã xác minh từ mail (mới nhất qualifying) trong danh sách đã đọc. Rỗng nếu không có.

    Lọc theo ``dich_vu`` (người gửi/tiêu đề/nội dung) và ``chi_dau_hieu`` (phải có từ khoá xác minh ->
    bỏ mail quảng cáo có số năm/số lạ). Danh sách ``mails`` theo thứ tự mới -> cũ.
    """
    dv = dich_vu.lower().strip()
    for m in mails:
        if dv and dv not in (m.get("from", "") + " " + m.get("subject", "")
                             + " " + m.get("text", "")).lower():
            continue
        ma = tach_ma(m.get("text") or m.get("subject") or "", yeu_cau_dau_hieu=chi_dau_hieu)
        if ma:
            return ma
    return ""
