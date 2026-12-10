# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Hạ tầng NordVPN cho chức năng 'Mở khóa Press and Hold'.

- Nơi để extension NordVPN (bản Chrome, đã giải nén) : <base>/nordvpn_ext/
  (thư mục có manifest.json). Người dùng tự bỏ extension vào đây.
- Cài đặt (user/pass/quốc gia/thành phố) lưu ở data/config.json qua core.config.
- Danh sách quốc gia + thành phố đọc từ core/nordvpn_countries.json (đóng kèm).

Phần TỰ ĐỘNG HÓA UI của extension (đăng nhập NordVPN, đổi thành phố, kết nối)
nằm ở core/nordvpn_unlock.py — cần đúng extension mới hoàn thiện selector được.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import struct
import urllib.request
import zipfile

from . import config
from .paths import base_dir, tim as _tim

_BASE = base_dir()
EXT_DIR = _tim("nordvpn_ext") or os.path.join(_BASE, "nordvpn_ext")
SHARED_PROFILE = os.path.join(_BASE, "profiles", "_nordvpn_shared")
#: Thư mục chứa Chrome Portable (chrome.exe thật) + profile mẫu do người dùng tạo.
#: Dùng CHROME THẬT thay cho chromium_126 để qua được Cloudflare khi login NordVPN.
PROFILE_TEMPLATE = os.path.join(_BASE, "Profile")
_COUNTRIES_JSON = os.path.join(os.path.dirname(__file__), "nordvpn_countries.json")

#: ID chính thức của extension NordVPN trên Chrome Web Store (nordvpn S.A.).
CHROME_EXT_ID = "fjoaledfpmneenckfbpdfhkmimnjocfa"
_CRX_URL = (
    "https://clients2.google.com/service/update2/crx?response=redirect"
    "&acceptformat=crx2,crx3&prodversion=126.0.6478.0"
    f"&x=id%3D{CHROME_EXT_ID}%26installsource%3Dondemand%26uc")
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"


def ext_dir() -> str:
    """Thư mục extension NordVPN nếu đã có (có manifest.json), ngược lại rỗng."""
    if os.path.isfile(os.path.join(EXT_DIR, "manifest.json")):
        return EXT_DIR
    # Cũng chấp nhận trường hợp bỏ nguyên folder con vào nordvpn_ext/.
    try:
        for name in os.listdir(EXT_DIR):
            sub = os.path.join(EXT_DIR, name)
            if os.path.isfile(os.path.join(sub, "manifest.json")):
                return sub
    except OSError:
        pass
    return ""


def is_ready() -> bool:
    """Đủ điều kiện chạy luồng NordVPN.

    Cần một trong hai: (a) có extension NordVPN đã giải nén, hoặc (b) có Chrome
    Portable thật trong Profile/ (người dùng tự cài NordVPN + đăng nhập trong đó).
    Người dùng tự đăng nhập NordVPN trong cửa sổ nên KHÔNG bắt buộc lưu user/pass.
    """
    return bool(ext_dir() or chrome_exe())


# ---------- tự tải & cài extension NordVPN (bản Chrome) ----------
def _read_varint(buf: bytes, i: int):
    shift = result = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, i
        shift += 7


def _pb_fields(buf: bytes):
    """Duyệt các field protobuf (field_num, wire_type, value)."""
    i, n = 0, len(buf)
    while i < n:
        key, i = _read_varint(buf, i)
        fnum, wtype = key >> 3, key & 7
        if wtype == 0:
            val, i = _read_varint(buf, i)
            yield fnum, wtype, val
        elif wtype == 2:
            ln, i = _read_varint(buf, i)
            yield fnum, wtype, buf[i:i + ln]
            i += ln
        elif wtype == 5:
            yield fnum, wtype, buf[i:i + 4]
            i += 4
        elif wtype == 1:
            yield fnum, wtype, buf[i:i + 8]
            i += 8
        else:
            return


def _crx_public_keys(data: bytes):
    """Trích các public key (SPKI DER) từ header CRX3."""
    if data[:4] != b"Cr24" or struct.unpack("<I", data[4:8])[0] != 3:
        return
    hlen = struct.unpack("<I", data[8:12])[0]
    header = data[12:12 + hlen]
    for fnum, wtype, val in _pb_fields(header):
        if fnum in (2, 3) and wtype == 2:            # AsymmetricKeyProof (RSA/ECDSA)
            for f2, w2, v2 in _pb_fields(val):
                if f2 == 1 and w2 == 2:              # public_key
                    yield v2


