"""Nut "Dang thu 1 video" o tab Dat lich: khung da thu = khung da chay, khong duoc hen trung gio."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from core import autoup, fbupload, lich_dang
from core.modun import _dang_bai

KHUNG = [{"chay": "09:00", "dang": "20:00"}, {"chay": "10:00", "dang": "21:00"}]


def luc(gio):
    return datetime.strptime("2026-01-10 " + gio, "%Y-%m-%d %H:%M")


@pytest.fixture
def lich(tmp_path, monkeypatch):
    monkeypatch.setattr(fbupload, "is_ready", lambda p, settle=0: True)
    (tmp_path / "video").mkdir()
    for i in range(1, 5):
        (tmp_path / "video" / f"v{i}.mp4").write_bytes(b"x" * i)
    job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
    job.config = autoup.AutoUpConfig.from_dict({"target_kind": "lich", "page_id": "123", "enabled": True,
                                                "folder": str(tmp_path / "video"), "khung_lich": KHUNG})
    t = SimpleNamespace(job=job, hen=[], loi="", nhat_ky=lambda: " | ".join(d["text"] for d in job.history))

    def dang(path, caption):
        t.hen.append(job.lich_gio_hen(t.now)["gio"] if job.config.is_lich else "ngay")
        if t.loi:
            raise RuntimeError(t.loi)
        return "id"
    job.uploader = dang

    def thu(gio):
        t.now = luc(gio)
        return job.dang_ngay(job.next_video(), t.now)

    def nhip(gio):
        t.now = luc(gio)
        return job.tick(t.now)
    t.thu, t.nhip = thu, nhip
    return t


def test_dang_thu_xong_thi_khung_do_coi_nhu_da_chay(lich):
    assert lich.thu("08:30") and lich.hen == ["20:00"]
    assert lich.job.lich_hom_nay(luc("08:30"))["da_dang"] == 1
    lich.nhip("09:00")
    assert lich.hen == ["20:00"]                    # khung 20:00 khong bi hen lan hai
    lich.nhip("10:00")
    assert lich.hen == ["20:00", "21:00"]


def test_dang_thu_hai_lan_thi_sang_khung_ke(lich):
    lich.thu("08:30"), lich.thu("08:31")
    assert lich.hen == ["20:00", "21:00"]


def test_lich_vua_chay_khung_1_thi_dang_thu_sang_khung_2(lich):
    """Loi that: khung vua chay con nam trong bo nho -> dang thu hen lai dung gio do."""
    lich.nhip("09:00")
    lich.thu("09:30")
    assert lich.hen == ["20:00", "21:00"]


def test_dang_thu_hong_thi_khung_van_con(lich):
    lich.loi = "mạng lỗi"
    assert lich.thu("08:30") is None
    lich.loi = ""
    lich.nhip("09:00")
    assert lich.hen == ["20:00", "20:00"]


def test_bam_dang_roi_moi_loi_thi_van_coi_nhu_da_chay(lich):
    lich.loi = autoup.PUBLISHED_MARKS[0]
    lich.thu("08:30")
    assert lich.job.khung_dang_thu(luc("08:30"))["dang"] == "21:00"


def test_het_khung_thi_khong_dang(lich):
    lich.thu("08:30"), lich.thu("08:31")
    assert lich.thu("08:32") is None
    assert len(lich.hen) == 2 and "không còn khung giờ" in lich.nhat_ky()


def test_gio_da_qua_thi_khong_hen_vao(lich):
    lich.job.config.gio_bat_dau = "23:30"           # chua toi gio bat dau: moi khung deu hien "Cho"
    assert lich.thu("22:00") is None and lich.hen == []


def test_lich_dang_chay_do_thi_khong_dang_chong(lich):
    lich.job._busy = True
    assert lich.thu("08:30") is None and lich.hen == []
    assert lich.job._busy is True


def test_xong_thi_tha_khoa(lich):
    lich.loi = "mạng lỗi"
    lich.thu("08:30")
    assert lich.job._busy is False


def test_tab_cong_khai_van_dang_ngay(lich):
    lich.job.config.target_kind = "page"
    assert lich.thu("08:30") and lich.hen == ["ngay"]


def test_nut_dang_thu_goi_dung_cho(lich):
    goi = []
    lich.job.dang_ngay = lambda v: goi.append(v) or v
    _dang_bai.thao_tac_job(SimpleNamespace(log=lambda m: None, autoup=None),
                           {"job": lich.job, "hanh_dong": "dang_ngay", "video": "v.mp4"}, ("page", "lich"))
    assert goi == ["v.mp4"]


# ------------------------------------------------------------------ nhat ky ghi ro gio nuoc nao
HEN = {"ben_do": "11/12 06:06", "mui_gio": "America/Chicago", "gio_may": "11/12 19:06",
       "ngay": "11/12/2026", "gio": "20:06", "mui_gio_trinh_duyet": "Asia/Singapore"}


@pytest.mark.parametrize("doi, cau", [
    ({}, "06:06 11/12 giờ Chicago = 19:06 11/12 giờ máy = 20:06 11/12 trên trình duyệt (giờ Singapore)"),
    ({"mui_gio_trinh_duyet": ""}, "06:06 11/12 giờ Chicago = 19:06 11/12 giờ máy"),
    ({"mui_gio": "", "ben_do": "11/12 19:06"}, "19:06 11/12 giờ máy = 20:06 11/12 trên trình duyệt (giờ Singapore)"),
    ({"mui_gio": "Mỹ – New York (miền Đông) (UTC−5)"}, "06:06 11/12 giờ New York = 19:06 11/12 giờ máy = "
                                                       "20:06 11/12 trên trình duyệt (giờ Singapore)"),
])
def test_cau_ba_gio(doi, cau):
    assert lich_dang.cau_gio_hen(dict(HEN, **doi)) == cau


def test_nhat_ky_ghi_gio_nuoc_nao(lich):
    lich.job.config.mui_gio = "Asia/Ho_Chi_Minh"
    lich.job.config.khung_lich = [{"chay": "09:00", "dang": "23:50"}]
    lich.nhip("09:00")
    assert "→ hẹn 23:50 giờ Ho Chi Minh: đang đăng" in lich.nhat_ky()
    lich.job.bao_gio_hen(HEN)
    assert "06:06 11/12 giờ Chicago = 19:06 11/12 giờ máy = 20:06" in lich.job.history[-1]["text"]
