"""Comment LINK BÀI WEB dưới bài vừa đăng lên fanpage, ĐỨNG TÊN PAGE (người dùng chốt 12/12).

Bài hẹn giờ chỉ comment được khi đã lên sóng -> tool GHI NHỚ vào ``data/cho_comment.json`` rồi
quay lại sau giờ hẹn. Tắt tool lúc đó thì lần mở sau comment bù (quá 7 ngày thì bỏ).

Đi bằng TRÌNH DUYỆT của acc (người dùng chốt 12/12, bỏ Graph): Firefox mở bình thường qua proxy
của acc, cookie ``i_user`` = id trang -> đứng tên Page; agent JS tìm bài trên trang Page rồi gõ
comment (core/fbbusiness.comment_bai). Không lấy token: lấy token từng làm acc bị checkpoint.
Dùng chung khoá acc với lượt đăng: không bao giờ mở 2 trình duyệt của một acc cùng lúc.

Chống comment TRÙNG: agent xem dưới bài đã có comment chứa link chưa rồi mới gõ; trang tự tải lại
sau khi gửi thì sessionStorage giữ dấu, không gõ lần hai.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime
from typing import Callable, Optional

from . import fbbusiness, link_bai

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data",
                            "cho_comment.json")

#: Comment sau giờ lên sóng bao nhiêu giây (Facebook cần chút thời gian xử lý video).
TRE_DAU = 180
#: Chưa được thì thử lại sau 5, 10, 20, 40, 60 phút (khoảng 2 giờ) rồi bỏ.
THU_LAI = (300, 600, 1200, 2400, 3600)
#: Quá hạn comment 7 ngày (tool tắt cả tuần) thì bỏ, không comment vào bài cũ.
QUA_HAN = 7 * 86400
#: Mục xong / bỏ giữ lại bao lâu trong file rồi dọn.
GIU_XONG = 3 * 86400
#: Nhịp quét hàng chờ.
NHIP = 60
#: Acc đang bận đăng bài thì chờ khoá tối đa bao lâu rồi để lượt sau.
CHO_KHOA = 120.0

CHO, DANG_GUI, XONG, BO = "cho", "dang_gui", "xong", "bo"


class LoiComment(Exception):
    """Chưa comment được, thử lại sau."""


class LoiHan(LoiComment):
    """Không bao giờ comment được (acc không còn, Facebook cấm) -> bỏ ngay, báo comment tay."""


# ------------------------------------------------------------------ che bí mật trong nhật ký
_BI_MAT = (
    (re.compile(r"(access_token=)[^&\s'\"]+", re.IGNORECASE), r"\1…"),
    (re.compile(r"EAA[A-Za-z0-9]{6,}"), "EAA…"),
    (re.compile(r"//[^/\s:@]+:[^/\s@]+@"), "//…@"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "…"),
)


def an(loi, toi_da: int = 160) -> str:
    """Chữ lỗi để ghi nhật ký / file: che token, access_token trong URL, tài khoản và IP proxy."""
    s = str(loi or "")
    for mau, thay in _BI_MAT:
        s = mau.sub(thay, s)
    s = " ".join(s.split())
    return s[:toi_da]


# ------------------------------------------------------------------ dấu để tìm lại bài
def dau_hieu(caption: str, link: str) -> str:
    """Dấu tìm lại bài trên page, đã chuẩn hoá (link_bai.chuan): vài chữ ĐẦU CỦA BÀI.

    Link nằm trong caption -> 8 chữ ngay SAU link (agent còn đòi bài có link, xem ``co_link``). Không lấy
    chính link làm dấu: nhiều video dùng chung một link (các phần _01, _02), chỉ dò link thì khớp nhầm
    bài cũ đã có comment -> báo "đã có" sai và bài mới không được comment. Không có link -> 10 chữ đầu.
    Link ở CUỐI caption (ghi sẵn trong .txt, chỉ bật comment) -> 8 chữ ngay TRƯỚC link.
    """
    cap = caption or ""
    if link and link in cap:
        truoc, sau = cap.split(link, 1)
        chu = link_bai.chuan(sau).split()[:8] or link_bai.chuan(truoc).split()[-8:]
        return " ".join(chu)
    return " ".join(link_bai.chuan(cap).split()[:10])


# ------------------------------------------------------------------ hàng chờ (file)
class HangCho:
    def __init__(self, path: str = DEFAULT_PATH):
        self.path = path
        self._khoa = threading.Lock()
        self._ds = self._doc()

    def _doc(self) -> list:
        try:
            with open(self.path, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return []
        return [m for m in d if isinstance(m, dict) and m.get("ma")] if isinstance(d, list) else []

    def _ghi(self) -> None:
        """Ghi file tạm rồi thay: tắt máy giữa chừng không hỏng hàng chờ. Gọi khi đang giữ khoá."""
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tam = self.path + ".tmp"
        with open(tam, "w", encoding="utf-8") as fh:
            json.dump(self._ds, fh, ensure_ascii=False, indent=1)
        os.replace(tam, self.path)

    def them(self, **muc) -> dict:
        m = {"ma": uuid.uuid4().hex[:12], "trang_thai": CHO, "lan": 0, "loi": "", "xong_luc": 0,
             **muc}
        m.setdefault("hen", m.get("den_han"))
        with self._khoa:
            self._ds.append(m)
            self._ghi()
        return dict(m)

    def tat_ca(self) -> list:
        with self._khoa:
            return [dict(m) for m in self._ds]

    def den_han(self, now: float) -> list:
        with self._khoa:
            return [dict(m) for m in self._ds
                    if m.get("trang_thai") in (CHO, DANG_GUI) and float(m.get("den_han") or 0) <= now]

    def sua(self, ma: str, **thay) -> None:
        with self._khoa:
            for m in self._ds:
                if m.get("ma") == ma:
                    m.update(thay)
                    self._ghi()
                    return

    def don(self, now: float) -> None:
        with self._khoa:
            con = [m for m in self._ds
                   if not (m.get("trang_thai") in (XONG, BO)
                           and float(m.get("xong_luc") or 0) + GIU_XONG < now)]
            if len(con) != len(self._ds):
                self._ds = con
                self._ghi()


# ------------------------------------------------------------------ trình duyệt của acc
class MangTrinhDuyet:
    """Comment một mục bằng trình duyệt của acc (fbbusiness.comment_bai).

    ``khoa_acc(acc_id)`` -> threading.Lock: CHUNG khoá với lượt đăng (AutoUpManager._acc_lock).
    ``truoc_khi_mo(acc)``: giao diện đánh dấu cửa sổ sắp mở thuộc tab fanpage (Ẩn trình duyệt).
    """

    def __init__(self, manager, lay_acc: Callable, khoa_acc: Optional[Callable] = None,
                 cho_khoa: float = CHO_KHOA, truoc_khi_mo: Optional[Callable] = None,
                 log: Optional[Callable[[str], None]] = None):
        self._manager = manager
        self._lay_acc = lay_acc
        self._khoa_acc = khoa_acc
        self._cho_khoa = cho_khoa
        self._truoc_khi_mo = truoc_khi_mo
        self._log = log or (lambda _m: None)
        self._pid: dict = {}

    def comment(self, m: dict) -> str:
        """"xong" / "da_co". Ném LoiComment (thử lại sau) hoặc LoiHan (bỏ)."""
        acc_id = str(m.get("acc") or "")
        acc = self._lay_acc(acc_id) if acc_id else None
        if acc is None:
            raise LoiHan(f"không thấy acc {acc_id or '(trống)'} trong tool")
        khoa = self._khoa_acc(acc_id) if self._khoa_acc else None
        if khoa is not None and not khoa.acquire(timeout=self._cho_khoa):
            raise LoiComment(f"acc {acc_id} đang bận đăng bài")
        try:
            if self._manager.is_running(acc):
                # Người dùng đang dùng trình duyệt của acc: không tắt ngang của họ.
                raise LoiComment(f"trình duyệt của acc {acc_id} đang mở")
            ca_nhan = bool(m.get("canhan"))
            # Trang ca nhan: comment dung ten chinh acc -> khong can id trang (bot mot request).
            pid = "" if ca_nhan else self._id_trang(acc, m.get("pages") or [])
            if self._truoc_khi_mo is not None:
                try:
                    self._truoc_khi_mo(acc)
                except Exception:  # noqa: BLE001 -- chỉ là ẩn/hiện cửa sổ
                    pass
            try:
                return fbbusiness.comment_bai(self._manager, acc, "", link=m.get("link") or "",
                                              dau=m.get("dau_hieu") or "", chu=m.get("chu") or "",
                                              co_link=bool(m.get("co_link", True)), pid=pid,
                                              tag=bool(m.get("tag")), canhan=ca_nhan,
                                              log=self._log)
            except fbbusiness.ChuaThayBai as exc:
                noi = "trang cá nhân" if ca_nhan else "page"
                raise LoiComment(f"chưa thấy bài trên {noi} ({exc})") from exc
            except fbbusiness.BusinessError as exc:
                if any(v in str(exc) for v in fbbusiness.ACC_STATES.values()):
                    raise LoiHan(str(exc)) from exc
                raise LoiComment(str(exc)) from exc
        finally:
            if khoa is not None:
                khoa.release()

    def _id_trang(self, acc, pages) -> str:
        """ID trang (cookie i_user cần). Thử id Business Suite rồi id công khai; nhớ theo cả bộ id
        để lượt sau không đọc lại facebook.com (mỗi lần đọc là một request bằng cookie acc)."""
        ds = tuple(str(x).strip() for x in pages if str(x or "").strip())
        if ds in self._pid:
            return self._pid[ds]
        for p in ds:
            pid = fbbusiness.id_trang_moi(acc, p)
            if pid:
                self._pid[ds] = pid
                return pid
        raise LoiComment("không tìm ra ID trang của fanpage (mạng/proxy chập chờn hoặc phiên hết hạn)")


# ------------------------------------------------------------------ bộ chạy nền
def _gio_may(t: float) -> str:
    return datetime.fromtimestamp(t).strftime("%H:%M %d/%m")


class BoComment:
    def __init__(self, hang: HangCho, mang, bao: Optional[Callable] = None,
                 log: Optional[Callable[[str], None]] = None, gio: Callable[[], float] = time.time):
        self.hang = hang
        self.mang = mang
        self._bao = bao or (lambda _job, _chu, _ok: None)
        self._log = log or (lambda _m: None)
        self._gio = gio
        self._dung = threading.Event()
        self._luong: Optional[threading.Thread] = None

    # -------------------------------------------------------------- luồng
    def start(self) -> None:
        if self._luong and self._luong.is_alive():
            return
        self._dung.clear()
        self._luong = threading.Thread(target=self._vong, daemon=True, name="cho-comment")
        self._luong.start()

    def stop(self) -> None:
        self._dung.set()

    def _vong(self) -> None:
        while not self._dung.wait(NHIP):
            try:
                self.chay_mot_vong()
            except Exception as exc:  # noqa: BLE001 -- luồng nền không được chết
                self._log(f"Bộ comment link lỗi: {an(exc)}")

    # -------------------------------------------------------------- một vòng
    def chay_mot_vong(self, now: Optional[float] = None) -> int:
        """Xử lý mọi mục đã đến hạn. Trả số mục đã xử lý."""
        now = self._gio() if now is None else now
        ds = self.hang.den_han(now)
        for m in ds:
            if self._dung.is_set():
                break
            try:
                self.xu_ly(m, now)
            except Exception as exc:  # noqa: BLE001 -- vd không ghi được file: mục khác vẫn chạy
                self._log(f"Bộ comment link lỗi ở {m.get('ten')}: {an(exc)}")
        self.hang.don(now)
        return len(ds)

    def xu_ly(self, m: dict, now: float) -> None:
        if now - float(m.get("hen") or m.get("den_han") or now) > QUA_HAN:
            self._bo(m, now, "đã quá 7 ngày sau giờ lên sóng")
            return
        try:
            # Ghi TRƯỚC khi mở trình duyệt: tool chết giữa chừng thì file vẫn cho biết đã thử gửi.
            self.hang.sua(m["ma"], trang_thai=DANG_GUI)
            kq = self.mang.comment(m)
            self._xong(m, now, kq)
        except Exception as exc:  # noqa: BLE001 -- mọi lỗi đều xếp lịch thử lại / bỏ, không văng
            loi = an(exc) or type(exc).__name__
            lan = int(m.get("lan") or 0) + 1
            if isinstance(exc, LoiHan) or lan > len(THU_LAI):
                self._bo(m, now, loi, lan=lan)
                return
            den = now + THU_LAI[lan - 1]
            self.hang.sua(m["ma"], lan=lan, den_han=den, loi=loi)
            self._bao(m.get("job_id"), f"💬 Chưa comment được link cho {m.get('ten')}: {loi} — "
                                       f"thử lại lúc {_gio_may(den)} giờ máy.", True)

    def _xong(self, m: dict, now: float, kq: str = "xong") -> None:
        """``kq``: "xong" | "xong_tag" (comment có tag @followers) | "da_co"."""
        self.hang.sua(m["ma"], trang_thai=XONG, xong_luc=now, loi="")
        tag = ", có tag @followers" if kq == "xong_tag" else ""
        chu = (f"💬 Link đã có sẵn dưới bài {m.get('ten')} — không comment lại." if kq == "da_co"
               else f"💬 Đã comment link dưới bài {m.get('ten')} "
                    f"(đứng tên {'acc' if m.get('canhan') else 'Page'}{tag}).")
        self._bao(m.get("job_id"), chu, True)

    def _bo(self, m: dict, now: float, loi: str, lan: Optional[int] = None) -> None:
        thay = {"trang_thai": BO, "xong_luc": now, "loi": loi}
        if lan is not None:
            thay["lan"] = lan
        self.hang.sua(m["ma"], **thay)
        self._bao(m.get("job_id"), f"⚠️ Bỏ comment link cho {m.get('ten')}: {loi}. "
                                   f"Hãy comment tay: {m.get('link')}", False)
