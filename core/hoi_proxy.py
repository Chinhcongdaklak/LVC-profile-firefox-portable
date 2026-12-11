"""Acc Facebook CHUA CO PROXY -> hoi nguoi dung "co muon chay khong" truoc khi dung IP may.

Moi duong chay acc Facebook goi ``xin_phep(account)``: ProfileManager (mo Firefox) va proxy_acc
(request bang Python). Khong hoi duoc (khong co giao dien, hop hoi hong, het gio) = KHONG chay.

Module thuan: giao dien cam hop hoi vao qua ``dat_hop_hoi``.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

#: Cho nguoi dung tra loi toi da bao lau (giay). Het gio = khong chay, de lich dang khong treo mai.
CHO = 120.0
#: Vua tu choi thi khong hoi lai trong chung nay giay: mot lan bam co the goi nhieu buoc.
NHO_TU_CHOI = 30.0
#: "Ap dung cho moi acc" co hieu luc bao lau (giay) -> khong bao trum viec bam ve sau.
NHO_TAT_CA = 600.0

_hien: Optional[Callable] = None
_cho = CHO
_khoa = threading.Lock()          # bao ve cac bien duoi; khong giu luc dang cho nguoi dung
_luot = threading.Lock()          # luong nen xep hang, moi luc mot hop hoi
_dong_y: set = set()              # id acc da dong y (toi khi tat tool)
_tu_choi: dict = {}               # id acc -> thoi diem tu choi
_tat_ca: Optional[tuple] = None   # (cau tra loi, thoi diem)


def dat_hop_hoi(hien: Optional[Callable], cho: float = CHO) -> None:
    """``hien(account, xong, con_cho)``: hien hop hoi roi goi ``xong(dong_y, tat_ca)``.

    ``con_cho()`` = False nghia la khong ai doi nua -> dung hien / dong hop. Goi tu luong chinh
    thi ``hien`` phai cho xong moi tra ve; tu luong nen thi chi xep hang.
    """
    global _hien, _cho
    _hien, _cho = hien, cho


def dat_lai() -> None:
    global _tat_ca
    dat_hop_hoi(None)
    _dong_y.clear()
    _tu_choi.clear()
    _tat_ca = None


def co_proxy(account) -> bool:
    try:
        return bool(account.get_proxy().enabled)
    except Exception:  # noqa: BLE001  (khong doc duoc proxy -> coi nhu khong co -> hoi)
        return False


def _ma(account) -> str:
    return str(getattr(account, "id", "") or "")


def da_biet(account) -> Optional[bool]:
    """True/False neu khong can hoi; None = phai hoi. Viec chay ngam dung ham nay de khoi bat hop."""
    if co_proxy(account):
        return True
    ma, gio = _ma(account), time.monotonic()
    with _khoa:
        if ma in _dong_y:
            return True
        if _tat_ca is not None and gio - _tat_ca[1] < NHO_TAT_CA:
            return _tat_ca[0]
        if ma in _tu_choi and gio - _tu_choi[ma] < NHO_TU_CHOI:
            return False
    return None


def xin_phep(account) -> bool:
    """Duoc chay acc nay khong? Chua co proxy thi hoi nguoi dung."""
    biet = da_biet(account)
    if biet is not None:
        return biet
    if threading.current_thread() is threading.main_thread():
        return _hoi(account)      # khong xep hang: luong nen dang doi chinh luong nay ve hop hoi
    with _luot:
        biet = da_biet(account)   # luong truoc co the vua hoi xong dung acc nay
        return _hoi(account) if biet is None else biet


def _hoi(account) -> bool:
    global _tat_ca
    xong = threading.Event()
    ket = {"dong_y": False, "tat_ca": False, "het": False}

    def tra_loi(dong_y, tat_ca=False) -> None:
        if not ket["het"] and not xong.is_set():
            ket["dong_y"], ket["tat_ca"] = bool(dong_y), bool(tat_ca)
            xong.set()

    if _hien is not None:
        try:
            _hien(account, tra_loi, lambda: not ket["het"] and not xong.is_set())
            xong.wait(_cho)
        except Exception:  # noqa: BLE001  (hop hoi hong -> khong chay)
            pass
    ket["het"] = True
    ma, gio = _ma(account), time.monotonic()
    with _khoa:
        if ket["tat_ca"]:
            _tat_ca = (ket["dong_y"], gio)
        if ket["dong_y"]:
            _dong_y.add(ma)
        else:
            _tu_choi[ma] = gio
    return ket["dong_y"]


def ly_do(account) -> str:
    return f"Acc {_ma(account)} chưa có proxy — không chạy (bạn chưa đồng ý dùng IP máy)."
