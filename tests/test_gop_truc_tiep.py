"""Tab "Trực tiếp fanpage" gop vao "Công khai": bat Gan nhan AI = dang truc tiep fanpage."""
import json

import pytest

from core import autoup, chuyen_may

CFG = autoup.AutoUpConfig


def _ghi(tmp_path, jobs, **index):
    for ma, cfg in jobs.items():
        ten = autoup.STATE_NAME if ma == "1" else f"autoup-{ma}.json"
        (tmp_path / ten).write_text(json.dumps({"name": ma, "config": cfg}), encoding="utf-8")
    (tmp_path / autoup.INDEX_NAME).write_text(json.dumps(
        {"jobs": [{"id": m, "name": m} for m in jobs], **index}), encoding="utf-8")
    return autoup.AutoUpManager(str(tmp_path))


def test_trang_cong_khai_cu_khong_bi_doi_cach_dang():
    """Ban cu luu san nhan_ai=True cho MOI trang du o do khong hien -> khong duoc coi la da bat."""
    for cach in ("browser", "api"):
        c = CFG.from_dict({"target_kind": "page", "method": cach, "nhan_ai": True, "page_id": "1"})
        assert c.method == cach and not c.is_truc_tiep


def test_dang_nhom_khong_dinh():
    assert not CFG.from_dict({"target_kind": "group", "method": "truc_tiep", "nhan_ai": True}).is_truc_tiep


def test_trang_truc_tiep_cu_thanh_cong_khai_bat_nhan_ai():
    c = CFG.from_dict({"target_kind": "page_tt", "nhan_ai": True, "page_id": "9", "enabled": True})
    assert (c.target_kind, c.method, c.nhan_ai, c.is_truc_tiep) == ("page", "truc_tiep", True, True)
    assert c.page_id == "9" and c.enabled
    assert CFG.from_dict(c.to_dict()) == c                  # luu roi mo lai van the


def test_trang_truc_tiep_cu_da_tat_nhan_ai_thi_ve_business():
    c = CFG.from_dict({"target_kind": "page_tt", "nhan_ai": False})
    assert (c.target_kind, c.method, c.is_truc_tiep) == ("page", "browser", False)


def test_ca_nhan_giu_nguyen():
    c = CFG.from_dict({"target_kind": "canhan", "nhan_ai": False})
    assert c.target_kind == "canhan" and c.is_truc_tiep and not c.nhan_ai


def test_bat_nhan_ai_thi_dang_ca_anh_chu(tmp_path):
    job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "j.json"))
    assert job.effective_kind() == "video"
    job.config.method = "truc_tiep"
    assert job.effective_kind() == "auto"


def test_gop_tab_va_nhom_khong_mat_trang(tmp_path):
    m = _ghi(tmp_path, {"1": {"target_kind": "page", "nhom": "A"},
                        "2": {"target_kind": "page_tt", "nhom": "B"},
                        "3": {"target_kind": "page_tt", "tab_id": "t1", "nhom": "C"}},
             tabs=[{"id": "t1", "ten": "Khách X", "kind": "page_tt"}],
             nhom={"page|": ["A"], "page_tt|": ["A", "B"], "page_tt|t1": ["C"]})
    assert [j.job_id for j in m.by_kind("page", "")] == ["1", "2"]
    assert m.cac_nhom("page", "") == ["A", "B"]
    assert [j.job_id for j in m.by_kind("page", "t1")] == ["3"] and m.cac_nhom("page", "t1") == ["C"]
    assert [t["id"] for t in m.cac_tab("page")] == ["", "t1"]
    assert not m.by_kind("page_tt") and "page_tt" not in autoup.KIND_TRUC_TIEP


def test_kham_sang_khong_dung_trang_dang_truc_tiep(tmp_path):
    """Kham sang mo Business Suite -> chi kham trang dang qua Business Suite."""
    m = _ghi(tmp_path, {"1": {"target_kind": "page", "method": "truc_tiep", "enabled": True, "account_ids": ["a"]},
                        "2": {"target_kind": "page", "enabled": True, "account_ids": ["b"]}})
    kham = []
    m.canary = lambda j: (kham.append(j.job_id) or True, "")
    m._kham_that()
    assert kham == ["2"]


def test_chuyen_may_goi_cu_vao_dung_tab(tmp_path):
    """Goi xuat tu ban cu (con loai page_tt) nhap vao ban moi."""
    m = _ghi(tmp_path, {})
    muc = {"id": "7", "ten": "X"}
    goi = chuyen_may.Goi(duong_dan="", manifest={})
    goi.trang = {"fb": {"index": {"tabs": [{"id": "t5", "ten": "Khách", "kind": "page_tt"}],
                                  "nhom": {"page_tt|": ["N"]}},
                        "jobs": {"7": {"config": {"target_kind": "page_tt", "nhan_ai": True,
                                                  "tab_id": "t5", "nhom": "N2"}}}}}
    nt = chuyen_may.NenTang(store=None, profiles=None, autoup=m, data_dir=str(tmp_path))
    chuyen_may._gop_trang(goi, "fb", nt, {"trang_them": {"fb": [muc]}}, {}, {"trang_them": []})
    j = m.jobs[0]
    assert j.config.is_truc_tiep and [t["kind"] for t in m.tabs] == ["page"]
    assert m.tab_cua(j) == m.tabs[0]["id"]
    assert m.cac_nhom("page", "") == ["N"] and m.cac_nhom("page", m.tab_cua(j)) == ["N2"]


def test_chuyen_may_phan_biet_truc_tiep_va_business():
    k = chuyen_may.khoa_trang
    assert k({"target_kind": "page_tt", "page_id": "1"}, "fb") == k(
        {"target_kind": "page", "method": "truc_tiep", "page_id": "1"}, "fb")
    assert k({"target_kind": "page", "method": "browser", "page_id": "1"}, "fb") == ("page", "1")
