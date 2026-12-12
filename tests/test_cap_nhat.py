"""Bo cap nhat: sai o day la hong tool tren MOI may nguoi dung."""
import hashlib
import io
import json
import os
import urllib.error
from types import SimpleNamespace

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

    def mo(url, nhi_phan=False, timeout=30, dau=None):
        if url == capnhat.API:
            tep = [{"name": capnhat.TEN_TEP_PHAT_HANH, "browser_download_url": "exe", "size": gh["co"]}]
            if gh["mo_ta"] is not None:
                tep.append({"name": capnhat.TEN_MO_TA, "browser_download_url": "mota"})
            return _Tra(json.dumps({"tag_name": gh["ban"], "assets": tep}).encode())
        return _Tra(json.dumps(gh["mo_ta"]).encode() if url == "mota" else gh["tai"])

    monkeypatch.setattr(capnhat, "_mo", mo)
    monkeypatch.setattr(capnhat, "_ngu", lambda giay: None)
    gh["goc"] = tmp_path
    gh["bo"] = capnhat.BoCapNhat(goc=str(tmp_path), log=lambda m: None)
    gh["exe"] = lambda: (tmp_path / capnhat.TEN_EXE).read_bytes()
    return gh


@pytest.mark.parametrize("a, b, kq", [("1.10.0", "1.9.0", 1), ("v1.0", "1.0.0", 0), ("1.6.2", "1.6.3", -1)])
def test_so_sanh_ban(a, b, kq):
    assert capnhat.so_sanh(a, b) == kq


def test_ten_tep_khop_voi_ma_phat_hanh():
    for c, p in (("KHO", "KHO_GITHUB"), ("TEN_EXE", "TEN_EXE"), ("TEN_TEP_PHAT_HANH", "TEN_TEP_PHAT_HANH"),
                 ("TEN_EXE_CU", "TEN_EXE_CU"), ("TEN_MO_TA", "TEN_MO_TA"), ("TEN_FILE_PHIEN_BAN", "TEN_FILE_PHIEN_BAN"),
                 ("TEN_UPDATER", "TEN_UPDATER")):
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


# ------------------------------------------------------------------ mang cham / dut giua chung
# Loi that 11/12/2026: tai duoc ~50 MB thi tut con ~20 KB/s, khong bao loi -> cua so dung yen nhu treo.
KB = 1024
TEP = bytes(range(256)) * 4 * 4000                  # ~4 MB, moi doan mot khac
MA = hashlib.sha256(TEP).hexdigest()


class _MayChu:
    """May chu + dong ho gia. ``kieu`` = cach cu xu cua tung ket noi: (byte moi giay, so byte roi dut | None)."""

    def __init__(self, monkeypatch, kieu, *, range_ok=True, the=('"a"',), loi=0):
        self.kieu, self.range_ok, self.the, self.loi = kieu, range_ok, the, loi
        self.gio, self.tu = 0.0, []
        monkeypatch.setattr(capnhat, "_mo", self.mo)
        monkeypatch.setattr(capnhat, "_gio", lambda: self.gio)
        monkeypatch.setattr(capnhat, "_ngu", self.ngu)

    def ngu(self, giay):
        self.gio += giay

    def mo(self, url, nhi_phan=False, timeout=30, dau=None):
        n = len(self.tu)
        assert n < 300, "noi lai mai khong dung"
        tu = int((dau or {}).get("Range", "bytes=0-")[6:-1])
        self.tu.append(tu)
        if n < self.loi:
            raise urllib.error.URLError("mat mang")
        toc, dut = self.kieu[min(n, len(self.kieu) - 1)]
        co = self.range_ok and tu > 0
        tu = tu if co else 0
        chu, vi = self, {"tu": tu}

        class R:
            status = 206 if co else 200
            headers = {"ETag": chu.the[min(n, len(chu.the) - 1)],
                       "Content-Range": "bytes %d-%d/%d" % (tu, len(TEP) - 1, len(TEP))}
            __enter__ = lambda s: s
            __exit__ = lambda s, *a: None

            def read1(s, so):
                so = min(so, 16 * KB, toc)
                if dut is not None:
                    so = min(so, tu + dut - vi["tu"])
                k = TEP[vi["tu"]:vi["tu"] + so]
                vi["tu"] += len(k)
                chu.gio += len(k) / toc
                return k
            read = read1
        return R()


NHANH, CHAM = 4000 * KB, 17 * KB


def _tai(tmp_path, tong=len(TEP), **kw):
    kq = capnhat.tai_ve("exe", str(tmp_path / "tam"), tong, **kw)
    return kq, (tmp_path / "tam").read_bytes()


