"""Đăng video lên fanpage kèm LINK BÀI WEB: link lên dòng đầu caption + xếp hàng comment link."""
from __future__ import annotations

import os
import time
import types
from datetime import datetime

import pytest

from core import autoup, cho_comment, fbupload, link_bai

L1 = "https://newstoday.moicaucachep.com/6022/12/"
L2 = "https://tin.khac.net/7001/3/"
TEN = "H121201_01 abc.mp4"


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(fbupload, "is_ready", lambda p, settle=0: True)
    thu = tmp_path / "video"
    thu.mkdir()
    (thu / TEN).write_bytes(b"x")
    (thu / "H121201_01 abc.txt").write_text("Bài hay {lắm|quá}", encoding="utf-8")
    (thu / "H999999 xyz.mp4").write_bytes(b"xx")
    j = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
    j.config = autoup.AutoUpConfig.from_dict({
        "target_kind": "page", "page_id": "61500", "asset_id": "555", "enabled": True,
        "folder": str(thu), "account_ids": ["1001"], "delete_after": False,
        "bang_link": f"H121201 | {L1}", "link_caption": True, "link_comment": True})
    j.cho_comment = cho_comment.HangCho(str(tmp_path / "cho.json"))
    j.da_gui, j.hen, j.loi = [], None, ""

    def dang(path, caption):
        j.da_gui.append(caption)
        if j.hen:
            j.bao_gio_hen(j.hen)
        if j.loi:
            raise RuntimeError(j.loi)
        return "ok"
    j.uploader = dang
    j.video = str(thu / TEN)
    j.video_thieu = str(thu / "H999999 xyz.mp4")
    j.nhat_ky = lambda: " | ".join(d["text"] for d in j.history)
    return j


def _hang(j):
    return j.cho_comment.tat_ca()


def test_link_len_dong_dau_caption_sau_spintax(job):
    assert job.upload_now(job.video)
    cap = job.da_gui[0]
    assert cap.startswith(f"👉 {L1}\n\nBài hay ")
    assert "{" not in cap and ("lắm" in cap or "quá" in cap)


def test_xep_comment_cho_bai_dang_ngay(job):
    truoc = time.time()
    job.upload_now(job.video)
    [m] = _hang(job)
    assert (m["acc"], m["pages"], m["link"], m["chu"], m["ten"], m["job_id"]) == (
        "1001", ["555", "61500"], L1, f"👉 {L1}", TEN, job.job_id)
    # dấu = chữ của bài ngay sau link, và agent còn đòi bài có link (co_link)
    assert m["co_link"] is True and m["dau_hieu"] == cho_comment.dau_hieu(job.da_gui[0], L1)
    assert m["dau_hieu"] and "newstoday" not in m["dau_hieu"]
    assert truoc + cho_comment.TRE_DAU <= m["den_han"] <= time.time() + cho_comment.TRE_DAU
    assert "Sẽ comment link" in job.nhat_ky()


def test_bai_hen_gio_thi_comment_sau_gio_hen(job):
    job.config.target_kind = "lich"
    hen_utc = time.time() + 5 * 3600
    job.hen = {"hom_nay": "10/01/2026", "ngay": "10/01/2026", "gio": "20:00", "ben_do": "10/01 20:00",
               "gio_may": "10/01 20:00", "mui_gio_trinh_duyet": "", "mui_gio": "", "utc": hen_utc}
    job.upload_now(job.video)
    [m] = _hang(job)
    assert m["den_han"] == hen_utc + cho_comment.TRE_DAU


def test_gio_hen_cu_khong_dinh_sang_bai_sau(job):
    job.config.target_kind = "lich"
    job.hen = {"hom_nay": "10/01/2026", "ngay": "10/01/2026", "gio": "20:00", "ben_do": "10/01 20:00",
               "gio_may": "10/01 20:00", "mui_gio_trinh_duyet": "", "mui_gio": "", "utc": 1.0}
    job.upload_now(job.video)
    job.hen = None
    job.config.bang_link += f"\nH999999 | {L2}"
    truoc = time.time()
    job.upload_now(job.video_thieu)
    assert _hang(job)[-1]["den_han"] >= truoc + cho_comment.TRE_DAU


def test_thieu_link_van_dang_va_canh_bao(job):
    assert job.upload_now(job.video_thieu)
    assert L1 not in job.da_gui[0]
    assert "chưa có link" in job.nhat_ky() and "H999999 xyz.mp4" in job.nhat_ky()
    assert _hang(job) == []


