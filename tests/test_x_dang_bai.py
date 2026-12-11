"""Auto dang X: khong thay o soan thi thu trang soan bai, hong thi phai de lai bang chung."""
import json
import os
import re
from types import SimpleNamespace

import pytest

from core import evidence, fbupload, nordvpn, procutil, xpost
from tests.conftest import GOC


@pytest.fixture
def x(tmp_path, monkeypatch):
    """Gia lap: moi lan mo trinh duyet, agent bao ra 1 trang thai trong ``kich_ban``."""
    nk = SimpleNamespace(urls=[], ho_so=[], dong=[], log=[], kich_ban=[], song=True)
    anh = tmp_path / "a.jpg"
    anh.write_bytes(b"x")
    prof = str(tmp_path / "p")
    os.makedirs(prof)

    class QL:
        def is_installed(self, _a): return True
        def profile_dir(self, _a): return prof
        def app_dir(self, _a): return str(tmp_path / "app")
        def configure(self, _a): pass
        def close(self, _a, wait=0.0): nk.dong.append(len(nk.urls))

    def mo(_m, _a, url, log=None):
        nk.urls.append(url)
        kb = nk.kich_ban.pop(0)
        if kb:
            with open(os.path.join(prof, xpost.RESULT_NAME), "w", encoding="utf-8") as fh:
                json.dump({"state": kb[0], "detail": kb[1], "log": ["seen: abc", f"{kb[0]}: {kb[1]}"]}, fh)
        return {"ok": True}

    def chup(profile, app, nhan, ghi, files=None, base_dir=""):
        # luc chup phai con: trinh duyet CHUA dong o luot nay, file ket qua CHUA xoa
        nk.ho_so.append((nhan, ghi, nk.dong.count(len(nk.urls)),
                         os.path.isfile(os.path.join(prof, xpost.RESULT_NAME))))

    monkeypatch.setattr(nordvpn, "mo_qua_cong_vpn", mo)
    monkeypatch.setattr(evidence, "capture", chup)
    monkeypatch.setattr(xpost.time, "sleep", lambda _s: None)
    monkeypatch.setattr(procutil.CanhTrinhDuyet, "da_dong", lambda _s: not nk.song)
    nk.dang = lambda **kw: xpost.upload(QL(), SimpleNamespace(id="acc1"), str(anh), "chu",
                                        log=nk.log.append, timeout=5, **kw)
    return nk


def test_khong_thay_o_soan_thi_thu_trang_soan_bai(x):
    x.kich_ban = [("no-composer", "x"), ("post-done", "")]
    assert "đã đăng" in x.dang()
    assert x.urls == [xpost.X_HOME_URL, xpost.X_COMPOSE_URL]


def test_dat_lich_thu_lai_van_giu_lich(x, monkeypatch):
    lich, gui = {"ngay": "14/12/2026", "gio": "21:05"}, []
    that = xpost._put_cmd
    monkeypatch.setattr(xpost, "_put_cmd", lambda *a, **k: (gui.append(k["lich"]), that(*a, **k)))
    x.kich_ban = [("no-composer", "x"), ("scheduled-done", "")]
    assert "đã đặt lịch" in x.dang(lich=lich)
    assert gui == [lich, lich]


def test_chi_thu_lai_mot_lan(x):
    x.kich_ban = [("no-composer", "x"), ("no-composer", "x")]
    with pytest.raises(fbupload.UploadError, match="ô soạn bài"):
        x.dang()
    assert len(x.urls) == 2


@pytest.mark.parametrize("st", ["post-error", "file-error", "publish-timeout", "logged-out", "x-locked"])
def test_loi_khac_khong_mo_lai(x, st):
    """Nhat la loi SAU khi bam Dang: mo lai = dang trung."""
    x.kich_ban = [(st, "x")]
    try:
        x.dang()
    except fbupload.UploadError:
        pass
    assert x.urls == [xpost.X_HOME_URL]


def test_hong_thi_luu_ho_so_truoc_khi_dong_trinh_duyet(x):
    x.kich_ban = [("schedule-failed", "không thấy ô chọn ngày/giờ")]
    with pytest.raises(fbupload.UploadError):
        x.dang(lich={"ngay": "14/12/2026", "gio": "21:05"})
    [(nhan, ghi, dong, con_file)] = x.ho_so
    assert "schedule-failed" in nhan and "seen: abc" in ghi
    assert dong == 0 and con_file


def test_dang_duoc_thi_khong_luu_ho_so(x):
    x.kich_ban = [("post-done", "")]
    x.dang()
    assert not x.ho_so


def test_bi_dong_giua_chung_thi_noi_dang_o_buoc_nao(x):
    x.kich_ban = [("seen", "cho o soan")]
    x.song = False
    with pytest.raises(fbupload.UploadError, match="Trình duyệt bị đóng giữa chừng.*cho o soan"):
        x.dang()
    assert len(x.ho_so) == 1 and len(x.urls) == 1


def test_chup_anh_hong_khong_keo_do_viec_dang(x, monkeypatch):
    def no(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(evidence, "capture", no)
    x.kich_ban = [("file-error", "x")]
    with pytest.raises(fbupload.UploadError, match="composer"):
        x.dang()


# ------------------------------------------------------------------ agent (doc chu trong file js)
@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "xpost_agent.js"), encoding="utf-8-sig") as f:
        return f.read()


def test_khong_nham_nut_quang_cao(js):
    mau = re.compile(re.search(r"var CHU_NUT_DANG = /(.+?)/i;", js).group(1), re.I)
    for chu in ("Post", "Đăng", "Schedule", "Lên lịch"):
        assert mau.search(chu)
    for chu in ("Promote", "Quảng bá", "Post and promote", "Posts", "Add post", "Unschedule"):
        assert not mau.search(chu)


def test_hop_lich_thieu_o_thi_dung_truoc_khi_xac_nhan(js):
    than = js[js.index('buoc === "dien-lich"'):js.index('buoc === "xac-nhan-lich"')]
    assert than.index("lichThieu(ket)") < than.index('report("schedule-failed"') < than.index('buoc = "xac-nhan-lich"')


def test_bai_hen_gio_khong_bao_gio_bam_post(js):
    than = js[js.index('buoc === "bam-dang"'):js.index('buoc === "cho-xong"')]
    assert than.index("cmd.lich && !laNutLenLich(doc)") < than.index("clickReal(")


# ------------------------------------------------ giao dien X moi (12/2026): textarea + bang lich thang
def test_nhan_ra_o_soan_textarea(js):
    """X moi bo testid, o soan la <textarea aria-label="What's happening?"> -> truoc day khong thay."""
    assert "qa(goc, 'textarea,[contenteditable=\"true\"]')" in js
    assert 'el.tagName === "TEXTAREA" ? el.value' in js


def test_hop_lich_moi_phai_dinh_video_truoc(js):
    """Nut Schedule cua hop moi dat lich LUON: chua co video ma bam = len lich bai chi co chu."""
    assert 'buoc = cmd.path && !daGan ? "xin-file" : "lich-moi"' in js
    moi = js[js.index('buoc === "lich-moi"'):js.index('buoc === "sau-lich-moi"')]
    assert moi.index('ketM === "ok"') < moi.index("cmd.dry") < moi.index("daBamPost = true") < moi.index("clickReal(win, nutM)")


def test_hop_lich_moi_khong_bam_post_khi_lich_chua_ap(js):
    sau = js[js.index('buoc === "sau-lich-moi"'):js.index('buoc === "xac-nhan-lich"')]
    assert "nutDangBam(doc) && laNutLenLich(doc)" in sau and sau.count("clickReal(") == 1
