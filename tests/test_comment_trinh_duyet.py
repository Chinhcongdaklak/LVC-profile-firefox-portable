"""Comment link dưới bài fanpage BẰNG TRÌNH DUYỆT (agent JS), đứng tên Page qua cookie i_user.

Không Graph, không lấy token: mở Firefox của acc (qua proxy của acc), agent tìm bài trên trang Page
rồi gõ comment. Ở đây giả trình duyệt + agent: không mở gì thật.
"""
from __future__ import annotations

import threading
import types

import pytest

from core import cho_comment as cc
from core import fbbusiness, fblocale

LINK = "https://newstoday.moicaucachep.com/6022/12/"
PID = "61500000000001"


class QL:
    """ProfileManager giả: ghi lại thứ tự mở / đóng."""

    def __init__(self, dang_mo=False):
        self.viec = []
        self.dang_mo = dang_mo

    def profile_dir(self, _a):
        return "P"

    def close(self, _a, wait=0.0):
        self.viec.append("close")

    def launch(self, _a, url=""):
        self.viec.append(("launch", url))

    def is_running(self, _a):
        return self.dang_mo


@pytest.fixture
def cm(monkeypatch):
    """Chạy comment_bai với agent giả báo ``state``."""
    nk = types.SimpleNamespace(lenh=None, quyen=[], bo_quyen=0, clear=0, ho_so=[], tim_id=[],
                               pid=PID, ql=QL())

    def put(_p, **k):
        nk.lenh = k
    monkeypatch.setattr(fbbusiness, "clear", lambda p: setattr(nk, "clear", nk.clear + 1))
    monkeypatch.setattr(fbbusiness, "put_command", put)
    monkeypatch.setattr(fbbusiness, "dat_quyen_page", lambda p, pid: (nk.quyen.append(pid), True)[1])
    monkeypatch.setattr(fbbusiness, "id_trang_moi",
                        lambda acc, page, **k: (nk.tim_id.append(page), nk.pid)[1])
    monkeypatch.setattr(fbbusiness, "app_dir_cua", lambda *a: "")
    monkeypatch.setattr(fbbusiness, "_ho_so",
                        lambda m, a, nhan, ghi: nk.ho_so.append((nhan, ghi, nk.ql.viec.count("close"))))
    monkeypatch.setattr(fblocale, "bo_quyen_page",
                        lambda p: (setattr(nk, "bo_quyen", nk.bo_quyen + 1), "")[1])

    def chay(state, detail="", **kw):
        monkeypatch.setattr(fbbusiness, "wait_state",
                            lambda p, sts, **k: None if state is None else {"state": state, "detail": detail})
        kw.setdefault("pid", "")
        return fbbusiness.comment_bai(nk.ql, types.SimpleNamespace(id="a"), "555", link=LINK,
                                      dau="three desperate commands", chu=f"👉 {LINK}", **kw)
    nk.chay = chay
    return nk


def test_comment_xong_dung_lenh_va_dung_ten_page(cm):
    assert cm.chay("comment-done", "comment đã hiện dưới bài") == "xong"
    assert cm.lenh["action"] == "comment"
    assert (cm.lenh["link"], cm.lenh["chu"], cm.lenh["thu"]) == (LINK, f"👉 {LINK}", False)
    assert cm.lenh["dau"] == "three desperate commands" and cm.lenh["ma"]
    assert cm.lenh["coLink"] is True
    assert cm.tim_id == ["555"] and cm.quyen == [PID]
    assert ("launch", f"https://www.facebook.com/profile.php?id={PID}") in cm.ql.viec
    # đóng trình duyệt cũ TRƯỚC khi đặt quyền Page; sau khi xong thì đóng, xoá lệnh, trả quyền cá nhân
    assert cm.ql.viec[0] == "close" and cm.ql.viec[-1] == "close"
    assert cm.clear == 2 and cm.bo_quyen == 1


def test_tag_followers_toi_agent(cm):
    assert cm.chay("comment-done", "comment đã hiện dưới bài [tag @followers]", tag=True) == "xong_tag"
    assert cm.lenh["tag"] is True


def test_khong_bat_tag_thi_lenh_khong_tag(cm):
    assert cm.chay("comment-done", "comment đã hiện dưới bài") == "xong"
    assert cm.lenh["tag"] is False