def test_trung_khoa_thi_canh_bao_va_khong_gan(job):
    job.config.bang_link = f"H121201 | {L1}\nH121202 | {L2}"
    moi = os.path.join(os.path.dirname(job.video), "H121201 H121202.mp4")
    with open(moi, "wb") as fh:
        fh.write(b"xyz")
    job.upload_now(moi)
    assert L1 not in job.da_gui[0] and L2 not in job.da_gui[0]
    assert "trùng" in job.nhat_ky()


def test_tat_ca_hai_o_thi_y_nhu_cu(job):
    job.config.link_caption = job.config.link_comment = False
    job.upload_now(job.video)
    assert L1 not in job.da_gui[0] and _hang(job) == []
    assert "chưa có link" not in job.nhat_ky() and "comment" not in job.nhat_ky()


def test_chi_comment_khong_gan_caption(job):
    job.config.link_caption = False
    job.upload_now(job.video)
    assert L1 not in job.da_gui[0]
    [m] = _hang(job)
    assert m["co_link"] is False
    assert m["dau_hieu"] == " ".join(link_bai.chuan(job.da_gui[0]).split()[:10])


def _video_co_link_trong_txt(job, chu):
    v = os.path.join(os.path.dirname(job.video), "99626_g5502_H17110503_She tried.mp4")
    with open(v, "wb") as fh:
        fh.write(b"xyz")
    with open(os.path.splitext(v)[0] + ".txt", "w", encoding="utf-8") as fh:
        fh.write(chu)
    return v


def test_kieu_1_link_trong_txt_len_dong_dau_khong_can_bang(job):
    job.config.bang_link = ""
    v = _video_co_link_trong_txt(job, f"When she started debating.\n\n99626_g5502_H17110503\nRead more: {L2}.")
    assert job.upload_now(v)
    assert job.da_gui[0].startswith(f"Read more: {L2}.\n\nWhen she started debating.")
    assert job.da_gui[0].count(L2) == 1
    [m] = _hang(job)
    assert (m["link"], m["co_link"]) == (L2, True)
    assert m["dau_hieu"].startswith("when she started debating")


def test_kieu_1_chi_comment_lay_link_trong_txt(job):
    job.config.bang_link = ""
    job.config.link_caption = False
    v = _video_co_link_trong_txt(job, f"When she started debating.\n{L2}")
    job.upload_now(v)
    assert job.da_gui[0].endswith(L2)                       # caption y như file txt
    [m] = _hang(job)
    assert (m["link"], m["chu"]) == (L2, f"👉 {L2}")
    assert m["dau_hieu"] == "when she started debating"


def test_dang_hong_thi_khong_xep_comment(job):
    job.loi = "mạng lỗi"
    job.upload_now(job.video)
    assert _hang(job) == []


def test_bam_dang_roi_moi_loi_van_xep_comment(job):
    job.loi = autoup.PUBLISHED_MARKS[0]
    job.upload_now(job.video)
    assert len(_hang(job)) == 1


def test_dang_nhom_khong_gan_link(job):
    job.config.target_kind = "group"
    job.config.group_id = "777"
    job.upload_now(job.video)
    assert L1 not in job.da_gui[0] and _hang(job) == []


def test_khong_biet_acc_thi_khong_xep_comment_va_bao(job):
    job.config.account_ids = []
    job.upload_now(job.video)
    assert job.da_gui[0].startswith(f"👉 {L1}")
    assert _hang(job) == [] and "không comment được" in job.nhat_ky()


# ------------------------------------------------------------------ câu CTA theo nhóm (người dùng chốt 13/12)
def _cta(job, ds, cach="thu_tu", tag=False):
    job.lay_cta = lambda: {"ds": ds, "cach": cach, "tag": tag}


def test_cung_mot_cau_cta_cho_caption_va_comment(job):
    _cta(job, "Read more:\nĐọc tiếp tại {link} nhé\nFull story 👉", cach="ngau_nhien", tag=True)
    for _ in range(4):
        job.upload_now(job.video)
    for cap, m in zip(job.da_gui, _hang(job)):
        dau = cap.split("\n\n", 1)[0]
        assert L1 in dau and m["chu"] == dau            # comment = đúng dòng CTA của caption
        assert m["tag"] is True


def test_cta_theo_thu_tu_xoay_vong_tung_bai(job):
    _cta(job, "A:\nB:")
    for _ in range(3):
        job.upload_now(job.video)
    assert [c.split("\n")[0] for c in job.da_gui] == [f"A: {L1}", f"B: {L1}", f"A: {L1}"]
    assert [m["chu"] for m in _hang(job)] == [f"A: {L1}", f"B: {L1}", f"A: {L1}"]
    assert all(m["tag"] is False for m in _hang(job))


