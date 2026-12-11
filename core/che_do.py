"""CHE DO DEV — chay ban sua code SONG SONG voi ban .exe dang lam viec tren cung may.

Bat bang bien moi truong LVC_DEV=1 (run_dev.bat dat san). Ban .exe dong goi LUON bo qua bien
nay, nen may nguoi dung khong bao gio vao nham che do DEV.

Tach nhung thu hai ban dung chung theo MAY / theo tai khoan Windows: khoa "mot ban", muc mo cung
Windows, phien dang nhap va cong BiDi. data/ va profile/ da rieng san (nam canh ma nguon).

Module nay KHONG import gi cua du an de noi nao cung goi duoc.
"""

import os
import sys

LA_DEV = os.environ.get("LVC_DEV") == "1" and not getattr(sys, "frozen", False)

#: Cach xa cac cong cua ban lam viec (9337 + so luong quet, 9357, 9366).
_LECH_CONG = 1000


def tieu_de(ten: str) -> str:
    """Tieu de cua so. Dat [DEV] o DAU: ban lam viec tim cua so cua no theo chuoi mo dau."""
    return f"[DEV] {ten}" if LA_DEV else ten


def cong(so: int) -> int:
    """Cong BiDi: hai ban mo cung cong la dieu khien nham trinh duyet cua nhau."""
    return so + _LECH_CONG if LA_DEV else so