def test_facebook_gioi_han_tag_thi_van_xong_khong_tag(cm):
    kq = cm.chay("comment-done", "comment đã hiện dưới bài [không tag: không thấy gợi ý @followers]",
                 tag=True)
    assert kq == "xong"


def test_caption_khong_co_link_thi_agent_khong_doi_link(cm):
    cm.chay("comment-done", co_link=False)
    assert cm.lenh["coLink"] is False


def test_da_co_pid_thi_khong_tim_lai(cm):
    cm.chay("comment-done", pid="61599")
    assert cm.tim_id == [] and cm.quyen == ["61599"]


def test_link_da_co_san_duoi_bai(cm):
    assert cm.chay("comment-exists", "bài đã có comment chứa link") == "da_co"


def test_thu_chi_tim_o_khong_go(cm):
    kq = cm.chay("comment-thu", "THỬ (không gõ): ô div[textbox]", thu=True)
    assert cm.lenh["thu"] is True and kq.startswith("THỬ")


def test_chua_thay_bai_la_loi_rieng_khong_chup_ho_so(cm):
    with pytest.raises(fbbusiness.ChuaThayBai):
        cm.chay("comment-no-post", "cuộn 12 lần")
    assert cm.ho_so == [] and cm.bo_quyen == 1 and cm.ql.viec[-1] == "close"


@pytest.mark.parametrize("state", ["comment-no-box", "comment-type-failed", "comment-failed", "error"])
def test_hong_giao_dien_thi_chup_ho_so_truoc_khi_dong(cm, state):
    with pytest.raises(fbbusiness.BusinessError) as e:
        cm.chay(state, "chi tiết")
    assert not isinstance(e.value, fbbusiness.ChuaThayBai)
    assert len(cm.ho_so) == 1 and cm.ho_so[0][2] == 1      # mới đóng 1 lần (lần đóng trước khi mở)


def test_acc_checkpoint(cm):
    with pytest.raises(fbbusiness.BusinessError) as e:
        cm.chay("checkpoint", "x")
    assert fbbusiness.ACC_STATES["checkpoint"] in str(e.value) and cm.ho_so == []


def test_trinh_duyet_dong_giua_chung(cm):
    with pytest.raises(fbbusiness.BusinessError):
        cm.chay(fbbusiness.BROWSER_GONE, "bị tắt tay")


def test_het_gio(cm):
    with pytest.raises(fbbusiness.BusinessError):
        cm.chay(None)
    assert cm.bo_quyen == 1


def test_khong_ra_id_trang_thi_khong_mo_trinh_duyet(cm):
    cm.pid = ""
    with pytest.raises(fbbusiness.BusinessError):
        cm.chay("comment-done")
    assert not any(isinstance(v, tuple) for v in cm.ql.viec) and cm.quyen == []


# ------------------------------------------------------------------ MangTrinhDuyet (hàng chờ -> trình duyệt)
@pytest.fixture
def mtd(monkeypatch):
    nk = types.SimpleNamespace(goi=[], tim=[], kq="xong", loi=None, mo=[], acc=object(),
                               khoa={}, ql=QL())

    def comment_bai(manager, acc, page_id, **kw):
        nk.goi.append(kw)
        if nk.loi:
            raise nk.loi
        return nk.kq

    def tim(acc, page, **k):
        nk.tim.append(page)
        return PID if page == "61500" else ""
    monkeypatch.setattr(fbbusiness, "comment_bai", comment_bai)
    monkeypatch.setattr(fbbusiness, "id_trang_moi", tim)

    def khoa(acc_id):
        return nk.khoa.setdefault(acc_id, threading.Lock())
    nk.mang = cc.MangTrinhDuyet(nk.ql, lambda _id: nk.acc if _id == "1001" else None,
                                khoa_acc=khoa, cho_khoa=0.05, truoc_khi_mo=nk.mo.append)
    nk.muc = {"ma": "m1", "acc": "1001", "pages": ["555", "61500"], "link": LINK, "co_link": True,
              "dau_hieu": "three desperate commands", "chu": f"👉 {LINK}"}
    return nk


def test_mang_goi_comment_bai_dung_tham_so(mtd):
    assert mtd.mang.comment(mtd.muc) == "xong"
    kw = mtd.goi[0]
    assert (kw["link"], kw["dau"], kw["chu"], kw["pid"], kw["co_link"]) == (
        LINK, "three desperate commands", f"👉 {LINK}", PID, True)
    assert mtd.tim == ["555", "61500"] and mtd.mo == [mtd.acc]
    assert not mtd.khoa["1001"].locked()                    # trả khoá acc


