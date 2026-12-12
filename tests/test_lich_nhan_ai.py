"""Trang DAT LICH bat Gan nhan AI: dang truc tiep fanpage, hen gio trong hop "Reel settings"."""
import types
from datetime import datetime

import pytest

from core import autoup, fbbusiness, fbupload

CFG = autoup.AutoUpConfig
LICH = {"ngay": "14/12/2026", "gio": "20:30", "hom_nay": "11/12/2026"}


def test_trang_lich_cu_van_qua_business():
    """File cu luu san nhan_ai=True cho moi trang -> khong duoc coi la da bat."""
    c = CFG.from_dict({"target_kind": "lich", "method": "browser", "nhan_ai": True})
    assert c.is_lich and not c.is_truc_tiep


def test_bat_nhan_ai_thi_dang_truc_tiep_va_chi_dang_video(tmp_path):
    job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "j.json"))
    job.config = CFG.from_dict({"target_kind": "lich", "method": autoup.CACH_TRUC_TIEP})
    assert job.config.is_lich and job.config.is_truc_tiep
    assert job.effective_kind() == "video"


def test_gio_hen_kem_ngay_hom_nay_theo_dong_ho_trinh_duyet(tmp_path):
    """Agent can "hom nay" cua trinh duyet de doi chieu dong "Today at ..." Facebook hien."""
    job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "j.json"))
    job.config = CFG.from_dict({"target_kind": "lich", "mui_gio": "Asia/Ho_Chi_Minh"})
    job._lich_chay = {"dang": "20:00"}
    now = datetime(2026, 12, 11, 3, 0).astimezone()
    may = now.replace(tzinfo=None)
    h = job.lich_gio_hen(may, mui_gio_trinh_duyet="America/Los_Angeles")
    from core import lich_dang as ld
    assert h["hom_nay"] == now.astimezone(ld.vung("America/Los_Angeles")).strftime("%d/%m/%Y")
    assert job.lich_gio_hen(may)["hom_nay"] == "11/12/2026"


# ---------------------------------------------------------------- giao lenh cho trinh duyet
@pytest.fixture
def dang(tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    ghi = {"lenh": None}
    monkeypatch.setattr(fbbusiness, "clear", lambda p: None)
    monkeypatch.setattr(fbbusiness, "put_command", lambda p, **k: ghi.update(lenh=k))
    monkeypatch.setattr(fbbusiness, "dat_quyen_page", lambda *a: True)
    monkeypatch.setattr(fbbusiness, "id_trang_moi", lambda *a, **k: "61500000000001")
    monkeypatch.setattr(fbbusiness, "app_dir_cua", lambda *a: "")
    monkeypatch.setattr(fbbusiness, "_ho_so", lambda *a: None)
    from core import fblocale
    monkeypatch.setattr(fblocale, "bo_quyen_page", lambda p: "")
    manager = types.SimpleNamespace(profile_dir=lambda a: str(tmp_path), close=lambda *a, **k: None,
                                    launch=lambda *a, **k: None)

    def chay(state, detail="", lich=LICH):
        def cho(profile, trang_thai, **k):
            assert state in trang_thai, f"khong ai cho trang thai {state}"
            return {"state": state, "detail": detail}
        monkeypatch.setattr(fbbusiness, "wait_state", cho)
        return fbbusiness.upload_truc_tiep(manager, types.SimpleNamespace(id="a"), "page", "1",
                                           str(video), lich=lich)
    chay.ghi = ghi
    return chay


def test_lenh_mang_gio_hen_va_bao_da_dat_lich(dang):
    kq = dang("publish-done")
    assert dang.ghi["lenh"]["lich"] == LICH and dang.ghi["lenh"]["nhanAi"] is True
    assert "đặt lịch" in kq and "14/12/2026 20:30" in kq


def test_khong_hen_thi_lenh_khong_co_lich(dang):
    assert dang("publish-done", lich=None) == "đã đăng thẳng lên fanpage"
    assert dang.ghi["lenh"]["lich"] is None


def test_hen_gio_hong_thi_bao_loi(dang):
    with pytest.raises(fbbusiness.BusinessError, match="schedule-failed"):
        dang("schedule-failed", "không thấy ô giờ")


# ---------------------------------------------------------------- App chon duong dang
@pytest.fixture
def duong_dang(monkeypatch):
    from core import an_cua_so
    from ui.app import App
    monkeypatch.setattr(an_cua_so, "danh_dau", lambda *a: None)
    goi, kho, bao = [], {}, []
    nha = types.SimpleNamespace(
        manager=None, store=types.SimpleNamespace(get=lambda i: None), set_status=lambda m: None,
        autoup=types.SimpleNamespace(set_uploader_factory=lambda f: kho.update(f=f)),
        _mui_gio_acc=lambda cfg, acc, job=None: "America/New_York",
        _upload_truc_tiep=lambda *a, **k: goi.append(("truc_tiep", k.get("lich"))),
        _upload_via_browser=lambda *a, **k: goi.append(("business", k.get("lich"))))
    App._wire_uploader(nha)

    def chay(hen=LICH, **cfg):
        goi.clear()
        tz = []
        job = types.SimpleNamespace(
            config=CFG.from_dict({"page_id": "1", **cfg}), pick_account=lambda: "a",
            lich_gio_hen=lambda mui_gio_trinh_duyet="": (tz.append(mui_gio_trinh_duyet), hen)[1],
            bao_gio_hen=bao.append)
        kho["f"](job)("v.mp4", "mo ta")
        return goi, tz
    chay.goi, chay.bao = goi, bao
    return chay


def test_lich_bat_nhan_ai_di_truc_tiep_kem_gio_hen(duong_dang):
    goi, tz = duong_dang(target_kind="lich", method="truc_tiep")
    assert goi == [("truc_tiep", LICH)] and tz == ["America/New_York"]
    assert duong_dang.bao == [LICH]                 # nhat ky ghi ro hen gio nao


def test_lich_tat_nhan_ai_van_business(duong_dang):
    assert duong_dang(target_kind="lich", nhan_ai=True)[0] == [("business", LICH)]


@pytest.mark.parametrize("cach", ["browser", "truc_tiep"])
def test_khong_co_gio_hen_thi_khong_dang_gi(duong_dang, cach):
    """Dang NGAY thay vi hen gio la hong ca lich."""
    with pytest.raises(fbupload.UploadError, match="giờ hẹn"):
        duong_dang(hen=None, target_kind="lich", method=cach)
    assert duong_dang.goi == []


def test_cong_khai_bat_nhan_ai_van_dang_ngay(duong_dang):
    assert duong_dang(target_kind="page", method="truc_tiep")[0] == [("truc_tiep", None)]
