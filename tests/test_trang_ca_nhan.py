"""Trang cá nhân (người dùng chốt 15/12): hẹn giờ trên Facebook CHỈ cho acc đã đánh dấu Chuyên nghiệp,
kiểm "còn thiếu gì" dùng chung cho bật một trang / bật hàng loạt, và chế độ thử hẹn giờ không đăng."""
from __future__ import annotations

import os
import re
import types

import pytest

from core import autoup, fbbusiness
from core.store import PRO_BAT
from tests.conftest import GOC

CFG = autoup.AutoUpConfig


# ------------------------------------------------------------------ cấu hình
def test_hen_gio_ca_nhan_la_trang_lich_dang_thang_len_ca_nhan():
    c = CFG.from_dict({"target_kind": "canhan", "canhan_hen_gio": True})
    assert c.is_lich and c.is_canhan and c.is_truc_tiep
    assert CFG.from_dict(c.to_dict()) == c


def test_ca_nhan_cu_khong_hen_gio():
    c = CFG.from_dict({"target_kind": "canhan"})
    assert not c.canhan_hen_gio and not c.is_lich and c.is_canhan


def test_co_hen_gio_ma_khong_phai_ca_nhan_thi_khong_doi_gi():
    assert not CFG.from_dict({"target_kind": "page", "canhan_hen_gio": True}).is_lich
    assert not CFG.from_dict({"target_kind": "group", "canhan_hen_gio": True}).is_lich


def test_hen_gio_ca_nhan_chi_dang_video(tmp_path):
    job = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "j.json"))
    job.config = CFG.from_dict({"target_kind": "canhan"})
    assert job.effective_kind() == "auto"
    job.config.canhan_hen_gio = True
    assert job.effective_kind() == "video"


# ------------------------------------------------------------------ còn thiếu gì để bật
class Kho:
    def __init__(self, **accs):
        self.accs = accs

    def get(self, ma):
        return self.accs.get(ma)


def _acc(pro=""):
    return types.SimpleNamespace(pro_mode=pro)


@pytest.fixture
def job(tmp_path):
    j = autoup.AutoUploader(str(tmp_path), path=str(tmp_path / "j.json"))
    j.config = CFG.from_dict({"folder": str(tmp_path), "account_ids": ["a"], "page_id": "61500",
                              "times": ["09:00"]})
    return j


def test_fanpage_du_thi_khong_thieu(job):
    assert job.thieu_de_chay(Kho(a=_acc())) == []


def test_fanpage_thieu_thu_muc_id_va_acc(job):
    job.config.folder, job.config.page_id, job.config.account_ids = "", "", []
    thieu = job.thieu_de_chay(Kho())
    assert any("thư mục video" in t for t in thieu)
    assert any("ID fanpage" in t for t in thieu)
    assert any("acc đăng" in t for t in thieu)


def test_acc_khong_con_trong_bang(job):
    assert any("acc không còn trong bảng: a" in t for t in job.thieu_de_chay(Kho()))


def test_nhom_can_link_nhom(job):
    job.config.target_kind = "group"
    assert any("link nhóm" in t for t in job.thieu_de_chay(Kho(a=_acc())))


def test_trang_dat_lich_can_khung_va_mui_gio(job):
    job.config.target_kind = "lich"
    thieu = job.thieu_de_chay(Kho(a=_acc()))
    assert any("khung giờ đặt lịch" in t for t in thieu) and any("múi giờ" in t for t in thieu)


def test_ca_nhan_khong_can_id_fanpage_va_khong_can_chuyen_nghiep(job):
    job.config.target_kind, job.config.page_id = "canhan", ""
    assert job.thieu_de_chay(Kho(a=_acc())) == []


