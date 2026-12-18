"""Thứ tự đăng: "Theo tên" (mặc định, như Explorer sắp Name) hoặc "Video cũ trước" (ngày sửa)."""
from __future__ import annotations

import os

import pytest

from core import autoup, fbupload

GOC = 1_765_000_000  # mot moc epoch bat ky


def _tao(thu, ten, giay):
    p = thu / ten
    p.write_bytes(b"x")
    os.utime(p, (GOC + giay, GOC + giay))
    return p


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(fbupload, "is_ready", lambda p, settle=0: True)
    thu = tmp_path / "video"
    thu.mkdir()
    # Ten a < b < c, nhung lam ra theo thu tu b (som nhat) -> c -> a.
    _tao(thu, "a.mp4", 20)
    _tao(thu, "b.mp4", 0)
    _tao(thu, "c.mp4", 10)
    j = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
    j.config = autoup.AutoUpConfig.from_dict({
        "target_kind": "page", "page_id": "61500", "folder": str(thu),
        "account_ids": ["1001"], "delete_after": False})
    return j


def _ten(job):
    return [os.path.basename(p) for _i, p in job._bai_theo_thu_tu()]


def test_mac_dinh_theo_ten_va_file_cu_van_doc_duoc():
    assert autoup.AutoUpConfig().thu_tu == "ten"
    assert autoup.AutoUpConfig.from_dict({"target_kind": "page"}).thu_tu == "ten"
    cfg = autoup.AutoUpConfig.from_dict({"target_kind": "page", "thu_tu": "cu_truoc"})
    assert autoup.AutoUpConfig.from_dict(cfg.to_dict()).thu_tu == "cu_truoc"


def test_theo_ten_giu_nhu_cu(job):
    assert _ten(job) == ["a.mp4", "b.mp4", "c.mp4"]
    assert os.path.basename(job.next_video()) == "a.mp4"


def test_cu_truoc_xep_theo_ngay_sua(job):
    job.config.thu_tu = "cu_truoc"
    assert _ten(job) == ["b.mp4", "c.mp4", "a.mp4"]
    assert os.path.basename(job.next_video()) == "b.mp4"
    assert job.thu_tu_bai(job.next_video()) == (1, 3)


def test_cung_ngay_sua_thi_theo_ten(job):
    thu = job.config.folder
    for ten in ("a.mp4", "b.mp4", "c.mp4"):
        os.utime(os.path.join(thu, ten), (GOC, GOC))
    job.config.thu_tu = "cu_truoc"
    assert _ten(job) == ["a.mp4", "b.mp4", "c.mp4"]


def test_video_moi_chep_vao_nam_cuoi(job, tmp_path):
    job.config.thu_tu = "cu_truoc"
    _tao(tmp_path / "video", "0_moi.mp4", 999)
    assert _ten(job)[-1] == "0_moi.mp4"


def test_doi_thu_tu_dua_con_tro_ve_dau(job):
    job._vi_tri_bat_dau = 3
    job.doi_thu_tu("ten")                    # khong doi -> giu con tro
    assert job._vi_tri_bat_dau == 3
    job.doi_thu_tu("cu_truoc")
    assert job.config.thu_tu == "cu_truoc"
    assert job._vi_tri_bat_dau == 1
    lai = autoup.AutoUploader(os.path.dirname(job.path), path=job.path)
    assert lai.config.thu_tu == "cu_truoc"


def test_ngay_sua_file_mat_thi_xuong_cuoi(tmp_path):
    assert fbupload.ngay_sua(str(tmp_path / "khong_co.mp4")) == float("inf")
