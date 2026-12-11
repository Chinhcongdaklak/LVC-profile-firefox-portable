"""Acc Facebook chua co proxy: PHAI hoi nguoi dung truoc khi chay, khong tra loi = khong chay."""
import os
import subprocess
import threading
import time

import pytest

from core import fbgroup, hoi_proxy, profiles, proxy, proxy_acc
from core.store import Account
from tests.conftest import GOC

CK = "c_user=2002; xs=a"


@pytest.fixture(autouse=True)
def sach():
    proxy_acc._DANG_KY.clear()
    hoi_proxy.dat_lai()
    yield
    proxy_acc._DANG_KY.clear()
    hoi_proxy.dat_lai()


@pytest.fixture
def acc():
    a = Account(id="2002", cookie=CK)
    proxy_acc.dang_ky(a)
    return a


def _tra_loi(dong_y, tat_ca=False):
    hoi = []

    def hien(account, xong, cho):
        hoi.append(account.id)
        xong(dong_y, tat_ca)
    hoi_proxy.dat_hop_hoi(hien)
    return hoi


def test_co_proxy_thi_khong_hoi():
    hoi = _tra_loi(False)
    a = Account(id="1", proxy=proxy.parse("1.2.3.4:80").to_dict())
    assert hoi_proxy.xin_phep(a) and not hoi


def test_dong_y_thi_chay_va_khong_hoi_lai(acc):
    hoi = _tra_loi(True)
    assert hoi_proxy.xin_phep(acc) and hoi_proxy.xin_phep(acc)
    assert hoi == ["2002"]


def test_tu_choi_thi_khong_chay_bam_lai_sau_thi_hoi_lai(acc, monkeypatch):
    hoi = _tra_loi(False)
    assert not hoi_proxy.xin_phep(acc) and not hoi_proxy.xin_phep(acc)
    assert len(hoi) == 1                       # mot lan bam khong hien 2 hop
    monkeypatch.setattr(hoi_proxy, "NHO_TU_CHOI", 0)
    hoi_proxy.xin_phep(acc)
    assert len(hoi) == 2


def test_ap_dung_cho_tat_ca(acc):
    hoi = _tra_loi(True, tat_ca=True)
    assert hoi_proxy.xin_phep(acc) and hoi_proxy.xin_phep(Account(id="3"))
    assert hoi == ["2002"]


def test_khong_co_giao_dien_hoac_hop_hoi_hong_thi_khong_chay(acc, monkeypatch):
    assert not hoi_proxy.xin_phep(acc)
    monkeypatch.setattr(hoi_proxy, "NHO_TU_CHOI", 0)

    def hong(*a):
        raise RuntimeError("hong")
    hoi_proxy.dat_hop_hoi(hong)
    assert not hoi_proxy.xin_phep(acc)


def test_khong_ai_tra_loi_thi_khong_chay_va_dong_hop(acc):
    nhan = []
    hoi_proxy.dat_hop_hoi(lambda a, xong, cho: nhan.append((xong, cho)), cho=0.1)
    assert not hoi_proxy.xin_phep(acc)
    xong, cho = nhan[0]
    assert not cho()                           # hop con xep hang -> khong hien nua
    xong(True, True)                           # bam muon cung vo hieu
    assert not hoi_proxy.xin_phep(acc)


def test_nhieu_luong_cung_acc_chi_hoi_mot_lan(acc):
    hoi, ket = [], []

    def hien(a, xong, cho):
        hoi.append(a.id)
        threading.Timer(0.1, xong, (True, False)).start()
    hoi_proxy.dat_hop_hoi(hien)
    ts = [threading.Thread(target=lambda: ket.append(hoi_proxy.xin_phep(acc))) for _ in range(5)]
    [t.start() for t in ts]
    [t.join(5) for t in ts]
    assert ket == [True] * 5 and hoi == ["2002"]


def test_go_proxy_giua_chung_thi_phai_hoi(acc):
    hoi = _tra_loi(False)
    acc.set_proxy(proxy.parse("1.2.3.4:80"))
    assert hoi_proxy.xin_phep(acc)
    acc.proxy = {}
    assert not hoi_proxy.xin_phep(acc) and hoi


# ------------------------------------------------------------------ mo Firefox
@pytest.fixture
def ql(tmp_path, monkeypatch):
    q = profiles.ProfileManager.__new__(profiles.ProfileManager)
    q.hoi_proxy = True
    q.is_installed = lambda a: True
    q.app_dir = q.profile_dir = lambda a: str(tmp_path)
    q.firefox_exe = lambda a: str(tmp_path / "firefox.exe")
    q.configure = q._set_taskbar_id = lambda a: None
    q.close = lambda a, wait=0: 0
    q.mo = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **k: q.mo.append(args))
    return q


_MO = {"launch": ("https://facebook.com",), "mo_tay": ("https://facebook.com",),
       "launch_debug": ("https://facebook.com", 9222)}


@pytest.mark.parametrize("ham", _MO)
def test_tu_choi_thi_firefox_khong_mo(ql, acc, ham):
    _tra_loi(False)
    with pytest.raises(profiles.ProfileError, match="chưa có proxy"):
        getattr(ql, ham)(acc, *_MO[ham])
    assert not ql.mo


@pytest.mark.parametrize("ham", _MO)
def test_dong_y_thi_firefox_mo(ql, acc, ham):
    hoi = _tra_loi(True)
    getattr(ql, ham)(acc, *_MO[ham])
    assert len(ql.mo) == 1 and len(hoi) == 1


def test_acc_x_khong_bi_hoi(ql, acc):
    hoi = _tra_loi(False)
    ql.hoi_proxy = False
    ql.launch(acc)
    assert ql.mo and not hoi


def test_app_bat_hoi_cho_facebook():
    with open(os.path.join(GOC, "ui", "app.py"), encoding="utf-8") as f:
        s = f.read()
    assert "self.manager.hoi_proxy = True" in s and "hoi_proxy.dat_hop_hoi(" in s


# ------------------------------------------------------------------ request bang Python
@pytest.mark.parametrize("dong_y", [True, False])
def test_request_cookie_va_token(acc, dong_y):
    _tra_loi(dong_y)
    proxy_acc.dang_ky_token("TOK", acc)
    for px in (proxy_acc.theo_cookie(CK), proxy_acc.theo_token("TOK"), proxy_acc.chon(acc.get_proxy(), CK)):
        assert (px is None) if dong_y else proxy_acc.bi_chan(px)


def test_tu_choi_thi_khong_tai_media(acc):
    _tra_loi(False)
    with pytest.raises(fbgroup.FbGroupError):
        fbgroup._opener(acc.get_proxy(), CK)


def test_request_vo_danh_khong_hoi():
    hoi = _tra_loi(False)
    assert proxy_acc.chon(proxy.Proxy(), "sid=1") is None and not hoi