def test_hen_gio_ca_nhan_acc_chua_danh_dau_chuyen_nghiep(job):
    job.config = CFG.from_dict({**job.config.to_dict(), "target_kind": "canhan", "page_id": "",
                                "canhan_hen_gio": True, "mui_gio": "Asia/Ho_Chi_Minh",
                                "khung_lich": [{"chay": "07:00", "dang": "20:00"}]})
    thieu = job.thieu_de_chay(Kho(a=_acc()))
    assert len(thieu) == 1 and "a" in thieu[0] and "Chuyên nghiệp" in thieu[0]
    assert job.thieu_de_chay(Kho(a=_acc(PRO_BAT))) == []


def test_hen_gio_ca_nhan_van_can_khung_gio(job):
    job.config = CFG.from_dict({**job.config.to_dict(), "target_kind": "canhan",
                                "canhan_hen_gio": True})
    thieu = job.thieu_de_chay(Kho(a=_acc(PRO_BAT)))
    assert any("khung giờ đặt lịch" in t for t in thieu) and any("múi giờ" in t for t in thieu)


# ------------------------------------------------------------------ chốt chặn lúc đăng
LICH = {"hom_nay": "15/12/2026", "ngay": "17/12/2026", "gio": "20:00"}


@pytest.fixture
def dang(monkeypatch, tmp_path):
    goi = []
    monkeypatch.setattr(fbbusiness, "upload_group", lambda *a, **k: goi.append(k) or "ok")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    return types.SimpleNamespace(goi=goi, video=str(video))


def test_hen_gio_ca_nhan_acc_chua_chuyen_nghiep_thi_khong_mo_trinh_duyet(dang):
    with pytest.raises(fbbusiness.BusinessError) as e:
        fbbusiness.upload_truc_tiep(object(), _acc(), "canhan", "", dang.video, lich=LICH)
    assert "Chuyên nghiệp" in str(e.value) and dang.goi == []


def test_hen_gio_ca_nhan_acc_chuyen_nghiep_thi_dang(dang):
    fbbusiness.upload_truc_tiep(object(), _acc(PRO_BAT), "canhan", "", dang.video, lich=LICH)
    assert dang.goi[0]["dich"] == "canhan" and dang.goi[0]["lich"] == LICH


def test_dang_ngay_ca_nhan_khong_can_chuyen_nghiep(dang):
    fbbusiness.upload_truc_tiep(object(), _acc(), "canhan", "", dang.video)
    assert dang.goi[0]["lich"] is None


def test_thu_hen_gio_chuyen_toi_upload_group(dang):
    fbbusiness.upload_truc_tiep(object(), _acc(PRO_BAT), "canhan", "", dang.video, lich=LICH,
                                lich_thu=True)
    assert dang.goi[0]["lich_thu"] is True


# ------------------------------------------------------------------ chế độ thử hẹn giờ (đăng thẳng)
@pytest.fixture
def nhom(monkeypatch, tmp_path):
    nk = types.SimpleNamespace(lenh=None)
    monkeypatch.setattr(fbbusiness, "clear", lambda p: None)
    monkeypatch.setattr(fbbusiness, "put_command", lambda p, **k: setattr(nk, "lenh", k))
    monkeypatch.setattr(fbbusiness, "app_dir_cua", lambda *a: "")
    monkeypatch.setattr(fbbusiness, "_ho_so", lambda *a: None)
    import core.fblocale as fblocale
    monkeypatch.setattr(fblocale, "bo_quyen_page", lambda p: "")
    ql = types.SimpleNamespace(profile_dir=lambda a: "P", close=lambda a, wait=0: None,
                               launch=lambda a, url="": None)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")

    def chay(state, detail="", **kw):
        monkeypatch.setattr(fbbusiness, "wait_state", lambda p, sts, **k: (
            nk.__setattr__("cho", set(sts)), {"state": state, "detail": detail})[1])
        return fbbusiness.upload_group(ql, _acc(PRO_BAT), "", str(video), dich="canhan",
                                       url=fbbusiness.CANHAN_URL, **kw)
    nk.chay = chay
    return nk


