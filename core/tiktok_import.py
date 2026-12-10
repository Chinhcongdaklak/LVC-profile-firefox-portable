"""Nhap acc TikTok: dinh dang CO DINH THEO VI TRI, 8 cot ngan cach "|".

Nguoi dung chot (2026-11-17) — moi dong mot acc, DUNG thu tu:

    username | pass TikTok | mail KP | pass mail KP | token auth | client_id | mail KP 2 | cookie

- (1) username  -> Account.id           (dinh danh dang nhap + ten thu muc profile)
- (2) pass TikTok -> Account.password
- (3) mail KP   -> Account.recovery_mail
- (4) pass mail KP -> Account.recovery_mail_password
- (5) token auth (OAuth doc OTP email, VD Outlook refresh token "M.C..$$") ->
      Account.extra["mail_token"]   (BI MAT, khong in ra log/UI)
- (6) client_id (UUID app doc mail) -> Account.extra["mail_client_id"]
- (7) mail KP 2 -> Account.recovery_mail_backup
- (8) cookie TikTok -> Account.cookie

KHAC x_import/yt_import: cac truong o day KHONG tu nhan dien theo hinh dang (cookie dai
chua day ";" se lam doan sai dau phan cach) -> LUON tach theo VI TRI, dau phan cach "|".
GIU o trong giua cac truong (khong loc) de cot khong bi lech.

API GIONG core/x_import de dung chung hop thoai nhap hang loat (XBulkImportDialog):
``TikTokDong`` co ``loi``, TT_FIELDS/TT_FIELD_LABEL/TT_FIELD_KEY/TT_MAC_DINH,
de_xuat/tach_van_ban/nhap_vao_store.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .store import Account
from .x_import import la_email

#: (khoa thuoc tinh TikTokDong, nhan hien thi) theo thu tu cot trai -> phai.
TT_FIELDS = (
    ("", "(bỏ qua)"),
    ("username", "Username"),
    ("pass_tt", "Pass TikTok"),
    ("mail_kp", "Mail KP"),
    ("pass_mail_kp", "Pass Mail KP"),
    ("token", "Token auth"),
    ("client_id", "Client ID"),
    ("mail_kp2", "Mail KP 2"),
    ("cookie", "Cookie"),
)
TT_FIELD_LABEL = dict(TT_FIELDS)
TT_FIELD_KEY = {lbl: k for k, lbl in TT_FIELDS}
#: Thu tu cot MAC DINH (8 truong, dung thu tu dinh dang nguoi dung dua).
TT_MAC_DINH = ["username", "pass_tt", "mail_kp", "pass_mail_kp",
               "token", "client_id", "mail_kp2", "cookie"]


@dataclass
class TikTokDong:
    """Mot dong da tach. ``loi`` rong = hop le."""
    goc: str = ""
    username: str = ""
    pass_tt: str = ""
    mail_kp: str = ""
    pass_mail_kp: str = ""
    token: str = ""
    client_id: str = ""
    mail_kp2: str = ""
    cookie: str = ""
    thua: list = field(default_factory=list)
    loi: str = ""

    def to_account(self, group: str = "") -> Account:
        acc = Account(id=self.username, password=self.pass_tt,
                      recovery_mail=self.mail_kp,
                      recovery_mail_password=self.pass_mail_kp,
                      recovery_mail_backup=self.mail_kp2,
                      cookie=self.cookie, group=group)
        if self.token:
            acc.extra["mail_token"] = self.token          # bi mat, khong in ra
        if self.client_id:
            acc.extra["mail_client_id"] = self.client_id
        if self.thua:
            acc.extra["tt_thua"] = "|".join(self.thua)
        return acc


def _kiem(d: TikTokDong) -> TikTokDong:
    """Dat ``loi`` neu dong khong hop le (username la bat buoc)."""
    if not d.username or " " in d.username or la_email(d.username):
        d.loi = "thiếu / sai cột Username"
    return d


def tach_dong(line: str) -> TikTokDong:
    """Tach MOT dong theo VI TRI co dinh (khong doan hinh dang). THUAN.

    GIU o trong giua cac truong de khong lech cot; chi dau phan cach "|" (hoac Tab).
    """
    d = TikTokDong(goc=line)
    sep = "|" if "|" in line else "\t"
    parts = [p.strip() for p in line.split(sep)]
    for i, khoa in enumerate(TT_MAC_DINH):
        if i < len(parts):
            setattr(d, khoa, parts[i])
    if len(parts) > len(TT_MAC_DINH):
        d.thua = [p for p in parts[len(TT_MAC_DINH):] if p]
    return _kiem(d)


def tach_dong_theo(line: str, sep: str, fields: list) -> TikTokDong:
    """Tach mot dong THEO DINH DANG COT nguoi dung chon (khong doan). THUAN."""
    d = TikTokDong(goc=line)
    parts = [p.strip() for p in line.split(sep)]
    for i, k in enumerate(fields):
        if k and i < len(parts) and parts[i]:
            setattr(d, k, parts[i])
    d.thua = [p for i, p in enumerate(parts) if p and (i >= len(fields) or not fields[i])]
    return _kiem(d)


def _dong_that(text: str) -> list:
    return [r.strip() for r in (text or "").splitlines()
            if r.strip() and not r.strip().startswith("#")]


def de_xuat(text: str, so_cot: int = 8) -> tuple:
    """TU DE XUAT dinh dang cot. LUON dau phan cach "|", mapping THEO VI TRI.

    (Cookie TikTok chua nhieu ";" nen KHONG dung dem dau phan cach nhu x_import.)
    """
    return "|", (TT_MAC_DINH + [""] * so_cot)[:so_cot]


def tach_van_ban(text: str, sep: str = "", fields=None) -> list:
    """Moi dong khong trong -> TikTokDong (bo dong bat dau bang '#').

    Co ``fields`` -> tach THEO DINH DANG COT; khong -> tach theo vi tri mac dinh.
    """
    out = []
    for line in _dong_that(text):
        out.append(tach_dong_theo(line, sep or "|", fields) if fields else tach_dong(line))
    return out


def nhap_vao_store(store, text: str, group: str = "", *, sep: str = "", fields=None,
                   ua_loai=None) -> tuple:
    """Them acc TikTok moi vao store (bo qua trung username / dong loi). Tra (so them, loi)."""
    added, errors = 0, []
    co = {a.id.lower() for a in store.accounts}
    ua_loai = [x for x in (ua_loai or []) if x]
    for d in tach_van_ban(text, sep, fields):
        if d.loi:
            errors.append(f"{d.goc[:40]} — {d.loi}")
            continue
        if d.username.lower() in co:
            errors.append(f"{d.username} — đã có trong danh sách")
            continue
        acc = d.to_account(group)
        if ua_loai:
            from . import useragent
            ua = useragent.chon_theo_cac_loai(ua_loai)
            if ua:
                acc.extra["user_agent"] = ua
        acc.created_at = time.strftime("%Y-%m-%d %H:%M")
        store.accounts.append(acc)
        co.add(d.username.lower())
        added += 1
    if group and group not in store.group_names:
        store.group_names.append(group)
    if added or group:
        store.save()
    return added, errors
