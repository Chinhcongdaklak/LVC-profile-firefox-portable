"""Proxy: sai o day la lo IP that cua may -> mat acc hang loat."""
import pytest

from core import autoconfig, proxy, proxy_acc
from core.store import Account, AccountStore


@pytest.fixture(autouse=True)
def kho(tmp_path):
    k = AccountStore(str(tmp_path / "accounts.json"))
    k.add(Account(id="1001", cookie="c_user=1001; xs=a", proxy=proxy.parse("10.0.0.1:8080:u:p").to_dict(),
                  extra={"token": "TOK1"}))
    k.add(Account(id="1002", cookie="c_user=1002; xs=b", proxy=proxy.parse("10.0.0.2:8080").to_dict()))
    k.add(Account(id="1003", cookie="c_user=1003; xs=c"))
    proxy_acc._DANG_KY.clear()
    proxy_acc.dat_kho(k)
    yield k
    proxy_acc._DANG_KY.clear()
    proxy_acc.dat_kho()


@pytest.mark.parametrize("chuoi, mong", [
    ("1.2.3.4:8080", ("http", "1.2.3.4", 8080, "", "")),
    ("1.2.3.4:8080:user:pass", ("http", "1.2.3.4", 8080, "user", "pass")),
    ("user:pass@1.2.3.4:8080", ("http", "1.2.3.4", 8080, "user", "pass")),
    ("socks5://user:pass@1.2.3.4:1080", ("socks5", "1.2.3.4", 1080, "user", "pass")),
    ("user:p@ss@1.2.3.4:8080", ("http", "1.2.3.4", 8080, "user", "p@ss")),
])
def test_tach_dinh_dang(chuoi, mong):
    p = proxy.parse(chuoi)
    assert (p.scheme, p.host, p.port, p.username, p.password) == mong


@pytest.mark.parametrize("chuoi", ["1.2.3.4", "1.2.3.4:abc"])
def test_sai_dinh_dang_thi_bao_loi(chuoi):
    with pytest.raises(ValueError):
        proxy.parse(chuoi)


def test_rong_la_khong_proxy():
    assert not proxy.parse("  ").enabled


def test_sua_lai_khong_mat_thong_tin():
    p = proxy.parse("socks5://u:p@1.2.3.4:1080")
    assert proxy.parse(p.as_text()) == p


def test_mat_khau_co_dau_hai_cham():
    p = proxy.parse("1.2.3.4:8080:user:pa:ss")
    assert (p.username, p.password) == ("user", "pa:ss")


def test_hien_thi_che_mat_khau():
    assert "bimat" not in proxy.parse("1.2.3.4:80:u:bimat").display()


def test_moi_acc_dung_dung_proxy_cua_no():
    assert "10.0.0.1" in proxy_acc.theo_cookie("c_user=1001; xs=moi")["https"]
    assert "10.0.0.2" in proxy_acc.theo_cookie("c_user=1002; xs=moi")["https"]


def test_cookie_json_cung_tim_ra_acc():
    ck = '[{"name": "c_user", "value": "1002", "domain": ".facebook.com"}]'
    assert "10.0.0.2" in proxy_acc.theo_cookie(ck)["https"]


def test_theo_token():
    assert "10.0.0.1" in proxy_acc.theo_token("TOK1")["https"]


@pytest.mark.parametrize("goi", [
    lambda: proxy_acc.theo_cookie("c_user=9999; xs=la"),
    lambda: proxy_acc.theo_token("TOKEN_LA"),
    lambda: proxy_acc.chon(None, "c_user=9999"),
], ids=["cookie-la", "token-la", "chua-biet-acc"])
def test_khong_do_ra_acc_thi_CHAN_khong_di_ip_may(goi):
    assert proxy_acc.bi_chan(goi())


def test_acc_khong_dat_proxy_duoc_dong_y_va_request_vo_danh_thi_di_thang(monkeypatch):
    from core import hoi_proxy
    monkeypatch.setattr(hoi_proxy, "xin_phep", lambda a: True)
    assert proxy_acc.theo_cookie("c_user=1003; xs=c") is None
    assert proxy_acc.cho_request("", "") is None


def test_page_token_ke_thua_proxy_cua_acc(kho):
    proxy_acc.ke_thua_token({"data": [{"access_token": "PAGE1"}]}, kho.get("1001"))
    assert "10.0.0.1" in proxy_acc.theo_token("PAGE1")["https"]


def test_url_ma_hoa_mat_khau_va_dns_qua_proxy():
    assert proxy_acc.url(proxy.parse("socks5://u:a#b@1.2.3.4:1080")) == "socks5h://u:a%23b@1.2.3.4:1080"


@pytest.mark.parametrize("chuoi", ["1.2.3.4:8080", "socks5://1.2.3.4:1080"])
def test_firefox_khoa_proxy_khong_roi_ve_mang_that(chuoi):
    cfg = autoconfig._pref_lines(proxy.parse(chuoi))
    assert 'lockPref("network.proxy.failover_direct", false)' in cfg
    assert "1.2.3.4" in cfg
