"""Hang rao an toan phai that su chan -- no hong thi ca bo test thanh nguy hiem."""
import os
import socket
import subprocess
import sys

import pytest

from tests.conftest import GOC, ViPham


@pytest.mark.parametrize("lam", [
    lambda: socket.create_connection(("127.0.0.1", 9), timeout=1),
    lambda: subprocess.Popen([sys.executable, "-c", ""]),
    lambda: open(os.path.join(GOC, "data", "accounts.json"), "w"),
    lambda: os.remove(os.path.join(GOC, "data", "khong-co.json")),
], ids=["mang", "tien-trinh", "ghi-data", "xoa-data"])
def test_chan(lam, vi_pham):
    with pytest.raises(ViPham):
        lam()
    assert vi_pham
    vi_pham.clear()


def test_cho_ghi_thu_muc_tam(tmp_path):
    (tmp_path / "a.txt").write_text("ok")
