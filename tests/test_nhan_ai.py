"""Kiểm nhãn AI cho bài đã đăng tay (người dùng chốt 18/12).

Sổ ``data/nhan_ai.json`` nhớ bài đã kiểm theo từng trang cá nhân / page; mô-đun ``kiem_nhan_ai`` đi trang
cá nhân rồi từng page acc quản lý; agent (action "nhanai") lướt dòng thời gian, bài có "AI content" thì bỏ
qua, chưa có thì Edit post -> bật nhãn -> lưu. Giao diện thật đo 18/12: kiểu A (trang /post/edit) và kiểu
B (hộp "Edit post" với ô "AI label off").
"""
import json
import os
import re
import threading
from types import SimpleNamespace

import pytest

from core import nhan_ai
from tests.conftest import GOC


# ------------------------------------------------------------------ sổ đã kiểm
@pytest.fixture
def so(tmp_path):
    return str(tmp_path / "nhan_ai.json")


def test_so_trong_thi_chua_kiem_gi(so):
    assert nhan_ai.da_kiem("page:1", so) == []


def test_chi_ghi_bai_co_san_da_bat_va_khong_phai_video(so):
    nhan_ai.ghi("page:1", {"a": "da_bat", "b": "co_san", "c": "khong_video", "d": "loi: không lưu được"}, so)
    assert sorted(nhan_ai.da_kiem("page:1", so)) == ["a", "b", "c"]     # bài lỗi để lần sau thử lại
    assert nhan_ai.da_kiem("acc:1", so) == []


def test_so_giu_toi_da_500_id_moi_nhat(so):
    nhan_ai.ghi("acc:9", {str(i): "co_san" for i in range(450)}, so)
    nhan_ai.ghi("acc:9", {f"m{i}": "da_bat" for i in range(100)}, so)
    ids = nhan_ai.da_kiem("acc:9", so)
    assert len(ids) == nhan_ai.TOI_DA_NHO == 500
    assert "m99" in ids and "0" not in ids and "449" in ids


def test_ghi_tu_nhieu_luong_khong_mat(so):
    luong = [threading.Thread(target=nhan_ai.ghi, args=(f"page:{i}", {f"x{i}": "da_bat"}, so))
             for i in range(8)]
    for t in luong:
        t.start()
    for t in luong:
        t.join()
    with open(so, encoding="utf-8") as f:
        assert len(json.load(f)) == 8


def test_file_hong_thi_coi_nhu_trong(so):
    with open(so, "w", encoding="utf-8") as f:
        f.write("{hỏng")
    assert nhan_ai.da_kiem("page:1", so) == []


def test_lan_dau_kiem_it_bai_hon_lan_sau(so):
    assert nhan_ai.toi_da("page:1", so) == nhan_ai.LAN_DAU
    nhan_ai.ghi("page:1", {"a": "co_san"}, so)
    assert nhan_ai.toi_da("page:1", so) == nhan_ai.LAN_SAU


# ------------------------------------------------------------------ mô-đun theo acc
class Manager:
    def __init__(self, dang_mo=()):
        self.dang_mo = set(dang_mo)

    def is_installed(self, acc):
        return True

    def is_running(self, acc):
        return acc.id in self.dang_mo

    def close(self, acc, wait=0.0):
        pass


@pytest.fixture
def modun(monkeypatch, so):
    from core import fbbusiness, fbpage
    from core.modun import kiem_nhan_ai
    goi = []

    def kiem(manager, account, page_id="", *, da_kiem, toi_da, log=None, **_k):
        goi.append((account.id, page_id, list(da_kiem), toi_da))
        if page_id == "hong":
            raise fbbusiness.BusinessError("trang không phản hồi")
        return {f"{page_id or 'cn'}-1": "da_bat", f"{page_id or 'cn'}-2": "co_san"}

    monkeypatch.setattr(fbbusiness, "kiem_nhan_ai", kiem)
    monkeypatch.setattr(fbpage, "list_managed_pages",
                        lambda cookie: ([{"id": "hong", "name": "Hỏng"}, {"id": "p2", "name": "Page 2"}], ""))
    return SimpleNamespace(m=kiem_nhan_ai, goi=goi, so=so)


def _chay(modun, accs, manager=None, **tham_so):
    from core.modun import NguCanh
    nc = NguCanh(manager=manager or Manager(), store=None, so_luong=2)
    return modun.m.chay(nc, accs, dict(tham_so, so_ghi=modun.so))


def _acc(i):
    return SimpleNamespace(id=i, cookie="c_user=" + i)


