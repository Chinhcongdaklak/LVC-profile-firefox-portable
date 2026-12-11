"""Cookie, 2FA va kho acc: sai o day la mat dang nhap hoac mat danh sach acc."""
import json
import sqlite3

import os

import pytest

from core import cookies, importfmt, totp
from core.store import Account, AccountStore


@pytest.fixture
def kho(tmp_path):
    return AccountStore(str(tmp_path / "accounts.json"))


def _ho_so(tmp_path, moi=True):
    """Profile Firefox gia voi cookies.sqlite (moi = schema 17, expiry tinh bang mili giay)."""
    db = sqlite3.connect(str(tmp_path / "cookies.sqlite"))
    db.execute("CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, originAttributes TEXT, name TEXT, value TEXT, "
               "host TEXT, path TEXT, expiry INTEGER, isSecure INTEGER, isHttpOnly INTEGER, sameSite INTEGER"
               + (", updateTime INTEGER" if moi else "") + ", UNIQUE(name, host, path, originAttributes))")
    db.execute(f"PRAGMA user_version = {17 if moi else 15}")
    db.commit()
    db.close()
    return str(tmp_path)


def test_doc_chuoi_ngan():
    ds = cookies.parse("c_user=100; xs=a=b", ".facebook.com")
    assert [(c.name, c.value, c.host) for c in ds] == [("c_user", "100", ".facebook.com"), ("xs", "a=b", ".facebook.com")]


def test_chuoi_ngan_thieu_domain_thi_bao_loi():
    with pytest.raises(cookies.CookieError):
        cookies.parse("c_user=100")


def test_doc_json_va_netscape():
    j = cookies.parse('[{"name":"xs","value":"v","domain":".facebook.com","httpOnly":true,"sameSite":"lax"}]')[0]
    assert (j.name, j.http_only, j.same_site) == ("xs", True, 1)
    n = cookies.parse(".facebook.com\tTRUE\t/\tTRUE\t1999999999\txs\tv")[0]
    assert (n.name, n.expiry, n.secure) == ("xs", 1999999999, True)


def test_json_hong_thi_bao_loi():
    with pytest.raises(cookies.CookieError):
        cookies.parse("[{hong")


@pytest.mark.parametrize("moi, nhan", [(True, 1000), (False, 1)], ids=["firefox-moi-ms", "firefox-cu-giay"])
def test_ghi_dung_don_vi_han_dung(tmp_path, moi, nhan):
    p = _ho_so(tmp_path, moi)
    cookies.write_to_profile(p, [cookies.Cookie("xs", "v", ".facebook.com", expiry=2_000_000_000)])
    db = sqlite3.connect(p + "/cookies.sqlite")
    assert db.execute("SELECT expiry FROM moz_cookies").fetchone()[0] == 2_000_000_000 * nhan
    db.close()
    assert cookies.read_from_profile(p)[0].expiry == 2_000_000_000


def test_thay_cookie_chi_xoa_dung_domain(tmp_path):
    p = _ho_so(tmp_path)
    C = cookies.Cookie
    cookies.write_to_profile(p, [C("cu", "1", ".facebook.com"), C("SID", "g", ".google.com")])
    cookies.write_to_profile(p, [C("c_user", "2", ".facebook.com")], replace_all=True)
    assert {c.name for c in cookies.read_from_profile(p)} == {"SID", "c_user"}


def test_xuat_cookie_chi_lay_facebook():
    C = cookies.Cookie
    ds = cookies.chi_facebook([C("xs", "2", ".facebook.com"), C("c_user", "1", "www.facebook.com"),
                               C("x", "0", ".google.com"), C("y", "0", "notfacebook.com")])
    assert cookies.to_header(ds) == "c_user=1; xs=2"


def test_2fa_theo_vector_chuan_rfc6238():
    bi_mat = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp.generate(bi_mat, at=59, digits=8) == "94287082"
    assert totp.generate("otpauth://totp/x?secret=gezd gnbv gy3t qojq gezd gnbv gy3t qojq", at=59) == "287082"


def test_luu_roi_mo_lai_con_nguyen(kho):
    kho.add(Account(id="1", password="mật khẩu", cookie="c", group="Nhóm A", extra={"token": "T"}))
    a = AccountStore(kho.path).get("1")
    assert (a.password, a.cookie, a.group, a.extra) == ("mật khẩu", "c", "Nhóm A", {"token": "T"})


def test_file_acc_hong_thi_khong_duoc_mat_du_lieu(tmp_path):
    f = tmp_path / "accounts.json"
    f.write_text('{"accounts": [{"id": "ACC_QUY"}, ', encoding="utf-8")
    k = AccountStore(str(f))
    k.add(Account(id="moi"))
    assert any("ACC_QUY" in p.read_text(encoding="utf-8") for p in tmp_path.iterdir())


