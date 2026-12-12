"""Tool KHONG tu lay thong tin acc (ten, avatar, ngay sinh, gioi tinh) khi nguoi dung chua bat (chot 11/12/2026).

Loi that: tat profile xong tool tu mo lai trinh duyet cua acc de doc ngay sinh.
"""
import json
from types import SimpleNamespace

import pytest

from core import config
from core.store import Account
from ui.app import App


@pytest.fixture
def tool(monkeypatch):
    """App gia, mot acc thieu het thong tin. ``mo`` = acc dang mo trinh duyet khong; ``lam`` = viec tool tu chay."""
    acc = Account(id="1001", cookie="c_user=1001; xs=a", proxy={"host": "10.0.0.1", "port": 8080})
    t = SimpleNamespace(settings=config.Settings(), store=SimpleNamespace(accounts=[acc]), mo=False, lam=[],
                        _busy_accs=set(), TU_LAY_NGAY_SINH_MOI_LUOT=App.TU_LAY_NGAY_SINH_MOI_LUOT)
    t.manager = SimpleNamespace(is_installed=lambda a: True, is_running=lambda a: t.mo)
    t._tt_chay_modun = lambda accs, **k: t.lam.append("cookie")
    t._tt_xep_ho_so = lambda accs: t.lam.append("trinh duyet")
    t._chay_nen_lay_thong_tin = lambda work, xong: t.lam.append("mo tool")
    monkeypatch.setattr("core.hoi_proxy.da_biet", lambda a: True)
    monkeypatch.setattr("core.avatar.co_avatar", lambda i: False)
    return t


def _mo_roi_tat(t):
    for t.mo in (True, False):
        App._tu_thong_tin_khi_mo(t)


def test_mac_dinh_khong_tu_lam_gi(tool):
    App._tu_lay_thong_tin(tool)
    _mo_roi_tat(tool)
    assert tool.lam == []


def test_nguoi_dung_bat_thi_moi_lay(tool):
    tool.settings.tu_lay_ngay_sinh = tool.settings.tu_lay_khi_mo = True
    App._tu_lay_thong_tin(tool)
    _mo_roi_tat(tool)
    assert tool.lam == ["mo tool", "cookie", "trinh duyet"]


def test_may_dang_dung_ban_cu_cung_thanh_tat(tmp_path, monkeypatch):
    """Ban 1.6.5 - 1.6.7 da ghi san ``tu_lay_thong_tin: true`` vao settings.json cua moi nguoi."""
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"tu_lay_thong_tin": True, "profiles_root": str(tmp_path)}), encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_PATH", str(f))
    monkeypatch.setattr(config, "EXTENSION_DIR", str(tmp_path))
    s = config.Settings.load()
    assert s.profiles_root == str(tmp_path) and s.tu_lay_khi_mo is False
