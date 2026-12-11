"""Lich dang: sai o day la dang trung, dang loat hoac mat video."""
from datetime import datetime

import pytest

from core import autoup, fbupload, schedule_gen

SANG = datetime(2026, 1, 10, 8, 30)


class Dang:
    """Uploader gia: ghi lai cac lan goi; ``loi`` = thong bao loi se nem."""
    def __init__(self, loi=""):
        self.loi, self.goi = loi, []

    def __call__(self, path, caption):
        import os
        self.goi.append((os.path.basename(path), caption))
        if self.loi:
            raise RuntimeError(self.loi)
        return "id1"


@pytest.fixture
def tao(tmp_path, monkeypatch):
    monkeypatch.setattr(fbupload, "is_ready", lambda p, settle=0: True)
    videos = tmp_path / "video"
    videos.mkdir()

    def lam(so_video=3, loi="", **cfg):
        for i in range(so_video):
            (videos / f"v{i + 1}.mp4").write_bytes(b"x" * (i + 1))
        job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
        job.config.enabled = True
        job.config.folder = str(videos)
        job.config.page_id = "123"
        job.config.times = ["08:00", "12:00"]
        for k, v in cfg.items():
            setattr(job.config, k, v)
        job.uploader = Dang(loi)
        job.save()
        return job

    lam.con = lambda: sorted(p.name for p in videos.glob("*.mp4"))
    return lam


def test_den_gio_thi_dang_bai_dau_va_xoa_file(tao):
    job = tao()
    assert job.tick(SANG)
    assert job.uploader.goi == [("v1.mp4", "v1")]
    assert tao.con() == ["v2.mp4", "v3.mp4"]


def test_chua_den_gio_thi_khong_dang(tao):
    job = tao()
    assert job.tick(datetime(2026, 1, 10, 7, 59)) is None
    assert job.uploader.goi == []


def test_moi_moc_chi_dang_mot_lan(tao):
    job = tao()
    for _ in range(5):
        job.tick(SANG)
    assert len(job.uploader.goi) == 1


def test_mo_lai_tool_khong_dang_lai_moc_da_chay(tao, tmp_path):
    tao().tick(SANG)
    moi = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
    moi.uploader = Dang()
    moi.tick(SANG)
    assert moi.uploader.goi == []


def test_hom_sau_dang_tiep(tao):
    job = tao()
    job.tick(SANG)
    job.tick(datetime(2026, 1, 11, 8, 30))
    assert [g[0] for g in job.uploader.goi] == ["v1.mp4", "v2.mp4"]


def test_tat_cong_tac_thi_khong_dang(tao):
    job = tao(enabled=False)
    job.tick(SANG)
    assert job.uploader.goi == []
    assert job._fired == {}          # bat lai thi moc nay van con


def test_dang_loi_thi_GIU_video(tao):
    job = tao(loi="mạng lỗi")
    job.tick(SANG)
    assert tao.con() == ["v1.mp4", "v2.mp4", "v3.mp4"]
    assert job.ok_count == 0


def test_mot_moc_thu_toi_da_3_bai(tao):
    job = tao(so_video=5, loi="mạng lỗi")
    job.tick(SANG)
    assert [g[0] for g in job.uploader.goi] == ["v1.mp4", "v2.mp4", "v3.mp4"]


@pytest.mark.parametrize("loi", autoup.PUBLISHED_MARKS)
def test_bam_dang_roi_moi_loi_thi_KHONG_dang_lai(tao, loi):
    job = tao(loi=loi, account_ids=["a1", "a2"], delete_after=False)
    job.tick(SANG)
    assert len(job.uploader.goi) == 1
    job.uploader = Dang()
    job.tick(datetime(2026, 1, 10, 12, 30))
    assert [g[0] for g in job.uploader.goi] == ["v2.mp4"]


def test_giu_file_thi_van_khong_dang_lai_video_cu(tao):
    job = tao(delete_after=False)
    job.tick(SANG)
    job.tick(datetime(2026, 1, 10, 12, 30))
    assert [g[0] for g in job.uploader.goi] == ["v1.mp4", "v2.mp4"]


def test_acc_checkpoint_thi_chuyen_acc_va_khong_dung_acc_do_nua(tao):
    job = tao(account_ids=["a1", "a2"])
    dung = []

    def up(path, cap):
        dung.append(job.pick_account())
        if dung[-1] == "a1":
            raise RuntimeError("CHECKPOINT: acc bị khoá")
        return "id"
    job.uploader = up
    job.tick(SANG)
    assert dung == ["a1", "a2"]
    assert job.accounts_usable() == ["a2"]


def test_hong_3_moc_lien_tiep_thi_tu_dung(tao):
    job = tao(loi="mạng lỗi")
    for ngay in (10, 11, 12):
        job.tick(datetime(2026, 1, ngay, 8, 30))
    assert job.config.enabled is False


def test_luan_phien_acc(tao):
    job = tao(account_ids=["a1", "a2"])
    dung = []
    job.uploader = lambda p, c: dung.append(job.pick_account()) or "id"
    job.tick(SANG)
    job.tick(datetime(2026, 1, 10, 12, 30))
    assert dung == ["a1", "a2"]


def test_bo_qua_moc_da_qua_khi_vua_bat_tool(tao):
    job = tao()
    assert job.skip_past(SANG) == ["08:00"]
    job.tick(SANG)
    assert job.uploader.goi == []


def test_kieu_cach_phut(tao):
    job = tao(schedule_mode="delay", delay_minutes=60)
    job.tick(SANG)
    job.tick(datetime(2026, 1, 10, 9, 29))
    assert len(job.uploader.goi) == 1
    job.tick(datetime(2026, 1, 10, 9, 30))
    assert len(job.uploader.goi) == 2


def test_hai_trang_khong_giu_cung_mot_video(tao):
    job = tao()
    job.claim_check = lambda key: not key.startswith("v1.mp4")
    job.tick(SANG)
    assert job.uploader.goi[0][0] == "v2.mp4"


def test_video_dang_chep_do_thi_chua_dang(tao, monkeypatch):
    job = tao(so_video=1)
    monkeypatch.setattr(fbupload, "is_ready", lambda p, settle=0: False)
    job.tick(SANG)
    assert job.uploader.goi == []


@pytest.mark.parametrize("vao, ra", [("8:5", "08:05"), ("08.05", "08:05"), ("0805", "08:05"), ("8h30", "08:30")])
def test_doc_gio(vao, ra):
    assert autoup.normalize_time(vao) == ra


@pytest.mark.parametrize("sai", ["24:00", "8:60", "abc", ""])
def test_gio_sai_thi_bao_loi(sai):
    with pytest.raises(ValueError):
        autoup.normalize_time(sai)


def test_gio_lech_qua_nua_dem():
    assert schedule_gen.sinh_gio_lech("7:00, 23:59", 3, 2) == [["7:03", "0:02"], ["7:06", "0:05"]]


def test_tieu_de_cat_theo_byte_khong_vo_chu():
    ten = autoup.ten_rut_gon("ก" * 200)
    assert len(ten.encode("utf-8")) <= autoup.TIEU_DE_TOI_DA_BYTE
    assert set(ten) == {"ก"}
