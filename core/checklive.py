"""Check live/die UID Facebook NHANH qua HTTP graph (khong mo trinh duyet).

Giong timuid.com: goi ``graph.facebook.com/<uid>?fields=name`` bang MOT access token
con song, chay SONG SONG nhieu UID. Token: nguoi dung dan vao (chac chan), hoac tu
lay tu acc da dang nhap (best-effort, xem ``derive_token``).

Phan loai (khi token con song):
  live       -> graph tra {id, name}
  die        -> UID khong ton tai / bi vo hieu hoa (code 803/100 subcode 33, "do not exist")
  checkpoint -> UID bi khoa/han che (code 368 / "temporarily blocked")
  loi        -> loi khac (mang, dinh dang)
Token chet (code 190) -> nem TokenChet de dung ca me, bao nguoi dung thay token.

Module KHONG import tkinter, KHONG mo trinh duyet cho viec CHECK (chi ``derive_token``
moi mo, va do la duong lay token, khong phai check).
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from core import che_do

GRAPH = "https://graph.facebook.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")

TRANG_THAI = ("live", "die", "checkpoint", "token_loi", "loi")


class CheckLiveError(RuntimeError):
    pass


class TokenChet(CheckLiveError):
    """Token het han / bi vo hieu hoa (graph code 190) -> khong check tiep duoc."""


def parse_uids(text: str) -> list:
    """Moi dong / khoang trang mot UID; chi giu chuoi so; bo trung (giu thu tu).

    Nhan ca link facebook.com/<uid> hoac profile.php?id=<uid> -> rut so ra.
    """
    seen, ra = set(), []
    for tok in re.split(r"[\s,;|]+", text or ""):
        tok = tok.strip()
        if not tok:
            continue
        m = re.search(r"(?:profile\.php\?id=|facebook\.com/)(\d{5,})", tok)
        uid = m.group(1) if m else tok
        # UID Facebook co the ngan (UID 4 = Mark) -> chap nhan chuoi so 1..25 chu so.
        if uid.isdigit() and 1 <= len(uid) <= 25 and uid not in seen:
            seen.add(uid)
            ra.append(uid)
    return ra


def _fetch_graph(url: str, timeout: float) -> tuple:
    """(http_status, json_dict). Loi mang -> (0, {'_neterr': ...}).

    BAT BUOC qua proxy cua acc so huu token; khong biet token cua acc nao -> CHAN, khong di IP may.
    """
    import requests
    from urllib.parse import parse_qs, urlsplit

    from core import proxy_acc
    token = (parse_qs(urlsplit(url).query).get("access_token") or [""])[0]
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout,
                         proxies=proxy_acc.theo_token(token))
    except requests.RequestException as e:      # khong ghi str(e): trong do co token
        return 0, {"_neterr": f"lỗi mạng: {type(e).__name__}"}
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, body if isinstance(body, dict) else {}


def phan_loai(status: int, body: dict) -> tuple:
    """(trang_thai, name, detail) tu ket qua graph. Nem TokenChet neu code 190."""
    err = (body or {}).get("error") or {}
    if not err and (body or {}).get("id"):
        return "live", body.get("name") or "", ""
    code = err.get("code")
    sub = err.get("error_subcode")
    msg = (err.get("message") or "").strip()
    if body.get("_neterr"):
        return "loi", "", body["_neterr"]
    if code == 190:
        raise TokenChet(msg or "Token hết hạn / bị vô hiệu hoá.")
    low = msg.lower()
    if code == 803 or "do not exist" in low or "does not exist" in low:
        return "die", "", msg[:120]
    if code == 100 and (sub in (33, 33013) or "unsupported get request" in low or "cannot be loaded" in low):
        return "die", "", msg[:120]
    if code == 368 or sub == 1348092 or "temporarily blocked" in low or "checkpoint" in low or "misused" in low:
        return "checkpoint", "", msg[:120]
    if not err and not body:
        return "loi", "", "phản hồi rỗng"
    return "loi", "", (msg or f"code={code}")[:120]


def check_uid(uid: str, token: str, *, timeout: float = 15.0,
              fetch: Optional[Callable[[str, float], tuple]] = None) -> dict:
    """Check MOT uid. Tra {uid, status, name, detail}. Nem TokenChet khi token chet."""
    fetch = fetch or _fetch_graph
    url = f"{GRAPH}/{uid}?fields=id,name&access_token={(token or '').strip()}"
    status, body = fetch(url, timeout)
    tt, name, detail = phan_loai(status, body)
    return {"uid": uid, "status": tt, "name": name, "detail": detail}


def check_batch(uids: list, token: str, *, workers: int = 10, timeout: float = 15.0,
                fetch: Optional[Callable[[str, float], tuple]] = None,
                on_row: Optional[Callable[[dict], None]] = None,
                dung: Optional[Callable[[], bool]] = None) -> dict:
    """Check nhieu uid SONG SONG. Token chet -> dung ngay, danh dau cac uid con lai.

    Tra {"rows": [dict theo THU TU uids], "token_chet": bool, "detail": str}.
    ``on_row`` goi moi khi mot uid xong (de UI ve dan). ``dung()`` True -> dung som.
    """
    dung = dung or (lambda: False)
    uids = list(uids)
    ket: dict = {}
    token_chet = {"v": False, "msg": ""}

    def one(uid: str) -> None:
        if dung() or token_chet["v"]:
            ket[uid] = {"uid": uid, "status": "loi", "name": "", "detail": "bỏ qua"}
            return
        try:
            ket[uid] = check_uid(uid, token, timeout=timeout, fetch=fetch)
        except TokenChet as e:
            token_chet["v"] = True
            token_chet["msg"] = str(e)
            ket[uid] = {"uid": uid, "status": "token_loi", "name": "", "detail": str(e)[:120]}
        if on_row:
            on_row(ket[uid])

    with ThreadPoolExecutor(max_workers=max(1, min(int(workers), 30))) as pool:
        pool.map(one, uids)

    rows = [ket.get(u, {"uid": u, "status": "loi", "name": "", "detail": "chưa chạy"}) for u in uids]
    return {"rows": rows, "token_chet": token_chet["v"], "detail": token_chet["msg"]}


# ---------------------------------------------------------------- token
def kiem_token(token: str, *, timeout: float = 15.0,
               fetch: Optional[Callable[[str, float], tuple]] = None) -> tuple:
    """(ok, detail) — token con song khong (goi /me). Khong nem."""
    fetch = fetch or _fetch_graph
    status, body = fetch(f"{GRAPH}/me?fields=id&access_token={(token or '').strip()}", timeout)
    if (body or {}).get("id"):
        return True, body["id"]
    err = (body or {}).get("error") or {}
    return False, (err.get("message") or body.get("_neterr") or "token không dùng được")[:150]


def derive_token(manager, account, *, port: int = che_do.cong(9357),
                 log: Optional[Callable[[str], None]] = None) -> str:
    """Best-effort: mo acc da dang nhap, lay access token trong phien de check.

    Thu nhieu cach trong trang (bootloader/DTSG/business). CHUA chac lay duoc voi FB
    moi (xem PHAT-HIEN) -> nem CheckLiveError neu khong ra token; nguoi dung dan token thay.
    """
    from core import bidi
    noi = log or (lambda _m: None)
    # Cach nguoi dung chi (07/10): mo business.facebook.com/business_locations/ (phien da nhap 2FA)
    # roi tim dong EAAG trong HTML. Uu tien EAAG (token Business Suite), xep token DAI len truoc.
    grab = r"""
    (async () => {
      const found = new Set();
      const scan = s => { const m = (s||'').match(/EAA[A-Za-z0-9]{20,}/g); if (m) m.forEach(x => found.add(x)); };
      scan(document.documentElement.innerHTML);
      for (const u of ["https://business.facebook.com/business_locations/",
                       "https://business.facebook.com/content_management",
                       "https://business.facebook.com/settings"]) {
        try { const r = await fetch(u, {credentials:'include'}); scan(await r.text()); } catch (e) {}
      }
      const arr = [...found].sort((a, b) =>
        (b.startsWith('EAAG') - a.startsWith('EAAG')) || (b.length - a.length));
      return JSON.stringify(arr.slice(0, 5));
    })()
    """
    try:
        manager.close(account, wait=6.0)
        manager.launch_debug(account, "https://business.facebook.com/business_locations/", port)
        if not bidi.wait_ready(port, timeout=30):
            raise CheckLiveError("Trình duyệt chưa sẵn sàng để lấy token.")
        import time
        time.sleep(6)
        raw = bidi.run_js(port, grab, timeout=60)
        toks = json.loads(raw) if raw.strip().startswith("[") else []
        from core import proxy_acc
        for t in toks:
            proxy_acc.dang_ky_token(t, account)     # de lenh kiem di qua proxy cua acc nay
            ok, _ = kiem_token(t)
            if ok:
                noi(f"lấy được token từ acc {account.id}")
                return t
        raise CheckLiveError(
            "Không lấy được access token từ acc này (Facebook mới không để lộ token). "
            "Hãy dán token vào ô Token.")
    finally:
        try:
            manager.close(account, wait=6.0)
        except Exception:  # noqa: BLE001
            pass