def test_ca_nhan_truoc_roi_tung_page_loi_mot_page_khong_dung(modun):
    kq = _chay(modun, [_acc("1")])
    assert [g[1] for g in modun.goi] == ["", "hong", "p2"]
    assert kq.ok == ["1"] and not kq.loi
    assert "Hỏng" in kq.ghi_chu or "Hỏng" in json.dumps(kq.du_lieu, ensure_ascii=False)
    assert sorted(nhan_ai.da_kiem("acc:1", modun.so)) == ["cn-1", "cn-2"]
    assert sorted(nhan_ai.da_kiem("page:p2", modun.so)) == ["p2-1", "p2-2"]
    assert nhan_ai.da_kiem("page:hong", modun.so) == []


def test_lan_sau_dua_so_da_kiem_cho_agent(modun):
    _chay(modun, [_acc("1")])
    modun.goi.clear()
    _chay(modun, [_acc("1")])
    ca_nhan = modun.goi[0]
    assert sorted(ca_nhan[2]) == ["cn-1", "cn-2"] and ca_nhan[3] == nhan_ai.LAN_SAU


def test_bo_qua_acc_dang_mo_trinh_duyet(modun):
    kq = _chay(modun, [_acc("1"), _acc("2")], manager=Manager(dang_mo={"1"}))
    assert {g[0] for g in modun.goi} == {"2"}
    assert [i for i, _ in kq.loi] == ["1"] and "đang mở" in kq.loi[0][1]


def test_bo_qua_acc_job_dang_giu_khoa(modun):
    khoa = threading.Lock()
    khoa.acquire()
    kq = _chay(modun, [_acc("1")], khoa_acc=lambda i: [khoa])
    assert modun.goi == [] and "đang bận" in kq.loi[0][1]


def test_chay_xong_tra_khoa(modun):
    khoa = threading.Lock()
    _chay(modun, [_acc("1")], khoa_acc=lambda i: [khoa])
    assert khoa.acquire(blocking=False)


# ------------------------------------------------------------------ agent (core/assets/fbupload_agent.js)
@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "fbupload_agent.js"), encoding="utf-8") as f:
        return f.read()


def _mau(js, ten):
    return re.compile(re.search(rf"var {ten} = /(.+)/i;", js).group(1), re.I)


def test_agent_nhan_lenh_nhanai_tren_www(js):
    chay = js[js.index("function runCommand("):]
    assert 'cmd.action === "nhanai"' in chay[:chay.index("function onPage(")]
    cong = js[js.index("var kiem_nhan"):]
    assert 'cmd.action === "nhanai"' in cong[:cong.index(";")]
    assert "!kiem_nhan" in js[js.index("var kiem_nhan"):js.index("// Trang nay dung ra rat lau")]


def test_nhan_ra_bai_co_nhan_va_nut_cua_bai(js):
    nhan = _mau(js, "NA_NHAN")
    for chu in ("AI content", "Nội dung AI", "AI info"):
        assert nhan.search(chu), chu
    for chu in ("About AI content", "Add AI label", "AI label off"):
        assert not nhan.search(chu), chu
    sua = _mau(js, "NA_SUA")
    for chu in ("Edit post", "Chỉnh sửa bài viết", "Edit reel"):
        assert sua.search(chu), chu
    for chu in ("Edit date", "View edit history", "Edit audience"):
        assert not sua.search(chu), chu
    assert 'aria-label^="Actions for this post"' in js


def test_bai_co_nhan_san_thi_khong_bam_sua(js):
    than = js[js.index("function naChon("):js.index("function naSua(")]
    assert than.index("b.coNhan") < than.index("return b")
    assert "naSua(" not in than


def test_dung_o_bai_da_kiem_tu_lan_truoc(js):
    """Chỉ bài mới: gặp 3 bài liền nhau đã có trong sổ thì dừng, không lướt tiếp xuống bài cũ."""
    than = js[js.index("function naPham("):js.index("function naChon(")]
    assert "lienTiep >= 3" in than and "daKiem" in than and "toiDa" in than


def test_bam_luu_xong_moi_sang_bai_sau(js):
    """Chờ Facebook lưu xong (rời /post/edit hoặc hộp sửa đóng) rồi mới đánh dấu da_bat."""
    a = js[js.index("function naKieuA("):js.index("function naKieuB(")]
    assert a.index("st.luu = ") < a.index("clickIt(win, luu)") < a.index('"da_bat"')
    b = js[js.index("function naKieuB("):js.index("function naChay(")]
    assert b.index("clickIt(win, x.luu)") < b.index('"da_bat"')