def test_mang_tot_thi_chi_noi_mot_lan(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(NHANH, None)])
    assert _tai(tmp_path) == ((MA, len(TEP)), TEP) and m.tu == [0]


def test_tut_toc_do_thi_noi_lai_tai_tiep(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(CHAM, None), (NHANH, None)])
    tin = []
    assert _tai(tmp_path, noi=tin.append) == ((MA, len(TEP)), TEP)
    assert len(m.tu) == 2 and m.tu[1] > 0 and m.gio < 30 and "chậm" in tin[0]      # cham mai thi mat 4 phut


def test_dut_giua_chung_thi_tai_tiep(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(NHANH, 1000 * KB), (NHANH, None)])
    assert _tai(tmp_path) == ((MA, len(TEP)), TEP) and m.tu == [0, 1000 * KB]


def test_mat_mang_mot_luc_thi_thu_lai(tmp_path, monkeypatch):
    _MayChu(monkeypatch, [(NHANH, None)], loi=3)
    assert _tai(tmp_path) == ((MA, len(TEP)), TEP)


def test_mat_mang_han_thi_bao_loi(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(NHANH, None)], loi=999)
    with pytest.raises(RuntimeError):
        _tai(tmp_path)
    assert m.gio < 60


def test_mang_von_da_cham_thi_van_tai_xong(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(CHAM, None)])
    assert _tai(tmp_path) == ((MA, len(TEP)), TEP) and len(m.tu) <= 8


@pytest.mark.parametrize("kw", [{"range_ok": False}, {"the": ('"a"', '"b"')}], ids=["khong-cho-tai-tiep", "file-da-doi"])
def test_khong_noi_tiep_duoc_thi_tai_lai_tu_dau(tmp_path, monkeypatch, kw):
    _MayChu(monkeypatch, [(NHANH, 1000 * KB), (NHANH, None)], **kw)
    assert _tai(tmp_path) == ((MA, len(TEP)), TEP)


def test_nguoi_dung_dung_thi_thoi(tmp_path, monkeypatch):
    m = _MayChu(monkeypatch, [(NHANH, None)])
    with pytest.raises(RuntimeError, match="dừng"):
        _tai(tmp_path, dung=lambda: True)
    assert len(m.tu) == 1


# ------------------------------------------------------------------ tool tu thay bo cap nhat
@pytest.fixture
def kem(may, monkeypatch):
    """Thu muc tool co bo cap nhat cu; Release co bo moi."""
    f = may["goc"] / capnhat.TEN_UPDATER
    f.write_bytes(b"BO CU")
    d = {"assets": [{"name": capnhat.TEN_UPDATER, "browser_download_url": "up", "size": len(MOI),
                     "digest": "sha256:" + hashlib.sha256(MOI).hexdigest()}]}
    return SimpleNamespace(f=f, d=d, tep=d["assets"][0], may=may,
                           chay=lambda: capnhat.lam_moi_bo_cap_nhat(str(may["goc"]), d))


def test_tu_thay_bo_cap_nhat_cu(kem):
    assert kem.chay() is True and kem.f.read_bytes() == MOI
    kem.may["tai"] = b"khong duoc tai lai"
    assert kem.chay() is False and kem.f.read_bytes() == MOI


def test_thieu_bo_cap_nhat_thi_tai_ve(kem):
    kem.f.unlink()
    assert kem.chay() is True and kem.f.read_bytes() == MOI


@pytest.mark.parametrize("hong", ["sai-ma", "khong-co-ma", "release-khong-co", "tai-cut", "dang-chay"])
def test_khong_chac_thi_giu_bo_cu(kem, monkeypatch, hong):
    if hong == "sai-ma":
        kem.may["tai"] = b"EXE BAN GIA"
    elif hong == "khong-co-ma":
        kem.tep["digest"] = None
    elif hong == "release-khong-co":
        kem.d["assets"] = []
    elif hong == "tai-cut":
        kem.may["tai"] = b"EXE"
    else:
        monkeypatch.setattr(capnhat, "cho_nha_file", lambda *a, **k: True)
    assert kem.chay() is False and kem.f.read_bytes() == b"BO CU"
    assert not list(kem.may["goc"].glob("*.tai_tam"))