def _ext_id_from_pubkey(pub: bytes) -> str:
    """ID extension Chrome = 16 byte đầu SHA256(pubkey), mỗi nibble -> a..p."""
    h = hashlib.sha256(pub).digest()[:16]
    out = []
    for b in h:
        out.append(chr(ord("a") + (b >> 4)))
        out.append(chr(ord("a") + (b & 0xF)))
    return "".join(out)


def _key_for_official_id(data: bytes) -> str:
    """Base64 public key khớp ID chính thức CHROME_EXT_ID, hoặc "" nếu không thấy."""
    for pub in _crx_public_keys(data):
        if _ext_id_from_pubkey(pub) == CHROME_EXT_ID:
            return base64.b64encode(pub).decode()
    return ""


def _inject_key(out: str, data: bytes) -> None:
    """Ghi 'key' vào manifest.json để extension giải nén giữ ĐÚNG ID chính thức.

    Nhờ vậy khi nạp bằng --load-extension nó có ID cố định = CHROME_EXT_ID,
    mở được popup chrome-extension://<id>/index.html để điều khiển & phát hiện.
    """
    key = _key_for_official_id(data)
    if not key:
        return
    mpath = os.path.join(out, "manifest.json")
    try:
        with open(mpath, encoding="utf-8") as f:
            man = json.load(f)
        if man.get("key") == key:
            return
        man["key"] = key
        with open(mpath, "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=2)
    except (OSError, ValueError):
        pass


def ensure_manifest_key(on_log=None) -> bool:
    """Đảm bảo extension đã giải nén có 'key' (ID chính thức). Tải lại CRX nếu cần."""
    d = ext_dir()
    if not d:
        return False
    mpath = os.path.join(d, "manifest.json")
    try:
        with open(mpath, encoding="utf-8") as f:
            man = json.load(f)
    except (OSError, ValueError):
        return False
    if man.get("key"):
        return True
    log = on_log or (lambda _m: None)
    try:
        log("Đang lấy khóa ID chính thức cho extension NordVPN…")
        req = urllib.request.Request(_CRX_URL, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        _inject_key(d, data)
    except Exception:  # noqa: BLE001
        return False
    try:
        with open(mpath, encoding="utf-8") as f:
            return bool(json.load(f).get("key"))
    except (OSError, ValueError):
        return False


def _unpack_crx(data: bytes, out: str) -> None:
    if data[:4] != b"Cr24":
        raise ValueError("File tải về không phải CRX.")
    ver = struct.unpack("<I", data[4:8])[0]
    if ver == 3:
        zip_start = 12 + struct.unpack("<I", data[8:12])[0]
    elif ver == 2:
        pub, sig = struct.unpack("<II", data[8:16])
        zip_start = 16 + pub + sig
    else:
        raise ValueError(f"CRX version lạ: {ver}")
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data[zip_start:])) as z:
        z.extractall(out)
    _inject_key(out, data)            # giữ ID chính thức khi nạp unpacked


