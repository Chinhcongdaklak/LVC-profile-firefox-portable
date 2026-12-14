"""YEU CAU SO MOT: moi thu thuoc ve mot acc phai di qua proxy cua acc do, KHONG BAO GIO bang IP may.

Facebook thay nhieu acc cung IP may la checkpoint hang loat. Test hong o day -> KHONG phat hanh.
"""
import ast
import os

import pytest
import requests

from core import autoconfig, checklive, download, fbgroup, fbupload, fbxoabai, hotmail, profiles, proxy, proxy_acc
from core.store import Account
from tests.conftest import GOC

PX = "10.0.0.1:8080:u:p"
TRONG = proxy.parse(PX)


@pytest.fixture
def acc():
    a = Account(id="1001", cookie="c_user=1001; xs=a", proxy=TRONG.to_dict())
    proxy_acc._DANG_KY.clear()
    proxy_acc.dang_ky(a)
    yield a
    proxy_acc._DANG_KY.clear()


@pytest.fixture
def mang(monkeypatch):
    """Ghi lai moi request cua thu vien requests (khong vao mang)."""
    goi = []

    class R:
        status_code, text, headers, url = 200, "{}", {}, "x"

        def json(self):
            return {"id": "1", "video_id": "1", "upload_session_id": "s", "start_offset": 0, "end_offset": 0}

    def gia(phuong_thuc):
        def f(url, **kw):
            goi.append((phuong_thuc, url, kw.get("proxies")))
            return R()
        return f
    for m in ("get", "post", "delete", "head", "put"):
        monkeypatch.setattr(requests, m, gia(m))
    return goi


def _qua_proxy(goi):
    return bool(goi) and all(p and "10.0.0.1" in p["https"] and "10.0.0.1" in p["http"] for _m, _u, p in goi)


# ------------------------------------------------------------------ ra soat TOAN BO ma nguon
#: Noi duoc phep goi mang ma khong ghi ``proxies=`` ngay tai cho goi. Them dong moi PHAI co ly do:
#: khong mang cookie/token cua acc nao, hoac da di qua proxy bang cach khac.
CHO_PHEP = {
    "core/ai.py": "API AI, khong dinh acc",
    "core/ai_client.py": "API AI, khong dinh acc",
    "core/claude_oauth.py": "dang nhap Claude, khong dinh acc",
    "core/licensing.py": "may chu ban quyen LVC",
    "core/nordvpn.py": "tai addon / hoi IP may de so sanh, khong mang cookie acc",
    "core/chan_doan.py": "do ket noi toi proxy + hoi IP may, khong mang cookie acc",
    "core/autoconfig.py": "noi toi CHINH proxy de hoi realm",
    "core/proxy_relay.py": "chinh no la lop proxy",
    "core/rhm/proxy_relay.py": "chinh no la lop proxy",
    "core/download.py": "yt-dlp nhan proxy qua opts (co test rieng)",
    "core/fbgroup.py": "ProxyHandler trong _opener (co test rieng)",
    "core/fbupload.py": "_post chuyen tiep **kwargs co proxies (co test rieng)",
    "core/hotmail.py": "IMAP khong co proxy thi di thang, co thi PySocks (co test rieng)",
    "core/rhm/get_token.py": "LO IP DA BIET (Microsoft, khong phai Facebook) - xem test xfail ben duoi",
    "core/rhm/nordvpn_ext.py": "tai addon NordVPN",
    "core/rhm/fvia/api.py": "mail tam, khong dinh acc",
    "core/rhm/inboxes/api.py": "mail tam, khong dinh acc",
    "core/rhm/moakt/api.py": "mail tam, khong dinh acc",
    "core/rhm/tempmail/mail.py": "mail tam, khong dinh acc",
}
_HTTP = {"get", "post", "put", "delete", "head", "patch", "request"}


def _goi_mang_khong_proxy(nguon):
    """Dong nao goi mang ma khong ghi proxies= tai cho."""
    ra = []
    for n in ast.walk(ast.parse(nguon)):
        if not isinstance(n, ast.Call):
            continue
        if isinstance(n.func, ast.Name):
            if n.func.id in {"urlopen", "build_opener", "create_connection", "YoutubeDL"}:
                ra.append(n.lineno)
            continue
        if not isinstance(n.func, ast.Attribute):
            continue
        ten, goc = n.func.attr, ast.unparse(n.func.value)
        http = ten in _HTTP and goc.split(".")[-1] in {"requests", "_requests()", "httpx", "_req", "_rq"}
        khac = (ten in {"urlopen", "build_opener", "create_connection", "YoutubeDL", "urlretrieve"}
                or (ten == "Session" and goc == "requests"))
        if khac or (http and not any(k.arg == "proxies" for k in n.keywords)):
            ra.append(n.lineno)
    return ra


