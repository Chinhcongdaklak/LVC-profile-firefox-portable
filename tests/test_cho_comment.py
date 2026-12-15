"""Hàng chờ comment link dưới bài (đứng tên Page): bài hẹn giờ lên sóng rồi tool mới comment được.

Trình duyệt giả + đồng hồ giả: không mở Facebook thật. Phần trình duyệt: test_comment_trinh_duyet.
"""
from __future__ import annotations

import json

import pytest

from core import cho_comment as cc

LINK = "https://newstoday.moicaucachep.com/6022/12/"
T0 = 1_800_000_000.0


class MangGia:
    """Thay MangTrinhDuyet: một lệnh comment(m) -> "xong" | "da_co", hoặc ném LoiComment / LoiHan."""

    def __init__(self):
        self.goi = []
        self.kq = "xong"
        self.loi = None

    def comment(self, m):
        self.goi.append(dict(m))
        if self.loi:
            raise self.loi
        return self.kq


@pytest.fixture
def bo(tmp_path):
    hang = cc.HangCho(str(tmp_path / "cho_comment.json"))
    mang = MangGia()
    bao = []
    b = cc.BoComment(hang, mang, bao=lambda job, chu, ok: bao.append((job, chu, ok)))
    b.bao_ds = bao
    hang.them(job_id="j1", ten="H121201_01.mp4", acc="1001", pages=["555", "61500"], link=LINK,
              chu=f"👉 {LINK}", dau_hieu=cc.dau_hieu(f"👉 {LINK}\n\nBài", LINK),
              dang_luc=T0, den_han=T0 + 3600)
    return b


def _muc(b):
    return b.hang.tat_ca()[0]


# ------------------------------------------------------------------ hàng chờ
def test_hang_cho_con_nguyen_sau_khi_mo_lai_tool(bo, tmp_path):
    lai = cc.HangCho(str(tmp_path / "cho_comment.json"))
    m = lai.tat_ca()[0]
    assert (m["ten"], m["link"], m["trang_thai"], m["lan"]) == ("H121201_01.mp4", LINK, cc.CHO, 0)


def test_chua_den_han_thi_chua_lam(bo):
    assert bo.chay_mot_vong(T0 + 3599) == 0
    assert bo.mang.goi == []


def test_comment_thanh_cong(bo):
    assert bo.chay_mot_vong(T0 + 3600) == 1
    assert _muc(bo)["trang_thai"] == cc.XONG
    g = bo.mang.goi[0]
    assert (g["acc"], g["pages"], g["link"], g["chu"]) == ("1001", ["555", "61500"], LINK, f"👉 {LINK}")
    assert g["dau_hieu"] == cc.dau_hieu(f"👉 {LINK}\n\nBài", LINK) == "bai"
    job, chu, ok = bo.bao_ds[-1]
    assert job == "j1" and ok and "Đã comment" in chu and "H121201_01.mp4" in chu
    assert bo.chay_mot_vong(T0 + 99999) == 0          # xong rồi thì không làm lại


def test_comment_co_tag_thi_bao_co_tag(bo):
    bo.mang.kq = "xong_tag"
    bo.chay_mot_vong(T0 + 3600)
    assert _muc(bo)["trang_thai"] == cc.XONG
    job, chu, ok = bo.bao_ds[-1]
    assert ok and "Đã comment" in chu and "@followers" in chu


def test_link_da_co_san_thi_xong_khong_bao_da_comment(bo):
    bo.mang.kq = "da_co"
    bo.chay_mot_vong(T0 + 3600)
    assert _muc(bo)["trang_thai"] == cc.XONG
    job, chu, ok = bo.bao_ds[-1]
    assert ok and "đã có sẵn" in chu and "Đã comment" not in chu


def test_chua_thay_bai_thi_thu_lai_theo_lich_roi_bo(bo):
    bo.mang.loi = cc.LoiComment("chưa thấy bài trên page")
    now = T0 + 3600
    for cho in cc.THU_LAI:
        bo.chay_mot_vong(now)
        m = _muc(bo)
        assert m["trang_thai"] != cc.BO and m["den_han"] == now + cho
        now += cho
    bo.chay_mot_vong(now)
    m = _muc(bo)
    assert m["trang_thai"] == cc.BO and m["lan"] == len(cc.THU_LAI) + 1
    job, chu, ok = bo.bao_ds[-1]
    assert not ok and "comment tay" in chu and LINK in chu
    assert len(bo.mang.goi) == len(cc.THU_LAI) + 1


def test_loi_han_thi_bo_ngay(bo):
    bo.mang.loi = cc.LoiHan("ACC BỊ CHECKPOINT")
    bo.chay_mot_vong(T0 + 3600)
    assert _muc(bo)["trang_thai"] == cc.BO


def test_ghi_dang_gui_truoc_khi_mo_trinh_duyet(bo):
    """Tool chết giữa lúc comment: file phải cho biết đã thử gửi (agent tự xem link đã có chưa)."""
    thay = []
    bo.mang.comment = lambda m: (thay.append(bo.hang.tat_ca()[0]["trang_thai"]), "xong")[1]
    bo.chay_mot_vong(T0 + 3600)
    assert thay == [cc.DANG_GUI]


def test_dang_gui_do_dang_van_duoc_thu_lai(bo):
    bo.mang.loi = cc.LoiComment("trình duyệt đã đóng giữa chừng")
    bo.chay_mot_vong(T0 + 3600)
    m = _muc(bo)
    assert (m["trang_thai"], m["lan"]) == (cc.DANG_GUI, 1)
    bo.mang.loi = None
    bo.chay_mot_vong(m["den_han"])
    assert _muc(bo)["trang_thai"] == cc.XONG and len(bo.mang.goi) == 2