def test_thu_hen_gio_xong_khi_facebook_ghi_dung_gio_khong_dang(nhom):
    kq = nhom.chay("schedule-thu-ok", "Facebook ghi 'Dec 17 at 8:00 PM'", lich=LICH, lich_thu=True)
    assert nhom.lenh["lichThu"] is True and nhom.lenh["lich"] == LICH
    assert "schedule-thu-ok" in nhom.cho and "publish-done" not in nhom.cho
    assert kq.startswith("THỬ") and "Dec 17" in kq


def test_khong_thu_thi_lenh_khong_co_lich_thu(nhom):
    nhom.chay("publish-done", "", lich=LICH)
    assert nhom.lenh["lichThu"] is False


def test_thu_hen_gio_hong_thi_bao_loi(nhom):
    with pytest.raises(fbbusiness.BusinessError):
        nhom.chay("schedule-failed", "không thấy dòng 'Scheduling options'", lich=LICH, lich_thu=True)


@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "fbupload_agent.js"), encoding="utf-8") as f:
        return f.read()


def test_agent_thu_hen_gio_dung_lai_khong_bam_dang(js):
    """lichThu: hẹn xong thì báo schedule-thu-ok rồi DỪNG vòng bấm nút; kiểu B không bấm nút chốt."""
    than = js[js.index("function ttBamDang("):js.index("function ttChay(")]
    cb = than[than.index("function henGio("):than.index("function henHong(")]
    assert "cmd.lichThu" in cb and "schedule-thu-ok" in cb
    assert cb.index("cmd.lichThu") < cb.index("daHen = true")
    assert re.search(r"cmd\.lichThu[^;]*\{[^}]*clearInterval\(t\)", cb)
    hen = js[js.index("function ttHenGio("):js.index("function ttBamDang(")]
    kieu_b = hen[hen.index("if (kieuB) {"):hen.index("function nut()")]
    assert kieu_b.index("cmd.lichThu") < kieu_b.index("clickIt(win, n)")


def test_agent_ca_nhan_khong_thay_hen_gio_thi_nhac_chuyen_nghiep(js):
    than = js[js.index("function ttBamDang("):js.index("function ttChay(")]
    assert 'cmd.dich === "canhan"' in than and "chế độ chuyên nghiệp" in than


# --- Trang soạn bài riêng /post/create (đo thật 15/12, acc 61584751311403) ---------------------------
# Bấm "What's on your mind?" có lúc Facebook mở CẢ TRANG /post/create thay vì hộp thoại: trang tải lại,
# agent chạy lại trên đó, tìm nút mở ô soạn không thấy -> "no-composer". Trên trang này KHÔNG có
# [role="dialog"]: ô soạn, công tắc "Add AI label", nút "Schedule"/"Post" đều nằm trong [role="main"].

def _ham(js, ten, sau):
    return js[js.index(f"function {ten}("):js.index(f"function {sau}(")]


def test_nhan_ra_trang_soan_rieng(js):
    m = re.search(r"function ttTrangSoan\(win\) \{\s*try \{ return /(.+?)/\.test\(win\.location\.pathname", js)
    mau = re.compile(m.group(1).replace("\\/", "/"))
    for duong in ("/post/create", "/post/create/"):
        assert mau.search(duong)
    for duong in ("/me", "/", "/profile.php", "/post/create_something", "/groups/1/post/create"):
        assert not mau.search(duong)


def test_dang_o_trang_soan_thi_khong_tim_nut_mo_o_soan(js):
    than = _ham(js, "runGroup", "pickRandomBackground")
    assert "var trangSoan = !!cmd.dich && ttTrangSoan(win);" in than
    assert "var o = trangSoan ? null : findComposerEntry(win, doc);" in than
    # Đi thẳng bước gắn file: hộp = cả trang khi không có hộp thoại.
    assert "openDialog(doc) || (trangSoan ? doc.body : null)" in than
    # Có nút mở thì mới bấm.
    assert re.search(r"if \(o\) \{\s*report\(\"composer-found\"", than)


