"""Thong ke FOLLOW + LUOT XEM VIDEO tung fanpage: hom nay, hom qua, tang/giam (23/11).

Nguon so (DA DO THAT 23/11, page Quinn Harper 3, acc 61580762650304):
  - Token acc (lay tu business_locations, xem fbxoabai.token_tu_cookie) CHI chay khi gui KEM COOKIE
    cua acc -- khong cookie thi Graph tra "Invalid request" (code 1) ngay ca voi /me.
  - /{page}?fields=access_token -> PAGE TOKEN; /{page}?fields=followers_count -> follow hien tai.
  - /{page}/insights metric=page_video_views,page_follows period=day -> luot xem video moi ngay +
    tong follow cuoi moi ngay. end_time cua moi gia tri = 00h ngay HOM SAU (gio Thai Binh Duong)
    -> gia tri thuoc ngay = end_time - 1 ngay. Insights tre ~1 ngay: ngay hom nay chua co thi dung
    ngay gan nhat co so va GHI RO ngay do.

So luu o data/page_thong_ke.json: {page_id: {"ngay": {"YYYY-MM-DD": {"follow": n, "view": n}},
"luc": "...", "loi": ""}}. Follow HOM QUA lay tu so (ban chup moi lan cap nhat); chua co thi lay
page_follows cua ngay truoc tu Insights.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta
from typing import Callable, Optional

from core import fbxoabai as xb

METRIC_VIEW = "page_video_views"
METRIC_FOLLOW = "page_follows"
#: Giu bao nhieu ngay trong so (chon khoang tuy y toi ~1 nam).
GIU_NGAY = 400
#: Moi lan cap nhat lay lai bao nhieu ngay Insights: du cho "1 thang" + 1 thang truoc de so sanh.
#: CONG TAC CA TINH NANG. False (nguoi dung 25/11): lay token de doc follow/view lam acc bi
#: checkpoint nhieu -> App khong tao kho, khong tu cap nhat, an het nut/khung thong ke view.
BAT = False

SO_NGAY_MAC_DINH = 62
#: Insights chi cho toi da ~93 ngay moi lan goi -> chia doan.
DOAN_NGAY = 90
#: Che do xem cua bang Thong ke view.
CD_HOM_NAY, CD_7, CD_30, CD_TUY = "hom_nay", "7_ngay", "30_ngay", "tuy_chon"


class TokenLoi(Exception):
    pass


# ------------------------------------------------------------------ thuan
def ngay_cua_gia_tri(end_time: str) -> str:
    """'2026-11-21T08:00:00+0000' -> '2026-11-20' (gia tri cua ngay TRUOC end_time)."""
    try:
        d = datetime.strptime(str(end_time)[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    return (d - timedelta(days=1)).strftime("%Y-%m-%d")


def theo_ngay(insights: dict, metric: str) -> dict:
    """Rut {ngay: gia_tri} cua mot metric tu ket qua /insights."""
    out: dict = {}
    for x in (insights or {}).get("data") or []:
        if x.get("name") != metric:
            continue
        for v in x.get("values") or []:
            ngay = ngay_cua_gia_tri(v.get("end_time", ""))
            gt = v.get("value")
            if ngay and isinstance(gt, (int, float)):
                out[ngay] = int(gt)
    return out


def phan_tram(nay, qua) -> Optional[float]:
    """% thay doi; qua = 0 / thieu -> None (khong chia duoc)."""
    if nay is None or qua in (None, 0):
        return None
    return (nay - qua) * 100.0 / qua


def so_gon(n) -> str:
    """12345 -> '12.345', 1234567 -> '1,2tr'."""
    if n is None:
        return "—"
    n = int(n)
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "tr"
    return f"{n:,}".replace(",", ".")


def chenh(nay, qua) -> str:
    """'+12' / '−3' / '' (khong co so hom qua)."""
    if nay is None or qua is None:
        return ""
    d = int(nay) - int(qua)
    return f"+{so_gon(d)}" if d >= 0 else f"−{so_gon(-d)}"


def _pt_dau(tt: dict, nay_key: str, qua_key: str) -> str:
    pt = phan_tram(tt.get(nay_key), tt.get(qua_key))
    if pt is not None:
        return f"{'+' if pt >= 0 else '−'}{abs(pt):.0f}%"
    return chenh(tt.get(nay_key), tt.get(qua_key))


def o_bang(tt: dict) -> dict:
    """Cac o da dinh dang cho bang thong ke / bang dieu khien page."""
    tt = tt or {}
    view_ss = "view_nay" if not tt.get("view_cho") else "view_qua"
    goc_ss = "view_qua" if not tt.get("view_cho") else "view_kia"
    return {
        "follow_nay": so_gon(tt.get("follow")),
        "follow_qua": so_gon(tt.get("follow_qua")),
        "follow_tg": chenh(tt.get("follow"), tt.get("follow_qua")),
        "view_nay": "chưa có số" if tt.get("view_cho") else so_gon(tt.get("view_nay")),
        "view_qua": so_gon(tt.get("view_qua")),
        "view_tg": _pt_dau(tt, view_ss, goc_ss),
        "so_video": so_gon(tt.get("so_video")),
        "luc": tt.get("luc", ""),
        "loi": tt.get("loi", ""),
    }


def dong_hien(tt: dict) -> str:
    """Mot dong ngan: '👥 1.234 (+5) · ▶ 320 (+12%)'."""
    if not tt:
        return ""
    if tt.get("loi") and tt.get("follow") is None:
        return "⚠ " + str(tt["loi"])[:60]
    o = o_bang(tt)
    phan = []
    if tt.get("follow") is not None:
        phan.append(f"👥 {o['follow_nay']}" + (f" ({o['follow_tg']})" if o["follow_tg"] else ""))
    if tt.get("view_nay") is not None or tt.get("view_qua") is not None:
        phan.append(f"▶ {o['view_nay']}" + (f" ({o['view_tg']})" if o["view_tg"] else ""))
    return " · ".join(phan)


def chi_tiet(tt: dict) -> str:
    """Nhieu dong cho bang dieu khien page."""
    if not tt:
        return "Chưa có số liệu."
    o = o_bang(tt)
    d = []
    if tt.get("follow") is not None:
        d.append(f"👥 Follow — hôm nay: {o['follow_nay']}  ·  hôm qua: {o['follow_qua']}"
                 + (f"  ({o['follow_tg']})" if o["follow_tg"] else ""))
    if tt.get("view_nay") is not None or tt.get("view_qua") is not None:
        dong = (f"▶ View video — hôm nay: {o['view_nay']}  ·  hôm qua: {o['view_qua']}"
                + (f"  ({o['view_tg']})" if o["view_tg"] else ""))
        if tt.get("view_cho"):
            dong += f"  [Facebook chưa cập nhật số hôm nay — so hôm qua với hôm kia {so_gon(tt.get('view_kia'))}]"
        d.append(dong)
    if tt.get("so_video") is not None:
        d.append(f"🎬 Tổng video trên page: {o['so_video']}")
    if tt.get("luc"):
        d.append(f"Cập nhật lúc {tt['luc']}")
    if tt.get("loi"):
        d.append("⚠ " + str(tt["loi"]))
    return chr(10).join(d)


# ------------------------------------------------------------------ so luu
class KhoThongKe:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.RLock()
        self.du_lieu: dict = {}
        self.nap()

    def nap(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.du_lieu = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            self.du_lieu = {}

    def luu(self) -> None:
        with self._lock:
            tmp = f"{self.path}.{os.getpid()}.{threading.get_ident()}.tmp"
            try:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.du_lieu, f, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def ghi(self, page_id: str, so: dict, now: Optional[datetime] = None) -> None:
        """so = {follow, view_theo_ngay: {ngay: n}, follow_theo_ngay: {ngay: n}}."""
        now = now or datetime.now()
        hom_nay = now.strftime("%Y-%m-%d")
        with self._lock:
            p = self.du_lieu.setdefault(str(page_id), {})
            ngay = p.setdefault("ngay", {})
            for nd, v in (so.get("view_theo_ngay") or {}).items():
                ngay.setdefault(nd, {})["view"] = int(v)
            for nd, v in (so.get("follow_theo_ngay") or {}).items():
                ngay.setdefault(nd, {}).setdefault("follow", int(v))
            if so.get("follow") is not None:
                ngay.setdefault(hom_nay, {})["follow"] = int(so["follow"])
            for nd in sorted(ngay)[:-GIU_NGAY]:
                ngay.pop(nd, None)
            if so.get("so_video") is not None:
                p["so_video"] = int(so["so_video"])
            p["luc"] = now.strftime("%d/%m %H:%M")
            p["loi"] = ""
        self.luu()

    def ghi_loi(self, page_id: str, loi: str, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        with self._lock:
            p = self.du_lieu.setdefault(str(page_id), {})
            p["loi"] = str(loi)[:200]
            p["luc_loi"] = now.strftime("%d/%m %H:%M")
        self.luu()

    def tom_tat(self, page_id: str, now: Optional[datetime] = None,
                now_pt: Optional[datetime] = None) -> dict:
        """{follow, follow_qua, view_nay, view_qua, view_kia, view_cho, luc, loi} cho giao dien."""
        now = now or datetime.now()
        with self._lock:
            p = dict(self.du_lieu.get(str(page_id)) or {})
        if not p:
            return {}
        ngay = p.get("ngay") or {}
        hom_nay = now.strftime("%Y-%m-%d")
        hom_qua = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        tt = {"luc": p.get("luc", ""), "loi": p.get("loi", ""), "so_video": p.get("so_video")}
        tt["follow"] = (ngay.get(hom_nay) or {}).get("follow")
        tt["follow_qua"] = (ngay.get(hom_qua) or {}).get("follow")
        # Insights dem view theo ngay GIO THAI BINH DUONG (UTC-8) -> "hom nay" la ngay do ben My.
        nay_pt = (now_pt or (datetime.utcnow() - timedelta(hours=8))).date()

        def view(lui):
            return (ngay.get((nay_pt - timedelta(days=lui)).strftime("%Y-%m-%d")) or {}).get("view")

        tt["view_nay"], tt["view_qua"], tt["view_kia"] = view(0), view(1), view(2)
        # Hom nay chua co so / con 0 trong khi hom qua co -> Facebook chua dem xong, KHONG phai giam.
        tt["view_cho"] = (not tt["view_nay"]) and bool(tt["view_qua"])
        return tt


    def khoang(self, page_id: str, tu, den) -> dict:
        with self._lock:
            p = dict(self.du_lieu.get(str(page_id)) or {})
        if not p:
            return {}
        kq = tong_hop_khoang(p.get("ngay") or {}, tu, den)
        kq["luc"], kq["loi"] = p.get("luc", ""), p.get("loi", "")
        kq["so_video"] = p.get("so_video")
        return kq


# ------------------------------------------------------------------ lich tu cap nhat
def tach_gio(chuoi: str) -> list:
    """Gio khung 24h: '8h, 20h30; 13:00' -> ['08:00', '13:00', '20:30'] (bo sai/trung, sap xep)."""
    out = []
    for phan in str(chuoi or "").replace(";", ",").replace(" ", ",").split(","):
        phan = phan.strip().lower().replace("h", ":")
        if not phan:
            continue
        if phan.endswith(":"):
            phan += "00"
        if ":" not in phan:
            phan += ":00"
        try:
            g, p = (int(x) for x in phan.split(":", 1))
        except ValueError:
            continue
        if 0 <= g <= 23 and 0 <= p <= 59:
            hh = f"{g:02d}:{p:02d}"
            if hh not in out:
                out.append(hh)
    return sorted(out)


def den_luot(now: datetime, gio: list, lan_cuoi: Optional[datetime]) -> bool:
    """THUAN: toi luc tu cap nhat chua. Toi luot khi co moc HOM NAY da qua ma lan cuoi con truoc
    moc do (mo tool muon van chay bu MOT lan cho moc gan nhat, khong chay lap). Khong co gio = tat."""
    moc_qua = [now.replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0) for h in gio]
    moc_qua = [m for m in moc_qua if m <= now]
    if not moc_qua:
        return False
    return lan_cuoi is None or lan_cuoi < max(moc_qua)


def lan_ke(now: datetime, gio: list) -> Optional[datetime]:
    """Lan tu cap nhat ke tiep (de hien cho nguoi dung). None = chua dat gio."""
    for ngay in (0, 1):
        for h in gio:
            m = (now + timedelta(days=ngay)).replace(hour=int(h[:2]), minute=int(h[3:]),
                                                   second=0, microsecond=0)
            if m > now:
                return m
    return None


def mo_ta_lich(gio: list) -> str:
    if not gio:
        return "chưa đặt giờ — không tự cập nhật (chỉ khi bấm nút)"
    return "hằng ngày lúc " + ", ".join(gio)


# ------------------------------------------------------------------ theo khoang ngay
def hom_nay_pt(now_utc: Optional[datetime] = None):
    """Ngay hien tai theo gio Thai Binh Duong (Insights dem theo ngay nay)."""
    return ((now_utc or datetime.utcnow()) - timedelta(hours=8)).date()


def doc_ngay(chuoi: str):
    """'dd/mm/yyyy' | 'd/m/yyyy' | 'yyyy-mm-dd' -> date, sai -> None."""
    chuoi = (chuoi or "").strip()
    for mau in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(chuoi, mau).date()
        except ValueError:
            continue
    return None


def khoang_cua(che_do: str, tu: str = "", den: str = "", nay=None) -> tuple:
    """(tu, den) kieu date cho che do 7 ngay / 30 ngay / tuy chon. Sai -> ValueError."""
    nay = nay or hom_nay_pt()
    if che_do == CD_7:
        return nay - timedelta(days=6), nay
    if che_do == CD_30:
        return nay - timedelta(days=29), nay
    d_tu, d_den = doc_ngay(tu), doc_ngay(den)
    if not d_tu or not d_den:
        raise ValueError("ngày phải dạng dd/mm/yyyy")
    if d_tu > d_den:
        d_tu, d_den = d_den, d_tu
    return d_tu, d_den


def tong_hop_khoang(ngay: dict, tu, den) -> dict:
    """THUAN: {follow_cuoi, follow_dau, view_ky, view_truoc, so_ngay, thieu_ngay} tu so theo ngay.

    follow_cuoi = follow ngay gan nhat <= den; follow_dau = follow ngay gan nhat < tu (dau ky).
    view_ky = tong view tu..den; view_truoc = tong view cua khoang DUNG BANG DO DAI ngay truoc do.
    """
    so = (den - tu).days + 1
    khoa = sorted(ngay)

    def follow_den(moc):
        m = moc.strftime("%Y-%m-%d")
        ds = [k for k in khoa if k <= m and "follow" in (ngay.get(k) or {})]
        return ngay[ds[-1]]["follow"] if ds else None

    def tong_view(a, b):
        tong, co, thieu = 0, 0, 0
        for i in range((b - a).days + 1):
            v = (ngay.get((a + timedelta(days=i)).strftime("%Y-%m-%d")) or {}).get("view")
            if v is None:
                thieu += 1
            else:
                tong += int(v)
                co += 1
        return (tong if co else None), thieu

    view_ky, thieu = tong_view(tu, den)
    view_truoc, _ = tong_view(tu - timedelta(days=so), tu - timedelta(days=1))
    return {"follow_cuoi": follow_den(den), "follow_dau": follow_den(tu - timedelta(days=1)),
            "view_ky": view_ky, "view_truoc": view_truoc, "so_ngay": so, "thieu_ngay": thieu}


def o_khoang(kq: dict) -> dict:
    """Dinh dang 6 o so cho bang (cung cot voi che do hom nay/hom qua)."""
    pt = phan_tram(kq.get("view_ky"), kq.get("view_truoc"))
    return {"so_video": so_gon(kq.get("so_video")),
            "follow_nay": so_gon(kq.get("follow_cuoi")), "follow_qua": so_gon(kq.get("follow_dau")),
            "follow_tg": chenh(kq.get("follow_cuoi"), kq.get("follow_dau")),
            "view_nay": so_gon(kq.get("view_ky")), "view_qua": so_gon(kq.get("view_truoc")),
            "view_tg": (f"{'+' if pt >= 0 else '−'}{abs(pt):.0f}%" if pt is not None
                        else chenh(kq.get("view_ky"), kq.get("view_truoc")))}


# ------------------------------------------------------------------ goi Graph
def dem_video(page_id: str, page_token: str, *, cookie: str = "",
              get: Optional[Callable] = None, toi_da_trang: int = 100) -> Optional[int]:
    """Tong so video cua page: Graph KHONG co summary total_count cho /videos (do that 23/11)
    -> dem theo trang 100 video/lan. Loi -> None (khong hien so sai)."""
    get = get or xb._get
    url, params = f"{xb.GRAPH}/{page_id}/videos", {"fields": "id", "limit": 100,
                                                     "access_token": page_token}
    n = 0
    for _ in range(toi_da_trang):
        st, d, _h = get(url, params, cookie)
        code, _msg = xb.ma_loi(d)
        if code or st >= 400:
            return n or None
        n += len((d or {}).get("data") or [])
        url = ((d or {}).get("paging") or {}).get("next") or ""
        if not url:
            break
        params = {}
    return n


def so_lieu_page(page_id: str, token: str, *, cookie: str = "",
                 get: Optional[Callable] = None, now: Optional[float] = None,
                 so_ngay: int = SO_NGAY_MAC_DINH) -> dict:
    """Doc follow hien tai + luot xem video / follow theo ngay (``so_ngay`` ngay gan nhat) cua MOT page.

    ``token`` la token acc (user) hoac page token; tu doi sang page token. Nem TokenLoi neu token
    chet (190), ValueError neu khong doc duoc.
    """
    get = get or xb._get
    now = now or time.time()
    st, d, _h = get(f"{xb.GRAPH}/{page_id}", {"fields": "access_token", "access_token": token}, cookie)
    code, msg = xb.ma_loi(d)
    if code == 190:
        raise TokenLoi(f"token hết hạn (190): {msg}")
    pt = str((d or {}).get("access_token") or "") or token
    st, d, _h = get(f"{xb.GRAPH}/{page_id}", {"fields": "followers_count,fan_count",
                                              "access_token": pt}, cookie)
    code, msg = xb.ma_loi(d)
    if code == 190:
        raise TokenLoi(f"token hết hạn (190): {msg}")
    if code or st >= 400:
        raise ValueError(f"không đọc được page ({code or st}): {msg}")
    follow = (d or {}).get("followers_count")
    if follow is None:
        follow = (d or {}).get("fan_count")
    so_video = dem_video(page_id, pt, cookie=cookie, get=get)
    view_ngay, follow_ngay, loi_ins = {}, {}, ""
    den = int(now + 86400)
    bat_dau = int(now - max(2, int(so_ngay)) * 86400)
    while den > bat_dau:
        tu = max(bat_dau, den - DOAN_NGAY * 86400)
        st, ins, _h = get(f"{xb.GRAPH}/{page_id}/insights", {
            "metric": f"{METRIC_VIEW},{METRIC_FOLLOW}", "period": "day",
            "since": tu, "until": den, "access_token": pt}, cookie)
        code, msg = xb.ma_loi(ins)
        if code == 190:
            raise TokenLoi(f"token hết hạn (190): {msg}")
        if code:
            loi_ins = f"{code}: {msg}"
            break
        view_ngay.update(theo_ngay(ins, METRIC_VIEW))
        follow_ngay.update(theo_ngay(ins, METRIC_FOLLOW))
        den = tu
    return {
        "follow": int(follow) if isinstance(follow, (int, float)) else None,
        "so_video": so_video,
        "view_theo_ngay": view_ngay,
        "follow_theo_ngay": follow_ngay,
        "loi_insights": loi_ins,
    }


# ------------------------------------------------------------------ token + cap nhat nhieu page
def cookie_acc(manager, account) -> str:
    xb.dang_ky_proxy(account)
    try:
        from core.modun.check_tuong import cookie_cua_acc
        return cookie_cua_acc(manager, account)
    except Exception:  # noqa: BLE001
        return getattr(account, "cookie", "") or ""


def token_con_song(token: str, cookie: str, get: Optional[Callable] = None) -> bool:
    if not token:
        return False
    get = get or xb._get
    st, d, _h = get(f"{xb.GRAPH}/me", {"fields": "id", "access_token": token}, cookie)
    return st < 400 and bool((d or {}).get("id"))


def cap_nhat(pages: list, manager, store, kho: KhoThongKe, *, log: Callable = None,
             get: Optional[Callable] = None, lay_token: Optional[Callable] = None,
             dang_ban: Optional[Callable] = None, so_ngay: int = SO_NGAY_MAC_DINH,
             so_luong: int = 1) -> dict:
    """Cap nhat so lieu cho ``pages`` = [(page_id, [acc_id, ...]), ...].

    Moi page thu lan luot cac acc dang cua no: dung token da luu (extra["token"]); token chet /
    chua co -> TU LAY token moi (lay_token(manager, acc) -> (token, loi), mac dinh
    fbxoabai.token_tu_cookie -- co the mo trinh duyet) roi luu vao acc. Acc dang mo trinh duyet /
    dang ban (dang_ban(acc) True) thi KHONG lay token moi (tranh dong trinh duyet cua job).
    ``so_luong`` = so page lam CUNG LUC (theo o "Luong" cua tab Quan ly acc). Moi acc chi MOT
    luong lay token (khoa theo acc) -> 2 page cung acc khong mo 2 trinh duyet.
    Tra {page_id: "ok" | ly do loi}.
    """
    log = log or (lambda _m: None)
    lay_token = lay_token or (lambda m, a: xb.token_tu_cookie(m, a))
    dang_ban = dang_ban or (lambda a: False)
    by = {a.id: a for a in getattr(store, "accounts", [])}
    da_lay: dict = {}          # acc_id -> token moi lay trong luot nay (hoac "" = lay hong)
    kq: dict = {}
    khoa_chung = threading.Lock()
    khoa_acc: dict = {}        # moi acc MOT khoa: 2 page cung acc khong mo 2 trinh duyet lay token

    def khoa_cua(aid):
        with khoa_chung:
            return khoa_acc.setdefault(aid, threading.Lock())

    def token_cho(aid, acc, ck):
        """(token, cookie, loi). Trong khoa cua acc -> chi MOT luong lay token cho moi acc."""
        with khoa_cua(aid):
            tok = da_lay.get(aid) or (acc.extra or {}).get("token") or ""
            if aid in da_lay or token_con_song(tok, ck, get):
                return tok, ck, ""
            if dang_ban(acc):
                return "", ck, f"token acc {aid} hết hạn, acc đang bận — để lượt sau"
            log(f"[thống kê] lấy token mới cho acc {aid}...")
            try:
                tok, loi = lay_token(manager, acc)
            except Exception as exc:  # noqa: BLE001
                tok, loi = "", str(exc)
            da_lay[aid] = tok or ""
            if not tok:
                return "", ck, f"không lấy được token acc {aid}: {loi}"[:160]
            acc.extra = dict(acc.extra or {})
            acc.extra["token"] = tok
            try:
                store.save()
            except Exception:  # noqa: BLE001
                pass
            return tok, cookie_acc(manager, acc), ""

    def lam_page(page_id, acc_ids):
        loi_cuoi = "chưa gán acc đăng"
        for aid in acc_ids or []:
            acc = by.get(aid)
            if acc is None:
                loi_cuoi = f"acc {aid} không có trong bảng"
                continue
            tok, ck, loi = token_cho(aid, acc, cookie_acc(manager, acc))
            if not tok:
                loi_cuoi = loi or loi_cuoi
                continue
            try:
                so = so_lieu_page(page_id, tok, cookie=ck, get=get, so_ngay=so_ngay)
            except TokenLoi as exc:
                with khoa_cua(aid):
                    da_lay[aid] = ""
                loi_cuoi = str(exc)
                continue
            except Exception as exc:  # noqa: BLE001
                loi_cuoi = str(exc)[:160]
                continue
            kho.ghi(page_id, so)
            log(f"[thống kê] page {page_id}: follow {so_gon(so.get('follow'))}")
            return page_id, "ok"
        kho.ghi_loi(page_id, loi_cuoi)
        return page_id, loi_cuoi

    so_luong = max(1, min(int(so_luong or 1), len(pages) or 1))
    if so_luong == 1:
        for page_id, acc_ids in pages:
            pid, ket = lam_page(page_id, acc_ids)
            kq[pid] = ket
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=so_luong) as pool:
            for pid, ket in pool.map(lambda pa: lam_page(*pa), pages):
                kq[pid] = ket
    return kq
