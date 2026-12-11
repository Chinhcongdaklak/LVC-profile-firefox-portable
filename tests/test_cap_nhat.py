"""Bo cap nhat: sai o day la hong tool tren MOI may nguoi dung."""
import hashlib
import io
import json
import os
import urllib.error

import pytest

import capnhat
from core import phien_ban

MOI = b"EXE BAN MOI"


class _Tra(io.BytesIO):
    headers = {}


@pytest.fixture
def may(tmp_path, monkeypatch):
    """May nguoi dung dang cai 1.0.0; GitHub gia co 1.1.0."""
    (tmp_path / capnhat.TEN_EXE).write_bytes(b"EXE CU")
    (tmp_path / capnhat.TEN_FILE_PHIEN_BAN).write_text("1.0.0")
    gh = {"mo_ta": {"phien_ban": "1.1.0", "sha256": hashlib.sha256(MOI).hexdigest()}, "tai": MOI, "ban": "v1.1.0",
          "co": len(MOI)}

    def mo(url, nhi_phan=False, timeout=30):
        if url == capnhat.API:
            tep = [{"name": capnhat.TEN_TEP_PHAT_HANH, "browser_download_url": "exe", "size": gh["co"]}]
            if gh["mo_ta"] is not None:
                tep.append({"name": capnhat.TEN_MO_TA, "browser_download_url": "mota"})
            return _Tra(json.dumps({"tag_name": gh["ban"], "assets": tep}).encode())
        return _Tra(json.dumps(gh["mo_ta"]).encode() if url == "mota" else gh["tai"])

    monkeypatch.setattr(capnhat, "_mo", mo)
    gh["goc"] = tmp_path
    gh["bo"] = capnhat.BoCapNhat(goc=str(tmp_path), log=lambda m: None)
    gh["exe"] = lambda: (tmp_path / capnhat.TEN_EXE).read_bytes()
    return gh


@pytest.mark.parametrize("a, b, kq", [("1.10.0", "1.9.0", 1), ("v1.0", "1.0.0", 0), ("1.6.2", "1.6.3", -1)])
def test_so_sanh_ban(a, b, kq):
    assert capnhat.so_sanh(a, b) == kq


def test_ten_tep_khop_voi_ma_phat_hanh():
    for c, p in (("KHO", "KHO_GITHUB"), ("TEN_EXE", "TEN_EXE"), ("TEN_TEP_PHAT_HANH", "TEN_TEP_PHAT_HANH"),
                 ("TEN_EXE_CU", "TEN_EXE_CU"), ("TEN_MO_TA", "TEN_MO_TA"), ("TEN_FILE_PHIEN_BAN", "TEN_FILE_PHIEN_BAN")):
        assert getattr(capnhat, c) == getattr(phien_ban, p)


def test_cap_nhat_thanh_cong(may):
    xong, _ = may["bo"].chay()
    assert xong and may["exe"]() == MOI
    assert capnhat.phien_ban_dang_cai(str(may["goc"])) == "1.1.0"
    assert sorted(os.listdir(may["goc"])) == sorted([capnhat.TEN_EXE, capnhat.TEN_FILE_PHIEN_BAN])


def test_dang_ban_moi_nhat_thi_khong_tai(may):
    (may["goc"] / capnhat.TEN_FILE_PHIEN_BAN).write_text("1.1.0")
    assert may["bo"].chay()[0] is False
    assert may["exe"]() == b"EXE CU"


@pytest.mark.parametrize("tai", [b"EXE BAN GIA", b"EXE"], ids=["sai-ma-kiem-tra", "tai-cut"])
def test_file_hong_thi_giu_ban_cu(may, tai):
    may["tai"] = tai
    assert may["bo"].chay()[0] is False
    assert may["exe"]() == b"EXE CU"
    assert not list(may["goc"].glob("*.tai_tam"))


def test_thay_luon_exe_ten_cu(may):
    cu = may["goc"] / capnhat.TEN_EXE_CU[0]
    cu.write_bytes(b"EXE CU")
    may["bo"].chay()
    assert cu.read_bytes() == MOI


def test_tool_dang_chay_thi_khong_thay(may, monkeypatch):
    monkeypatch.setattr(capnhat, "cho_nha_file", lambda *a, **k: True)
    assert may["bo"].chay()[0] is False
    assert may["exe"]() == b"EXE CU"


@pytest.mark.xfail(reason="LOI THAT: thieu ma kiem tra SHA-256 ma van cai", raises=AssertionError)
def test_thieu_ma_kiem_tra_thi_khong_duoc_cai(may):
    may["mo_ta"], may["tai"] = None, b"EXE BAN GIA"       # cung do dai voi MOI
    may["bo"].chay()
    assert may["exe"]() == b"EXE CU"


@pytest.mark.xfail(reason="LOI THAT: loi chung chi HTTPS thi bo luon kiem tra", raises=AssertionError)
def test_loi_chung_chi_thi_phai_dung(monkeypatch):
    goi = []

    def urlopen(req, timeout=0, context=None):
        goi.append(context)
        if len(goi) == 1:
            raise urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")
        return _Tra(b"{}")
    monkeypatch.setattr(capnhat.urllib.request, "urlopen", urlopen)
    try:
        capnhat._mo("https://api.github.com")
    except urllib.error.URLError:
        pass
    assert all(c is None or c.verify_mode == capnhat.ssl.CERT_REQUIRED for c in goi)