@pytest.mark.parametrize("ma_nguon, goi", [(False, 1), (True, 0)])
def test_mo_tool_len_thi_thay_bo_cap_nhat(monkeypatch, ma_nguon, goi):
    """Chi hoi GitHub MOT lan (ca cong ty chung IP, hoi nhieu bi chan); chay tu ma nguon thi khong dung toi file."""
    from ui import nut_capnhat
    hoi, thay = [], []

    class Luong:
        def __init__(self, target, **k):
            self.start = target
    monkeypatch.setattr(nut_capnhat, "threading", SimpleNamespace(Thread=Luong))
    monkeypatch.setattr(nut_capnhat, "la_ma_nguon", lambda: ma_nguon)
    monkeypatch.setattr(nut_capnhat, "phien_ban_hien", lambda: "1.0.0")
    monkeypatch.setattr(capnhat, "doc_release", lambda: hoi.append(1) or {
        "tag_name": "v1.1.0", "assets": [{"name": capnhat.TEN_TEP_PHAT_HANH, "browser_download_url": "x"}]})
    monkeypatch.setattr(capnhat, "lam_moi_bo_cap_nhat", lambda goc, d: thay.append(d))
    hien = []
    n = SimpleNamespace(app=SimpleNamespace(_post=lambda f: f()), _hien=lambda *a: hien.append(a[0]))
    nut_capnhat.NutCapNhat._hoi(n)
    assert (hien, len(hoi), len(thay)) == (["1.1.0"], 1, goi)


# ------------------------------------------------------------------ phat hanh xong thi tai thu mot luot
@pytest.fixture
def vua_phat_hanh(may, monkeypatch, tmp_path):
    import phat_hanh
    (tmp_path / "goc" / "dist").mkdir(parents=True)
    monkeypatch.setattr(phat_hanh, "GOC", str(tmp_path / "goc"))
    ma = "sha256:" + hashlib.sha256(MOI).hexdigest()
    rel = {"assets": [{"name": n, "browser_download_url": "exe", "size": len(MOI), "digest": ma}
                      for n in ("LVC.firefox.exe", "LVCProfileUpdate.exe", "capnhat.json")]}
    return SimpleNamespace(may=may, chay=lambda: phat_hanh.tai_thu(rel), con=lambda: os.listdir(tmp_path / "goc" / "dist"))


def test_phat_hanh_xong_tai_thu_cac_exe(vua_phat_hanh, capsys):
    vua_phat_hanh.chay()
    chu = capsys.readouterr().out
    assert chu.count("khớp") == 2 and "capnhat.json" not in chu
    assert vua_phat_hanh.con() == []                # khong de lai file rac trong dist


@pytest.mark.parametrize("hong", ["sai-file", "mat-mang"])
def test_tai_thu_hong_thi_chi_bao_khong_lam_hong_luot_phat_hanh(vua_phat_hanh, monkeypatch, capsys, hong):
    if hong == "sai-file":
        vua_phat_hanh.may["tai"] = b"EXE BAN GIA"
    else:
        def mo(*a, **k):
            raise urllib.error.URLError("mat mang")
        monkeypatch.setattr(capnhat, "_mo", mo)
    vua_phat_hanh.chay()
    assert "⚠️" in capsys.readouterr().out and vua_phat_hanh.con() == []


def test_hien_toc_do_de_khong_tuong_bi_treo(monkeypatch):
    gio = [100.0]
    monkeypatch.setattr(capnhat, "_gio", lambda: gio[0])
    toc = capnhat.do_toc_do()
    assert toc(0) == ""                             # chua du so lieu
    gio[0] += 2
    assert toc(40 * 1024) == " · 20 KB/s"
    gio[0] += 2
    assert toc(40 * 1024 + 10 * 1024 * 1024) == " · 5.0 MB/s"
    gio[0] += 0.1
    assert toc(60 * 1024 * 1024) == " · 5.0 MB/s"   # khong nhay so lien tuc


def test_tai_thu_lau_qua_thi_thoi(vua_phat_hanh, monkeypatch, capsys):
    import phat_hanh
    monkeypatch.setattr(phat_hanh, "TAI_THU_TOI_DA", -1)
    vua_phat_hanh.chay()
    assert capsys.readouterr().out.count("⚠️") == 2


def test_buoc_tai_thu_loi_thi_van_tinh_la_phat_hanh_xong(tmp_path, monkeypatch):
    """Cua so Phat hanh thay ma loi se tra so ban ve cu, du ban moi da len GitHub."""
    import phat_hanh
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / phat_hanh.TEN_EXE).write_bytes(MOI)
    monkeypatch.setattr(phat_hanh, "GOC", str(tmp_path))
    monkeypatch.setattr(phat_hanh, "doc_token", lambda: "x")
    monkeypatch.setattr(phat_hanh, "repo_trong", lambda t: False)
    monkeypatch.setattr(phat_hanh, "tim_release", lambda t, tag: {"id": 1, "assets": []})
    monkeypatch.setattr(phat_hanh, "day_tep", lambda *a, **k: None)

    def hong(rel):
        raise OSError("mat mang")
    monkeypatch.setattr(phat_hanh, "tai_thu", hong)
    assert phat_hanh.main([]) == 0
