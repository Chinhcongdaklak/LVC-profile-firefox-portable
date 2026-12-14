"""Bảng link bài web: ghép video với link theo mã / đoạn tên, gắn link lên dòng đầu caption.

Link web chỉ là số (vd https://newstoday.moicaucachep.com/6022/12/), không chứa mã hay tên bài
-> người dùng dán "mã | link"; tool ghép theo mã ở đầu tên file (hoặc trong file .txt đi kèm).
"""
from __future__ import annotations

import os
import random

import pytest

from core import link_bai, spintax

L1 = "https://newstoday.moicaucachep.com/6022/12/"
L2 = "https://tin.khac.net/7001/3/"
L3 = "https://web3.org/88/"


# ------------------------------------------------------------------ đọc ô dán
@pytest.mark.parametrize("dong", [
    f"H121201 | {L1}",
    f"H121201\t{L1}",                 # 2 cột copy từ Excel / Google Sheet
    f"H121201 {L1}",
    f"  H121201   |   {L1}  ",
    f"{L1} | H121201",                # cột link đứng trước
    f"{L1}\tH121201",
])
def test_doc_cac_kieu_dong(dong):
    kq = link_bai.doc_bang(dong)
    assert [(d.khoa, d.link) for d in kq.dong] == [("H121201", L1)]
    assert kq.bo == []


def test_dong_chi_co_link_hoac_khong_co_link_thi_bao_bo():
    kq = link_bai.doc_bang(f"{L1}\nMã\tLink\n\n# ghi chú\nH1|{L2}")
    assert [(d.khoa, d.link) for d in kq.dong] == [("H1", L2)]
    ly_do = dict(kq.bo)
    assert "thiếu mã" in ly_do[L1]
    assert "không có link" in ly_do["Mã\tLink"]
    assert len(kq.bo) == 2               # dòng trống và dòng # không tính là lỗi


def test_link_dinh_lien_dau_gach():
    kq = link_bai.doc_bang(f"{L1}|H121201")
    assert [(d.khoa, d.link) for d in kq.dong] == [("H121201", L1)]


def test_khoa_lap_lai_thi_dong_sau_thang():
    kq = link_bai.doc_bang(f"H121201 | {L1}\nh121201 | {L2}")
    assert [(d.khoa, d.link) for d in kq.dong] == [("h121201", L2)]