def test_pham_vi_tim_nut_gom_main_chi_o_trang_soan(js):
    ttd = _ham(js, "ttD", "ttDump")
    assert """ttTrangSoan(doc.defaultView) ? ':is([role="dialog"],[role="main"])' : '[role="dialog"]'""" in ttd
    # Mọi bước của đường đăng thẳng (ô soạn, công khai, nhãn AI, nút Post/Schedule, ô hẹn giờ) tìm qua ttD:
    # không còn chỗ nào chỉ tìm trong hộp thoại (sót một chỗ là trang /post/create đứng chờ).
    vung = js[js.index("function ttHop(doc, cmd)"):js.index("function ttSoi(")]
    assert 'role="dialog"' not in vung
    assert "TT_LICH_SEL" not in js


def test_o_soan_trang_rieng_nhan_video_xem_truoc_ngoai_main(js):
    than = _ham(js, "ttHop", "ttNutXanh")
    assert 'ds[i].getAttribute("role") === "main" && doc.querySelector("video")' in than


# --- Hộp gợi ý hashtag che nút (người dùng báo 16/12, ảnh "Reel settings") -------------------------
# Mô tả kết thúc bằng "#bodycam": dán xong Facebook xổ danh sách gợi ý (#bodycamera, …) che dòng
# "Scheduling options" / nút Post / Schedule. ttNutXanh và ttDongLich bỏ qua nút bị che (đúng), nên
# agent đứng chờ rồi báo no-publish-button / schedule-failed. Phải đóng hộp gợi ý TRƯỚC khi tìm nút.

def test_dong_goi_y_hashtag_truoc_khi_tim_nut(js):
    than = _ham(js, "ttBamDang", "ttChay")
    chinh = than[than.index("if (dangHen || giay < nghi) { return; }"):]
    assert 'report("tt-dong-goi-y"' in chinh
    assert chinh.index("ttGoiYMo(doc)") < chinh.index("ttDongLich(doc)")
    assert chinh.index("ttGoiYMo(doc)") < chinh.index("ttNutXanh(win, doc, !!cmd.lich)")


def test_chi_nhan_goi_y_hashtag_hoac_tag(js):
    """Danh sách giờ trong hộp hẹn giờ ("12:15 PM") cũng là listbox: không được đóng nhầm nó."""
    than = _ham(js, "ttGoiYMo", "ttDongGoiY")
    assert '[role="option"]' in than
    m = re.search(r"/(\^\\s\*\[#@\])/\.test\(", than)
    mau = re.compile(m.group(1))
    assert mau.search("#bodycamera") and mau.search(" @followers")
    assert not mau.search("12:15 PM") and not mau.search("Public")


def test_dong_goi_y_chi_go_phim_khi_dang_o_o_soan(js):
    """Space khi tiêu điểm đang ở nút sẽ bấm nhầm nút: chỉ gõ khi đang ở ô soạn."""
    than = _ham(js, "ttDongGoiY", "ttCho")
    assert "isContentEditable" in than
    assert than.index("isContentEditable") < than.index('phimTip(win, " ", 32, "Space")')


def test_mat_tieu_diem_thi_bam_nen_trang_bang_su_kien_trong_trang(js):
    """Thử thật 16/12 (ép ô soạn mất tiêu điểm, 2 acc, cá nhân + fanpage): hộp gợi ý KHÔNG tự đóng khi mất
    tiêu điểm, hộp soạn không có tiêu đề nào bấm được, còn một cú bấm bất kỳ ra ngoài hộp gợi ý thì đóng nó.
    -> bấm vào body bằng sự kiện trong trang; KHÔNG dùng chuột thật theo toạ độ (trúng lớp nền là đóng hộp soạn)."""
    than = _ham(js, "ttDongGoiY", "ttCho")
    assert "bamVaoO(win, doc.body)" in than
    assert "bamThatVaoO" not in than
    assert "ttDongGoiY(win, doc));" in _ham(js, "ttBamDang", "ttChay")
