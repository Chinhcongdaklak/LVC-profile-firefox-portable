"""Nút "Bật chế độ chuyên nghiệp" trên acc ĐÃ bật sẵn phải nhận ra là đã bật, không báo lỗi.

Lỗi thật 15/12 (2 acc bật chuyên nghiệp bằng tay): menu "..." ghi "Turn off pro mode" — không có chữ
"professional" / "chuyên nghiệp" -> agent không thấy mục nào, báo no-pro-item thay vì already-pro.
"""
import json
import os
import re

import pytest

from tests.conftest import GOC


@pytest.fixture(scope="module")
def js():
    with open(os.path.join(GOC, "core", "assets", "fbcreate_agent.js"), encoding="utf-8") as f:
        return f.read()


def _khop(js, chu):
    """Mô phỏng menuItemBy(doc, PRO_KEYS): chữ thường của mục chứa một khoá."""
    keys = json.loads(re.search(r"var PRO_KEYS = (\[[^\]]*\]);", js).group(1))
    return any(k in chu.lower() for k in keys)


@pytest.mark.parametrize("chu", ["Turn off pro mode", "Turn on pro mode", "Turn off professional mode",
                                 "Tắt chế độ chuyên nghiệp", "Bật chế độ chuyên nghiệp"])
def test_nhan_ra_muc_bat_tat_chuyen_nghiep(js, chu):
    assert _khop(js, chu)


@pytest.mark.parametrize("chu", ["Profile status", "Profile and tagging settings", "Professional tools"
                                 .replace("Professional", "Pro"), "Archive", "View as"])
def test_khong_nham_muc_khac(js, chu):
    assert not _khop(js, chu)


def test_muc_tat_la_da_chuyen_nghiep(js):
    than = js[js.index("function runPromode("):js.index("function waitConfirm(")]
    assert re.search(r'"turn off"\) !== -1\)\s*\{\s*report\("already-pro"', than)
