"""Che do DEV khong duoc lot vao ban .exe phat hanh."""
import importlib
import sys

import pytest

from core import che_do


@pytest.mark.parametrize("bien, frozen, mong", [("1", False, True), ("1", True, False), ("", False, False)],
                         ids=["dev", "exe-bo-qua", "thuong"])
def test_che_do(monkeypatch, bien, frozen, mong):
    monkeypatch.setenv("LVC_DEV", bien)
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    try:
        assert importlib.reload(che_do).LA_DEV is mong
    finally:
        monkeypatch.undo()
        importlib.reload(che_do)
