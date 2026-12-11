"""HANG RAO AN TOAN cho moi test: chay bao nhieu lan cung khong dung toi acc/du lieu that.

Dung audit hook cua Python de CHAN tan goc: noi mang, mo tien trinh (Firefox, PowerShell...),
ghi registry, ghi/xoa trong data/ profile/ ... va thu muc dang nhap LVC. Code cua tool hay nuot
loi bang ``except Exception`` nen hang rao con GHI LAI vi pham va danh hong test o cuoi.
"""
import os
import sys

import pytest

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CAM_GHI = [os.path.join(GOC, t) for t in ("data", "profile", "profile_x", "avatar", "setup", "extension")]
_LOCAL = os.environ.get("LOCALAPPDATA")
if _LOCAL:
    _CAM_GHI += [os.path.join(_LOCAL, t) for t in ("LVC Manager Profile", "LVC Manager Profile DEV")]
_CAM_GHI = [os.path.normcase(os.path.abspath(p)) for p in _CAM_GHI]
_vi_pham: list = []


class ViPham(RuntimeError):
    pass


def _cam(duong) -> bool:
    if isinstance(duong, bytes):
        duong = os.fsdecode(duong)
    if not isinstance(duong, (str, os.PathLike)):
        return False
    p = os.path.normcase(os.path.abspath(os.fspath(duong)))
    return any(p == c or p.startswith(c + os.sep) for c in _CAM_GHI)


def _chan(mo_ta):
    _vi_pham.append(mo_ta)
    raise ViPham("TEST BI CHAN: " + mo_ta)


_CHAN_THANG = {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system", "os.startfile",
               "winreg.SetValue", "winreg.DeleteValue", "winreg.DeleteKey"}


def _gac(su_kien, args):
    if su_kien in _CHAN_THANG:
        _chan(su_kien)
    elif su_kien == "open":
        duong, che_do, co = args
        ghi = (any(c in che_do for c in "wax+") if isinstance(che_do, str)
               else bool((co or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)))
        if ghi and _cam(duong):
            _chan(f"ghi {duong}")
    elif su_kien in ("os.remove", "os.rmdir", "os.mkdir", "shutil.rmtree", "sqlite3.connect"):
        if args and _cam(args[0]):
            _chan(f"{su_kien} {args[0]}")
    elif su_kien in ("os.rename", "shutil.move", "shutil.copyfile"):
        # copy TU thu muc cam thi vo hai, doi ten TU no la lam mat file
        xet = args[1:2] if su_kien == "shutil.copyfile" else args[:2]
        if any(_cam(a) for a in xet):
            _chan(f"{su_kien} {args[:2]}")


sys.addaudithook(_gac)


@pytest.fixture(autouse=True)
def hang_rao():
    _vi_pham.clear()
    yield
    loi, _vi_pham[:] = list(_vi_pham), []
    assert not loi, f"test dung toi thu that: {loi}"


@pytest.fixture
def vi_pham():
    """Cho test cua chinh hang rao: doc va xoa danh sach vi pham."""
    return _vi_pham
