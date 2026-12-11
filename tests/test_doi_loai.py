"""Chuyen / chep trang giua tab Cong khai va Dat lich."""
import pytest

from core import autoup


@pytest.fixture
def m(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    m.remove("1")                       # thu muc trong -> tool tu tao san "Trang 1"
    return m


def _trang(m, kind, **cfg):
    j = m.add("A", kind=kind)
    for k, v in {"page_id": "9", "account_ids": ["acc1"], "folder": "D:/v", **cfg}.items():
        setattr(j.config, k, v)
    j.save()
    return j


def _doc_lai(m):
    return {j.job_id: j.config for j in autoup.AutoUpManager(m.data_dir).jobs}


def test_lich_sang_cong_khai_giu_cau_hinh_va_tat_may(m):
    j = _trang(m, "lich", enabled=True, method="truc_tiep", mui_gio="America/Chicago", nhom="N")
    j._posted = ["v1.mp4|10"]
    khung = list(j.config.khung_lich)
    assert m.doi_loai(j.job_id, "page") == ""
    c = _doc_lai(m)[j.job_id]
    assert (c.target_kind, c.enabled, c.page_id, c.account_ids, c.method) == (
        "page", False, "9", ["acc1"], "truc_tiep")
    assert c.khung_lich == khung and c.mui_gio == "America/Chicago"     # chuyen ve lai van con
    assert j._posted == ["v1.mp4|10"]
    assert m.by_kind("page") == [j] and m.by_kind("lich") == []


def test_lich_sang_cong_khai_bat_len_khong_dang_lien(m):
    """Trang lich chay kieu "cach 30 phut"; giu nguyen thi bat Cong khai la dang NGAY."""
    j = _trang(m, "lich")
    assert j.config.schedule_mode == "delay"
    m.doi_loai(j.job_id, "page")
    assert j.config.schedule_mode == "list"


def test_cong_khai_sang_lich_co_san_khung_gio(m):
    j = _trang(m, "page", schedule_mode="delay", delay_minutes=240)
    m.doi_loai(j.job_id, "lich")
    c = j.config
    assert c.is_lich and not c.enabled and c.gio_bat_dau == "09:00"
    assert [k["dang"] for k in c.khung_lich] == list(autoup.GIO_DAT_LICH_MAC_DINH)
    assert (c.schedule_mode, c.delay_minutes) == ("delay", 30)


def test_di_roi_ve_van_dung_khung_gio_da_dat(m):
    k = [{"chay": "08:00", "dang": "20:00"}]
    j = _trang(m, "lich", khung_lich=k, schedule_mode="list")
    m.doi_loai(j.job_id, "page")
    m.doi_loai(j.job_id, "lich")
    assert j.config.khung_lich == k and j.config.schedule_mode == "list"


def test_di_roi_ve_khong_dat_lich_trung_khung(m):
    j = _trang(m, "lich")
    j._fired = {"khung 7:00": {"xong": "2026-12-11 09:00:00"}}
    m.doi_loai(j.job_id, "page")
    m.doi_loai(j.job_id, "lich")
    assert j._fired == {"khung 7:00": {"xong": "2026-12-11 09:00:00"}}


@pytest.mark.parametrize("ban", ["cho", "chay", "thu"])
def test_dang_dang_bai_thi_khong_chuyen(m, ban):
    """Doi loai giua chung: bai dang hen gio se bi dang NGAY."""
    j = _trang(m, "lich", enabled=True)
    if ban == "cho":
        m._queued.add(j.job_id)
    elif ban == "chay":
        j._busy = True
    else:
        j._acc_dang = "acc1"            # nut "Đăng thử 1 video"
    assert "đang đăng" in m.doi_loai(j.job_id, "page")
    assert j.config.is_lich and j.config.enabled


def test_chep_thi_trang_cu_con_nguyen(m):
    j = _trang(m, "lich", enabled=True)
    assert m.doi_loai(j.job_id, "page", chep=True) == ""
    moi = m.by_kind("page")[0]
    assert j.config.is_lich and j.config.enabled
    assert not moi.config.enabled and (moi.name, moi.config.page_id) == ("A", "9")
    moi.config.account_ids.append("acc2")
    assert j.config.account_ids == ["acc1"]
    assert set(_doc_lai(m)) == {j.job_id, moi.job_id}


def test_vao_dung_tab_con(m):
    t = m.them_tab("page", "Khách")["id"]
    j = _trang(m, "lich")
    m.doi_loai(j.job_id, "page", t)
    assert m.by_kind("page", t) == [j]


def test_khong_chuyen_bay(m):
    tab_lich = m.them_tab("lich", "X")["id"]
    nhom, lich = _trang(m, "group"), _trang(m, "lich")
    for goi in ((nhom.job_id, "page"), (lich.job_id, "group"), (lich.job_id, "lich"),
                ("khong-co", "page"), (lich.job_id, "page", tab_lich)):
        assert m.doi_loai(*goi)
    assert nhom.config.is_group and lich.config.is_lich