def _quet_ma_nguon():
    ra = {}
    for d in ("core", "ui"):
        for p, _, fs in os.walk(os.path.join(GOC, d)):
            for f in fs:
                if f.endswith(".py"):
                    duong = os.path.join(p, f)
                    with open(duong, encoding="utf-8-sig") as fh:
                        dong = _goi_mang_khong_proxy(fh.read())
                    if dong:
                        ra[os.path.relpath(duong, GOC).replace(os.sep, "/")] = dong
    return ra


def test_khong_co_cho_goi_mang_moi_ma_quen_proxy():
    la = {f: d for f, d in _quet_ma_nguon().items() if f not in CHO_PHEP}
    assert not la, f"goi mang KHONG qua proxy acc (file: dong): {la}"


def test_bo_quet_bat_duoc_loi():
    assert _goi_mang_khong_proxy("requests.get(u)\nrequests.post(u, proxies=p)\nurllib.request.urlopen(u)") == [1, 3]


# ------------------------------------------------------------------ Firefox
@pytest.mark.parametrize("chuoi", [PX, "socks5://10.0.0.1:1080"])
def test_firefox_bit_moi_duong_lo_ip(chuoi):
    cfg = autoconfig.render(proxy.parse(chuoi), "", "ten", autoconfig.Identity(), False, "")
    for dong in ('lockPref("network.proxy.type", 1)',
                 'lockPref("network.proxy.failover_direct", false)',      # proxy chet -> khong vao mang
                 'lockPref("media.peerconnection.enabled", false)',       # WebRTC
                 'lockPref("network.dns.disablePrefetch", true)',         # DNS
                 'lockPref("network.predictor.enabled", false)'):
        assert dong in cfg


def test_socks_phan_giai_ten_mien_qua_proxy():
    assert 'lockPref("network.proxy.socks_remote_dns", true)' in autoconfig._pref_lines(proxy.parse("socks5://1.2.3.4:1"))


def test_doi_kieu_proxy_thi_xoa_proxy_cu():
    assert 'lockPref("network.proxy.http", "")' in autoconfig._pref_lines(proxy.parse("socks5://1.2.3.4:1"))
    assert 'lockPref("network.proxy.socks", "")' in autoconfig._pref_lines(proxy.parse("1.2.3.4:1"))


def test_user_js_du_phong_cung_chan():
    assert 'user_pref("network.proxy.failover_direct", false)' in proxy.build_user_js(TRONG)


@pytest.mark.parametrize("cong", ["0", "65536", "99999"])
def test_cong_sai_bi_tu_choi(cong):
    """Cong 0 / qua lon lam proxy bi bo qua am tham -> Firefox di IP may."""
    with pytest.raises(ValueError):
        proxy.parse(f"1.2.3.4:{cong}")


@pytest.mark.parametrize("ket_qua, bi_chan", [([], True), (["ok"], False)], ids=["cai-hong", "cai-duoc"])
def test_khong_cai_duoc_proxy_thi_khong_mo_trinh_duyet(acc, tmp_path, monkeypatch, ket_qua, bi_chan):
    ql = profiles.ProfileManager.__new__(profiles.ProfileManager)
    ql.settings = type("S", (), {"use_tz_shim": False})()
    ql.relays = type("R", (), {"stop": lambda self, i: None})()
    for ten in ("_write_ini", "_seed_data_folder", "_set_taskbar_id"):
        setattr(ql, ten, lambda a: None)
    ql.is_installed = lambda a: True
    ql.app_dir = ql.profile_dir = lambda a: str(tmp_path)
    monkeypatch.setattr(autoconfig, "install", lambda *a, **k: ket_qua)
    from core import passkey
    monkeypatch.setattr(passkey, "day_vao_profile", lambda *a: None)
    if bi_chan:
        with pytest.raises(profiles.ProfileError):
            ql.configure(acc)
    else:
        ql.configure(acc)


# ------------------------------------------------------------------ request bang Python
def test_kiem_token_qua_proxy(acc, mang):
    proxy_acc.dang_ky_token("EAAG1", acc)
    checklive.kiem_token("EAAG1")
    assert _qua_proxy(mang)