def test_bai_hong_khong_tang_con_tro_cta(job):
    _cta(job, "A:\nB:")
    job.loi = "mạng lỗi"
    job.upload_now(job.video)
    job.loi = ""
    job.upload_now(job.video)
    assert job.da_gui[-1].startswith(f"A: {L1}")


def test_con_tro_cta_con_sau_khi_mo_lai_tool(job):
    _cta(job, "A:\nB:")
    job.upload_now(job.video)
    job.save()
    lai = autoup.AutoUploader(os.path.dirname(job.path), path=job.path)
    assert lai._cta_idx == 1


def test_kieu_1_caption_giu_dong_txt_comment_dung_cta_nhom(job):
    _cta(job, "Đọc tiếp:")
    job.config.bang_link = ""
    v = _video_co_link_trong_txt(job, f"When she started debating.\nRead more: {L2}.")
    job.upload_now(v)
    assert job.da_gui[0].startswith(f"Read more: {L2}.\n\n")
    assert "Đọc tiếp" not in job.da_gui[0]
    assert _hang(job)[0]["chu"] == f"Đọc tiếp: {L2}"


def test_chua_co_cta_nhom_thi_nhu_cu(job):
    job.lay_cta = None
    job.upload_now(job.video)
    assert job.da_gui[0].startswith(f"👉 {L1}\n\n")
    assert _hang(job)[0]["chu"] == f"👉 {L1}" and _hang(job)[0]["tag"] is False


def test_cau_hinh_cu_khong_co_truong_moi_van_doc_duoc():
    c = autoup.AutoUpConfig.from_dict({"target_kind": "lich", "page_id": "1"})
    assert (c.bang_link, c.link_caption, c.link_comment) == ("", False, False)
    # bản thử trước còn mẫu riêng từng trang: đọc vẫn được, khoá cũ bị bỏ
    c = autoup.AutoUpConfig.from_dict({"target_kind": "page", "mau_link": "x {link}", "mau_comment": "y"})
    assert not hasattr(c, "mau_link") and not hasattr(c, "mau_comment")