def download_extension(on_log=None) -> str:
    """Tải extension NordVPN (bản Chrome) từ Web Store và giải nén vào EXT_DIR.

    Trả thư mục extension nếu xong. Ném lỗi nếu không tải/giải nén được.
    """
    log = on_log or (lambda _m: None)
    existing = ext_dir()
    if existing:
        return existing
    log("Đang tải extension NordVPN (bản Chrome)…")
    req = urllib.request.Request(_CRX_URL, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    if not data or data[:4] != b"Cr24":
        raise ValueError("Không tải được CRX NordVPN (Web Store trả về lạ).")
    shutil.rmtree(EXT_DIR, ignore_errors=True)
    _unpack_crx(data, EXT_DIR)
    log("Đã cài extension NordVPN.")
    d = ext_dir()
    if not d:
        raise ValueError("Giải nén xong nhưng không thấy manifest.json.")
    return d


# ---------- profile dùng chung + vòng đời ----------
def recycle_count() -> int:
    """Chạy bao nhiêu acc thì làm mới profile dùng chung (tối thiểu 1)."""
    try:
        return max(1, int(config.get("nordvpn_recycle") or 10))
    except (TypeError, ValueError):
        return 10


def chrome_exe() -> str:
    """Tìm chrome.exe THẬT trong thư mục Profile/ (Chrome Portable).

    Dùng Chrome thật để qua Cloudflare khi đăng nhập NordVPN. Trống nếu không có.
    """
    if not os.path.isdir(PROFILE_TEMPLATE):
        return ""
    # Vị trí chuẩn của Google Chrome Portable, rồi mới quét rộng.
    guess = os.path.join(PROFILE_TEMPLATE, "GoogleChromePortable", "App",
                         "Chrome-bin", "chrome.exe")
    if os.path.isfile(guess):
        return guess
    for root, _dirs, files in os.walk(PROFILE_TEMPLATE):
        if "chrome.exe" in files:
            return os.path.join(root, "chrome.exe")
    return ""


def template_profile_dir() -> str:
    """User-data-dir mẫu bên trong Chrome Portable (profile người dùng đã dựng).

    Google Chrome Portable lưu profile ở GoogleChromePortable/Data/profile.
    Trả đường dẫn nếu đã có dữ liệu (đã chạy/đăng nhập ít nhất 1 lần), ngược lại "".
    """
    exe = chrome_exe()
    if not exe:
        return ""
    # .../GoogleChromePortable/App/Chrome-bin/chrome.exe -> .../GoogleChromePortable
    portable_root = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
    prof = os.path.join(portable_root, "Data", "profile")
    try:
        if os.path.isdir(prof) and any(os.scandir(prof)):
            return prof
    except OSError:
        pass
    return ""


def _copy_tree_into(src: str, dst: str) -> None:
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        s = os.path.join(src, name)
        d = os.path.join(dst, name)
        try:
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
        except OSError:
            pass


def shared_profile() -> str:
    """Đường dẫn profile Chromium dùng chung (tạo nếu chưa có).

    Nếu profile dùng chung đang trống và có profile mẫu trong Chrome Portable thì
    CHÉP profile mẫu sang (để dùng lại NordVPN/cookie đã đăng nhập).
    """
    try:
        has_data = os.path.isdir(SHARED_PROFILE) and any(os.scandir(SHARED_PROFILE))
    except OSError:
        has_data = False
    if not has_data:
        tpl = template_profile_dir()
        if tpl:
            shutil.rmtree(SHARED_PROFILE, ignore_errors=True)
            _copy_tree_into(tpl, SHARED_PROFILE)
    os.makedirs(SHARED_PROFILE, exist_ok=True)
    return SHARED_PROFILE


def profile_has_nordvpn() -> bool:
    """Profile dùng chung đã có sẵn extension NordVPN (chép từ Chrome Portable)?"""
    for prof in ("Default", "."):
        p = os.path.join(SHARED_PROFILE, prof, "Extensions", CHROME_EXT_ID)
        if os.path.isdir(p):
            return True
    return False


def delete_shared_profile() -> bool:
    """Xóa sạch profile dùng chung (để NordVPN/Hotmail đăng nhập lại từ đầu).

    Trả True nếu có xóa, False nếu vốn không tồn tại.
    """
    if not os.path.isdir(SHARED_PROFILE):
        return False
    shutil.rmtree(SHARED_PROFILE, ignore_errors=True)
    return True


def settings() -> dict:
    """Trả cài đặt NordVPN hiện tại."""
    return {
        "user": config.get("nordvpn_user") or "",
        "password": config.get("nordvpn_pass") or "",
        "country": config.get("nordvpn_country") or "United States",
        "city": config.get("nordvpn_city") or "",
    }


def save_settings(user: str, password: str, country: str, city: str) -> None:
    config.set("nordvpn_user", (user or "").strip())
    config.set("nordvpn_pass", password or "")
    config.set("nordvpn_country", (country or "").strip())
    config.set("nordvpn_city", (city or "").strip())


# ---------- danh sách quốc gia / thành phố ----------
_cache: list | None = None


def _load_countries() -> list:
    global _cache
    if _cache is not None:
        return _cache
    try:
        with open(_COUNTRIES_JSON, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        _cache = []
        return _cache
    out = []
    for c in raw:
        cities = sorted((t.get("name", "") for t in (c.get("cities") or [])
                         if t.get("name")), key=str.lower)
        out.append({"name": c.get("name", ""), "code": c.get("code", ""),
                    "cities": cities})
    out.sort(key=lambda c: c["name"].lower())
    _cache = out
    return _cache


def countries() -> list[str]:
    return [c["name"] for c in _load_countries() if c["name"]]


def cities(country: str) -> list[str]:
    for c in _load_countries():
        if c["name"] == country:
            return list(c["cities"])
    return []


def next_city(country: str, current: str) -> str:
    """Thành phố kế tiếp trong quốc gia (vòng tròn) — để đổi IP mỗi lần thử.

    Trống/không có danh sách -> trả "" (để NordVPN tự chọn trong nước).
    """
    ds = cities(country)
    if not ds:
        return ""
    if current not in ds:
        return ds[0]
    return ds[(ds.index(current) + 1) % len(ds)]