def test_kiem_token_la_thi_chan(mang):
    proxy_acc._DANG_KY.clear()
    checklive.kiem_token("TOKEN_LA")
    assert all(proxy_acc.bi_chan(p) for _m, _u, p in mang) and mang


@pytest.mark.parametrize("lon", [False, True], ids=["mot-lan", "chia-khuc"])
def test_dang_video_bang_graph_qua_proxy(acc, mang, tmp_path, monkeypatch, lon):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x" * 10)
    if lon:
        monkeypatch.setattr(fbupload, "CHUNKED_THRESHOLD", 1)
    fbupload.upload_video("1", "TOK", str(v), proxies=proxy_acc.cua_acc(acc))
    assert _qua_proxy(mang)


def test_graph_trang_2_van_qua_proxy(acc, mang):
    """Link trang sau mang token TRONG URL -- tung bi sot."""
    proxy_acc.dang_ky_token("PAGETOK", acc)
    fbxoabai._get("https://graph.facebook.com/x?access_token=PAGETOK&after=1", {})
    fbxoabai._delete("https://graph.facebook.com/x", {"access_token": "PAGETOK"})
    assert len(mang) == 2 and _qua_proxy(mang)


def test_comment_link_tim_id_trang_qua_proxy(acc, mang):
    """Comment link dưới bài (core/cho_comment, bằng trình duyệt): bước tìm ID trang đọc facebook.com
    bằng cookie của acc -> phải qua proxy của acc. Trình duyệt: test_khong_cai_duoc_proxy_... ở trên."""
    from core import fbbusiness
    fbbusiness.id_trang_moi(acc, "555")
    assert len(mang) == 1 and _qua_proxy(mang)


def test_comment_link_acc_khong_proxy_thi_chan(mang):
    from core import fbbusiness
    proxy_acc._DANG_KY.clear()
    fbbusiness.id_trang_moi(Account(id="1002", cookie="c_user=1002; xs=a"), "555")
    assert mang and all(proxy_acc.bi_chan(p) for _m, _u, p in mang)


def test_doc_trang_bang_cookie_qua_proxy(acc, mang):
    fbxoabai.token_tu_business(acc)
    fbxoabai.token_tu_business(cookie=acc.cookie)
    assert len(mang) == 2 and _qua_proxy(mang)


def test_tai_video_bang_cookie_qua_proxy(monkeypatch, tmp_path):
    yt_dlp = pytest.importorskip("yt_dlp")
    from core import config
    monkeypatch.setattr(config, "TEMP_DIR", str(tmp_path))
    nhan = {}

    class Y:
        def __init__(self, opts):
            nhan.update(opts)
            raise RuntimeError("dung o day")
    monkeypatch.setattr(yt_dlp, "YoutubeDL", Y)
    with pytest.raises(RuntimeError):
        download.download_video("https://facebook.com/reel/1", str(tmp_path), proxy=TRONG)
    assert nhan["proxy"] == "http://u:p@10.0.0.1:8080"


def test_mo_duong_tai_anh_qua_proxy():
    import urllib.request
    xu_ly = [h for h in fbgroup._opener(TRONG).handlers if isinstance(h, urllib.request.ProxyHandler)]
    assert xu_ly[0].proxies["https"] == "http://u:p@10.0.0.1:8080"
    with pytest.raises(fbgroup.FbGroupError):           # urllib khong di duoc SOCKS -> phai CHAN
        fbgroup._opener(proxy.parse("socks5://1.2.3.4:1080"))


def test_imap_proxy_loi_thi_bao_loi_khong_di_thang(monkeypatch):
    socks = pytest.importorskip("socks")
    import socket
    thang = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: thang.append(a))

    def hong(self, *a):
        raise OSError("proxy chet")
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, p, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 8080))])
    monkeypatch.setattr(socks.socksocket, "connect", hong)
    with pytest.raises(OSError):
        hotmail._socket_qua_proxy("outlook.office365.com", 993, TRONG, 1)
    assert not thang


@pytest.mark.xfail(reason="LO IP (Microsoft): doi code lay token Hotmail di bang IP may. File chep tu tool "
                          "LVC Read Hotmail, phai sua o tool goc", raises=AssertionError)
def test_doi_code_hotmail_nhan_proxy():
    import inspect

    from core.rhm import get_token
    assert "proxies" in inspect.signature(get_token.exchange_code).parameters