def test_cta_luu_theo_nhom_trang(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    a, b, c = m.add(), m.add(), m.add()
    m.dat_nhom(a.job_id, "Tin Mỹ")
    m.dat_nhom(b.job_id, "Tin Mỹ")
    assert m.cta_cua(a) == autoup.CTA_MAC_DINH
    m.dat_cta(a, {"ds": "Read more:\nFull 👉", "cach": "thu_tu", "tag": True})
    muon = {"ds": "Read more:\nFull 👉", "cach": "thu_tu", "tag": True}
    assert m.cta_cua(b) == muon and b.lay_cta() == muon          # cùng nhóm: dùng chung
    assert m.cta_cua(c) == autoup.CTA_MAC_DINH                    # chưa phân nhóm: riêng
    lai = autoup.AutoUpManager(str(tmp_path))
    assert lai.cta_cua(lai.get(b.job_id)) == muon                 # còn sau khi mở lại tool


def test_cta_nhom_chua_phan_nhom_cung_co_cta_rieng(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    a, b = m.add(), m.add()
    m.dat_cta(a, {"ds": "X:", "cach": "ngau_nhien", "tag": False})
    assert m.cta_cua(b)["ds"] == "X:"


def test_doi_ten_nhom_giu_cta_bo_nhom_thi_ve_cta_chua_phan_nhom(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    a = m.add()
    m.dat_nhom(a.job_id, "A")
    m.dat_cta(a, {"ds": "X:", "cach": "thu_tu", "tag": True})
    m.doi_ten_nhom("page", "", "A", "B")
    assert m.cta_cua(a)["ds"] == "X:"
    m.xoa_nhom("page", "", "B")
    assert m.cta_cua(a) == autoup.CTA_MAC_DINH
    assert not any(k.endswith("|B") or k.endswith("|A") for k in m.cta_nhom)


def test_dat_cta_lam_sach_gia_tri_la(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    a = m.add()
    m.dat_cta(a, {"ds": None, "cach": "lung tung", "tag": "có"})
    assert m.cta_cua(a) == {"ds": "", "cach": "ngau_nhien", "tag": True}


def test_chuyen_may_mang_theo_cta_nhom(tmp_path):
    from core import chuyen_may
    m = autoup.AutoUpManager(str(tmp_path / "a"))
    a = m.add()
    m.dat_nhom(a.job_id, "Tin Mỹ")
    m.dat_cta(a, {"ds": "Read more:", "cach": "thu_tu", "tag": True})
    goi = str(tmp_path / "goi.zip")
    kho = types.SimpleNamespace(accounts=[], group_names=[])
    nt = chuyen_may.NenTang(store=kho, profiles=None, autoup=m, data_dir=str(tmp_path / "a"))
    chuyen_may.xuat_goi(goi, {"fb": nt}, co_profile=False, co_acc=False)
    g = chuyen_may.doc_goi(goi)
    assert g.trang["fb"]["index"]["cta_nhom"]["page||Tin Mỹ"]["ds"] == "Read more:"

    moi = autoup.AutoUpManager(str(tmp_path / "b"))
    nt2 = chuyen_may.NenTang(store=None, profiles=None, autoup=moi, data_dir=str(tmp_path / "b"))
    chuyen_may._gop_trang(g, "fb", nt2, {"trang_them": {"fb": [{"id": a.job_id, "ten": "X"}]}}, {},
                          {"trang_them": []})
    nhap = moi.jobs[-1]                                          # jobs[0] là trang mặc định
    assert nhap.config.nhom == "Tin Mỹ"
    assert moi.cta_cua(nhap) == {"ds": "Read more:", "cach": "thu_tu", "tag": True}


def test_lich_gio_hen_tra_them_utc(tmp_path):
    j = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "job.json"))
    j.config = autoup.AutoUpConfig.from_dict({"target_kind": "lich", "page_id": "1", "enabled": True,
                                              "khung_lich": [{"chay": "09:00", "dang": "20:00"}]})
    now = datetime(2026, 1, 10, 8, 30)
    hen = j.lich_gio_hen(now)
    assert hen["utc"] == datetime(2026, 1, 10, 20, 0).astimezone().timestamp()


def test_manager_noi_hang_cho_vao_job(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    j = m.add()
    assert j.cho_comment is m.cho_comment
    assert m.cho_comment.path == str(tmp_path / "cho_comment.json")
    assert autoup.AutoUpManager(str(tmp_path / "x"), platform="x").cho_comment is None


def test_manager_bat_bo_comment_va_bao_vao_nhat_ky_job(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path))
    j = m.add()
    ql = object()
    m.bat_comment(lambda _id: None, ql)
    bo = m.bo_comment
    m.bat_comment(lambda _id: None, ql)
    assert bo is not None and m.bo_comment is bo           # gọi lại không tạo bộ thứ hai
    # comment bằng TRÌNH DUYỆT của acc: dùng chung khoá acc với lượt đăng (không mở 2 lần cùng lúc)
    assert bo.mang._manager is ql and bo.mang._khoa_acc == m._acc_lock
    m._bao_comment(j.job_id, "💬 Đã comment link dưới bài a.mp4 (đứng tên Page).", True)
    assert j.history[-1]["text"].startswith("💬 Đã comment")
    m.start()
    try:
        assert bo._luong is not None and bo._luong.is_alive()
    finally:
        m.stop()
    bo._luong.join(timeout=2)
    assert not bo._luong.is_alive()


def test_manager_x_khong_co_bo_comment(tmp_path):
    m = autoup.AutoUpManager(str(tmp_path), platform="x")
    m.bat_comment(lambda _id: None, object())
    assert m.bo_comment is None

# ------------------------------------------------------------------ trang cá nhân (người dùng chốt 15/12)
def test_trang_ca_nhan_gan_link_va_xep_comment_dung_ten_acc(job):
    job.config.target_kind, job.config.page_id, job.config.asset_id = "canhan", "", ""
    assert job.upload_now(job.video)
    assert job.da_gui[0].startswith(f"👉 {L1}\n\n")
    [m] = _hang(job)
    assert m["canhan"] is True and m["pages"] == [] and m["chu"] == f"👉 {L1}"
    assert "đứng tên acc" in job.nhat_ky()


def test_trang_ca_nhan_hen_gio_comment_sau_gio_hen(job):
    job.config.target_kind, job.config.page_id, job.config.asset_id = "canhan", "", ""
    job.config.canhan_hen_gio = True
    hen_utc = time.time() + 5 * 3600
    job.hen = {"hom_nay": "10/01/2026", "ngay": "10/01/2026", "gio": "20:00", "ben_do": "10/01 20:00",
               "gio_may": "10/01 20:00", "mui_gio_trinh_duyet": "", "mui_gio": "", "utc": hen_utc}
    job.upload_now(job.video)
    [m] = _hang(job)
    assert m["canhan"] is True and m["den_han"] == hen_utc + cho_comment.TRE_DAU


def test_fanpage_khong_danh_dau_ca_nhan(job):
    job.upload_now(job.video)
    [m] = _hang(job)
    assert m["canhan"] is False and "đứng tên Page" in job.nhat_ky()
