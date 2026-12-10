"""Quản lý PASSKEY theo profile (thuần + đọc/ghi đĩa, không giao diện, KHÔNG gọi mạng).

Passkey do agent ``passkey_agent.js`` sinh ra và ký ngay trong trình duyệt; khoá bí mật nằm ở
``<profile>/lvc-passkeys.json``. Module này lo phần còn lại:

* đọc / ghi kho trong profile (ghi nguyên tử + giữ một bản ``.bak``);
* giữ MỘT BẢN SAO trong ``account.extra["passkeys"]`` -> gói "chuyển máy" chỉ có thông tin acc
  (không kèm profile) vẫn mang được passkey sang máy khác; lúc cấu hình profile, passkey nào
  profile chưa có thì được đẩy vào;
* liệt kê, xoá, xuất, nhập.

Khoá bí mật để dạng thường (như cookie và mật khẩu acc trong tool): ai chép được thư mục
profile / file acc là đăng nhập được. Không log, không in khoá ra giao diện.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Optional

from . import autoconfig

TEN_KHO = autoconfig.PASSKEY_KHO
KHOA_EXTRA = "passkeys"
#: Các trường của một passkey; ``khoa`` (PKCS8, base64url) là BÍ MẬT.
TRUONG = ("id", "rp", "rp_ten", "user_id", "user_ten", "user_hien", "khoa", "cong", "tao",
          "dung_cuoi", "lan")
_khoa_ghi = threading.Lock()


class KhoHong(Exception):
    """File kho có nhưng không đọc được — KHÔNG được ghi đè (mất hết khoá)."""


def hop_le(muc) -> bool:
    return (isinstance(muc, dict) and bool(str(muc.get("id") or "").strip())
            and bool(str(muc.get("rp") or "").strip()) and bool(str(muc.get("khoa") or "").strip()))


def chuan(muc: dict) -> dict:
    ra = {k: muc[k] for k in TRUONG if k in muc}
    for k in ("tao", "dung_cuoi", "lan"):
        try:
            ra[k] = int(ra.get(k) or 0)
        except (TypeError, ValueError):
            ra[k] = 0
    return ra


def duong_kho(profile_dir: str) -> str:
    return os.path.join(profile_dir, TEN_KHO)


def doc_kho(profile_dir: str) -> list:
    """Danh sách passkey trong profile. Chưa có file -> ``[]``; file hỏng -> ném ``KhoHong``."""
    p = duong_kho(profile_dir)
    if not os.path.isfile(p):
        return []
    try:
        with open(p, encoding="utf-8-sig") as fh:
            text = fh.read()
        d = json.loads(text) if text.strip() else {"ds": []}
        ds = d["ds"]
        assert isinstance(ds, list)
    except Exception as exc:  # noqa: BLE001
        raise KhoHong(f"không đọc được {TEN_KHO}: {type(exc).__name__}") from exc
    return [chuan(m) for m in ds if hop_le(m)]


def ghi_kho(profile_dir: str, ds: list) -> None:
    """Ghi nguyên tử; bản đang có được giữ lại thành ``.bak``."""
    p = duong_kho(profile_dir)
    with _khoa_ghi:
        os.makedirs(profile_dir, exist_ok=True)
        tam = f"{p}.{os.getpid()}.tmp"
        with open(tam, "w", encoding="utf-8") as fh:
            json.dump({"v": 1, "ds": [chuan(m) for m in ds if hop_le(m)]}, fh, ensure_ascii=False)
        if os.path.isfile(p):
            try:
                os.replace(p, p + ".bak")
            except OSError:
                pass
        os.replace(tam, p)


def gop(*nhom) -> list:
    """Hợp nhiều danh sách theo ``id``; trùng thì giữ bản dùng gần đây hơn. Giữ thứ tự tạo."""
    ra: dict = {}
    for ds in nhom:
        for m in ds or []:
            if not hop_le(m):
                continue
            m = chuan(m)
            cu = ra.get(m["id"])
            if cu is None or (m.get("dung_cuoi", 0), m.get("lan", 0)) > (cu.get("dung_cuoi", 0), cu.get("lan", 0)):
                ra[m["id"]] = m
    return sorted(ra.values(), key=lambda m: (m.get("tao", 0), m["id"]))


def cua_acc(account) -> list:
    """Bản sao passkey lưu trong acc (đi theo file acc)."""
    ds = (getattr(account, "extra", None) or {}).get(KHOA_EXTRA) or []
    return [chuan(m) for m in ds if hop_le(m)] if isinstance(ds, list) else []


def _dat_acc(account, ds: list) -> bool:
    moi = [chuan(m) for m in ds if hop_le(m)]
    if moi == cua_acc(account):
        return False
    if moi:
        account.extra[KHOA_EXTRA] = moi
    else:
        account.extra.pop(KHOA_EXTRA, None)
    return True


def _thu_muc(manager, account) -> str:
    try:
        if manager is None or not manager.is_installed(account):
            return ""
        return manager.profile_dir(account)
    except Exception:  # noqa: BLE001
        return ""


def day_vao_profile(account, profile_dir: str) -> int:
    """Passkey acc đang giữ mà profile CHƯA có -> ghi vào profile. Trả số cái vừa thêm; không ném.

    Gọi mỗi lần cấu hình profile (trước khi mở trình duyệt): acc nhập từ máy khác / profile vừa
    tạo lại vẫn có đủ passkey.
    """
    cua = cua_acc(account)
    if not cua or not profile_dir:
        return 0
    try:
        co = doc_kho(profile_dir)
    except KhoHong:
        return 0
    da = {m["id"] for m in co}
    thieu = [m for m in cua if m["id"] not in da]
    if not thieu:
        return 0
    try:
        ghi_kho(profile_dir, gop(co, thieu))
    except OSError:
        return 0
    return len(thieu)


def dong_bo(manager, account) -> tuple:
    """Gộp hai chiều profile <-> acc. Trả ``(danh_sách, acc_đổi)``; ``acc_đổi`` -> người gọi lưu kho acc.

    Profile hỏng kho -> ném ``KhoHong`` (không đụng gì).
    """
    thu_muc = _thu_muc(manager, account)
    trong = doc_kho(thu_muc) if thu_muc else []
    ds = gop(trong, cua_acc(account))
    if thu_muc and ds != trong:
        ghi_kho(thu_muc, ds)
    return ds, _dat_acc(account, ds)


def xoa(manager, account, ids) -> int:
    """Xoá passkey theo id ở CẢ profile lẫn acc. Trả số cái đã xoá."""
    ids = {str(i) for i in ids or []}
    ds, _ = dong_bo(manager, account)
    con = [m for m in ds if m["id"] not in ids]
    thu_muc = _thu_muc(manager, account)
    if thu_muc:
        ghi_kho(thu_muc, con)
    _dat_acc(account, con)
    return len(ds) - len(con)


def them(manager, account, moi: list) -> int:
    """Nhập thêm passkey (từ file xuất) vào acc + profile. Trả số cái MỚI."""
    ds, _ = dong_bo(manager, account)
    da = {m["id"] for m in ds}
    them_ = [chuan(m) for m in moi if hop_le(m) and m["id"] not in da]
    if not them_:
        return 0
    tat = gop(ds, them_)
    thu_muc = _thu_muc(manager, account)
    if thu_muc:
        ghi_kho(thu_muc, tat)
    _dat_acc(account, tat)
    return len(them_)


def xuat(ds: list, acc_id: str = "") -> str:
    """Văn bản JSON để lưu ra file (CÓ khoá bí mật — giữ kỹ)."""
    return json.dumps({"loai": "lvc-passkey", "v": 1, "acc": str(acc_id), "luc": int(time.time()),
                       "ds": [chuan(m) for m in ds if hop_le(m)]}, ensure_ascii=False, indent=1)


def doc_xuat(text: str) -> list:
    """Đọc file do ``xuat`` tạo (hoặc chính file kho). Sai định dạng -> ``ValueError``."""
    try:
        d = json.loads(text)
        ds = d["ds"]
    except Exception as exc:  # noqa: BLE001
        raise ValueError("không phải file passkey của tool") from exc
    if not isinstance(ds, list):
        raise ValueError("không phải file passkey của tool")
    return [chuan(m) for m in ds if hop_le(m)]


def _gio(ms: int) -> str:
    if not ms:
        return "—"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(ms / 1000))


def dong_hien(muc: dict) -> tuple:
    """Một dòng cho bảng: (trang web, tài khoản, tạo lúc, dùng lần cuối, số lần). KHÔNG có khoá."""
    ten = muc.get("user_ten") or muc.get("user_hien") or "—"
    if muc.get("user_hien") and muc.get("user_hien") != ten:
        ten = f"{ten} ({muc['user_hien']})"
    return (muc.get("rp", ""), ten, _gio(muc.get("tao", 0)), _gio(muc.get("dung_cuoi", 0)),
            str(muc.get("lan", 0) or 0))


def tom_tat(account) -> str:
    n = len(cua_acc(account))
    return f"{n} passkey" if n else ""
