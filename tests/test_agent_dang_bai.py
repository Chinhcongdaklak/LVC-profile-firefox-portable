"""Agent dang truc tiep: hop moi chao sau khi bam Dang phai duoc tu choi, khong bam nham nut khac."""
import os
import re

import pytest

from tests.conftest import GOC


@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "fbupload_agent.js"), encoding="utf-8") as f:
        return f.read()


def test_nut_tu_choi_dung_chu(js):
    mau = re.compile(re.search(r"var TT_TU_CHOI = /(.+)/i;", js).group(1), re.I)
    for chu in ("Not now", "Lúc khác", "Để sau", "Không phải bây giờ"):
        assert mau.search(chu)
    for chu in ("Add button", "Post", "Đăng", "Save", "Refresh", "Close", "Cancel", "Not now please"):
        assert not mau.search(chu)


def test_con_hop_moi_chao_thi_chua_tinh_la_dang_xong(js):
    """Xet hop moi chao PHAI dung truoc doan dem "hop soan da dong" -> khong bao dang xong nham."""
    than = js[js.index("function ttBamDang("):js.index("function ttChay(")]
    assert 0 < than.index("ttNutTuChoi(doc)") < than.index("mat = ttHop(")


# ---------------------------------------------------------------- bai HEN GIO (dat lich + nhan AI)
def _bam_dang(js):
    return js[js.index("function ttBamDang("):js.index("function ttChay(")]


def test_nut_hen_gio_dung_chu(js):
    mau = re.compile(re.search(r"var TT_LICH_NUT = /(.+)/i;", js).group(1), re.I)
    for chu in ("Schedule", "Lên lịch", "Đặt lịch"):
        assert mau.search(chu)
    for chu in ("Post", "Đăng", "Save", "Scheduling options", "Schedule for later", "Publish now"):
        assert not mau.search(chu)


def test_bai_hen_gio_chi_bam_nut_lich_sau_khi_da_hen(js):
    """Bam "Post" o bai hen gio = dang NGAY, hong ca lich."""
    assert "if (cmd.lich ? daHen && TT_LICH_NUT.test(n.chu) : nutCuoi)" in _bam_dang(js)


def test_hen_gio_hong_thi_dung_han(js):
    than = _bam_dang(js)
    assert "if (!ok) { henHong(vi); return; }" in than
    hong = than[than.index("function henHong("):]
    assert hong.index("clearInterval") < hong.index('report("schedule-failed"')


# ------------------------------------------- hop "Lua chon lich dang" ban tieng Viet (loi 13/12)
# May nguoi dung 13/12: hop hen gio co 2 radio (Đăng ngay / Lên lịch) va nut chot la "Xong",
# khong co "Schedule for later" -> agent dien ngay gio dung roi dung im, bao schedule-failed.
def _xac_nhan(js):
    return js[js.index("function xacNhan()"):js.index("//: Bam Dang xong Facebook hay moi chao them")]


def test_nut_chot_gio_kieu_xong_dung_chu(js):
    mau = re.compile(re.search(r"var TT_LICH_XONG = /(.+)/i;", js).group(1), re.I)
    for chu in ("Xong", "Done"):
        assert mau.search(chu)
    for chu in ("Đăng", "Post", "Lưu", "Save", "Đăng ngay", "Xong rồi", "Lựa chọn lịch đăng"):
        assert not mau.search(chu)


def test_nut_xong_chi_lay_canh_o_ngay_va_dang_hien(js):
    """Chữ "Xong" có ở nhiều hộp: chỉ lấy nút gần ô ngày nhất và đang hiện thật trên màn hình."""
    than = js[js.index("function ttNutXongLich("):]
    than = than[:than.index("\n  }\n")]
    assert "ttONgay(doc)" in than
    assert "ttTren(doc," in than


def test_hen_gio_nhan_nut_xong_nhung_van_doi_chieu_gio(js):
    than = _xac_nhan(js)
    assert than.index("TT_LICH_SAU") < than.index("ttNutXongLich(doc)")
    # Bấm "Xong" rồi vẫn phải đọc lại dòng Facebook ghi giờ hẹn trước khi báo hẹn xong.
    assert than.index("ttNutXongLich(doc)") < than.index("ttPhuDeDung(chu, lich)")