def test_mang_chuyen_co_tag_cua_muc(mtd):
    mtd.mang.comment(mtd.muc)
    assert mtd.goi[0]["tag"] is False                       # mục cũ không có khoá "tag"
    mtd.muc["tag"] = True
    mtd.mang.comment(mtd.muc)
    assert mtd.goi[1]["tag"] is True


def test_mang_nho_id_trang(mtd):
    mtd.mang.comment(mtd.muc)
    mtd.mang.comment(mtd.muc)
    assert mtd.tim == ["555", "61500"]


def test_mang_khong_ra_id_trang_thi_thu_lai_sau(mtd):
    mtd.muc["pages"] = ["555"]
    with pytest.raises(cc.LoiComment) as e:
        mtd.mang.comment(mtd.muc)
    assert not isinstance(e.value, cc.LoiHan) and mtd.goi == []


def test_mang_acc_khong_con_thi_bo(mtd):
    mtd.muc["acc"] = "999"
    with pytest.raises(cc.LoiHan):
        mtd.mang.comment(mtd.muc)


def test_mang_acc_dang_ban_dang_bai_thi_de_luot_sau(mtd):
    k = mtd.khoa.setdefault("1001", threading.Lock())
    k.acquire()
    try:
        with pytest.raises(cc.LoiComment) as e:
            mtd.mang.comment(mtd.muc)
    finally:
        k.release()
    assert "bận" in str(e.value) and mtd.goi == []


def test_mang_khong_dong_trinh_duyet_nguoi_dung_dang_mo(mtd):
    """Người dùng đang dùng trình duyệt của acc: không được tắt ngang để comment."""
    mtd.ql.dang_mo = True
    with pytest.raises(cc.LoiComment) as e:
        mtd.mang.comment(mtd.muc)
    assert "đang mở" in str(e.value) and mtd.goi == [] and not mtd.khoa["1001"].locked()


def test_mang_chua_thay_bai_thi_thu_lai(mtd):
    mtd.loi = fbbusiness.ChuaThayBai("cuộn 12 lần")
    with pytest.raises(cc.LoiComment) as e:
        mtd.mang.comment(mtd.muc)
    assert not isinstance(e.value, cc.LoiHan) and "chưa thấy bài" in str(e.value)
    assert not mtd.khoa["1001"].locked()


def test_mang_acc_checkpoint_thi_bo_ngay(mtd):
    mtd.loi = fbbusiness.BusinessError(fbbusiness.ACC_STATES["checkpoint"] + " — x")
    with pytest.raises(cc.LoiHan):
        mtd.mang.comment(mtd.muc)


def test_mang_loi_giao_dien_thi_thu_lai(mtd):
    mtd.loi = fbbusiness.BusinessError("comment-no-box: không thấy ô")
    with pytest.raises(cc.LoiComment) as e:
        mtd.mang.comment(mtd.muc)
    assert not isinstance(e.value, cc.LoiHan)


def test_mang_da_co_san(mtd):
    mtd.kq = "da_co"
    assert mtd.mang.comment(mtd.muc) == "da_co"


# ------------------------------------------------------------------ trang cá nhân (người dùng chốt 15/12)
def test_comment_trang_ca_nhan_dung_ten_acc_khong_quyen_page(cm):
    assert cm.chay("comment-done", "comment đã hiện dưới bài", canhan=True) == "xong"
    assert cm.tim_id == [] and cm.quyen == []                  # không tìm id trang, không i_user
    assert ("launch", fbbusiness.CANHAN_URL) in cm.ql.viec
    # trả quyền cá nhân TRƯỚC khi mở (acc có thể đang kẹt quyền Page) và sau khi xong
    assert cm.bo_quyen == 2 and cm.lenh["action"] == "comment"


def test_mang_muc_ca_nhan_khong_tim_id_trang(mtd):
    mtd.muc.update(canhan=True, pages=[])
    assert mtd.mang.comment(mtd.muc) == "xong"
    assert mtd.tim == [] and mtd.goi[0]["canhan"] is True and mtd.goi[0]["pid"] == ""


def test_mang_muc_fanpage_van_dung_ten_page(mtd):
    mtd.mang.comment(mtd.muc)
    assert mtd.goi[0]["canhan"] is False