# ------------------------------------------------------------------ ghép video -> link
def _video(tmp_path, ten, txt=None):
    p = tmp_path / ten
    p.write_bytes(b"x")
    if txt is not None:
        (tmp_path / (p.stem + ".txt")).write_text(txt, encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("ten", [
    "H121201.mp4",
    "H121201_01 He tried to bite the officer.mp4",
    "H121201_02 He tried to bite the officer.mp4",
    "h121201-03.mp4",
])
def test_ma_dau_ten_file_khop_ca_cac_phan(tmp_path, ten):
    g = link_bai.tim_link(_video(tmp_path, ten), f"H121201 | {L1}")
    assert (g.link, g.cach) == (L1, "ma")


@pytest.mark.parametrize("ten", ["H1212010_01 abc.mp4", "XH121201 abc.mp4", "H12120.mp4"])
def test_ma_khong_khop_ma_dai_hon_hay_ngan_hon(tmp_path, ten):
    g = link_bai.tim_link(_video(tmp_path, ten), f"H121201 | {L1}")
    assert (g.link, g.cach) == ("", "")


def test_khop_ma_trong_file_txt(tmp_path):
    v = _video(tmp_path, "He tried to bite the officer during the airpo.mp4",
               txt="He tried to bite the officer...\n\n94006_g2241_H03123502")
    assert link_bai.tim_link(v, f"H03123502 | {L1}").link == L1


def test_khop_doan_ten_co_dau(tmp_path):
    v = _video(tmp_path, "Cảnh sát bắt giữ tài xế say rượu.mp4")
    g = link_bai.tim_link(v, f"canh sat bat giu | {L1}")
    assert (g.link, g.cach) == (L1, "ten")
    g = link_bai.tim_link(v, f"Cảnh sát BẮT GIỮ | {L1}")
    assert g.link == L1


def test_khoa_dai_nhat_thang(tmp_path):
    v = _video(tmp_path, "94006_g2241_H03123502_He tried.mp4")
    g = link_bai.tim_link(v, f"H03123502 | {L1}\n94006_g2241_H03123502 | {L2}")
    assert (g.link, g.khoa) == (L2, "94006_g2241_H03123502")


def test_hai_khoa_dai_bang_nhau_link_khac_thi_trung(tmp_path):
    v = _video(tmp_path, "H111111 H222222.mp4")
    g = link_bai.tim_link(v, f"H111111 | {L1}\nH222222 | {L2}")
    assert (g.link, g.cach) == ("", "trung")
    assert "H111111" in g.khoa and "H222222" in g.khoa


def test_hai_khoa_dai_bang_nhau_cung_link_thi_van_dung(tmp_path):
    v = _video(tmp_path, "H111111 H222222.mp4")
    assert link_bai.tim_link(v, f"H111111 | {L1}\nH222222 | {L1}").link == L1


def test_khoa_trung_nguyen_ten_file_thang_moi_khoa(tmp_path):
    v = _video(tmp_path, "H121201_01 abc.mp4")
    bang = f"H121201_01 abc xyz dai hon nhieu | {L3}\nH121201 | {L1}\nH121201_01 abc | {L2}"
    g = link_bai.tim_link(v, bang)
    assert (g.link, g.cach) == (L2, "ten_file")


def test_khong_co_bang_thi_khong_co_link(tmp_path):
    v = _video(tmp_path, "H121201.mp4")
    assert link_bai.tim_link(v, "").link == ""
    assert link_bai.tim_link(v, None).link == ""


def test_nhan_ca_danh_sach_da_doc(tmp_path):
    v = _video(tmp_path, "H121201.mp4")
    ds = link_bai.doc_bang(f"H121201 | {L1}").dong
    assert link_bai.tim_link(v, ds).link == L1


# ------------------------------------------------------------------ gắn link lên caption
def test_gan_link_dong_dau():
    assert link_bai.gan_caption("Nội dung bài", L1) == f"👉 {L1}\n\nNội dung bài"


def test_gan_link_theo_mau_rieng():
    assert link_bai.gan_caption("Bài", L1, "Đọc full: {link}") == f"Đọc full: {L1}\n\nBài"
    assert link_bai.gan_caption("Bài", L1, "Đọc full:") == f"Đọc full: {L1}\n\nBài"
    assert link_bai.gan_caption("Bài", L1, "") == f"{L1}\n\nBài"


def test_mau_co_ngoac_khac_khong_vo():
    assert link_bai.gan_caption("Bài", L1, "{x} 👉 {link}") == f"{{x}} 👉 {L1}\n\nBài"


def test_caption_da_co_link_o_dong_dau_thi_giu_nguyen():
    cap = f"Đọc: {L1}\n\nBài hay"
    assert link_bai.gan_caption(cap, L1) == cap


def test_caption_da_co_link_thi_chuyen_ca_dong_len_dau_khong_gan_lai():
    """Người dùng chốt 13/12: link ghi sẵn trong .txt -> chuyển DÒNG có link lên đầu, giữ chữ trên dòng."""
    assert link_bai.gan_caption(f"Bài hay\n{L1}", L1) == f"{L1}\n\nBài hay"
    cap = f"Bài hay\nquá\n\nRead more: {L1}.\n\n#police"
    assert link_bai.gan_caption(cap, L1) == f"Read more: {L1}.\n\nBài hay\nquá\n\n#police"
    assert link_bai.gan_caption(f"\n\n{L1}\nBài", L1) == f"\n\n{L1}\nBài"   # dòng trống trước: vẫn là đầu


# ------------------------------------------------------------------ kiểu 1: link ghi sẵn trong .txt
@pytest.mark.parametrize("chu, link", [
    (f"Bài hay\n\n{L1}", L1),
    (f"Read more: {L1}.", L1),
    (f"({L1})", L1),
    (f"Xem: {L1}👈 nhé", L1),
    (f"{L1}, {L2}", L1),                       # nhiều link: lấy link đầu
    ("Không có link nào", ""),
    ("", ""),
])
def test_link_trong_chu(chu, link):
    assert link_bai.link_trong_chu(chu) == link


def test_link_ghi_san_trong_txt(tmp_path):
    v = _video(tmp_path, "99626_g5502_H17110503_She tried.mp4",
               txt=f"When she started debating...\n\n99626_g5502_H17110503\n{L1}")
    for bang in ("", None, f"H999999 | {L2}"):
        assert link_bai.tim_link(v, bang) == link_bai.Ghep(L1, "txt")


def test_link_trong_txt_thang_bang_ma(tmp_path):
    v = _video(tmp_path, "H121201_01 abc.mp4", txt=f"Bài\n{L2}")
    assert link_bai.tim_link(v, f"H121201 | {L1}") == link_bai.Ghep(L2, "txt")


def test_sua_tay_trong_hop_xem_truoc_thang_link_trong_txt(tmp_path):
    """Dòng sửa tay (khoá = nguyên tên file) là người dùng vừa chọn cho đúng video đó -> thắng txt."""
    v = _video(tmp_path, "H121201_01 abc.mp4", txt=f"Bài\n{L2}")
    bang = link_bai.them_dong_tay(f"H121201 | {L1}", v, L3)
    assert link_bai.tim_link(v, bang).link == L3


def test_txt_khong_co_link_thi_ghep_theo_bang_nhu_cu(tmp_path):
    v = _video(tmp_path, "H121201_01 abc.mp4", txt="Bài không link")
    assert link_bai.tim_link(v, f"H121201 | {L1}") == link_bai.Ghep(L1, "ma", "H121201")


def test_xem_truoc_dem_video_co_link_trong_txt(tmp_path):
    ds = [_video(tmp_path, "a.mp4", txt=f"Bài\n{L1}"), _video(tmp_path, "b.mp4")]
    xt = link_bai.xem_truoc(ds, "")
    assert [g.cach for _p, g in xt.hang] == ["txt", ""]
    assert (xt.co, xt.thieu) == (1, 1)


def test_khong_co_link_thi_giu_nguyen_caption():
    assert link_bai.gan_caption("Bài", "") == "Bài"


def test_caption_rong_thi_chi_con_link():
    assert link_bai.gan_caption("", L1) == f"👉 {L1}"


def test_link_gan_sau_spintax_khong_bi_xao():
    link = "https://web.com/{a|b}/1"
    cap = spintax.spin("{Chào|Xin chào} cả nhà", random.Random(1))
    assert link_bai.gan_caption(cap, link).startswith(f"👉 {link}\n\n")


def test_chu_comment():
    assert link_bai.chu_comment(L1) == f"👉 {L1}"
    assert link_bai.chu_comment(L1, "Xem tại {link} nhé") == f"Xem tại {L1} nhé"
    assert link_bai.chu_comment("", "x {link}") == ""


# ------------------------------------------------------------------ bảng xem trước + sửa tay
def test_xem_truoc_dem_tung_loai(tmp_path):
    ds = [_video(tmp_path, "H121201_01 a.mp4"), _video(tmp_path, "H121201_02 a.mp4"),
          _video(tmp_path, "H111111 H222222.mp4"), _video(tmp_path, "Khong ma.mp4"),
          _video(tmp_path, "Cảnh sát bắt giữ.mp4")]
    bang = f"H121201 | {L1}\nH111111 | {L1}\nH222222 | {L2}\ncanh sat | {L3}\n{L2}"
    xt = link_bai.xem_truoc(ds, bang)
    assert [(os.path.basename(p), g.cach) for p, g in xt.hang] == [
        ("H121201_01 a.mp4", "ma"), ("H121201_02 a.mp4", "ma"), ("H111111 H222222.mp4", "trung"),
        ("Khong ma.mp4", ""), ("Cảnh sát bắt giữ.mp4", "ten")]
    assert (xt.co, xt.trung, xt.thieu) == (3, 1, 1)
    assert [d for d, _l in xt.bo] == [L2]
    assert "5 video" in xt.tom_tat() and "1 dòng dán bị bỏ" in xt.tom_tat()


def test_sua_tay_ghi_them_dong_ten_file_va_thang(tmp_path):
    v = _video(tmp_path, "H121201_01 a.mp4")
    bang = link_bai.them_dong_tay(f"H121201 | {L1}", v, L2)
    assert bang == f"H121201 | {L1}\nH121201_01 a | {L2}"
    assert link_bai.tim_link(v, bang).link == L2
    assert link_bai.them_dong_tay("", v, L2) == f"H121201_01 a | {L2}"


def test_sua_tay_link_sai_thi_bao_loi(tmp_path):
    v = _video(tmp_path, "a.mp4")
    with pytest.raises(ValueError):
        link_bai.them_dong_tay("", v, "web.com/1")


# ------------------------------------------------------------------ câu CTA (người dùng chốt 13/12: theo nhóm trang)
def test_ds_cta_moi_dong_mot_cau():
    chu = "  Read more:  \n\n# ghi chú\nĐọc full tại {link} nhé\n👉"
    assert link_bai.ds_cta(chu) == ["Read more:", "Đọc full tại {link} nhé", "👉"]
    assert link_bai.ds_cta("") == link_bai.ds_cta(None) == []


def test_chon_cta_theo_thu_tu_xoay_vong():
    ds = ["A:", "B:", "C:"]
    assert [link_bai.chon_cta(ds, "thu_tu", i) for i in range(5)] == ["A:", "B:", "C:", "A:", "B:"]


def test_chon_cta_ngau_nhien_lay_trong_danh_sach():
    ds = ["A:", "B:", "C:"]
    rng = random.Random(7)
    ra = {link_bai.chon_cta(ds, "ngau_nhien", 0, rng) for _ in range(50)}
    assert ra == set(ds)


def test_chon_cta_danh_sach_rong_thi_mac_dinh():
    assert link_bai.chon_cta([], "thu_tu", 3) == link_bai.MAU_MAC_DINH
    assert link_bai.chon_cta([], "ngau_nhien", 0) == link_bai.MAU_MAC_DINH


def test_cta_khong_co_cho_link_thi_link_dung_sau():
    assert link_bai.chu_comment(L1, "Read more:") == f"Read more: {L1}"
    assert link_bai.gan_caption("Bài", L1, "Read more:") == f"Read more: {L1}\n\nBài"
