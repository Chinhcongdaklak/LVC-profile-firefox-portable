"""Duong dan cho loi LVC Read Hotmail khi chay TRONG LVC Firefox.

base_dir() = <LVC>/data/rhm : moi du lieu cua phan Hotmail (data/config.json, data/profiles/<email>,
data/tempmail_accounts.json...) nam GOM o day, KHONG dung toi data/ cua Facebook.
Chromium 126: tim lan luot o <LVC>/chromium_126, <LVC>/data/rhm/chromium_126, roi thu muc tool LVC Read Hotmail.
"""

from __future__ import annotations

import os
import sys


def lvc_goc() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def base_dir() -> str:
    d = os.path.join(lvc_goc(), "data", "rhm")
    os.makedirs(d, exist_ok=True)
    return d


#: Cac thu muc goc co the chua chromium_126 / nordvpn_ext (tool LVC Read Hotmail cai tren may).
TOOL_GOC = [r"D:\congcode\LVC readrehotmail", r"G:\congcode\LVC readrehotmail"]


def tim(ten: str, tep: str = "") -> str:
    """Duong dan toi <goc>/<ten>[/<tep>] dau tien co that; khong co -> ""."""
    for goc in [lvc_goc(), base_dir()] + TOOL_GOC:
        p = os.path.join(goc, ten, tep) if tep else os.path.join(goc, ten)
        if (os.path.isfile(p) if tep else os.path.isdir(p)):
            return p
    return ""


def chromium_exe() -> str:
    return tim("chromium_126", "chrome.exe")


def resource(name: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or lvc_goc()
    return os.path.join(base, name)