def test_qua_7_ngay_sau_gio_hen_thi_bo_khong_goi_mang(bo):
    """Tool tắt cả tuần: mở lại thì bỏ, không comment vào bài cũ. Tính từ GIỜ HẸN (bài có thể
    được hẹn trước nhiều ngày), không tính từ lúc đặt lịch."""
    bo.chay_mot_vong(T0 + 3600 + cc.QUA_HAN - 1)
    assert _muc(bo)["trang_thai"] == cc.XONG
    bo.hang.them(job_id="j1", ten="b.mp4", acc="1001", pages=["555"], link=LINK, chu="x",
                 dau_hieu="x", dang_luc=T0, den_han=T0 + 3600)
    bo.mang.goi.clear()
    bo.chay_mot_vong(T0 + 3600 + cc.QUA_HAN + 1)
    assert bo.hang.tat_ca()[-1]["trang_thai"] == cc.BO
    assert bo.mang.goi == []


def test_nhat_ky_va_file_khong_lo_token_proxy(bo, tmp_path):
    bo.mang.loi = cc.LoiComment(
        "HTTPSConnectionPool: /v21.0/555/published_posts?fields=id&access_token=EAAGBIMAT123&x=1 "
        "ProxyError http://u:p@10.0.0.1:8080 PAGEBIMAT EAAGKHAC999999999999999999")
    bo.chay_mot_vong(T0 + 3600)
    chu = " ".join(c for _j, c, _o in bo.bao_ds) + (tmp_path / "cho_comment.json").read_text(encoding="utf-8")
    for bi_mat in ("EAAGBIMAT123", "EAAGKHAC", "10.0.0.1", "u:p@"):
        assert bi_mat not in chu


def test_don_muc_cu(bo):
    bo.chay_mot_vong(T0 + 3600)
    bo.hang.don(T0 + 3600 + cc.GIU_XONG - 1)
    assert len(bo.hang.tat_ca()) == 1
    bo.hang.don(T0 + 3600 + cc.GIU_XONG + 1)
    assert bo.hang.tat_ca() == []


def test_file_hong_thi_hang_cho_rong(tmp_path):
    p = tmp_path / "cho_comment.json"
    p.write_text("{không phải json", encoding="utf-8")
    assert cc.HangCho(str(p)).tat_ca() == []


def test_mot_muc_loi_la_khong_lam_sap_vong(bo):
    bo.hang.them(job_id="j2", ten="b.mp4", acc="1002", pages=["9"], link=LINK, chu="x",
                 dau_hieu="x", dang_luc=T0, den_han=T0)

    def no(*_a):
        raise RuntimeError("lỗi lạ")
    bo.mang.comment = no
    assert bo.chay_mot_vong(T0 + 3600) == 2
    assert all(m["trang_thai"] == cc.DANG_GUI and m["lan"] == 1 for m in bo.hang.tat_ca())


# ------------------------------------------------------------------ dấu để tìm lại bài
def test_dau_hieu_la_chu_ngay_sau_link():
    """Dấu là CHỮ CỦA BÀI ngay sau link (agent còn đòi bài phải có link)."""
    cap = f"👉 {LINK}\n\nBài hay quá đi thôi các bạn ơi nhớ xem hết nhé"
    assert cc.dau_hieu(cap, LINK) == "bai hay qua di thoi cac ban oi"


def test_hai_video_chung_mot_link_thi_khac_dau():
    """Các phần _01, _02 dùng chung link: chỉ dò link thì khớp nhầm bài cũ (đã có comment -> báo 'đã có'
    sai, bài mới không được comment). Dấu phải khác nhau theo chữ của từng bài."""
    a = cc.dau_hieu(f"👉 {LINK}\n\nPhần một: anh cảnh sát gặp kẻ cầm xà beng", LINK)
    b = cc.dau_hieu(f"👉 {LINK}\n\nPhần hai: cuộc đối đầu lên tới đỉnh điểm", LINK)
    assert a and b and a != b and "newstoday" not in a


def test_caption_chi_co_link_thi_dau_rong():
    assert cc.dau_hieu(f"👉 {LINK}", LINK) == ""


def test_link_o_cuoi_caption_thi_dau_la_chu_truoc_link():
    """Link ghi sẵn ở cuối .txt và chỉ bật comment (không chuyển link lên đầu): sau link không còn chữ
    -> dấu rỗng thì agent khớp bài nào có link cũng được (nhầm bài cũ). Lấy 8 chữ ngay TRƯỚC link."""
    cap = f"Một hai ba bốn năm sáu bảy tám chín mười\n\nRead more: {LINK}."
    assert cc.dau_hieu(cap, LINK) == "nam sau bay tam chin muoi read more"


def test_dau_hieu_la_10_chu_dau_neu_caption_khong_co_link():
    cap = "Một hai ba bốn năm sáu bảy tám chín mười mười một"
    assert cc.dau_hieu(cap, LINK) == "mot hai ba bon nam sau bay tam chin muoi"




def test_muc_trang_ca_nhan_bao_dung_ten_acc(bo):
    bo.hang.sua(_muc(bo)["ma"], canhan=True)
    bo.chay_mot_vong(T0 + 3600)
    job, chu, ok = bo.bao_ds[-1]
    assert ok and "đứng tên acc" in chu and "Page" not in chu