@pytest.mark.parametrize("hong", ["", "\0" * 50, '{"accounts": [{"id": "1"', "null", '{"accounts": 5}'],
                         ids=["rong", "mat-dien", "cut", "null", "sai-kieu"])
def test_file_acc_hong_thi_tu_khoi_phuc(kho, hong):
    kho.add(Account(id="1", password="p"))
    kho.add(Account(id="2"))
    with open(kho.path, "w", encoding="utf-8") as f:
        f.write(hong)
    lai = AccountStore(kho.path)
    assert [a.id for a in lai] == ["1", "2"] and "khôi phục" in lai.canh_bao
    assert [a.id for a in AccountStore(kho.path)] == ["1", "2"]      # file chinh da lanh


def test_mat_file_acc_thi_tu_khoi_phuc(kho):
    kho.add(Account(id="1"))
    os.remove(kho.path)
    assert [a.id for a in AccountStore(kho.path)] == ["1"]


def test_hong_ca_hai_file_thi_giu_lai_va_bao(kho):
    kho.add(Account(id="1"))
    for p in (kho.path, kho.path + ".bak"):
        with open(p, "w") as f:
            f.write("HONG")
    k = AccountStore(kho.path)
    k.add(Account(id="2"))
    assert k.canh_bao
    thu_muc = os.path.dirname(kho.path)
    giu = [f for f in os.listdir(thu_muc) if ".hong-" in f]
    assert len(giu) == 2                       # ca hai ban con nguyen de cuu tay


def test_file_acc_bi_khoa_thi_khong_mo_len_rong(kho, monkeypatch):
    """OneDrive / diet virus dang giu file: thieu quyen doc KHONG duoc coi la danh sach rong."""
    import builtins
    from core import store
    kho.add(Account(id="1"))
    goc = builtins.open

    def khoa(p, *a, **k):
        if str(p) == kho.path:
            raise PermissionError("dang bi khoa")
        return goc(p, *a, **k)
    monkeypatch.setattr(store.time, "sleep", lambda s: None)
    with monkeypatch.context() as m:
        m.setattr(builtins, "open", khoa)
        with pytest.raises(OSError):
            AccountStore(kho.path)
    assert [a.id for a in AccountStore(kho.path)] == ["1"]


def test_ghi_hong_giua_chung_thi_file_cu_con_nguyen(kho, monkeypatch):
    from core import store
    kho.add(Account(id="1"))

    def hong(*a, **k):
        raise OSError("het dia")
    monkeypatch.setattr(store.time, "sleep", lambda s: None)
    with monkeypatch.context() as m:
        m.setattr(store.os, "replace", hong)
        with pytest.raises(OSError):
            kho.add(Account(id="2"))
    assert [a.id for a in AccountStore(kho.path)] == ["1"]
    assert not [f for f in os.listdir(os.path.dirname(kho.path)) if f.endswith(".tmp")]


def test_file_cu_chua_co_ban_sao_thi_tao_ngay_luc_mo(kho):
    kho.add(Account(id="1"))
    os.remove(kho.path + ".bak")
    AccountStore(kho.path)
    assert os.path.isfile(kho.path + ".bak")


def test_trung_id_va_thieu_id_thi_tu_choi(kho):
    kho.add(Account(id="1"))
    for a in (Account(id="1"), Account(id=" ")):
        with pytest.raises(ValueError):
            kho.add(a)


def test_nhap_hang_loat(kho):
    so, loi = kho.import_lines("# ghi chú\n1|p1|m@x.com|ABC|1.2.3.4:80:u:p\n2|p2\n|thieuid\n1|trung\n3|p|m|s|proxy-sai",
                               group="Nhóm")
    assert so == 2 and len(loi) == 3
    a = kho.get("1")
    assert (a.password, a.twofa, a.get_proxy().username, a.group) == ("p1", "ABC", "u", "Nhóm")


def test_sua_hang_loat_o_trong_giu_nguyen(kho):
    kho.add(Account(id="1", password="cu", recovery_mail="m@x.com"))
    so, loi = kho.update_lines("1||moi\n9|x|y", fields=["id", "recovery_mail", "password"])
    assert so == 1 and len(loi) == 1
    assert (kho.get("1").password, kho.get("1").recovery_mail) == ("moi", "m@x.com")


def test_xoa_nhom_khong_xoa_acc(kho):
    kho.add(Account(id="1", group="A"))
    kho.remove_group("A")
    assert kho.get("1").group == ""


def test_doan_cot_khi_dan_danh_sach():
    sep, cot = importfmt.detect("100012345678901|matkhau|ABCDEFGHIJKLMNOP|a@x.com|passmail|1.2.3.4:8080")
    assert sep == "|"
    assert cot[:6] == ["id", "password", "twofa", "recovery_mail", "recovery_mail_password", "proxy"]
