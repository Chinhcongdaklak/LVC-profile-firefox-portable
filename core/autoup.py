"""Canh gio quet thu muc video roi tu dang len fanpage.

Cach chay: nguoi dung dat mot danh sach moc gio theo dong ho MAY TINH (vd 08:00,
12:30, 20:00). Den moc gio nao thi quet thu muc, lay video CU NHAT, dang len
fanpage da chon, dang xong thi xoa file di.

Moi moc gio chi chay MOT LAN trong ngay. Tool tat roi mo lai giua ngay cung
khong dang lai moc da chay -- xem ``_da_chay``, no duoc ghi ra file.

Module nay khong biet gi ve giao dien lan ve cach dang. Viec dang duoc truyen
vao qua ``uploader`` nen thay Graph API bang duong trinh duyet chi la doi mot
tham so, va test khong can mang.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import unicodedata
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Callable, Optional

from . import fbupload

#: Ten file luu cau hinh + nhat ky, nam canh accounts.json.
STATE_NAME = "autoup.json"

#: Uploader nhan (duong_dan, loi_tua) va tra ve id video. Nem loi neu hong.
Uploader = Callable[[str, str], str]

#: Trang treo 0% may lan lien tiep thi tat tu dong dang, khoi chay vo ich.
STUCK_LIMIT = 3
#: Dang hong thi thu lai bao nhieu lan nua truoc khi bo cuoc.
RETRY_TIMES = 2
#: Nghi bao nhieu giay giua hai lan thu -- de trinh duyet dong han va trang nghi.
RETRY_PAUSE = 15
#: Hong du ngan nay LUOT (khung gio) lien tiep thi tam dung trang va chi nguoi
#: dung cach phan biet loi tool hay loi acc.
SLOT_FAIL_LIMIT = 3
#: MOT MOC GIO thu toi da bao nhieu BAI. Bai hong -> tat trinh duyet, sang bai KE.
#: Het ca ngan nay bai van hong -> bao kiem tra lai, cho moc sau (nguoi dung chot 01/10).
SO_BAI_MOI_MOC = 3
#: Loi nao co chu nay thi coi la "trang hong", dem vao so lan treo.
STUCK_MARK = "không tải lên được phần trăm nào"
#: Loi mang chu nay la chuyen cua ACC (xem fbbusiness.ACC_STATES): khong thu
#: lai, khong dem treo -- bao thang va dung.
CHECKPOINT_MARK = "CHECKPOINT"
LOGOUT_MARK = "ĐĂNG XUẤT"
#: Loi XAY RA SAU KHI DA BAM "Dang" -> bai co the DA len roi. KHONG duoc thu lai,
#: neu khong se dang trung 2-3 lan. (publish-timeout da duoc coi la thanh cong o
#: fbbusiness; con lai publish-error va bat cu thong bao nao co "bấm Đăng".)
PUBLISHED_MARKS = ("publish-error", "publish-timeout", "bấm Đăng", "bam Dang")
#: Kham trang truoc moc dang som nhat bao nhieu phut.
CANARY_AHEAD = 20
#: Mot ACC hong du ngan nay LUOT -> bo qua acc do (chi dang bang acc con lai) cho toi khi "Mo lai acc".
ACC_FAIL_LIMIT = 2
#: Trang Auto dang X: acc loi 3 lan moi bo (nguoi dung chot 2026-09-29).
ACC_FAIL_LIMIT_X = 3
#: X bao "You've hit the daily post limit": KHONG phai loi acc/tool -- tam dung acc DUNG 24 GIO
#: roi tu dang lai (vd bao luc 08:00 29/09 -> dang lai 08:00 30/09). Bai chua len, video giu nguyen.
GIOI_HAN_MARK = "GIỚI HẠN ĐĂNG"
#: Dang NHOM bi Facebook chan vi SPAM ("chúng tôi giới hạn tần suất bạn đăng bài").
#: Giong GIOI_HAN_MARK: bai CHUA len, video giu nguyen, acc tam nghi roi TU dang lai --
#: chi khac la nghi theo NGAY (nguoi dung tu dat, mac dinh 3 ngay).
SPAM_MARK = "BỊ CHẶN VÌ SPAM"
#: Nen tang TU CHOI chinh video nay (vd X: "Some of your media failed to load" -- video qua dai).
#: Loi cua VIDEO, khong phai acc: khong thu lai, khong dem loi acc, ghi video vao danh sach bo qua.
VIDEO_TU_CHOI_MARK = "X KHÔNG NHẬN VIDEO"
#: TIEU DE video (= TEN FILE) dai qua thi Facebook khoa nut "Đăng" va chi hien mot dong
#: "Một bài viết của bạn có tiêu đề quá dài" — khong noi la bai nao.
#:
#: DO THAT 01/10 tren page cua nguoi dung (ten file chinh xac tren dia):
#:     134 ky tu / 152 byte  (Latin + tieng Viet)  -> DANG DUOC
#:      86 ky tu / 248 byte  (tieng Thai)          -> DANG DUOC
#:      83 ky tu / 239 byte  (tieng Thai)          -> DANG DUOC
#:      73 ky tu / 207 byte  (tieng Thai)          -> DANG DUOC
#:      93 ky tu / 257 byte  (tieng Thai)          -> BI TU CHOI
#:      96 ky tu / 268 byte  (tieng Thai)          -> BI TU CHOI
#: => Facebook dem BYTE UTF-8 (tran nam giua 248 va 257, gan nhu chac chan la 255),
#:    KHONG dem ky tu: 134 ky tu lot ma 93 ky tu truot. Chu Thai 3 byte/chu, tieng Viet
#:    co dau 2-3 byte, chu Latin 1 byte -> cung mot so ky tu nhung byte khac han.
TIEU_DE_TOI_DA_BYTE = 250
#: Tran theo KY TU (0 = khong gioi han). Mac dinh TAT: da do that 134 ky tu van dang duoc,
#: cat theo ky tu la cat oan nhung tieu de Latin dang chay tot.
TIEU_DE_TOI_DA_KY_TU = 0
#: Facebook che TIEU DE (ten video) qua dai -> nut "Đăng" khong bao gio sang.
#: Cung la loi cua BAI chu khong phai acc -> xu ly y het VIDEO_TU_CHOI_MARK.
TIEU_DE_DAI_MARK = "TIÊU ĐỀ QUÁ DÀI"
#: Cac loi thuoc ve CHINH BAI do: khong thu lai, khong dem loi acc, bo qua bai
#: va chuyen sang bai ke tiep.
BO_BAI_MARKS = (VIDEO_TU_CHOI_MARK, TIEU_DE_DAI_MARK)


#: Loi doc/mo FILE (file hong, dang bi khoa, duong dan sai...). Loi cua FILE chu khong
#: phai acc -> KHONG dem loi acc (dem thi 2 file hong la acc bi bo oan), nhung bai do
#: van bi bo qua o luot sau nhu moi bai hong khac.
FILE_LOI_MARK = "file-read-error"


def ghi_chu_so_ngay(so_ngay: int, now: Optional[datetime] = None) -> str:
    """Dong chu mo canh o "So ngay dat lich" -- NGAN GON, chi noi dat den ngay nao.

    Tinh HOM NAY la ngay 1: dat 3 ngay tu 02/10 -> "bạn đặt lịch đến ngày 4/10".
    Nguoi dung chot 02/10: chi can mot cau nay, khong dai dong.
    """
    now = now or datetime.now()
    try:
        so = int(so_ngay)
    except (TypeError, ValueError):
        so = 1
    cuoi = now + timedelta(days=max(1, so) - 1)
    return f"bạn đặt lịch đến ngày {cuoi.day}/{cuoi.month}"


def ten_rut_gon(ten: str, toi_da_byte: int = TIEU_DE_TOI_DA_BYTE,
                toi_da_ky_tu: int = TIEU_DE_TOI_DA_KY_TU) -> str:
    """Cat PHAN TEN (khong duoi) cho vua ``toi_da_byte`` byte UTF-8.

    Cat theo BYTE vi Facebook dem byte (xem bang so o TIEU_DE_TOI_DA_BYTE). Windows khong
    cho ten file ket thuc bang khoang trang hay dau cham, va de dau phu lo lung thi chu
    hong -> bo not o duoi.
    """
    ra = str(ten or "")
    if toi_da_ky_tu:
        ra = ra[:toi_da_ky_tu]
    while ra and len(ra.encode("utf-8", "ignore")) > toi_da_byte:
        ra = ra[:-1]
    while ra and unicodedata.combining(ra[-1]):
        ra = ra[:-1]
    return ra.rstrip(" .") or "video"


def tieu_de_qua_dai(ten: str, toi_da_byte: int = TIEU_DE_TOI_DA_BYTE,
                    toi_da_ky_tu: int = TIEU_DE_TOI_DA_KY_TU) -> bool:
    """Tieu de nay co dai qua muc Facebook nhan khong (do theo BYTE UTF-8)."""
    ten = str(ten or "")
    if toi_da_ky_tu and len(ten) > toi_da_ky_tu:
        return True
    return len(ten.encode("utf-8", "ignore")) > toi_da_byte


def rut_gon_ten_video(path: str, toi_da_byte: int = TIEU_DE_TOI_DA_BYTE,
                      log: Optional[Callable[[str], None]] = None) -> str:
    """Ten file dai hon ``toi_da`` -> DOI TEN file cho ngan lai. Tra duong dan (moi).

    Vi sao: Business Suite lay TEN FILE lam TIEU DE video, tieu de dai qua thi Facebook
    khoa nut "Đăng" va khong noi ro bai nao -> ca hang doi ket.

    CAPTION VAN DAY DU: ten goc duoc ghi ra file ``.txt`` di kem (caption_for doc file do
    truoc khi lay ten file). Bai da co caption rieng (``<ten>.txt`` hoac ``<ten>_xao/``)
    thi GIU NGUYEN caption do, chi doi ten cac file di kem theo.
    """
    noi = log or (lambda _m: None)
    thu_muc, ten_file = os.path.split(path)
    goc, duoi = os.path.splitext(ten_file)
    if not tieu_de_qua_dai(goc, toi_da_byte):
        return path

    moi = ten_rut_gon(goc, toi_da_byte)
    dich = os.path.join(thu_muc, moi + duoi)
    lan = 2
    while os.path.exists(dich) and os.path.normcase(dich) != os.path.normcase(path):
        hau = f" {lan}"                       # trung ten -> them so, VAN giu <= tran
        moi = ten_rut_gon(goc, toi_da_byte - len(hau)) + hau
        dich = os.path.join(thu_muc, moi + duoi)
        lan += 1
    if os.path.normcase(dich) == os.path.normcase(path):
        return path

    cap_cu = os.path.join(thu_muc, goc + ".txt")
    xao_cu = os.path.join(thu_muc, goc + "_xao")
    co_caption = os.path.isfile(cap_cu) or os.path.isdir(xao_cu)
    try:
        os.rename(path, dich)
    except OSError as exc:
        noi(f"Không đổi được tên {ten_file} (tiêu đề {len(goc)} ký tự): {exc}")
        return path

    # Caption di kem phai di theo ten moi, khong thi bai mat caption.
    for cu, moi_duong in ((cap_cu, os.path.join(thu_muc, moi + ".txt")),
                          (xao_cu, os.path.join(thu_muc, moi + "_xao"))):
        if os.path.exists(cu) and not os.path.exists(moi_duong):
            try:
                os.rename(cu, moi_duong)
            except OSError as exc:
                noi(f"Không chuyển được caption {os.path.basename(cu)}: {exc}")
    if not co_caption:
        # Chua co caption rieng -> ghi TEN GOC ra .txt de caption dang DAY DU.
        try:
            with open(os.path.join(thu_muc, moi + ".txt"), "w", encoding="utf-8") as fh:
                fh.write(goc)
        except OSError as exc:
            noi(f"Không ghi được caption cho {moi}{duoi}: {exc}")
    noi(f"Tiêu đề {len(goc.encode('utf-8', 'ignore'))} byte (Facebook chỉ nhận "
        f"~255 byte) — đã đổi tên video thành “{moi}{duoi}” "
        f"({len(moi.encode('utf-8', 'ignore'))} byte); caption vẫn đăng đủ tiêu đề gốc.")
    return dich


def la_loi_file(loi) -> bool:
    return FILE_LOI_MARK in str(loi or "")


def la_loi_bo_bai(loi) -> bool:
    """Loi nay co phai "bai nay khong dang duoc, sang bai khac" khong."""
    chu = str(loi or "")
    return any(m in chu for m in BO_BAI_MARKS)
GIOI_HAN_GIO = 24
#: Acc bi chan vi spam thi nghi bao nhieu NGAY (mac dinh; nguoi dung sua trong tab).
SPAM_NGAY_MAC_DINH = 3


def _la_thu_muc(d: str) -> bool:
    """os.path.isdir chiu duong dan DAI (>260) tren Windows (long path \\?\\)."""
    if os.path.isdir(d):
        return True
    if os.name == "nt":
        try:
            return os.path.isdir("\\\\?\\" + os.path.abspath(d))
        except OSError:
            return False
    return False
#: Tran tren cho "dat truoc N ngay" -- de khong ai go nham 365 roi tool dang ca nam mot luot.
SO_NGAY_DAT_LICH_TOI_DA = 30
#: Cho khoa acc DU PHONG toi da bao nhieu giay (acc do co the dang ban o trang khac); het gio thi bo qua
#: acc do luot nay -- khong ngoi cho vo han (tranh deadlock 2 trang cho khoa cheo nhau).
ACC_LOCK_WAIT = 300
#: Trang thai acc trong mot cong viec: "ok" | "bo" (hong ACC_FAIL_LIMIT lan) | "checkpoint" | "dang_xuat".
ACC_TT_OK, ACC_TT_BO, ACC_TT_CHECKPOINT, ACC_TT_DANG_XUAT = "ok", "bo", "checkpoint", "dang_xuat"
#: Acc bi nen tang GIOI HAN DANG trong ngay: tam dung toi moc "den" roi TU dung lai.
ACC_TT_GIOI_HAN = "gioi_han"


#: Moc gio mac dinh khi chua cai gi -- rai deu tu sang toi khuya.
DEFAULT_TIMES = ["07:00", "09:00", "11:00", "13:00", "15:00",
                 "18:00", "19:00", "20:00", "21:00", "22:00"]

#: Mo Business Suite dung mot fanpage. ``asset_id`` la cai chon fanpage nao.
BUSINESS_URL = "https://business.facebook.com/latest/bulk_upload_composer?asset_id={page_id}"
BUSINESS_HOME = "https://business.facebook.com/latest/home?asset_id={page_id}"
#: Trang cua mot nhom. Dang bai vao nhom lam thang tren trang nay, khong qua
#: Business Suite -- Business Suite khong quan ly nhom.
GROUP_URL = "https://www.facebook.com/groups/{group_id}"
#: Dia chi CHINH TRANG fanpage (xem bai da len the nao), khac Business Suite.
PAGE_URL = "https://www.facebook.com/{page_id}"


def business_url(page_id: str, home: bool = False) -> str:
    """Dia chi Business Suite da tro san vao fanpage co id nay."""
    mau = BUSINESS_HOME if home else BUSINESS_URL
    return mau.format(page_id=str(page_id).strip())


def page_url(page_id: str) -> str:
    """Dia chi CHINH fanpage (facebook.com/<id>) -- de xem bai da len the nao.

    Khac ``business_url``: cai kia mo Business Suite de DANG bai, cai nay mo trang that.
    """
    return PAGE_URL.format(page_id=str(page_id).strip().strip("/").split("/")[-1])


def group_url(group_id: str) -> str:
    """Dia chi trang nhom. Nhan ca id lan duong dan da dan vao."""
    return GROUP_URL.format(group_id=parse_group_id(group_id))


def parse_group_id(text: str) -> str:
    """Rut id nhom ra khoi thu nguoi dung dan vao.

    Nhan ca id tran, link ``facebook.com/groups/123456`` va link dang ten
    ``facebook.com/groups/ten-nhom``. Nhom co the dung ten thay so nen khong ep
    phai la chu so.
    """
    raw = (text or "").strip().rstrip("/")
    if not raw:
        return ""
    found = re.search(r"facebook\.com/groups/([^/?#]+)", raw)
    if found:
        return found.group(1)
    return raw.split("/")[-1].split("?")[0]


#: Kieu trang LUON dang thang (khong qua Business Suite, dung o soan "Ban dang nghi gi?"):
#: "canhan" = len trang ca nhan acc. Fanpage ("page") thi dang thang khi bat Gan nhan AI.
KIND_TRUC_TIEP = ("canhan",)

#: Cau CTA cua mot NHOM trang (nguoi dung chot 13/12): "ds" moi dong mot cau, boc "ngau_nhien" hay
#: "thu_tu"; "tag" = go @followers truoc cau CTA trong comment. Nhom chua dat -> nhu truoc day.
CTA_MAC_DINH = {"ds": "👉 {link}", "cach": "ngau_nhien", "tag": False}


def lam_sach_cta(raw) -> dict:
    """Cai dat CTA doc tu file / giao dien -> dung khuon (gia tri la thi ve mac dinh)."""
    if not isinstance(raw, dict) or not raw:
        return dict(CTA_MAC_DINH)
    cach = raw.get("cach") if raw.get("cach") in ("ngau_nhien", "thu_tu") else "ngau_nhien"
    return {"ds": str(raw.get("ds") or ""), "cach": cach, "tag": bool(raw.get("tag"))}
#: Cach dang cua trang "page" / "lich" khi bat Gan nhan AI: dang thang len fanpage. Gan nhan AI chi lam
#: duoc khi dang thang, nen hai viec nay la MOT cong tac.
CACH_TRUC_TIEP = "truc_tiep"


def loai_trang(kind) -> str:
    """Loai trang hien hanh. "page_tt" (tab "Trực tiếp fanpage" cu) da gop vao "page"."""
    kind = str(kind or "page")
    return "page" if kind == "page_tt" else kind


@dataclass
class AutoUpConfig:
    enabled: bool = False
    #: "Thu muc video": nguon video LE co san de dang len nhom (quet folder).
    folder: str = ""
    #: "Thu muc bai cho dang": noi luu media cua cac dong hang doi (quet ve tu
    #: group khac / them tay). Dang xong -> xoa dong + xoa file o day. TACH RIENG
    #: voi ``folder`` de hai chuc nang khong lan nhau.
    queue_dir: str = ""
    #: Cac moc gio trong ngay, dang "HH:MM".
    times: list = field(default_factory=lambda: list(DEFAULT_TIMES))
    #: Acc dung de mo Business Suite (id acc trong bang). Giu lai cho tuong
    #: thich nguoc; khi co ``account_ids`` thi day la acc dau danh sach.
    account_id: str = ""
    #: Nhieu acc dang luan phien cho MOT trang. Rong -> dung ``account_id``.
    account_ids: list = field(default_factory=list)
    #: Kich ban khi co nhieu acc:
    #:   "turn" = luan phien moi bai (acc1 dang mot moc, acc2 dang moc sau...);
    #:   "day"  = moi acc dang tron mot ngay roi doi acc.
    rotate: str = "turn"
    #: Dang vao dau: "page" (fanpage) hay "group" (nhom facebook).
    target_kind: str = "page"
    #: Tab con chua trang nay (nguoi dung tu tao them tab). Rong = TAB MAC DINH cua loai.
    #: Tab da bi xoa -> coi nhu rong (xem ``AutoUpManager.tab_cua``).
    tab_id: str = ""
    #: Nhom gom cac trang trong CUNG MOT TAB cho de quan ly. Rong = chua phan nhom.
    nhom: str = ""
    #: Kieu bai: "video", "image" (anh) hay "text" (chi co chu).
    post_kind: str = "video"
    #: Dang NHOM bi Facebook chan vi spam -> acc do nghi bao nhieu NGAY roi dang lai.
    spam_ngay: int = SPAM_NGAY_MAC_DINH
    #: YouTube: kieu dang "tu_dong" | "shorts" | "video" (xem core/ytpost.che_do_video).
    yt_che_do: str = "tu_dong"
    #: Trang DAT LICH: mui gio DONG HO TRINH DUYET cua acc dang bai. Rong = TU DONG
    #: (lay theo proxy cua acc; khong co thi dung dong ho may).
    mui_gio_acc: str = ""
    #: Gan nhan AI vao bai -- chi dung cho trang dang THANG. Trang "page" / "lich": DUNG xet truong nay ma
    #: xet ``is_truc_tiep`` -- file cu luu san True cho moi trang du chua ai bat.
    nhan_ai: bool = True
    #: Nhom se dang vao (khi target_kind = "group"). Nhan ca id lan link.
    group_id: str = ""
    #: Ten nhom do duoc (chi de nhin cho de).
    group_name: str = ""
    #: Fanpage se dang len.
    page_id: str = ""
    #: Ten fanpage do duoc (chi de hien cho de nhin).
    page_name: str = ""
    #: So ma BUSINESS SUITE dung, quy doi tu ``page_id``. Rong = chua quy doi.
    #:
    #: Phai la mot truong RIENG chu khong suy ra tu page_name: da gap truong hop
    #: page_name co roi ma page_id van la so cong khai, dan vao Business Suite thi
    #: ra trang "Sorry, this content isn't available right now".
    asset_id: str = ""
    #: Token cua fanpage -- chi can khi dang bang Graph API.
    token: str = ""
    delete_after: bool = True
    #: Thu tu lay bai trong thu muc: "ten" = theo ten (nhu Explorer sap Name), "cu_truoc" =
    #: file co NGAY SUA cu nhat len truoc (Date modified; copy file van giu moc nay).
    thu_tu: str = "ten"
    #: Video dai hon ngan nay GIAY thi BO QUA (khong mo trinh duyet). 0 = theo nen tang:
    #: X = 140s (acc thuong chi nhan <= 2:20), Facebook = khong gioi han. Acc X Premium dat so lon hon.
    video_toi_da_giay: int = 0
    #: Tu dong 'xao' (viet lai caption + anh bang AI) khi them bai vao hang doi.
    auto_xao: bool = False
    #: Khi dang: CHI dang bai da xao xong (bo qua bai chua/loi xao).
    only_post_xao: bool = False
    #: "browser" (Business Suite), "api" (Graph), hoac CACH_TRUC_TIEP (Gan nhan AI, loai "page" va "lich").
    method: str = "browser"
    #: "list" = theo danh sach moc gio; "delay" = cu cach nhau bao nhieu phut.
    schedule_mode: str = "list"
    #: Khoang cach giua hai bai khi chay kieu "delay".
    delay_minutes: int = 60
    #: LECH GIO NGAU NHIEN (an mac dinh): kieu "list" (moc gio), moi moc dang lech
    #: ngau nhien +/- ``gio_lech_phut`` phut quanh moc (vd moc 9:00, 2 phut -> 8:58..9:02,
    #: moi ngay/moc roll mot lan, KHONG co dinh). Tat (mac dinh) -> dang dung moc.
    gio_lech_bat: bool = False
    gio_lech_phut: int = 2
    #: Mau TUONG TAC gan cho job: {ten, so_phut, so_like, so_video} hoac None. Co gan ->
    #: TRUOC khi dang bai, acc xem reel + like theo mau (KHONG dung delay cua tab).
    tuong_tac_mau: Optional[dict] = None

    # --- Chi dung khi target_kind = "lich" (dang DAT LICH, xem core/lich_dang.py) ---
    #: Mui gio cua PAGE (nhan trong lich_dang.DANH_SACH_MUI_GIO hoac ten IANA).
    mui_gio: str = ""
    #: Cac khung: [{"chay": "25/09 07:00", "dang": "25/09 07:00"}, ...]
    #: "chay" = gio MAY (tool bat dau lam); "dang" = gio theo MUI GIO PAGE.
    khung_lich: list = field(default_factory=list)
    #: CUA 1 - do tre cho phep (phut). CUA 2 - khoang an toan (phut).
    tre_phut: int = 5
    an_toan_phut: int = 30
    #: Trang CA NHAN hen gio tren Facebook (nguoi dung chot 15/12): dung CHUNG bo may dat lich o tren
    #: (khung gio, mui gio, so ngay) nhung dang thang len trang ca nhan. Chi acc da danh dau Chuyen nghiep.
    canhan_hen_gio: bool = False
    #: Gio SOM NHAT trang nay duoc chay trong ngay ("HH:MM", gio MAY). Rong = khong chan.
    #: Hai trang trung gio bat dau -> con bi rao "cach nhau N phut giua cac trang".
    gio_bat_dau: str = ""
    #: DAT TRUOC may NGAY LIEN TIEP trong mot luot. 1 = chi dat cho hom nay (nhu cu);
    #: 3 = moi khung gio dat luon 3 bai cho 3 ngay lien tiep roi nghi du 3 ngay.
    so_ngay_dat_lich: int = 1

    # --- LINK BAI WEB (core/link_bai.py, core/cho_comment.py) -- chi trang fanpage "page" / "lich" ---
    #: Bang "ma | link" nguoi dung dan (giu nguyen van). Ghep luc DANG, khong luc dan.
    bang_link: str = ""
    #: Gan link len DONG DAU caption khi dang (nguoi dung chot 12/12).
    link_caption: bool = False
    #: Comment link duoi bai, DUNG TEN PAGE, sau khi bai len song.
    link_comment: bool = False
    # Cau CTA truoc link (+ tag @followers) luu theo NHOM trang: AutoUpManager.cta_nhom.

    def label(self) -> str:
        if self.target_kind == "group":
            if self.group_name:
                return f"{self.group_name} ({self.group_id})"
            return self.group_id or "(chưa nhập nhóm)"
        if self.target_kind == "canhan":
            return "Trang cá nhân của acc"
        if self.page_name:
            return f"{self.page_name} ({self.page_id})"
        return self.page_id or "(chưa nhập ID fanpage)"

    @property
    def is_group(self) -> bool:
        return self.target_kind == "group"

    @property
    def is_truc_tiep(self) -> bool:
        """Dang THANG len trang (khong qua Business Suite): trang ca nhan, hoac fanpage
        (dang ngay / dat lich) bat nhan AI."""
        return (self.target_kind in KIND_TRUC_TIEP
                or (self.target_kind in ("page", "lich") and self.method == CACH_TRUC_TIEP))

    @property
    def is_canhan(self) -> bool:
        """Dang thang len TRANG CA NHAN cua acc (khong can ID fanpage)."""
        return self.target_kind == "canhan"

    @property
    def dung_link(self) -> bool:
        """Trang fanpage / trang ca nhan co bat gan link (caption hoac comment). Nhom: khong."""
        return (self.target_kind in ("page", "lich", "canhan")
                and (self.link_caption or self.link_comment))

    @property
    def is_lich(self) -> bool:
        """Trang chay theo LICH DAT TRUOC (gio chay tool + gio dang + mui gio page): trang dat lich
        fanpage, hoac trang ca nhan bat hen gio tren Facebook."""
        return self.target_kind == "lich" or (self.target_kind == "canhan" and self.canhan_hen_gio)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "AutoUpConfig":
        raw = dict(raw or {})
        raw["times"] = [str(t) for t in (raw.get("times") or [])] or list(DEFAULT_TIMES)
        # File cau hinh doi cu: truoc day fanpage nam trong danh sach "targets".
        cu = raw.pop("targets", None)
        if cu and not raw.get("page_id"):
            dau = cu[0] if isinstance(cu[0], dict) else {}
            raw["page_id"] = str(dau.get("page_id") or "")
            raw["page_name"] = str(dau.get("page_name") or "")
            raw["token"] = str(dau.get("token") or "")
        if raw.get("target_kind") == "page_tt":
            # Tab "Trực tiếp fanpage" cu -> trang Cong khai; dang bat nhan AI thi van dang thang.
            raw["method"] = CACH_TRUC_TIEP if raw.get("nhan_ai", True) else "browser"
            raw["target_kind"] = loai_trang("page_tt")
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def loc_nhat_ky_gan(history, so_ngay: int = 2, moc_hom_nay=None) -> list:
    """Giu cac dong nhat ky trong ``so_ngay`` ngay gan nhat (theo khoa 'at' YYYY-MM-DD ...).

    so_ngay=2 -> giu HOM NAY + HOM QUA. Dong khong doc duoc ngay bi bo (rac). Tranh
    nhat ky phinh to khi tool chay lien tuc nhieu ngay.
    """
    from datetime import date, datetime, timedelta
    hom_nay = moc_hom_nay or date.today()
    cutoff = hom_nay - timedelta(days=max(1, so_ngay) - 1)
    ra = []
    for d in history or []:
        try:
            ngay = datetime.strptime((d.get("at") or "")[:10], "%Y-%m-%d").date()
        except (ValueError, AttributeError):
            continue
        if ngay >= cutoff:
            ra.append(d)
    return ra


def normalize_time(text: str) -> str:
    """Doi "8:5", "08.05", "0805" thanh "08:05". Sai dinh dang thi nem ValueError."""
    raw = (text or "").strip().replace(".", ":").replace("h", ":").replace(" ", "")
    if raw.isdigit() and len(raw) == 4:
        raw = raw[:2] + ":" + raw[2:]
    if ":" not in raw:
        raise ValueError(f"Giờ không hợp lệ: {text!r}. Hãy nhập dạng HH:MM.")
    gio, _, phut = raw.partition(":")
    try:
        gio_i, phut_i = int(gio), int(phut)
    except ValueError:
        raise ValueError(f"Giờ không hợp lệ: {text!r}. Hãy nhập dạng HH:MM.") from None
    if not (0 <= gio_i <= 23 and 0 <= phut_i <= 59):
        raise ValueError(f"Giờ không hợp lệ: {text!r}. Giờ 0-23, phút 0-59.")
    return f"{gio_i:02d}:{phut_i:02d}"


def parse_times(text: str) -> list[str]:
    """Doc o nhap nhieu moc gio (xuong dong / dau phay) thanh danh sach da sap xep."""
    parts = [p for p in (text or "").replace(",", "\n").replace(";", "\n").split("\n")]
    result = []
    for part in parts:
        if part.strip():
            gio = normalize_time(part)
            if gio not in result:
                result.append(gio)
    return sorted(result)


def _acc_state_sach(raw) -> dict:
    """Trang thai acc day du khoa, kieu dung (doc tu file cu/thieu khoa van ra dang chuan)."""
    raw = raw if isinstance(raw, dict) else {}
    tt = str(raw.get("tt") or ACC_TT_OK)
    if tt not in (ACC_TT_OK, ACC_TT_BO, ACC_TT_CHECKPOINT, ACC_TT_DANG_XUAT, ACC_TT_GIOI_HAN):
        tt = ACC_TT_OK
    try:
        loi = int(raw.get("loi") or 0)
    except (TypeError, ValueError):
        loi = 0
    ra = {"loi": loi, "tt": tt, "ly_do": str(raw.get("ly_do") or "")[:200],
          "at": str(raw.get("at") or "")}
    if tt == ACC_TT_GIOI_HAN:
        ra["den"] = str(raw.get("den") or "")      # "YYYY-MM-DD HH:MM:SS": luc duoc dang lai
    return ra


class AutoUploader:
    """MOT cong viec dang bai: mot fanpage, mot thu muc, mot lich rieng.

    Moi tab trong giao dien la mot cai nay. Cau hinh, nhat ky va bo dem cua tung
    cong viec nam o mot file rieng nen khong dam nhau.

    Tu no cung chay duoc mot minh (``start()``/``stop()``); khi co nhieu cong
    viec thi ``AutoUpManager`` chay chung mot vong lap cho tat ca.
    """

    def __init__(self, data_dir: str, log: Optional[Callable[[str], None]] = None,
                 job_id: str = "", name: str = "", path: Optional[str] = None,
                 platform: str = "fb"):
        self.job_id = job_id or "1"
        #: Nen tang dang bai: "fb" (Facebook, mac dinh) hay "x" (X.com).
        #: Quyet dinh kieu bai (X nhan ca anh/chu) va cach lay caption.
        self.platform = platform or "fb"
        self.name = name or "Trang 1"
        self.path = path or os.path.join(data_dir, STATE_NAME)
        self.config = AutoUpConfig()
        self.history: list = []
        self._fired: dict = {}          # "HH:MM" -> "YYYY-MM-DD" da chay
        self._lech: dict = {}           # "YYYY-MM-DD|HH:MM" -> gio dang THUC te da roll (lech ngau nhien)
        self._lich_chay: Optional[dict] = None   # khung dat lich dang chay luot nay
        self._thieu_video_khoa: str = ""         # khung da bao "thieu video" roi
        self._chua_dang_khoa: str = ""           # khung da bao "chua dang duoc" roi
        self._last_run: str = ""        # lan dang gan nhat, cho kieu "delay"
        self._stuck: int = 0            # so lan lien tiep trang treo o 0%
        self._slot_fails: int = 0       # so LUOT (khung gio) hong lien tiep
        self._turn: int = 0             # dem luot dang, de luan phien nhieu acc
        self.ok_count: int = 0          # tong so video da dang duoc
        self.fail_count: int = 0        # tong so video dang hong
        self._posted: list = []         # dau vet video da dang, de khong dang trung
        self.queue: list = []           # hang doi bai cho dang (tu tab Quet bai)
        self._log = log or (lambda _m: None)
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._busy = False
        self.uploader: Optional[Uploader] = None
        #: Manager cai vao: xin giu mot video. Tra ve True neu duoc giu.
        #: Phai lam trong MOT nhip khoa: kiem roi moi giu thi hai cong viec cung
        #: lot qua duoc (da do -- ca hai deu dang cung mot video).
        self.claim_check: Optional[Callable[[str], bool]] = None
        #: Manager cai vao: tra lai cho da giu khi hoa ra chua dung duoc.
        self.unclaim: Optional[Callable[[str], None]] = None
        #: Manager cai vao: khoa rieng cua mot acc (de acc DU PHONG cung duoc khoa khi doi acc giua luot).
        self.acc_lock: Optional[Callable[[str], threading.Lock]] = None
        #: Trang thai tung acc cua cong viec nay: acc -> {"loi", "tt", "ly_do", "at"} (xem ACC_TT_*).
        self.acc_states: dict = {}
        #: Acc DANG THU trong upload_now (ke ca acc du phong) -> pick_account tra dung acc nay
        #: de uploader/factory mo dung profile. Rong = ngoai luot dang.
        self._acc_dang: str = ""
        #: Dau vet video nen tang TU CHOI (load() ghi de neu file co).
        self._bo_video: list = []
        self._vi_tri_bat_dau: int = 1
        self._dot_bat_dau: str = ""
        #: Mui gio TOOL DO DUOC cua tung acc luc dang: {acc_id: {iana, nhan, nguon, luc}}.
        self._tz_acc: dict = {}
        self._trong_moc = False               # dang o trong mot MOC GIO hay goi rieng
        #: Luot vua roi KHONG HE THU dang (trang da tat / het acc dung duoc / dang bi
        #: gioi han) -> KHONG duoc tinh la mot "moc hong" (xem _tick_lich).
        self._khong_thu = False
        #: Manager co vong lap rieng va tu giao viec cho job nay -> job KHONG tu mo
        #: luong tick rieng (hai nguoi cung dieu khien se vuot tran "chay cung luc",
        #: bo qua khoa acc va rao giua cac trang dat lich).
        self.co_vong_lap_ngoai = False
        #: Manager cai vao: trang DAT LICH bao "that su bat dau dang" (da lay khung,
        #: sap mo trinh duyet) -> luc do moi bat rao giua cac trang.
        self.bao_bat_dau_lich: Optional[Callable[[], None]] = None
        #: Nguoi goi (App) cai vao: ghi TRANG THAI GAN NHAT cua mot acc ra bang Quan ly acc
        #: -- ghi_trang_thai(acc_id, ma, chu). Job khong giu kho acc nen phai nho ra ngoai.
        self.ghi_trang_thai: Optional[Callable[[str, str, str], None]] = None
        #: Manager cai vao: hang cho comment link duoi bai (core.cho_comment.HangCho).
        self.cho_comment = None
        #: Gio HEN (UTC, epoch) cua luot dang dang chay -- bao_gio_hen ghi, upload_now dat lai.
        self._hen_utc: Optional[float] = None
        #: Manager cai vao: cai dat CTA cua NHOM chua trang nay (lam_sach_cta). None -> mac dinh.
        self.lay_cta: Optional[Callable[[], dict]] = None
        #: Con tro cau CTA "theo thu tu" cua RIENG trang nay = so bai co link da dang duoc.
        self._cta_idx = 0
        self.load()

    # ---- luu / doc ---------------------------------------------------
    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return
        self.config = AutoUpConfig.from_dict(raw.get("config") or {})
        self.name = str(raw.get("name") or self.name)
        self.history = loc_nhat_ky_gan(list(raw.get("history") or []))[-500:]
        self._fired = dict(raw.get("fired") or {})
        self._lech = dict(raw.get("lech") or {})
        # Mo tool sang ngay moi -> so cua trang dat lich lam lai tu dau.
        self._don_so_lich()
        self._last_run = str(raw.get("last_run") or "")
        self._stuck = int(raw.get("stuck") or 0)
        self._slot_fails = int(raw.get("slot_fails") or 0)
        tz = raw.get("tz_acc")
        self._tz_acc = dict(tz) if isinstance(tz, dict) else {}
        self._turn = int(raw.get("turn") or 0)
        self.acc_states = {str(k): _acc_state_sach(v)
                           for k, v in (raw.get("acc_states") or {}).items() if k}
        # Ban cu chi co mot acc (account_id) -> dua vao danh sach account_ids.
        if not self.config.account_ids and self.config.account_id:
            self.config.account_ids = [self.config.account_id]
        self.ok_count = int(raw.get("ok_count") or 0)
        self.fail_count = int(raw.get("fail_count") or 0)
        self._posted = [str(x) for x in (raw.get("posted") or [])][-500:]
        # Hang doi bai cho dang (dua tu tab Quet bai): moi item la mot dict
        # {caption, media, base, status: "cho"|"dang"|"loi", at}.
        self.queue = [dict(x) for x in (raw.get("queue") or []) if isinstance(x, dict)]
        #: Dau vet video nen tang TU CHOI (khong chon lai). Xoa file / doi file thi dau vet doi.
        self._bo_video = [str(x) for x in (raw.get("bo_video") or [])][-500:]
        #: Bai dang BAT DAU tu vi tri nay (so thu tu trong thu muc, 1 = bai dau).
        #: Dang duoc bai nao thi con tro nhay toi vi tri bai do -> moc sau bo qua cac
        #: bai hong dung truoc. Xem ``dang_mot_moc``.
        try:
            self._vi_tri_bat_dau = max(1, int(raw.get("vi_tri_bat_dau") or 1))
        except (TypeError, ValueError):
            self._vi_tri_bat_dau = 1
        #: Ngay BAT DAU cua dot dat lich hien tai ("YYYY-MM-DD"). Dot keo dai so_ngay_lich()
        #: ngay ke tu moc nay; het dot moi mo dot moi (xem dot_bat_dau).
        self._dot_bat_dau = str(raw.get("dot_bat_dau") or "")
        try:
            self._cta_idx = max(0, int(raw.get("cta_idx") or 0))
        except (TypeError, ValueError):
            self._cta_idx = 0

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        data = {
            "name": self.name,
            "config": self.config.to_dict(),
            "history": loc_nhat_ky_gan(self.history)[-500:],
            "fired": self._fired,
            "lech": self._lech,
            "last_run": self._last_run,
            "stuck": self._stuck,
            "slot_fails": self._slot_fails,
            "turn": self._turn,
            "acc_states": self.acc_states,
            "ok_count": self.ok_count,
            "fail_count": self.fail_count,
            "posted": self._posted[-500:],
            "queue": self.queue[-500:],
            "bo_video": getattr(self, "_bo_video", [])[-500:],
            "vi_tri_bat_dau": int(getattr(self, "_vi_tri_bat_dau", 1) or 1),
            "dot_bat_dau": str(getattr(self, "_dot_bat_dau", "") or ""),
            "tz_acc": getattr(self, "_tz_acc", {}),
            "cta_idx": int(getattr(self, "_cta_idx", 0) or 0),
        }
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def note(self, text: str, ok: bool = True) -> None:
        """Ghi mot dong nhat ky, vua ra file vua len giao dien."""
        dong = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": ok, "text": text}
        with self._lock:
            self.history.append(dong)
            self.history = loc_nhat_ky_gan(self.history)[-500:]
        self._log(f"{dong['at']}  {'✔' if ok else '✖'}  {text}")

    # ---- hang doi bai cho dang --------------------------------------
    def add_to_queue(self, caption: str, media: str, base: str = "",
                     kind: str = "", source: str = "", download: str = "da") -> None:
        """Them mot bai vao hang doi (goi tu tab Quet bai). Chong trung theo base.

        ``kind`` la kieu bai ("image"/"text"/"video"/"link"); de trong thi suy ra
        tu duoi file. ``source`` la link bai goc (nguon). ``download`` la trang
        thai tai media: "da" (da tai ve thu muc), "cho", "loi".
        """
        base = base or os.path.splitext(os.path.basename(media or ""))[0]
        kind = kind or fbupload.kind_of(media or "")
        for it in self.queue:
            if base and it.get("base") == base:
                it.update(caption=caption, media=media, status="cho", kind=kind,
                          source=source, download=download)
                self.save()
                return
        self.queue.append({
            "caption": caption or "", "media": media or "", "base": base,
            "kind": kind, "source": source or "", "download": download,
            "status": "cho", "at": time.strftime("%Y-%m-%d %H:%M"),
            # Bat "Tu xao AI" thi bai moi = cho xao; nut/luong UI se xao sau.
            "xao": "cho" if self.config.auto_xao else "",
            "caption_goc": caption or "",
        })
        self.save()

    def _set_queue_status(self, path: str, status: str) -> None:
        """Doi trang thai item hang doi khop voi file vua dang (theo ten file)."""
        if not path:
            return
        base = os.path.splitext(os.path.basename(path))[0]
        name = os.path.basename(path)
        changed = False
        for it in self.queue:
            m = it.get("media") or ""
            if it.get("base") == base or (m and os.path.basename(m) == name):
                it["status"] = status
                it["done_at"] = time.strftime("%Y-%m-%d %H:%M")
                changed = True
        if changed:
            self.save()

    def clear_queue(self, only_done: bool = False) -> int:
        before = len(self.queue)
        if only_done:
            self.queue = [it for it in self.queue if it.get("status") != "da"]
        else:
            self.queue = []
        self.save()
        return before - len(self.queue)

    # ---- vong lap ----------------------------------------------------
    def start(self) -> None:
        """Bat lai trang nay (nguoi dung bam cong tac).

        Co ``_stop`` PHAI duoc xoa TRUOC moi cau return: truoc day no nam sau cau
        "luong rieng con song thi thoi", nen lan bat lai THU HAI khong xoa co ->
        ``_stop`` set vinh vien -> moi luot dang bo cuoc ngay o cua "da tat tu dong
        dang", moi luot tinh mot moc hong, 3 moc la trang tu dung (loi that 05/10
        tren trang dat lich X).
        """
        self._stop.clear()
        # Bat lai = cho trang mot co hoi moi: quen cac moc/lan treo hong truoc do,
        # khong thi mot lan hong dau tien la dung tiep (da do: "hong 4/3 moc").
        self._slot_fails = 0
        self._stuck = 0
        if self.co_vong_lap_ngoai:
            return                      # manager tu giao viec, khong mo luong rieng
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def busy(self) -> bool:
        return self._busy

    def _loop(self) -> None:
        # Kiem moi 20 giay la du min: moc gio tinh theo phut, va lo mot nhip cung
        # khong mat luot vi ``due_times`` chi bo qua moc da chay TRONG NGAY.
        while not self._stop.wait(20):
            try:
                self.tick()
            except Exception as exc:                      # khong duoc chet ca vong lap
                self.note(f"Lỗi vòng lặp: {exc}", ok=False)

    def gio_dang_thuc_te(self, moc: str, now: Optional[datetime] = None) -> str:
        """Gio dang THUC TE cua mot moc trong hom nay (lech ngau nhien neu bat).

        Tat ``gio_lech_bat`` -> tra dung ``moc``. Bat -> roll MOT LAN mot gio ngau nhien
        trong [moc - N, moc + N] phut (N = ``gio_lech_phut``), nho lai ca ngay (``_lech``)
        de khong nhay moi nhip 20s. Vd moc 9:00, N=2 -> 8:58..9:02.
        """
        if not self.config.gio_lech_bat:
            return moc
        n = max(0, int(self.config.gio_lech_phut or 0))
        if n <= 0:
            return moc
        now = now or datetime.now()
        hom_nay = now.strftime("%Y-%m-%d")
        key = f"{hom_nay}|{moc}"
        da = self._lech.get(key)
        if da:
            return da
        try:
            h, m = (int(x) for x in moc.split(":", 1))
        except (ValueError, TypeError):
            return moc
        goc = h * 60 + m
        phut = min(1439, max(0, goc + random.randint(-n, n)))
        thuc = f"{phut // 60:02d}:{phut % 60:02d}"
        # Don cac ngay cu, chi giu hom nay.
        self._lech = {k: v for k, v in self._lech.items() if k.startswith(hom_nay + "|")}
        self._lech[key] = thuc
        self.save()
        return thuc

    def due_times(self, now: Optional[datetime] = None) -> list[str]:
        """Cac moc gio da toi trong hom nay ma chua chay.

        Da toi = gio hien tai >= gio dang THUC TE cua moc (= moc, hoac moc +/- lech
        ngau nhien neu bat ``gio_lech_bat``). Tool mo luc 9h ma moc 8h chua chay thi
        van chay bu -- de tat may mot lat khong mat luot dang.
        """
        now = now or datetime.now()
        hom_nay = now.strftime("%Y-%m-%d")
        bay_gio = now.strftime("%H:%M")
        return [t for t in sorted(self.config.times)
                if self.gio_dang_thuc_te(t, now) <= bay_gio and self._fired.get(t) != hom_nay]

    #: Dinh dang moc thoi gian ghi ra file (cho kieu "delay").
    STAMP = "%Y-%m-%d %H:%M:%S"

    def delay_due(self, now: Optional[datetime] = None) -> bool:
        """Kieu "delay": da du so phut ke tu lan dang truoc chua.

        Chua dang lan nao thi dang ngay -- bat len la chay, khong bat nguoi dung
        ngoi cho het mot chu ky dau tien.
        """
        if not self._last_run:
            return True
        try:
            truoc = datetime.strptime(self._last_run, self.STAMP)
        except ValueError:
            return True                      # moc hong thi coi nhu chua chay
        cach = max(1, int(self.config.delay_minutes or 1))
        return (now or datetime.now()) - truoc >= timedelta(minutes=cach)

    def next_run_at(self, now: Optional[datetime] = None) -> Optional[datetime]:
        """Kieu "delay": luc nao dang bai ke tiep. None neu dang den han roi."""
        if not self._last_run:
            return None
        try:
            truoc = datetime.strptime(self._last_run, self.STAMP)
        except ValueError:
            return None
        cach = max(1, int(self.config.delay_minutes or 1))
        ke_tiep = truoc + timedelta(minutes=cach)
        return ke_tiep if ke_tiep > (now or datetime.now()) else None

    def tick(self, now: Optional[datetime] = None) -> Optional[str]:
        """Mot nhip kiem tra. Tra ve duong dan video vua dang, hoac None."""
        if not self.config.enabled or self._busy:
            return None
        if self.config.is_lich:
            return self._tick_lich(now)
        if self.config.schedule_mode == "delay":
            return self._tick_delay(now)
        return self._tick_list(now)

    def _tick_lich(self, now: Optional[datetime]) -> Optional[str]:
        """Trang DAT LICH: khung nao qua CA HAI CUA thi upload + hen gio bai do.

        Moi nhip chi chay MOT khung (rang buoc 4: moi luc chi mot video).
        """
        # KHONG CO VIDEO THI KHONG MO TRINH DUYET, va cung KHONG tieu mat khung:
        # kiem thu muc TRUOC khi goi lich_den_luot (ham do danh dau khung "da chay").
        # Con trong cua so do tre thi tha video vao van kip dang.
        video = self.next_video()
        if not video:
            mat = self.thu_muc_mat()
            if mat:
                self._bao_thu_muc_mat(mat)
            else:
                self._bao_thieu_video(now)
            return None

        # Tuong tu: CHUA chac dang duoc thi dung tieu khung. Het acc dung duoc
        # (checkpoint / dang xuat / loi 2 lan) hoac chua cai cach dang -> bo ve,
        # khung van con nguyen de luot sau chay (khong bi ghi "bo lo" oan).
        can = self._lich_chua_dang_duoc()
        if can:
            self._bao_chua_dang_duoc(can, now)
            return None

        so_ngay = self.so_ngay_lich()
        if self.dot_con_hieu_luc(now):
            # Dot truoc da dat lich phu het hom nay -> NGHI, khong mo trinh duyet.
            return None
        truoc = str(getattr(self, "_dot_bat_dau", "") or "")
        self.dot_bat_dau(now)                 # mo dot moi neu dot cu da het
        if truoc != self._dot_bat_dau:
            self.save()
        den_han = self.lich_den_luot(now)     # da danh dau "da chay", khong chay bu
        if den_han:
            khung = den_han[0]
            lech, khoa = 0, khung.get("khoa") or ""
        else:
            # Het gio cua HOM NAY -> sang cac NGAY SAU cua dot (ngay truoc, gio sau).
            muc = self.lich_muc_lech(now)
            if not muc or not self.lich_san_sang_lech(now):
                return None
            lech, k, khoa = muc
            khung = {"khung": k, "chay": str(k.get("chay") or ""),
                     "dang": str(k.get("dang") or ""), "khoa": khoa}
            self._fired[khoa] = {"bat_dau": (now or datetime.now()).strftime(self.STAMP)}
            self.save()

        self._lich_chay = khung
        self._lich_ngay_lech = lech
        moc = f"{khung.get('chay') or 'tới lượt'} → {self._chu_hen(khung)}"
        if so_ngay > 1:
            moc += f" (ngày {lech + 1}/{so_ngay})"
        if self.bao_bat_dau_lich is not None:
            self.bao_bat_dau_lich()           # bat rao: trang nay SAP mo trinh duyet

        self._busy = True
        ket = None
        try:
            ket = self.upload_now(video, moc)
            return ket
        finally:
            self._busy = False
            self._lich_ngay_lech = 0
            if ket:
                # Facebook da nhan lich -> ghi moc "xong" cho DUNG ngay do. Khong ghi thi
                # lan sau mo tool len se thay khung nay la DO DANG (bo lo), dung nhu y do.
                self.lich_ghi_xong(khoa, now)
                self._slot_fails = 0
                self._bao_xong_dot(now)
            elif not self._khong_thu:
                # Khung nay khong dang duoc -> tinh MOT luot hong; hong du SLOT_FAIL_LIMIT
                # luot lien tiep thi dung trang (nhu trang cong khai).
                # KHONG tinh khi chang he thu dang (trang da tat / het acc dung duoc /
                # dang bi gioi han dang) -- truoc day van tinh nen 3 nhip la trang tu dung
                # du khong mo trinh duyet lan nao (loi that 05/10).
                self._moc_hong(f"Khung {khung.get('dang')}: ", [os.path.basename(video)])
            if self.config.schedule_mode == "delay":
                # Bam gio SAU khi xong -> dong ho "cach N phut" dem tu luc ranh.
                self._last_run = (now or datetime.now()).strftime(self.STAMP)
                self.save()

    def _chu_hen(self, khung: dict) -> str:
        """'hẹn 06:06 giờ Chicago' -- noi ro gio NUOC NAO (trang nhat ky co toi ba dong ho)."""
        from core import lich_dang as ld
        return f"hẹn {khung.get('dang')} {ld.ten_ngan(self.config.mui_gio)}"

    def bao_gio_hen(self, hen: dict) -> None:
        """Ghi nhat ky bai sap duoc hen vao luc nao, du ca gio page / gio may / gio trinh duyet."""
        from core import lich_dang as ld
        self._hen_utc = hen.get("utc")            # bai hen gio: comment link SAU gio nay
        self.note("Hẹn đăng lúc " + ld.cau_gio_hen(hen), ok=True)

    def khung_dang_thu(self, now: Optional[datetime] = None) -> Optional[dict]:
        """Khung ma nut "Đăng thử 1 video" se hen vao: khung dau tien hom nay chua chay, con kip gio."""
        from core import lich_dang as ld
        return next((d for d in self.lich_danh_gia(now)
                     if d["ket_qua"] in (ld.CHO, ld.CHAY) and d["cua2"] == ld.OK
                     and not d["da_chay"]), None)

    def dang_ngay(self, video: str, now: Optional[datetime] = None) -> Optional[str]:
        """Nut "Đăng thử 1 video". Trang DAT LICH: hen vao khung ke tiep roi tinh khung do LA DA CHAY,
        khong thi lich tu dong hen them mot bai nua vao dung gio do."""
        if not self.config.is_lich:
            return self.upload_now(video)
        if self._busy:
            self.note("Đăng thử: trang này đang đăng dở bài khác — đợi xong rồi bấm lại.", ok=False)
            return None
        khung = self.khung_dang_thu(now)
        if khung is None:
            self.note("Đăng thử: hôm nay không còn khung giờ nào kịp đăng — thêm khung giờ mới "
                      "hoặc để sang ngày mai.", ok=False)
            return None
        self._busy = True
        self._lich_chay, self._lich_ngay_lech = khung, 0
        try:
            ket = self.upload_now(video, f"đăng thử → {self._chu_hen(khung)}")
            if ket:
                self.lich_ghi_xong(khung["khoa"], now)
            return ket
        finally:
            self._busy = False

    def _bao_xong_dot(self, now: Optional[datetime] = None) -> None:
        """Dat xong MUC CUOI CUNG cua dot -> bao ro cho toi ngay nao moi chay tiep."""
        if self.so_ngay_lich() <= 1:
            return
        if self.lich_muc_lech(now) is not None or self.lich_toi_luot(now):
            return                              # van con muc chua dat
        if getattr(self, "_dot_da_bao", "") == self.lich_dat_den():
            return                              # da bao roi, khong lap lai
        self._dot_da_bao = self.lich_dat_den()
        den = self.lich_dat_den()
        if not den:
            return
        ngay = datetime.strptime(den, "%Y-%m-%d")
        bao = (f"✅ Đã đặt lịch xong cả đợt {self.so_ngay_lich()} ngày — đến hết ngày "
               f"{ngay.strftime('%d/%m')}. Chờ đến ngày "
               f"{(ngay + timedelta(days=1)).strftime('%d/%m')} mới chạy đợt mới.")
        self.note(bao, ok=True)
        self._bao_console(bao)

    def _tick_delay(self, now: Optional[datetime]) -> Optional[str]:
        """Cu cach nhau ``delay_minutes`` phut thi dang mot bai.

        Dong ho chi bat dau chay SAU KHI dang xong va da dong trinh duyet, chu
        khong phai tu luc bat dau dang. Dang mot video co the mat vai phut; neu
        tinh gio tu luc bat dau thi hai bai lien nhau sat hon so phut da dat, ma
        video nang con co the chong lan len nhau.
        """
        if not self.delay_due(now):
            return None
        video = self.next_video()
        if not video:
            # Khong co video: van dat lai dong ho de khong quet lai moi 20 giay.
            self._last_run = (now or datetime.now()).strftime(self.STAMP)
            self.save()
            mat = self.thu_muc_mat()
            if mat:
                self._bao_thu_muc_mat(mat)
            else:
                con = self.so_con_lai()
                if con:
                    # CON video nhung deu bi bo qua (X khong nhan / qua dai / da dang) -> NOI RO,
                    # dung "khong co video nao" (nguoi dung bao 29/09: thu muc con 14 bai ma tool bao het).
                    self._bao_moi_bi_bo_qua(con)
                else:
                    self.note("Đến lượt đăng nhưng thư mục không có video nào.", ok=True)
            return None

        self._busy = True
        try:
            return self.dang_mot_moc(f"cách {self.config.delay_minutes} phút")
        finally:
            self._busy = False
            # Bam gio o DAY: da dang xong (hoac hong) va trinh duyet da dong.
            # ``now`` chi duoc truyen vao khi chay test voi dong ho gia -- luc do
            # khong co "luc xong" that su nen dung luon moc test dua.
            self._last_run = (now or datetime.now()).strftime(self.STAMP)
            self.save()

    def _tick_list(self, now: Optional[datetime]) -> Optional[str]:
        """Theo danh sach moc gio trong ngay."""
        den_han = self.due_times(now)
        if not den_han:
            return None
        moc = den_han[0]
        hom_nay = (now or datetime.now()).strftime("%Y-%m-%d")

        video = self.next_video()
        if not video:
            # Khong co video thi coi nhu da xong moc nay, khong quet lai lien tuc.
            self._fired[moc] = hom_nay
            self.save()
            mat = self.thu_muc_mat()
            if mat:
                self._bao_thu_muc_mat(mat)
            else:
                con = self.so_con_lai()
                if con:
                    # CON bai ma khong dang duoc (da dang / trang khac giu / bo qua...) -> noi RO,
                    # dung "khong co video nao" oan (nguoi dung bao 26/10: con 3 bai ma bao het).
                    self.note(f"Mốc {moc}:", ok=True)
                    self._bao_moi_bi_bo_qua(con)
                else:
                    self.note(f"Mốc {moc}: thư mục không có video nào.", ok=True)
            return None

        self._busy = True
        try:
            self._fired[moc] = hom_nay      # danh dau TRUOC khi dang: hong thi
            self.save()                      # cung khong dang lai cung mot moc
            return self.dang_mot_moc(moc)
        finally:
            self._busy = False

    def seconds_left(self, now: Optional[datetime] = None) -> Optional[int]:
        """Con bao nhieu giay nua toi luot dang. None neu khong o kieu "delay"."""
        if self.config.schedule_mode != "delay":
            return None
        if self._busy:
            return None                      # dang dang, chua bam gio
        # Trang DAT LICH co "Gio bat dau chay": truoc gio do khong mo trinh duyet lan nao.
        # Dong ho phai dem toi GIO DO, khong thi no hien 00:00 (do dong ho delay da toi han)
        # trong khi tool con cho ca tieng -> nguoi dung tuong tool treo (loi that 08/10).
        cho_mo = self.giay_toi_gio_bat_dau(now) if self.config.is_lich else 0
        ke_tiep = self.next_run_at(now)
        con = 0 if ke_tiep is None else max(
            0, int((ke_tiep - (now or datetime.now())).total_seconds()))
        return max(con, cho_mo)

    @staticmethod
    def _key(path: str) -> str:
        """Dau vet mot video: ten file + kich thuoc. Du de nhan ra da dang chua."""
        try:
            return f"{os.path.basename(path)}|{os.path.getsize(path)}"
        except OSError:
            return os.path.basename(path)

    def skip_past(self, now: Optional[datetime] = None) -> list[str]:
        """Danh dau cac moc gio DA QUA hom nay la xong -- khong chay bu.

        Bat tool luc 9h05 thi moc 9:00 (va cac moc truoc do) phai duoc bo qua,
        cho moc ke tiep. Chay bu don mot loat bai cu vao mot luc vua sai y
        "moi moc mot bai" vua de bi Facebook nghi ngo. Chi ap dung kieu danh
        sach moc gio; kieu "delay" co dong ho rieng cua no.

        (Dang chay lien tuc ma lo mot nhip thi due_times van dang bu nhu cu --
        ham nay chi duoc goi luc MO TOOL va luc nguoi dung BAT cong tac.)
        """
        # Trang DAT LICH co hai cua rieng (lich_den_luot) -- khong dung moc gio ngay.
        if self.config.schedule_mode == "delay" or self.config.is_lich:
            return []
        now = now or datetime.now()
        hom_nay = now.strftime("%Y-%m-%d")
        bay_gio = now.strftime("%H:%M")
        bo = [t for t in sorted(self.config.times)
              if t <= bay_gio and self._fired.get(t) != hom_nay]
        if not bo:
            return []
        for t in bo:
            self._fired[t] = hom_nay
        self.save()
        if self.config.enabled:
            sau = [t for t in sorted(self.config.times) if t > bay_gio]
            cho = f"chờ mốc {sau[0]}" if sau else "hết mốc hôm nay, chờ ngày mai"
            self.note(f"Bật lúc {bay_gio}: bỏ qua mốc đã qua "
                      f"({', '.join(bo)}) — {cho}.")
        return bo

    def begin_delay_countdown(self, now: Optional[datetime] = None) -> None:
        """Kieu "delay": BAT DAU DEM NGUOC tu bay gio (khong dang ngay).

        Goi luc MO TOOL: dat ``_last_run`` = bay gio -> phai cho du mot chu ky
        ``delay_minutes`` moi dang bai dau. Tranh "mo tool len la dang luon".

        Trang DAT LICH thi KHONG: no co khung gio rieng, nguoi dung tat tool mo lai
        DUNG GIO thi khung toi luot phai chay ngay (loi that 28/09: mo dung gio ma
        phai cho them N phut). Khoang cach giua hai bai van giu nho ``_last_run``
        cu; nhieu trang cung toi luot thi rao ``cach_tab_phut`` giai deu.
        """
        if self.config.schedule_mode != "delay" or self.config.is_lich:
            return
        self._last_run = (now or datetime.now()).strftime(self.STAMP)
        self.save()

    def run_delay_now(self) -> None:
        """Kieu "delay": cho dang NGAY o nhip toi (xoa ``_last_run``).

        Goi luc NGUOI DUNG VUA BAT cong tac: setup xong bat len la chay luon.
        """
        if self.config.schedule_mode != "delay":
            return
        self._last_run = ""
        self.save()

    # ---- Trang DAT LICH (target_kind = "lich") -----------------------------
    def lich_danh_gia(self, now: Optional[datetime] = None) -> list:
        """Cham TUNG khung theo HAI CUA cua ``core/lich_dang``.

        Tra ``[{"khung", "chay", "dang", "quy_doi", "ket_qua", "cua1", "cua2",
        "ly_do", "da_chay"}, ...]`` -- THUAN, khong dung dia/mang, de bang UI ve
        lai dung y het cai vong lap dung khi quyet dinh.
        """
        from core import lich_dang as ld
        cfg = self.config
        now = now or datetime.now()
        may = now.astimezone().tzinfo
        try:
            tz_page = ld.vung(cfg.mui_gio) if cfg.mui_gio else may
        except ld.LichError:
            tz_page = may
        now_utc = ld.ve_utc(now.replace(tzinfo=None), may)
        # QUAN TRONG: gio dat lich go KHONG kem ngay ("20:00") phai hieu la NGAY HOM
        # NAY CUA NUOC DO, khong phai ngay hom nay cua may. Sang 24/09 08:00 o VN thi
        # Brazil moi 23/09 22:00 -- lay ngay cua may se nhay sang hom sau, tre 24 tieng.
        now_page = ld.ra_may(now_utc, tz_page)

        # Chua toi "Gio bat dau chay" cua trang nay -> moi khung deu CHO.
        chua_mo = self.chua_toi_gio_bat_dau(now)
        # Kieu "cach N phut": khong co moc gio chay: khung DAU TIEN chua chay se
        # chay o nhip ke tiep cua dong ho delay; cac khung sau doi luot.
        theo_delay = cfg.schedule_mode == "delay"
        con_giay = self.seconds_left(now) if theo_delay else None
        da_gap_khung_cho = False

        ra = []
        for k in (cfg.khung_lich or []):
            chay_txt, dang_txt = str(k.get("chay") or ""), str(k.get("dang") or "")
            dong = {"khung": k, "chay": chay_txt, "dang": dang_txt, "quy_doi": "",
                    "dang_du": "", "ket_qua": "", "cua1": "", "cua2": "", "ly_do": "",
                    "khoa": "", "trang_thai": "", "da_chay": False}
            try:
                # NGAY dat lich = NGAY CUA MAY (ngay lam viec cua so), con GIO
                # hieu theo mui gio nuoc do. Truoc day neo theo ngay BEN DO: may
                # sang 26/09 ma Chicago con 25/09 21:14 -> tool nham cac gio cua
                # ngay 25 ben do (da qua het) -> bo qua sach, ca ngay khong chay gi.
                dang_nv = ld.doc_gio(dang_txt, now)
                dang_utc, gio_may = ld.quy_doi(dang_nv, tz_page, may)
                if theo_delay:
                    # Dong ho "cach N phut" quyet dinh luc chay, khong co moc gio go tay.
                    giay = 0 if con_giay is None else int(con_giay)
                    chay_nv = now + timedelta(seconds=giay)
                    chay_utc = now_utc + timedelta(seconds=giay)
                    dong["chay"] = (f"còn {giay // 60}′" if giay
                                    else f"tới lượt (cách {cfg.delay_minutes}′)")
                else:
                    chay_nv = ld.doc_gio(chay_txt, now)
                    chay_utc = ld.ve_utc(chay_nv, may)
            except ld.LichError as e:
                dong["ly_do"] = str(e)
                ra.append(dong)
                continue

            # So theo NGAY: khoa co ngay chay -> sang ngay moi tu reset, khong ket.
            dong["khoa"] = self._lich_khoa(k, chay_nv)
            dau = self._fired.get(dong["khoa"])
            if dau:
                # CHI "xong" moi tinh la da chay. Co "bat_dau" ma chua "xong" (tool
                # tat giua chung / dat lich hong) -> VAN CHAY LAI (nguoi dung chot
                # 2026-09-25: chi khi dang hoan tat moi bo qua khung).
                da_xong = bool(isinstance(dau, dict) and dau.get("xong"))
                dong["da_chay"] = da_xong
                dong["trang_thai"] = "xong" if da_xong else "do_dang"
            dong["dang_du"] = dang_nv.strftime("%d/%m %H:%M")   # ngay/gio DAY DU o nuoc do
            dong["quy_doi"] = gio_may.strftime("%d/%m %H:%M")
            dong.update(ld.danh_gia(now_utc, chay_utc, dang_utc,
                                    tre_phut=cfg.tre_phut, an_toan_phut=cfg.an_toan_phut))

            if dong["da_chay"]:
                # DA DANG XONG -> khong dung toi nua.
                xong_luc = (dau or {}).get("xong", "")
                dong["ket_qua"] = ld.DA_DANG
                dong["ly_do"] = f"đã đăng lúc {str(xong_luc)[11:16]}".rstrip(" ")
            elif chua_mo:
                # Chua toi gio bat dau: khong duoc coi la "bo lo" (chua he mo cua).
                dong["ket_qua"] = ld.CHO
                dong["ly_do"] = f"chưa tới giờ bắt đầu {cfg.gio_bat_dau}"
            elif theo_delay:
                if da_gap_khung_cho:
                    dong["ket_qua"] = ld.CHO
                    dong["ly_do"] = f"chờ lượt (mỗi {cfg.delay_minutes}′ một bài)"
                elif dong["ket_qua"] in (ld.QUA_GAN, ld.DA_QUA):
                    # Gio dat lich nay DA QUA (hoac qua gan) o nuoc do -> BO QUA khung,
                    # khung KE TIEP thanh ung vien. Khong dung im cho het ngay.
                    pass
                else:
                    da_gap_khung_cho = True      # khung dau tien con kip = khung toi luot
            if dong["trang_thai"] == "do_dang" and dong["ket_qua"] != ld.DA_DANG:
                dong["ly_do"] = "thử lại — lần trước chưa đặt lịch xong · " + dong["ly_do"]
            ra.append(dong)
        return ra

    def lich_danh_gia_dot(self, now: Optional[datetime] = None) -> list:
        """Cham CA DOT ``so_ngay_lich()`` ngay, khong chi hom nay.

        Ngay 0 cham day du (hai cua) nhu ``lich_danh_gia``; cac ngay sau suy ra tu ngay 0
        bang cach CONG THEM ngay vao gio da quy doi -- cung mui gio, cung phep tinh, chi
        khac ngay. Moi dong co them ``lech`` (so ngay cach hom nay).
        """
        from core import lich_dang as ld
        now = now or datetime.now()
        goc = self.lich_danh_gia(now)
        for d in goc:
            d["lech"] = 0
        so = self.so_ngay_lich()
        if so <= 1 or not goc:
            return goc
        try:
            neo = datetime.strptime(self.dot_bat_dau(now), "%Y-%m-%d")
        except ValueError:
            return goc

        def cong_ngay(txt: str, them: int) -> str:
            """'02/10 07:00' + 2 ngay -> '04/10 07:00' (chi hien ngay/thang nen khong can nam)."""
            try:
                t = datetime.strptime(txt, "%d/%m %H:%M").replace(year=now.year)
            except (ValueError, TypeError):
                return txt
            return (t + timedelta(days=them)).strftime("%d/%m %H:%M")

        ra = list(goc)
        for i in range(so):
            lech = (neo.date() + timedelta(days=i) - now.date()).days
            if lech < 1:
                continue
            for d0 in goc:
                if not d0.get("khoa"):
                    continue
                dong = dict(d0)
                dong["lech"] = lech
                dong["khoa"] = self._lich_khoa_ngay(d0["khoa"], lech)
                dau = self._fired.get(dong["khoa"])
                xong = bool(isinstance(dau, dict) and dau.get("xong"))
                dong["da_chay"] = xong
                dong["trang_thai"] = "xong" if xong else ""
                dong["ket_qua"] = ld.DA_DANG if xong else ld.CHO
                dong["ly_do"] = (f"đã đăng lúc {str((dau or {}).get('xong'))[11:16]}".rstrip()
                                 if xong else f"chờ lượt (ngày {i + 1}/{so})")
                dong["dang_du"] = cong_ngay(d0.get("dang_du") or "", lech)
                dong["quy_doi"] = cong_ngay(d0.get("quy_doi") or "", lech)
                ra.append(dong)
        return ra

    def chua_toi_gio_bat_dau(self, now: Optional[datetime] = None) -> bool:
        """Chua toi "Gio bat dau chay" cua trang nay trong hom nay."""
        gio = (self.config.gio_bat_dau or "").strip()
        if not gio:
            return False
        now = now or datetime.now()
        try:
            g, p = gio.split(":")
            moc = now.replace(hour=int(g), minute=int(p), second=0, microsecond=0)
        except ValueError:
            return False
        return now < moc

    def ghi_mui_gio_acc(self, acc_id: str, iana: str, nhan: str = "", nguon: str = "",
                        now: Optional[datetime] = None) -> None:
        """Nho MUI GIO TOOL DO DUOC cua acc luc dang bai, de hien ra o hang "Múi giờ của
        acc đăng bài".

        Truoc day ket qua do chi chay qua thanh trang thai roi mat -> nguoi dung khong biet
        tool dang hen gio theo mui gio nao (yeu cau 08/10).
        """
        if not acc_id:
            return
        ban = {"iana": str(iana or ""), "nhan": str(nhan or ""), "nguon": str(nguon or ""),
               "luc": (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")}
        cu = getattr(self, "_tz_acc", None)
        if not isinstance(cu, dict):
            cu = {}
        if cu.get(acc_id) == ban:
            return
        cu[acc_id] = ban
        self._tz_acc = cu
        self.save()

    def mui_gio_da_do(self, acc_id: str = "") -> dict:
        """Mui gio da do duoc: cua MOT acc (``acc_id``) hoac ca bang {acc: {...}}."""
        cu = getattr(self, "_tz_acc", None)
        cu = cu if isinstance(cu, dict) else {}
        if acc_id:
            ban = cu.get(acc_id)
            return dict(ban) if isinstance(ban, dict) else {}
        return {k: dict(v) for k, v in cu.items() if isinstance(v, dict)}

    def giay_toi_gio_bat_dau(self, now: Optional[datetime] = None) -> int:
        """Con bao nhieu GIAY nua toi "Gio bat dau chay" hom nay. 0 = da toi gio / khong dat."""
        gio = (self.config.gio_bat_dau or "").strip()
        if not gio:
            return 0
        now = now or datetime.now()
        try:
            g, p = gio.split(":")
            moc = now.replace(hour=int(g), minute=int(p), second=0, microsecond=0)
        except ValueError:
            return 0
        return max(0, int((moc - now).total_seconds()))

    def so_ngay_lich(self) -> int:
        """Mot luot dat lich cho may NGAY LIEN TIEP (>= 1). Nguoi dung dat trong tab."""
        try:
            so = int(self.config.so_ngay_dat_lich)
        except (TypeError, ValueError):
            return 1
        return max(1, min(SO_NGAY_DAT_LICH_TOI_DA, so))

    @staticmethod
    def _lich_khoa_ngay(khoa: str, them: int) -> str:
        """Khoa cua CUNG khung nhung LUI ``them`` ngay -- dung khi dat truoc nhieu ngay.

        Khoa co dang ``lich:YYYY-MM-DD|<chay>><dang>``; chi doi phan ngay.
        """
        if them <= 0 or not khoa.startswith("lich:"):
            return khoa
        try:
            ngay = datetime.strptime(khoa[5:15], "%Y-%m-%d") + timedelta(days=them)
        except ValueError:
            return khoa
        return "lich:" + ngay.strftime("%Y-%m-%d") + khoa[15:]

    def chay_lai_tu_dau(self) -> dict:
        """NGUOI DUNG bam "Chạy lại từ đầu": quen het dau cu, dang lai tu BAI DAU.

        Xoa: dau lich cua cac khung (de khung den luot lai ngay), NEO DOT (mo dot moi
        tu hom nay), con tro bai (ve bai 1), danh sach bai bi bo qua, so moc hong.
        KHONG dung toi danh sach BAI DA DANG (``_posted``) -- xoa cai do la dang TRUNG
        lai nhung bai da len. Tra {lich, bo_video, vi_tri} de bao lai cho nguoi dung.
        """
        lich = [k for k in self._fired if str(k).startswith("lich:")]
        for k in lich:
            self._fired.pop(k, None)
        bo = len(getattr(self, "_bo_video", []) or [])
        self._bo_video = []
        cu_vi_tri = int(getattr(self, "_vi_tri_bat_dau", 1) or 1)
        self._vi_tri_bat_dau = 1
        self._dot_bat_dau = ""
        self._dot_da_bao = ""
        self._slot_fails = 0
        self._lich_chay = None
        self._lich_ngay_lech = 0
        self.note(f"↺ Chạy lại từ đầu: xoá {len(lich)} dấu lịch, bỏ {bo} bài từng bị bỏ qua, "
                  f"con trỏ về bài 1 (đang ở bài {cu_vi_tri}). Các bài ĐÃ ĐĂNG vẫn được nhớ "
                  "để không đăng trùng.", ok=True)
        self.save()
        return {"lich": len(lich), "bo_video": bo, "vi_tri": cu_vi_tri}

    def dot_bat_dau(self, now: Optional[datetime] = None) -> str:
        """Ngay BAT DAU cua dot dat lich hien tai ("YYYY-MM-DD").

        Mot dot phu dung ``so_ngay_lich()`` ngay LIEN TIEP ke tu moc nay. Hom nay da qua
        ngay cuoi cua dot -> MO DOT MOI tinh tu hom nay. Neo co dinh nhu vay moi chan duoc
        viec "troi cua so": dat xong den 04/10 thi ngay 03/10 KHONG duoc nhin thay 05/10
        va chay tiep -- phai nghi den 05/10 (nguoi dung chot 02/10).
        """
        now = now or datetime.now()
        moc = str(getattr(self, "_dot_bat_dau", "") or "")
        if moc:
            try:
                cuoi = (datetime.strptime(moc, "%Y-%m-%d")
                        + timedelta(days=self.so_ngay_lich() - 1))
                if now.date() <= cuoi.date():
                    return moc
            except ValueError:
                pass
        self._dot_bat_dau = now.strftime("%Y-%m-%d")
        return self._dot_bat_dau

    def dot_con_hieu_luc(self, now: Optional[datetime] = None) -> bool:
        """Dot truoc VAN con phu hom nay (dat lich roi) -> trang nghi, khong chay gi."""
        now = now or datetime.now()
        moc = str(getattr(self, "_dot_bat_dau", "") or "")
        if not moc or self.so_ngay_lich() <= 1:
            return False
        try:
            cuoi = datetime.strptime(moc, "%Y-%m-%d") + timedelta(days=self.so_ngay_lich() - 1)
        except ValueError:
            return False
        return moc < now.strftime("%Y-%m-%d") <= cuoi.strftime("%Y-%m-%d")

    def lich_muc_lech(self, now: Optional[datetime] = None):
        """Muc KE TIEP thuoc cac NGAY SAU cua dot dat truoc: ``(lech, khung, khoa)``.

        Thu tu NGAY TRUOC, GIO SAU: xong HET cac gio cua ngay 1 moi sang ngay 2
        (nguoi dung chot 02/10). Ngay 0 do ``lich_toi_luot`` lo, o day chi xet lech >= 1.
        None = khong con muc nao.
        """
        now = now or datetime.now()
        so = self.so_ngay_lich()
        if so <= 1:
            return None
        try:
            neo = datetime.strptime(self.dot_bat_dau(now), "%Y-%m-%d")
        except ValueError:
            return None
        for i in range(so):                    # cac ngay cua DOT, tinh tu NEO
            lech = (neo.date() + timedelta(days=i) - now.date()).days
            if lech < 1:
                continue                       # ngay hom nay (va ngay da qua) do lich_toi_luot lo
            for k in (self.config.khung_lich or []):
                if not str(k.get("dang") or ""):
                    continue
                khoa = self._lich_khoa_ngay(self._lich_khoa(k, now), lech)
                dau = self._fired.get(khoa)
                if not (isinstance(dau, dict) and dau.get("xong")):
                    return lech, k, khoa
        return None

    def lich_san_sang_lech(self, now: Optional[datetime] = None) -> bool:
        """Con muc cua NGAY SAU va dong ho da cho phep mo trinh duyet lan nua chua.

        Kieu "cach N phut": theo dong ho delay (moi N phut mot bai -> dung nhip "lan 1,
        lan 2, lan 3..." nguoi dung mo ta). Kieu danh sach moc gio: khong co moc nao con
        trong hom nay -> cho sang ngay mai.
        """
        if self.lich_muc_lech(now) is None:
            return False
        if self.chua_toi_gio_bat_dau(now):
            return False
        if self.config.schedule_mode == "delay":
            return self.delay_due(now)
        return False

    def lich_dat_den(self) -> str:
        """Ngay XA NHAT da dat lich xong ("YYYY-MM-DD"); rong = chua dat truoc ngay nao."""
        ngays = [k[5:15] for k, v in self._fired.items()
                 if k.startswith("lich:") and isinstance(v, dict) and v.get("xong")]
        return max(ngays) if ngays else ""

    @staticmethod
    def _lich_khoa(khung: dict, ngay_chay: datetime) -> str:
        """Khoa so: CO NGAY CHAY -> sang ngay moi tu reset, khung chay lai duoc.

        Khong co ngay thi khung chi chay duoc DUNG MOT LAN roi ket vinh vien --
        dat 8 khung ma ca doi chi dang duoc 8 bai.
        """
        return f"lich:{ngay_chay.strftime('%Y-%m-%d')}|{khung.get('chay')}>{khung.get('dang')}"

    def lich_toi_luot(self, now: Optional[datetime] = None) -> list:
        """Cac khung QUA CA HAI CUA va CHUA chay -- CHI NHIN, KHONG danh dau gi.

        Phai tach khoi ``lich_den_luot``: ``is_due()`` duoc vong lap goi de HOI
        "co viec khong", neu no danh dau luon thi den luc ``tick()`` chay that
        khung da bi tieu mat -> khong dang gi ca ma so lai ghi "do dang" -> bo lo.
        """
        from core import lich_dang as ld
        return [d for d in self.lich_danh_gia(now)
                if d["ket_qua"] == ld.CHAY and not d["da_chay"]]

    def lich_den_luot(self, now: Optional[datetime] = None) -> list:
        """Lay MOT khung de chay ngay bay gio va danh dau no (khong chay bu).

        Chi ghi moc ``bat_dau``. Dang xong moi ghi ``xong`` (``lich_ghi_xong``).
        Co ``bat_dau`` ma khong co ``xong`` = tool tat giua chung -> BO LO han,
        KHONG chay lai: chay lai co the hen TRUNG hai bai cung mot gio.

        MOI LUOT MOT KHUNG (rang buoc 4): truoc day danh dau het cac khung cung
        toi luot nhung chi dang mot -> may khung con lai bi ghi "do dang" oan.
        """
        bo = self.lich_toi_luot(now)[:1]
        if not bo:
            return []
        luc = (now or datetime.now()).strftime(self.STAMP)
        for d in bo:
            self._fired[d["khoa"]] = {"bat_dau": luc}
        # Nho khung DANG CHAY: luc upload phai biet hen bai vao gio nao.
        self._lich_chay = bo[0]
        self._don_so_lich(now)      # PHAI cung dong ho voi luc cham, khong don nham dau vua ghi
        self.save()
        return bo

    def _lich_chua_dang_duoc(self) -> str:
        """Ly do KHONG THE dang luc nay (rong = dang duoc). Kiem TRUOC khi tieu khung."""
        if self.uploader is None:
            return "chưa cài cách đăng (uploader)"
        if self.accounts() and not self.accounts_usable():
            return "không còn acc nào dùng được (checkpoint / đăng xuất / lỗi 2 lần)"
        return ""

    def _bao_chua_dang_duoc(self, ly_do: str, now: Optional[datetime] = None) -> None:
        """Ghi nhat ky MOT LAN cho moi khung (vong lap 20 giay mot nhip)."""
        toi_luot = self.lich_toi_luot(now)
        khoa = toi_luot[0]["khoa"] if toi_luot else "?"
        if getattr(self, "_chua_dang_khoa", "") == khoa:
            return
        self._chua_dang_khoa = khoa
        self.note(f"Tới lượt nhưng chưa đăng được — {ly_do}. Khung vẫn còn, "
                  "chưa tính là bỏ lỡ.", ok=False)

    def thu_muc_mat(self) -> str:
        """Thu muc da DAT nhung KHONG CON tren may (vd o F: da rut / doi o). Rong = on.

        ``_post_folders`` lang le bo thu muc khong ton tai -> truoc day chi thay
        "khong co video", nguoi dung khong biet la do duong dan hong.
        """
        ds = [self.config.folder]
        if self.config.is_group:
            ds.insert(0, self.config.queue_dir)
        for d in ds:
            d = fbupload.chuan_thu_muc(d)
            if d and not _la_thu_muc(d):
                return d
        return ""

    def _bao_thu_muc_mat(self, mat: str) -> None:
        """Bao MOT LAN moi duong dan (vong lap 20 giay mot nhip) va GHI RA FILE."""
        if getattr(self, "_thu_muc_mat_bao", "") == mat:
            return
        self._thu_muc_mat_bao = mat
        self.note(f"Thư mục video KHÔNG TỒN TẠI: {mat} — ổ đĩa đã mất hoặc thư mục "
                  "bị đổi chỗ. Chọn lại thư mục video để trang chạy tiếp.", ok=False)
        self.save()

    def _bao_thieu_video(self, now: Optional[datetime] = None) -> None:
        """Toi luot ma thu muc rong: ghi nhat ky MOT LAN cho moi khung.

        Vong lap chay 20 giay mot nhip -- khong chan thi mot khung do tre 5 phut
        de ra 15 dong nhat ky giong het nhau.
        """
        toi_luot = self.lich_toi_luot(now)
        if not toi_luot:
            return
        khoa = toi_luot[0]["khoa"]
        if getattr(self, "_thieu_video_khoa", "") == khoa:
            return
        self._thieu_video_khoa = khoa
        self.note(f"Khung {toi_luot[0]['chay']}: thư mục không có video "
                  "— không mở trình duyệt.", ok=True)

    def lich_ghi_xong(self, khoa: str, now: Optional[datetime] = None) -> None:
        """Danh dau khung da dang XONG (Facebook da nhan lich)."""
        dau = self._fired.get(khoa)
        if not isinstance(dau, dict):
            dau = {"bat_dau": (now or datetime.now()).strftime(self.STAMP)}
        dau["xong"] = (now or datetime.now()).strftime(self.STAMP)
        self._fired[khoa] = dau
        self.save()

    def _don_so_lich(self, now: Optional[datetime] = None) -> int:
        """CHI giu lich su cua DUNG HOM NAY; sang ngay moi la xoa het, lam so moi.

        Nguoi dung chot: giu so cua ngay hom do thoi. Sang ngay sau xoa di lam lai
        -> khong the dinh dau cu cua hom qua ma bo mat mot khung gio cua hom nay,
        cung khong phinh file khi chay ca nam.
        """
        hom_nay = (now or datetime.now()).strftime("%Y-%m-%d")
        # GIU dau cua NGAY TUONG LAI: dat truoc N ngay thi cac ngay sau da duoc danh dau
        # "xong" roi -- xoa di la hom sau dat trung mot lan nua.
        bo = [k for k in self._fired
              if k.startswith("lich:") and k[5:15] < hom_nay]
        for k in bo:
            self._fired.pop(k, None)
        return len(bo)

    def lich_hom_nay(self, now: Optional[datetime] = None) -> dict:
        """Dem cua HOM NAY: {"tong", "da_dang", "bo_lo", "cho"} -- de hien mot dong."""
        from core import lich_dang as ld
        cham = self.lich_danh_gia(now)
        dem = {"tong": len(cham), "da_dang": 0, "bo_lo": 0, "cho": 0}
        for d in cham:
            if d["ket_qua"] == ld.DA_DANG:
                dem["da_dang"] += 1
            elif d["ket_qua"] in (ld.CHO, ld.CHAY):
                dem["cho"] += 1
            else:
                dem["bo_lo"] += 1
        return dem

    def lich_gio_hen(self, now: Optional[datetime] = None,
                     mui_gio_trinh_duyet: str = "") -> Optional[dict]:
        """Gio can HEN cho khung dang chay: {"ngay": "dd/mm/yyyy", "gio": "HH:MM"}.

        TRA VE GIO CUA DONG HO TRINH DUYET dang dang bai, KHONG phai gio cua nuoc do.
        ``mui_gio_trinh_duyet`` rong = dong ho MAY (nhu truoc). Acc chay proxy My + tool
        da khop mui gio theo proxy -> TRANG DA O GIO MY, phai truyen mui gio do vao,
        khong thi quy doi ve gio may la SAI (loi nguoi dung bao 07/10).

        DA DO THAT (24/09, page Riley James 3): dien gio cua nuoc do ("07:00" gio
        Mexico) vao o hen lich thi Facebook HIEU LA GIO MAY -> gio do da qua ->
        FB tu choi va giu mac dinh (~1 tieng sau) -> ca 5 bai deu bi hen sai, cach
        nhau dung mot tieng. Business Suite nhan gio theo dong ho CUA TRINH DUYET.
        """
        from core import lich_dang as ld
        if not self.config.is_lich:
            return None
        khung = getattr(self, "_lich_chay", None)
        if not khung:
            # Bam "Dang thu 1 video" (khong qua vong lap) -> hen theo khung CHO dau tien.
            khung = next((d for d in self.lich_danh_gia(now)
                          if d["ket_qua"] in (ld.CHO, ld.CHAY) and not d["da_chay"]), None)
        if not khung:
            return None
        now = now or datetime.now()
        may = now.astimezone().tzinfo
        try:
            # Dong ho ma TRINH DUYET cua acc dang theo (mac dinh = dong ho may).
            tz_tr = ld.vung(mui_gio_trinh_duyet) if mui_gio_trinh_duyet else may
        except ld.LichError:
            tz_tr = may
        try:
            tz_page = ld.vung(self.config.mui_gio) if self.config.mui_gio else may
            # NGAY = ngay cua MAY (xem lich_danh_gia), GIO theo mui gio nuoc do.
            ben_do = ld.doc_gio(str(khung.get("dang") or ""), now)
            # Dat truoc nhieu ngay: bai thu d duoc hen LUI d NGAY (cung gio ben nuoc do).
            lech = int(getattr(self, "_lich_ngay_lech", 0) or 0)
            if lech:
                ben_do = ben_do + timedelta(days=lech)
            # ...roi QUY DOI ra gio CUA DONG HO TRINH DUYET -- day moi la gio dien vao
            # o hen lich cua Business Suite.
            _utc, gio_tr = ld.quy_doi(ben_do, tz_page, tz_tr)
            _utc2, gio_may = ld.quy_doi(ben_do, tz_page, may)
        except ld.LichError:
            return None
        # "hom_nay" theo dong ho trinh duyet: de agent hieu dong "Today at ..." cua Facebook.
        return {"hom_nay": now.astimezone(tz_tr).strftime("%d/%m/%Y"),
                "ngay": gio_tr.strftime("%d/%m/%Y"), "gio": gio_tr.strftime("%H:%M"),
                "ben_do": ben_do.strftime("%d/%m %H:%M"),
                "gio_may": gio_may.strftime("%d/%m %H:%M"),
                "mui_gio_trinh_duyet": mui_gio_trinh_duyet or "",
                "mui_gio": self.config.mui_gio or "",
                # Luc bai LEN SONG (epoch) -> hang cho comment link biet khi nao quay lai.
                "utc": _utc.timestamp()}

    def lich_con_lai_dot(self, now: Optional[datetime] = None) -> int:
        """So BAI con phai dat trong dot (ca khung hom nay chua chay lan cac ngay sau)."""
        from core import lich_dang as ld
        if not self.config.is_lich:
            return 0
        now = now or datetime.now()
        con = sum(1 for d in self.lich_danh_gia(now)
                  if d["ket_qua"] in (ld.CHO, ld.CHAY))
        so = self.so_ngay_lich()
        if so <= 1:
            return con
        try:
            neo = datetime.strptime(self.dot_bat_dau(now), "%Y-%m-%d")
        except ValueError:
            return con
        for i in range(so):
            lech = (neo.date() + timedelta(days=i) - now.date()).days
            if lech < 1:
                continue
            for k in (self.config.khung_lich or []):
                if not str(k.get("dang") or ""):
                    continue
                khoa = self._lich_khoa_ngay(self._lich_khoa(k, now), lech)
                dau = self._fired.get(khoa)
                if not (isinstance(dau, dict) and dau.get("xong")):
                    con += 1
        return con

    def lich_con_khung(self, now: Optional[datetime] = None) -> bool:
        """Hom nay con khung nao chua chay khong (CHO hoac dang toi luot).

        Het khung thi phai DUNG HAN cho sang ngay mai -- khong dem nguoc, khong
        hen "bai ke tiep" nua (nguoi dung bao: du 5/5 ma dong ho van chay).
        """
        from core import lich_dang as ld
        if not self.config.is_lich:
            return True
        if any(d["ket_qua"] in (ld.CHO, ld.CHAY) for d in self.lich_danh_gia(now)):
            return True
        # Het khung HOM NAY nhung con cac ngay sau cua dot -> VAN con viec, chua "xong".
        return self.lich_muc_lech(now) is not None

    def lich_tom_tat(self, now: Optional[datetime] = None) -> str:
        """Mot dong trang thai cho trang dat lich.

        Dang chay:  "Ngày 24/09: đã chạy 3/6 video · 1 bỏ qua — bài kế 18:00 bên đó"
        Het khung:  "Ngày 24/09: đã chạy 6/6 video — xong hôm nay, chờ 07:00 ngày mai"
        """
        from core import lich_dang as ld
        now = now or datetime.now()
        cham = self.lich_danh_gia(now)
        if not cham:
            return "Chưa có khung nào."
        hn = self.lich_hom_nay(now)
        dau = f"Ngày {now.strftime('%d/%m')}: đã chạy {hn['da_dang']}/{hn['tong']} video"
        if hn["bo_lo"]:
            dau += f" · {hn['bo_lo']} bỏ qua"
        if self.chua_toi_gio_bat_dau(now):
            # Chua toi gio bat dau -> khung hom nay van con nguyen, KHONG duoc nhay sang
            # ngay mai (truoc day bao "bai ke 7:00 ngay 09/10" trong khi bai ke la HOM NAY).
            ke = next((d for d in cham if d["ket_qua"] in (ld.CHO, ld.CHAY)), None)
            phut = (self.giay_toi_gio_bat_dau(now) + 59) // 60
            cho = (f"chờ tới giờ bắt đầu chạy {self.config.gio_bat_dau} "
                   f"(còn {phut} phút)")
            if ke:
                gio = ke.get("dang_du") or ke["dang"]
                return (f"{dau} — {cho}; bài kế {gio} bên đó "
                        f"(≈ {ke['quy_doi']} giờ máy)")
            return f"{dau} — {cho}"
        # Khung cua HOM NAY con cho / toi luot thi BAI KE la cai do -- phai xet TRUOC cac
        # ngay sau cua dot, khong thi tom tat nhay sang "bai ke 7:00 ngay 09/10" trong khi
        # hom nay con khung 19:00 gio may chua chay (loi that 08/10).
        ke_hom_nay = next((d for d in cham if d["ket_qua"] in (ld.CHO, ld.CHAY)), None)
        if self.so_ngay_lich() > 1:
            muc = self.lich_muc_lech(now)
            if ke_hom_nay is not None and muc is not None:
                gio = ke_hom_nay.get("dang_du") or ke_hom_nay["dang"]
                con = self.lich_con_lai_dot(now)
                return (f"{dau} · còn {con} bài của đợt {self.so_ngay_lich()} ngày "
                        f"— bài kế {gio} bên đó (≈ {ke_hom_nay['quy_doi']} giờ máy)")
            if muc is not None:
                # HET khung hom nay, con bai cua cac ngay sau -> noi ro con bao nhieu va bai
                # ke la ngay nao, KHONG duoc ghi "xong hom nay, cho ngay mai" (nguoi dung
                # doc nham tuong tool dung -- bao 02/10).
                lech, k, _khoa = muc
                ngay_ke = (now + timedelta(days=lech)).strftime("%d/%m")
                con = self.lich_con_lai_dot(now)
                return (f"{dau} · còn {con} bài của đợt {self.so_ngay_lich()} ngày "
                        f"— bài kế {k.get('dang')} ngày {ngay_ke} bên đó.")
            den = self.lich_dat_den()
            if den > now.strftime("%Y-%m-%d") and not self.lich_toi_luot(now):
                # Dat XONG ca dot -> nghi tron den het dot.
                ngay = datetime.strptime(den, "%Y-%m-%d")
                return (f"{dau} · đã đặt lịch xong cả đợt đến hết ngày "
                        f"{ngay.strftime('%d/%m')} — chờ đến "
                        f"{(ngay + timedelta(days=1)).strftime('%d/%m')} mới đặt tiếp.")
        if ke_hom_nay:
            gio = ke_hom_nay.get("dang_du") or ke_hom_nay["dang"]
            return f"{dau} — bài kế {gio} bên đó (≈ {ke_hom_nay['quy_doi']} giờ máy)"
        # Het khung hom nay -> noi ro se bat dau lai luc nao NGAY MAI.
        # Phai so theo GIO, khong so theo chuoi: "10:00" < "7:00" khi so chuoi.
        def _phut(txt):
            try:
                g = ld.doc_gio(str(txt), now)
                return g.hour * 60 + g.minute
            except ld.LichError:
                return 24 * 60
        gio_list = [str(k.get("dang") or "") for k in (self.config.khung_lich or [])
                    if str(k.get("dang") or "")]
        dau_tien = min(gio_list, key=_phut) if gio_list else ""
        return f"{dau} — xong hôm nay, chờ {dau_tien} ngày mai" if dau_tien else \
               f"{dau} — xong hôm nay, chờ sang ngày mai"

    def is_due(self, now: Optional[datetime] = None) -> bool:
        """Da toi luot dang chua -- chi xem dong ho, khong dung toi dia hay mang.

        Tach rieng de vong lap loc nhanh: chay 100 cong viec ma cai nao cung quet
        thu muc thi mot vong da het vai chuc giay.
        """
        if not self.config.enabled or self._busy:
            return False
        if self.gioi_han_den(now) is not None:
            return False                      # dang tam dung vi GIOI HAN DANG -> cho toi moc
        if self.config.is_lich:
            # CHI NHIN. Danh dau la viec cua _tick_lich luc chay that.
            # Het khung cua HOM NAY nhung con ngay sau trong dot dat truoc -> van den luot.
            if self.dot_con_hieu_luc(now):
                return False              # dot truoc da phu het hom nay -> nghi
            return bool(self.lich_toi_luot(now)) or self.lich_san_sang_lech(now)
        if self.config.schedule_mode == "delay":
            return self.delay_due(now)
        return bool(self.due_times(now))

    def accounts(self) -> list:
        """Danh sach acc dang (id), da bo trung, giu thu tu.

        Uu tien ``account_ids``; ban cu chi co ``account_id`` thi dung cai do.
        """
        ids = [a for a in (self.config.account_ids or []) if a]
        if not ids and self.config.account_id:
            ids = [self.config.account_id]
        seen, ra = set(), []
        for a in ids:
            if a not in seen:
                seen.add(a)
                ra.append(a)
        return ra

    def accounts_usable(self, now: Optional[datetime] = None) -> list:
        """Acc CON DUNG DUOC = accounts() tru acc da bi bo / checkpoint / dang xuat / DANG bi gioi han.

        Acc bi gioi han dang ma da qua moc "den" -> TU mo lai (ve "ok") ngay tai day.
        """
        self._mo_acc_het_gioi_han(now)
        return [a for a in self.accounts()
                if (self.acc_states.get(a) or {}).get("tt", ACC_TT_OK) == ACC_TT_OK]

    def thieu_de_chay(self, acc_store) -> list:
        """Nhung thu con thieu de BAT tu dong dang (rong = du). Dung chung cho cong tac mot trang va
        bat hang loat. ``acc_store.get(id)`` -> acc hoac None."""
        from core.store import da_bat_pro
        cfg = self.config
        thieu = []
        if not cfg.folder or not os.path.isdir(cfg.folder):
            thieu.append("thư mục video (chưa chọn hoặc không tồn tại)")
        if cfg.is_lich:
            if not (cfg.khung_lich or []):
                thieu.append("khung giờ đặt lịch (chưa thêm khung nào)")
            if not cfg.mui_gio:
                thieu.append("múi giờ quốc gia đăng bài" if cfg.is_canhan else "múi giờ page")
        elif cfg.schedule_mode == "list" and not cfg.times:
            thieu.append("giờ đăng (chưa đặt mốc nào)")
        elif cfg.schedule_mode == "delay" and int(cfg.delay_minutes or 0) < 1:
            thieu.append("số phút giãn cách")
        ids = self.accounts()
        mat = [a for a in ids if acc_store.get(a) is None]
        if cfg.is_group:
            if not cfg.group_id:
                thieu.append("link nhóm")
            if not ids:
                thieu.append("acc đăng")
            elif mat:
                thieu.append("acc không còn trong bảng: " + ", ".join(mat))
            return thieu
        if self.platform in ("x", "yt") or cfg.is_canhan:
            # Dang len chinh acc (X / YouTube / trang ca nhan): khong co ID fanpage, bat buoc co acc.
            nen = {"x": "X", "yt": "YouTube"}.get(self.platform, "Facebook")
            if not ids:
                thieu.append(f"acc {nen} đăng bài (chọn từ tab Quản lý acc → {nen})")
            elif mat:
                thieu.append(f"acc không còn trong bảng {nen}: " + ", ".join(mat))
            if cfg.is_canhan and cfg.is_lich:
                chua = [a for a in ids if a not in mat and not da_bat_pro(acc_store.get(a))]
                if chua:
                    thieu.append("acc chưa đánh dấu Chuyên nghiệp: Bật (bảng acc → Sửa → "
                                 "Chuyên nghiệp (cột)): " + ", ".join(chua))
            return thieu
        if not cfg.page_id:
            thieu.append("ID fanpage")
        if cfg.method != "api":
            if not ids:
                thieu.append("acc đăng (cần phiên đăng nhập để vào Facebook)")
            elif mat:
                thieu.append("acc không còn trong bảng: " + ", ".join(mat))
        elif not cfg.token:
            thieu.append("token của fanpage (cách đăng Graph API cần token)")
        return thieu

    @property
    def acc_fail_limit(self) -> int:
        """So lan loi thi bo acc: X = 3 (nguoi dung chot 29/09), Facebook = 2 (ADR-014)."""
        return ACC_FAIL_LIMIT_X if self.platform == "x" else ACC_FAIL_LIMIT

    def _mo_acc_het_gioi_han(self, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        doi = False
        for a, st in list(self.acc_states.items()):
            if (st or {}).get("tt") != ACC_TT_GIOI_HAN:
                continue
            try:
                den = datetime.strptime(st.get("den") or "", "%Y-%m-%d %H:%M:%S")
            except ValueError:
                den = now
            if now >= den:
                self.acc_states[a] = _acc_state_sach({})
                self.note(f"acc {a} hết thời gian giới hạn đăng — đăng lại từ bây giờ.", ok=True)
                doi = True
        if doi:
            self.save()

    def gioi_han_den(self, now: Optional[datetime] = None) -> Optional[datetime]:
        """Trang DANG TAM DUNG vi gioi han dang: tra moc SOM NHAT duoc dang lai; None = khong.

        Chi khi KHONG con acc nao dung duoc va co it nhat mot acc dang bi gioi han.
        """
        if not self.accounts() or self.accounts_usable(now):
            return None
        mocs = []
        for a in self.accounts():
            st = self.acc_states.get(a) or {}
            if st.get("tt") == ACC_TT_GIOI_HAN:
                try:
                    mocs.append(datetime.strptime(st.get("den") or "", "%Y-%m-%d %H:%M:%S"))
                except ValueError:
                    pass
        return min(mocs) if mocs else None

    def mo_lai_acc(self, acc: str = "") -> int:
        """Dat lai trang thai acc (mot acc, hoac tat ca) ve "ok", loi = 0. Tra so acc da mo lai.

        Goi khi nguoi dung da go checkpoint / dang nhap lai / muon cho acc thu tiep."""
        n = 0
        for a in list(self.acc_states):
            if acc and a != acc:
                continue
            st = self.acc_states.get(a) or {}
            if st.get("tt", ACC_TT_OK) != ACC_TT_OK or int(st.get("loi") or 0):
                n += 1
            self.acc_states[a] = _acc_state_sach({})
        if n:
            self.note(f"Mở lại {n} acc (đặt lại đếm lỗi / checkpoint) — "
                      f"acc dùng được: {', '.join(self.accounts_usable()) or '(không)'}.")
            self.save()
        return n

    def pick_account(self, now: Optional[datetime] = None) -> str:
        """Acc dang bai LUOT NAY, theo kich ban luan phien, CHI trong acc con dung duoc.

        Dang o giua ``upload_now`` -> tra acc DANG THU (co the la acc du phong sau khi
        acc dau hong) de uploader mo dung profile. Ngoai luot: mot acc -> luon acc do;
        nhieu acc: "day" -> moi ngay mot acc; "turn" -> xen ke moi bai (bo dem ``_turn``,
        tang sau moi bai dang duoc). Het acc dung duoc -> "".
        """
        if self._acc_dang:
            return self._acc_dang
        ids = self.accounts_usable()
        if not ids:
            return ""
        if len(ids) == 1:
            return ids[0]
        if self.config.rotate == "day":
            dt = now or datetime.now()
            ngay = dt.date().toordinal() if hasattr(dt, "date") else dt.toordinal()
            return ids[ngay % len(ids)]
        return ids[self._turn % len(ids)]

    def effective_kind(self) -> str:
        """Kieu bai dung khi quet/dang.

        Nhom: "auto" -- tu nhan dien tung file (video/anh/text), khong bat nguoi
        dung chon. Fanpage: qua Business Suite chi dang video.
        X: composer x.com nhan ca video / anh / bai chi chu -> cung "auto".
        DAT LICH tren Facebook: chi video, ke ca khi dang thang.
        """
        if self.platform != "x" and self.config.is_lich:
            return "video"
        if self.config.is_group or self.config.is_truc_tiep or self.platform == "x":
            return "auto"
        return "video"

    def next_video(self, bo_qua=()) -> Optional[str]:
        """Bai ke tiep de dang: quet theo DUNG thu tu thu muc, bat dau tu CON TRO.

        Con tro (``_vi_tri_bat_dau``) = vi tri bai dang duoc gan nhat -> cac bai hong
        dung TRUOC no bi bo qua o nhung moc sau. ``bo_qua`` la dau vet cac bai da thu
        TRONG MOC NAY (xem ``dang_mot_moc``).

        Van loai hai nhom nhu truoc:
          * bai CHINH cong viec nay da dang -- neu khong, tat "dang xong xoa video"
            la no dang di dang lai mai mot video;
          * bai cong viec KHAC dang giu hoac da dang tu cung thu muc -- hai tab tro
            vao mot thu muc ma khong loai thi cung mot video len hai fanpage.

        GIU CHO TRUOC roi moi kiem file da chep xong chua: buoc kiem mat 2 giay, de sau
        thi may cong viec cung nam trong do va cung lay mot video.
        """
        da_dang = set(self._posted)
        toi_da = self.video_toi_da_giay()
        da_thu = set(bo_qua or ())
        tu = max(1, int(getattr(self, "_vi_tri_bat_dau", 1) or 1))
        for vi_tri, path in self._bai_theo_thu_tu():
            if vi_tri < tu:
                continue                       # chua toi con tro
            key = self._key(path)
            if key in da_dang or key in getattr(self, "_bo_video", ()):
                continue
            if key in da_thu:
                continue                       # da thu trong chinh moc nay roi
            # X: video MA HOA X khong nhan (HEVC...) hoac QUA DAI -> bo qua, KHONG mo trinh duyet.
            if self.platform == "x" and self._x_bo_qua(path, key):
                continue
            if toi_da and self.platform != "x" and self._qua_dai(path, key, toi_da):
                continue
            # "Chi dang bai da xao": bai trong hang doi ma chua xao xong thi bo qua.
            if self.config.only_post_xao:
                it = self._queue_item_for(path)
                if it is not None and it.get("xao") != "da":
                    continue
            # Tieu de (= TEN FILE) qua dai -> cat ten file NGAY TRUOC khi dang, de
            # Facebook khong khoa nut "Đăng". Lam sau cac buoc loc o tren: dau vet
            # bai da dang / bai bi bo qua tinh theo ten CU.
            path = self._rut_gon_tieu_de(path)
            key = self._key(path)
            if self.claim_check is not None and not self.claim_check(key):
                continue                       # cong viec khac dang giu
            if fbupload.is_ready(path):
                return path
            if self.unclaim is not None:       # chua chep xong -> tra cho lai
                self.unclaim(key)
        if tu > 1:
            # Con tro da chay qua het thu muc (bai cuoi da dang / da bi xoa) -> ve bai dau.
            self._vi_tri_bat_dau = 1
            self.save()
            return self.next_video(bo_qua=bo_qua)
        return None

    def so_ngay_spam(self) -> int:
        """So NGAY cho acc nghi khi bi Facebook chan vi spam (nguoi dung dat trong tab)."""
        try:
            so = int(self.config.spam_ngay)
        except (TypeError, ValueError):
            return SPAM_NGAY_MAC_DINH
        return so if so > 0 else SPAM_NGAY_MAC_DINH

    def video_toi_da_giay(self) -> int:
        """Gioi han thoi luong video (giay) cua trang nay; 0 = khong gioi han."""
        try:
            rieng = int(self.config.video_toi_da_giay or 0)
        except (TypeError, ValueError):
            rieng = 0
        if rieng > 0:
            return rieng
        return X_VIDEO_TOI_DA_GIAY if self.platform == "x" else 0

    def _x_bo_qua(self, path: str, key: str) -> bool:
        """X: video KHONG dang duoc -> True (bao 1 lan). Kiem MA HOA truoc (HEVC -> X tu choi,
        da do that 29/09 bdwayne1517), roi do dai (> video_toi_da_giay)."""
        if fbupload.kind_of(path) != "video":
            return False
        cache = self.__dict__.setdefault("_ly_do_bo", {})
        if key not in cache:
            from . import mp4info
            cache[key] = mp4info.ly_do_x_khong_nhan(path)
        ly_do = cache[key]
        if ly_do:
            da_bao = self.__dict__.setdefault("_da_bao_dai", set())
            if key not in da_bao:
                da_bao.add(key)
                self.note(f"Bỏ qua {os.path.basename(path)}: {ly_do} (vd dùng ffmpeg: "
                          "-c:v libx264 -c:a aac).", ok=False)
                self.save()
            return True
        toi_da = self.video_toi_da_giay()
        return bool(toi_da) and self._qua_dai(path, key, toi_da)

    def _qua_dai(self, path: str, key: str, toi_da: int) -> bool:
        """Video nay dai hon ``toi_da`` giay khong. Doc 1 lan/file (nho theo dau vet), bao 1 lan."""
        if fbupload.kind_of(path) != "video":
            return False
        cache = self.__dict__.setdefault("_thoi_luong", {})
        if key not in cache:
            from . import mp4info
            cache[key] = mp4info.thoi_luong(path)
        giay = cache[key]
        if not giay or giay <= toi_da:
            return False
        da_bao = self.__dict__.setdefault("_da_bao_dai", set())
        if key not in da_bao:
            da_bao.add(key)
            from .mp4info import mm_ss
            self.note(f"Bỏ qua {os.path.basename(path)}: video dài {mm_ss(giay)} — quá "
                      f"{mm_ss(toi_da)} (acc X thường chỉ đăng được video tối đa 2:20). "
                      "Cắt ngắn video hoặc dùng acc Premium.", ok=False)
            self.save()
        return True

    def _phan_tich_bo_qua(self) -> dict:
        """Vi sao cac bai trong thu muc KHONG dang duoc: dem theo tung ly do (giong bo loc
        cua next_video). Tra {da_dang, bo_video, giu_khac, chua_san_sang, cho_xao, x_loai}."""
        da_dang = set(self._posted)
        bo_video = set(getattr(self, "_bo_video", ()))
        toi_da = self.video_toi_da_giay()
        r = {"da_dang": 0, "bo_video": 0, "giu_khac": 0, "chua_san_sang": 0, "cho_xao": 0, "x_loai": 0}
        for _vi, path in self._bai_theo_thu_tu():
            key = self._key(path)
            if key in da_dang:
                r["da_dang"] += 1
                continue
            if key in bo_video:
                r["bo_video"] += 1
                continue
            if self.platform == "x" and self._x_bo_qua(path, key):
                r["x_loai"] += 1
                continue
            if toi_da and self.platform != "x" and self._qua_dai(path, key, toi_da):
                r["x_loai"] += 1
                continue
            if self.config.only_post_xao:
                it = self._queue_item_for(path)
                if it is not None and it.get("xao") != "da":
                    r["cho_xao"] += 1
                    continue
            if self.claim_check is not None and not self.claim_check(key):
                r["giu_khac"] += 1
                continue
            if not fbupload.is_ready(path):
                r["chua_san_sang"] += 1
            if self.unclaim is not None:
                self.unclaim(key)
        return r

    def _bao_moi_bi_bo_qua(self, con: int) -> None:
        """Bao (1 lan cho moi so luong) khi thu muc CON bai nhung khong bai nao dang duoc.
        Noi RO ly do tung nhom de nguoi dung biet xu ly (26/10: 'con 3 bai ma bao het')."""
        if getattr(self, "_bao_bo_qua_con", None) == con:
            return
        self._bao_bo_qua_con = con
        try:
            r = self._phan_tich_bo_qua()
        except Exception:  # noqa: BLE001
            r = {}
        ly = []
        if r.get("da_dang"):
            ly.append(f"{r['da_dang']} bài ĐÃ ĐĂNG rồi (có trong lịch sử — bấm \"↺ Chạy lại từ đầu\" "
                      "nếu muốn đăng lại)")
        if r.get("giu_khac"):
            ly.append(f"{r['giu_khac']} bài đang được TRANG KHÁC giữ (nhiều fanpage chung 1 thư mục)")
        if r.get("bo_video"):
            ly.append(f"{r['bo_video']} bài bị BỎ QUA (lỗi/định dạng — xem dòng 'Bỏ qua…')")
        if r.get("x_loai"):
            ly.append(f"{r['x_loai']} bài quá dài / định dạng không nhận")
        if r.get("cho_xao"):
            ly.append(f"{r['cho_xao']} bài chưa xào xong")
        if r.get("chua_san_sang"):
            ly.append(f"{r['chua_san_sang']} bài đang copy / chưa sẵn sàng")
        chi_tiet = ("; ".join(ly)) if ly else "lý do không rõ"
        self.note(f"Thư mục còn {con} bài nhưng KHÔNG bài nào đăng được: {chi_tiet}.", ok=False)

    def _rut_gon_tieu_de(self, path: str) -> str:
        """Fanpage (Business Suite): ten file qua dai -> cat ngan, caption van day du.

        Chi lam cho duong FANPAGE cua Facebook: dang NHOM khong co "tieu de" (chi co
        caption), con X thi composer khong lay ten file lam gi.
        """
        if self.platform != "fb" or self.config.is_group or self.config.is_truc_tiep:
            return path
        return rut_gon_ten_video(path, TIEU_DE_TOI_DA_BYTE,
                                 log=lambda m: self.note(m, ok=True))

    def _bai_theo_thu_tu(self) -> list:
        """[(vi tri 1-based, duong dan)] theo DUNG thu tu thu muc (nguoi dung nhin thay)."""
        ds = []
        for thu_muc in self._post_folders():
            mot = list(fbupload.find_by_kind(thu_muc, self.effective_kind()))
            if self.config.thu_tu == "cu_truoc":
                mot.sort(key=fbupload.ngay_sua)   # sort on dinh: cung gio thi giu thu tu ten
            ds += mot
        return list(enumerate(ds, start=1))

    def doi_thu_tu(self, moi: str) -> None:
        """Doi thu tu lay bai. Con tro la VI TRI trong thu tu cu -> dua ve bai 1, khong thi
        cac bai dung truoc no trong thu tu moi bi bo sot."""
        if moi == self.config.thu_tu:
            return
        self.config.thu_tu = moi
        self._vi_tri_bat_dau = 1
        nhan = "video cũ trước (ngày sửa)" if moi == "cu_truoc" else "theo tên"
        self.note(f"Thứ tự đăng: {nhan} — con trỏ về bài 1.", ok=True)
        self.save()

    def thu_tu_bai(self, path: str) -> tuple:
        """(bai thu may, tong so bai) theo DUNG thu tu thu muc -- de bao "bài thứ 2 lỗi".

        Dem ca cac bai da dang / da bo qua: nguoi dung nhin thu muc thay bai thu may thi
        tool phai noi dung so do, khong phai so sau khi da loc.
        """
        ds = self._bai_theo_thu_tu()
        can = os.path.normcase(os.path.abspath(path or ""))
        for i, p in ds:
            if os.path.normcase(os.path.abspath(p)) == can:
                return i, len(ds)
        return 0, len(ds)

    def nhan_bai(self, path: str) -> str:
        """ "bài thứ 2/12 (ten.mp4)" -- dung trong nhat ky de nguoi dung biet bai nao hong."""
        ten = os.path.basename(path or "")
        thu, tong = self.thu_tu_bai(path)
        if not thu:
            return ten
        return f"bài thứ {thu}/{tong} ({ten})"

    def _post_folders(self) -> list[str]:
        """Cac thu muc poster lay bai de dang, khong trung, chi cai co that.

        Nhom: [Thu muc bai cho dang, Thu muc video]. Fanpage: [Thu muc video].
        """
        ra = []
        if self.config.is_group:
            ra.append(fbupload.chuan_thu_muc(self.config.queue_dir))
        ra.append(fbupload.chuan_thu_muc(self.config.folder))
        seen, out = set(), []
        for d in ra:
            if not d:
                continue
            n = os.path.normcase(os.path.abspath(d))
            if n in seen or not _la_thu_muc(d):
                continue
            seen.add(n)
            out.append(d)
        return out

    def _acc_thu_tu(self) -> list:
        """Thu tu acc se THU cho mot bai: acc luot nay truoc, roi cac acc dung duoc con lai."""
        ids = self.accounts_usable()
        if not ids:
            return []
        dau = self.pick_account()
        i = ids.index(dau) if dau in ids else 0
        return ids[i:] + ids[:i]

    def _thu_mot_acc(self, video: str, loi_tua: str, nhan: str, ten: str, acc: str,
                     so_lan: int):
        """Thu dang MOT bai bang MOT acc, toi da ``so_lan`` lan.

        Tra (video_id, loi_cuoi, ket): ket = "ok" | "published" (da bam Dang roi moi loi ->
        coi nhu da dang) | "hong" (acc nay chiu, ghi trang thai acc) | "dung" (tool dang tat)."""
        acc_chu = f"acc {acc}: " if acc else ""
        self.note(f"{nhan}{acc_chu}đang đăng {ten}...", ok=True)
        loi_cuoi = None
        for lan in range(1, so_lan + 1):
            try:
                video_id = self.uploader(video, loi_tua)
                if lan > 1:
                    self.note(f"{nhan}{acc_chu}lần {lan} đăng được {ten}.", ok=True)
                self._acc_ok(acc)
                return video_id, None, "ok"
            except Exception as exc:
                loi_cuoi = exc
                loi_chu = str(exc)
                # CHONG DANG TRUNG: loi xay ra SAU KHI da bam "Dang" -> bai co the DA len.
                # Tuyet doi khong thu lai (ke ca bang acc khac); coi nhu DA DANG.
                if any(m in loi_chu for m in PUBLISHED_MARKS):
                    self.note(f"{nhan}{acc_chu}đã bấm Đăng rồi mới lỗi ({exc}) — "
                              f"coi như ĐÃ ĐĂNG, không đăng lại. Nên kiểm tra thủ công.",
                              ok=True)
                    self._acc_ok(acc)
                    return None, exc, "published"
                # Loi cua ACC (checkpoint / dang xuat) hay trang treo 0%: thu lai cung acc vo ich.
                con_thu = (lan < so_lan and STUCK_MARK not in loi_chu
                           and CHECKPOINT_MARK not in loi_chu and LOGOUT_MARK not in loi_chu
                           and GIOI_HAN_MARK not in loi_chu and SPAM_MARK not in loi_chu
                           and not la_loi_bo_bai(loi_chu)
                           and not la_loi_file(loi_chu))
                if not con_thu:
                    break
                self.note(f"{nhan}{acc_chu}lần {lan} hỏng ({exc}) — nghỉ "
                          f"{RETRY_PAUSE}s rồi thử lại.", ok=False)
                if self._stop_wait(RETRY_PAUSE):
                    return None, exc, "dung"         # dang tat tool, khong thu lai nua
        if la_loi_bo_bai(loi_cuoi) or la_loi_file(loi_cuoi):
            return None, loi_cuoi, "hong"        # loi cua BAI/FILE: khong dem loi acc
        self._acc_hong(acc, loi_cuoi, nhan, ten)
        return None, loi_cuoi, "hong"

    def dang_mot_moc(self, moc: str = "") -> Optional[str]:
        """MOT MOC GIO: thu toi da ``SO_BAI_MOI_MOC`` bai (nguoi dung chot 01/10).

        Bai hong -> trinh duyet da dong o ``upload_now`` -> sang bai KE TIEP. Dang duoc
        mot bai la XONG moc (con tro nhay toi vi tri bai do, moc sau bat dau tu day nen
        cac bai hong dung truoc bi bo qua). Ca ``SO_BAI_MOI_MOC`` bai deu hong -> bao
        kiem tra lai dung nhung bai do roi cho moc sau; hong ``SLOT_FAIL_LIMIT`` MOC
        lien tiep -> dung han trang.
        """
        da_thu, ten_thu = [], []
        self._acc_da_dem = set()              # moc moi: moi acc duoc dem lai tu dau
        self._trong_moc = True                # dang trong MOT moc (xem _acc_hong)
        # Moc truoc moi acc deu loi THUONG (khong checkpoint/dang xuat) -> cho thu lai
        # o moc nay. Trang chi dung khi hong du SLOT_FAIL_LIMIT moc lien tiep.
        if self.accounts() and not self.accounts_usable():
            tt = {(self.acc_states.get(a) or {}).get("tt") for a in self.accounts()}
            if ACC_TT_BO in tt and not (tt & {ACC_TT_CHECKPOINT, ACC_TT_DANG_XUAT}):
                self.mo_lai_acc()
                self.note("Mốc trước mọi acc đều lỗi — mở lại acc để thử tiếp mốc này.",
                          ok=False)
        nhan = f"Mốc {moc}: " if moc else ""
        for lan in range(1, SO_BAI_MOI_MOC + 1):
            if self._stop.is_set() or not self.config.enabled:
                self._trong_moc = False
                return None
            if self.gioi_han_den() is not None:
                self._trong_moc = False
                return None                   # acc dang bi GIOI HAN DANG -> cho het han
            video = self.next_video(bo_qua=da_thu)
            if video is None:
                break
            vi_tri, tong = self.thu_tu_bai(video)
            ten = os.path.basename(video)
            if lan > 1:
                self.note(f"{nhan}lần {lan}/{SO_BAI_MOI_MOC}: thử bài thứ {vi_tri}/{tong} "
                          f"({ten}).", ok=True)
            kq = self.upload_now(video, moc)
            if kq:
                self._trong_moc = False
                self._slot_fails = 0
                self.save()
                return kq
            da_thu.append(self._key(video))
            ten_thu.append(f"bài {vi_tri} ({ten})" if vi_tri else ten)
        self._trong_moc = False
        if ten_thu:
            self._moc_hong(nhan, ten_thu)
        return None

    def _moc_hong(self, nhan: str, ten_thu: list) -> None:
        """Ca mot MOC GIO deu hong: bao kiem tra lai dung nhung bai da thu."""
        self._slot_fails += 1
        self.note(f"{nhan}đã thử {len(ten_thu)} bài đều lỗi — hãy kiểm tra lại: "
                  + "; ".join(ten_thu)
                  + f". Chờ mốc giờ tiếp theo (hỏng {self._slot_fails}/{SLOT_FAIL_LIMIT} "
                    "mốc liên tiếp).", ok=False)
        if self._slot_fails >= SLOT_FAIL_LIMIT and self.config.enabled:
            self.config.enabled = False
            bao = (f"ĐÃ DỪNG trang này: {SLOT_FAIL_LIMIT} mốc giờ liên tiếp đều không đăng "
                   "được bài nào. Hãy thử ĐĂNG TAY một video lên trang: tay đăng ĐƯỢC thì "
                   "lỗi do tool (nhắn admin, kèm data/hoso-loi); tay cũng KHÔNG được thì "
                   "acc đã bị Facebook chặn đăng bài.")
            self.note(bao, ok=False)
            self._bao_console(bao)
        self.save()

    def _link_cho(self, video: str, ten: str, nhan: str) -> str:
        """Link bai web cua video theo bang link. Khong co / trung khoa -> canh bao, van dang."""
        from core import link_bai
        g = link_bai.tim_link(video, self.config.bang_link)
        if g.cach == "trung":
            self.note(f"{nhan}⚠️ {ten}: bảng link bị trùng — {g.khoa} cùng khớp mà link khác "
                      "nhau. Vẫn đăng, không gắn link. Hãy sửa bảng link.", ok=False)
        elif not g.link:
            self.note(f"{nhan}⚠️ {ten}: chưa có link trong bảng link — vẫn đăng, không gắn link.",
                      ok=False)
        return g.link

    def _cta_bai(self) -> tuple:
        """(cau CTA, tag @followers) cho MOT bai theo cai dat NHOM cua trang. Caption va comment cua
        bai dung CHUNG cau nay (nguoi dung chot 13/12)."""
        from core import link_bai
        cai = lam_sach_cta(self.lay_cta() if self.lay_cta else None)
        cau = link_bai.chon_cta(link_bai.ds_cta(cai["ds"]), cai["cach"], self._cta_idx)
        return cau, cai["tag"]

    def _xep_comment(self, ten: str, link: str, caption: str, acc: str, nhan: str,
                     cta: Optional[str] = None, tag: bool = False) -> None:
        """Bai da len (hoac da hen): xep hang cho comment link (core/cho_comment). Fanpage: dung ten
        Page; trang ca nhan: dung ten chinh acc (khong can id trang)."""
        from core import cho_comment as cc
        from core import link_bai
        if self.cho_comment is None:
            self.note(f"{nhan}⚠️ {ten}: không comment được link — bộ comment chưa chạy.", ok=False)
            return
        if not acc:
            self.note(f"{nhan}⚠️ {ten}: không comment được link — không rõ acc nào đăng bài này.",
                      ok=False)
            return
        ca_nhan = self.config.is_canhan
        pages = [] if ca_nhan else [p for p in dict.fromkeys([(self.config.asset_id or "").strip(),
                                                              (self.config.page_id or "").strip()]) if p]
        bay_gio = time.time()
        den = (self._hen_utc or bay_gio) + cc.TRE_DAU
        try:
            self.cho_comment.them(job_id=self.job_id, ten=ten, acc=acc, pages=pages, link=link,
                                  chu=link_bai.chu_comment(link, cta), tag=bool(tag),
                                  dau_hieu=cc.dau_hieu(caption, link), co_link=bool(link in caption),
                                  dang_luc=bay_gio, den_han=den, canhan=ca_nhan)
        except OSError as exc:
            self.note(f"{nhan}⚠️ {ten}: không ghi được hàng chờ comment link ({exc}).", ok=False)
            return
        self.note(f"{nhan}💬 Sẽ comment link dưới bài {ten} lúc "
                  f"{datetime.fromtimestamp(den).strftime('%H:%M %d/%m')} giờ máy "
                  f"(đứng tên {'acc' if ca_nhan else 'Page'}).")

    def upload_now(self, video: str, moc: str = "") -> Optional[str]:
        """Dang mot video ngay. Dung chung cho canh gio va nut "Chay thu".

        Thu TUNG acc con dung duoc theo thu tu luan phien: acc hong -> chuyen NGAY sang acc
        ke tiep dang lai cung bai (nhieu acc). Mot acc -> thu lai RETRY_TIMES lan nhu cu.
        Nhat ky moi dong deu ghi ro acc nao dang bai nao."""
        self._khong_thu = False          # dat lai: luot nay co thu dang hay khong
        self._td_cuoi = (-999, 0.0)      # ... va bo dem bao tien do tai len (bai moi, dem lai)
        if self.uploader is None:
            self.note("Chưa cài cách đăng (uploader).", ok=False)
            return None
        ten = os.path.basename(video)
        dau_vet = self._key(video)
        vi_tri_bai = self.thu_tu_bai(video)[0] or 1   # chot TRUOC khi dang: dang xong
                                                      # co the xoa file -> thu tu doi
        if not getattr(self, "_trong_moc", False):
            # Goi RIENG (nut "Đăng thử 1 video"), khong nam trong mot moc -> moi lan
            # la mot luot moi, acc duoc dem loi binh thuong.
            self._acc_da_dem = set()
        # Dang NHOM: khong co caption that thi de TRONG (khong lay ten file lam mo ta) — tranh
        # bai nhom hien ra ten file "qb_r..._56928". Fanpage va X: LAY TIEU DE (ten file) lam
        # caption khi khong co file .txt di kem (yeu cau nguoi dung 2026-09-28 cho tab Auto dang X).
        loi_tua = fbupload.caption_for(
            video, fbupload.kind_of(video),
            fallback_ten=not self.config.is_group)
        nhan = f"Mốc {moc}: " if moc else ""
        self._hen_utc = None
        # Link bai web: gan SAU spintax (caption_for da xao) -> dau {} trong link khong bi xao.
        link = self._link_cho(video, ten, nhan) if self.config.dung_link else ""
        cta, tag = self._cta_bai() if link else (None, False)
        if link and self.config.link_caption:
            from core import link_bai
            loi_tua = link_bai.gan_caption(loi_tua, link, cta)

        ung_vien = self._acc_thu_tu()
        if self.accounts() and not ung_vien:
            den = self.gioi_han_den()
            if den is not None:
                self._khong_thu = True
                self.note(f"{nhan}tạm dừng vì GIỚI HẠN ĐĂNG — đăng lại lúc "
                          f"{den.strftime('%H:%M %d/%m')}.", ok=False)
                return None
            self._khong_thu = True
            self.note(f"{nhan}không còn acc nào dùng được để đăng {ten} "
                      f"(checkpoint / đăng xuất / lỗi {self.acc_fail_limit} lần).", ok=False)
            self._dung_neu_het_acc()
            return None
        if not ung_vien:
            ung_vien = [""]                  # dang qua Graph API: khong can acc
        # MOI BAI chi thu MOT lan tren moi acc: hong thi tat trinh duyet roi sang BAI KE
        # (nguoi dung chot 01/10) -- thu lai cung mot bai chi ton them lan mo trinh duyet,
        # bai do van con nguyen trong thu muc nen moc sau van co co hoi.
        so_lan = 1
        video_id, loi_cuoi, ket, acc_dang = None, None, "hong", ""
        # Goi TU DONG (trong mot moc gio) hay goi TAY (nut "Đăng thử 1 video")?
        tu_dong = bool(getattr(self, "_trong_moc", False))
        for i, acc in enumerate(ung_vien):
            # Nguoi dung TAT "tu dong dang" giua chung (enabled=False + stop()) -> DUNG HAN ngay,
            # khong mo them browser cho acc ke tiep (yeu cau nguoi dung 2026-09-18).
            # NHUNG bam TAY "Đăng thử 1 video" thi PHAI dang du cong tac tu dong dang TAT
            # (truoc day chan luon -> bam nut khong dang gi, chi bao "đã tắt tự động đăng").
            # Tu acc THU HAI tro di van chan: nguoi dung tat giua chung thi dung churn acc.
            if (tu_dong or i > 0) and (self._stop.is_set() or not self.config.enabled):
                self._khong_thu = True
                self.note(f"{nhan}đã tắt tự động đăng — dừng, không đăng {ten} bằng acc tiếp theo nữa.",
                          ok=False)
                return None
            khoa = None
            if i > 0 and acc and self.acc_lock is not None:
                # Acc du phong: xin khoa rieng cua no (co the dang ban o trang khac).
                khoa = self.acc_lock(acc)
                if not khoa.acquire(timeout=ACC_LOCK_WAIT):
                    self.note(f"{nhan}acc {acc} đang bận ở trang khác — bỏ qua acc này lượt này.",
                              ok=False)
                    continue
            self._acc_dang = acc
            try:
                video_id, loi_cuoi, ket = self._thu_mot_acc(video, loi_tua, nhan, ten, acc, so_lan)
            finally:
                self._acc_dang = ""
                if khoa is not None:
                    khoa.release()
            if ket != "hong":
                acc_dang = acc
                break
            if la_loi_bo_bai(loi_cuoi) or la_loi_file(loi_cuoi):
                # Loi cua CHINH BAI/FILE (nen tang khong nhan video / tieu de qua dai /
                # khong doc duoc file):
                # acc khac dang cung bai do thi cung bi tu choi y het -- doi acc chi
                # ton them mot lan mo trinh duyet. Dung luon, de nhanh "bo qua bai".
                break
            if i + 1 < len(ung_vien):
                self.note(f"{nhan}chuyển sang acc {ung_vien[i + 1]} đăng lại {ten}.", ok=False)
        if ket == "dung":
            return None
        if ket in ("ok", "published"):
            # Dang duoc -> moc sau BAT DAU tu dung vi tri nay: cac bai hong dung truoc
            # bi bo qua, khong phai thu lai tu bai 1 moi moc.
            self._vi_tri_bat_dau = max(1, vi_tri_bai)
        if ket == "hong" and la_loi_bo_bai(loi_cuoi):
            # Bai nay KHONG dang duoc (nen tang khong nhan video / tieu de qua dai):
            # bo qua han (khong chon lai), acc va trang khong bi tinh loi.
            if dau_vet not in self._bo_video:
                self._bo_video.append(dau_vet)
            goi_y = ("Rút ngắn TÊN FILE (tab “Đổi tên file”) rồi bài này sẽ đăng lại được."
                     if TIEU_DE_DAI_MARK in str(loi_cuoi)
                     else "Muốn thử lại video này: đổi tên file.")
            self.note(f"{nhan}BỎ QUA {ten}: {loi_cuoi} — chuyển sang video kế tiếp. "
                      + goi_y, ok=False)
            self._set_queue_status(video, "loi")
            self.save()
            return None
        if ket == "hong" and (GIOI_HAN_MARK in str(loi_cuoi) or SPAM_MARK in str(loi_cuoi)):
            # Bi GIOI HAN DANG: bai CHUA len, giu video; khong dem la luot hong / trang treo.
            self._khong_thu = True
            self._set_queue_status(video, "cho")
            return None
        if ket == "hong":
            if vi_tri_bai:
                self.note(f"{nhan}BÀI THỨ {vi_tri_bai} ({ten}) LỖI — đã tắt trình duyệt, "
                          "thử bài kế tiếp.", ok=False)
            self._sau_khi_hong(nhan, ten, loi_cuoi)
            self._set_queue_status(video, "loi")
            self._dung_neu_het_acc()
            return None

        self._stuck = 0                  # dang duoc mot bai -> quen cac lan treo
        self._slot_fails = 0             # ... va quen luon cac luot hong truoc
        self.ok_count += 1
        # Xen ke moi bai: dang xong bai nay thi luot sau sang acc ke tiep.
        if self.config.rotate == "turn" and len(self.accounts_usable()) > 1:
            self._turn += 1
        self._set_queue_status(video, "da")   # danh dau da dang trong hang doi
        # Ghi dau vet TRUOC khi xoa file: xoa hong thi lan sau van khong dang lai.
        if dau_vet not in self._posted:
            self._posted.append(dau_vet)
            self._posted = self._posted[-500:]
        if link:
            self._cta_idx += 1           # "theo thu tu": bai sau sang cau ke (bai hong thi giu cau)
        if link and self.config.link_comment:
            self._xep_comment(ten, link, loi_tua, acc_dang, nhan, cta, tag)
        bang = f" bằng acc {acc_dang}" if acc_dang else ""
        # Bai tu THU MUC BAI CHO DANG: dang xong LUON xoa dong hang doi + xoa file
        # (theo yeu cau), du "dang xong xoa" co tat hay khong.
        la_bai_cho = self._is_queue_path(video)
        # YouTube: moi video con co ANH THUMB cung ten + <ten>_tag.txt -> xoa CUNG video,
        # khong thi thu muc dong rac anh/tag mo coi (nguoi dung chot bo cuc 06/10).
        di_kem = fbupload.file_di_kem(video) if self.platform == "yt" else ()
        if la_bai_cho:
            self._remove_queue_row(video)
            da_xoa = fbupload.remove_video(video, them=di_kem)
            # Xoa luon subfolder media phu (album) + ban XAO (AI), neu co.
            import shutil
            for suf in ("_media", "_xao"):
                sub = os.path.splitext(video)[0] + suf
                if os.path.isdir(sub):
                    shutil.rmtree(sub, ignore_errors=True)
            thua = "" if da_xoa else " (không xoá được file)"
            self.note(f"{nhan}ĐÃ ĐĂNG {ten}{bang} — xoá khỏi bài chờ đăng{thua}. {self.tally()}")
        elif self.config.delete_after:
            da_xoa = fbupload.remove_video(video, them=di_kem)
            thua = "" if da_xoa else " (không xoá được file)"
            self.note(f"{nhan}ĐÃ ĐĂNG {ten}{bang}{thua} — {self.tally()}")
        else:
            self.note(f"{nhan}ĐÃ ĐĂNG {ten}{bang} (giữ lại file) — {self.tally()}")
        self.save()
        return video

    def _is_queue_path(self, path: str) -> bool:
        """File nay co nam trong 'Thu muc bai cho dang' khong."""
        qd = (self.config.queue_dir or "").strip()
        if not qd or not path:
            return False
        try:
            return os.path.normcase(os.path.abspath(os.path.dirname(path))) \
                == os.path.normcase(os.path.abspath(qd))
        except OSError:
            return False

    def _queue_item_for(self, path: str):
        """Item hang doi khop voi file (theo base / ten file). None neu khong co."""
        base = os.path.splitext(os.path.basename(path))[0]
        name = os.path.basename(path)
        for it in self.queue:
            if it.get("base") == base or os.path.basename(it.get("media") or "") == name:
                return it
        return None

    def _remove_queue_row(self, path: str) -> None:
        """Xoa dong hang doi khop voi file vua dang (theo base / ten file)."""
        base = os.path.splitext(os.path.basename(path))[0]
        name = os.path.basename(path)
        truoc = len(self.queue)
        self.queue = [it for it in self.queue
                      if not (it.get("base") == base
                              or os.path.basename(it.get("media") or "") == name)]
        if len(self.queue) != truoc:
            self.save()

    def so_con_lai(self) -> int:
        """So video/bai con trong (cac) thu muc cho dang."""
        con = 0
        for d in self._post_folders():
            con += len(fbupload.find_by_kind(d, self.effective_kind()))
        return con

    def reset_loi(self) -> int:
        """Dat so DANG LOI ve 0 (nguoi dung tu bam o bang Thong ke). Tra so loi vua xoa.

        CHI xoa con so dem hien o cot "Đăng lỗi". Trang thai acc (checkpoint / bi bo) co
        nut "Mở lại acc" rieng; so moc hong lien tiep cung dat lai de trang khong bi dung
        oan ngay sau khi nguoi dung vua don so.
        """
        cu = int(self.fail_count or 0)
        self.fail_count = 0
        self._slot_fails = 0
        if cu:
            self.note(f"Đã đặt lại số đăng lỗi ({cu} → 0) — người dùng bấm ở bảng Thống kê.",
                      ok=True)
        self.save()
        return cu

    def thong_ke(self) -> dict:
        """Mot dong thong ke cho bang tong hop: ten, con lai, thanh cong, loi, trang thai."""
        return {"ten": self.name, "con_lai": self.so_con_lai(),
                "thanh_cong": int(self.ok_count), "loi": int(self.fail_count),
                "trang_thai": "Đang chạy" if self.config.enabled else "Đã dừng"}

    def tally(self) -> str:
        """Dong tong ket: da dang duoc bao nhieu, hong bao nhieu, con lai bao nhieu."""
        return (f"đã đăng {self.ok_count} video, lỗi {self.fail_count}, "
                f"còn {self.so_con_lai()} bài trong thư mục")

    def _stop_wait(self, giay: float) -> bool:
        """Nghi ``giay``, tra ve True neu trong luc do tool bao dung.

        Khong dung time.sleep tran: dong tool giua chung thi phai thoat duoc ngay
        chu khong ngoi cho het gio.
        """
        return self._stop.wait(giay)

    def bao_tien_do(self, text: str, *, moi_phan_tram: int = 10,
                    moi_giay: float = 60.0) -> None:
        """Bao TIEN DO tai video len (vd "đang tải video lên X: 46%").

        Ghi vao NHAT KY cua trang + console chu khong chi thanh trang thai: nguoi dung
        mo tab khac la khong thay gi, tuong tool treo (yeu cau 06/10). Co BOP: chi ghi
        khi phan tram nhay >= ``moi_phan_tram`` hoac da qua ``moi_giay`` giay -- khong
        thi mot video nang ghi ca tram dong rac.
        """
        so = -1
        m = re.search(r"(\d{1,3})\s*%", text or "")
        if m:
            so = int(m.group(1))
        gan = getattr(self, "_td_cuoi", (-999, 0.0))
        bay_gio = time.monotonic()
        if so >= 0 and gan[0] >= 0 and so - gan[0] < moi_phan_tram                 and bay_gio - gan[1] < moi_giay and so < 100:
            return
        self._td_cuoi = (so, bay_gio)
        self.note(text, ok=True)
        self._bao_console(text)

    def _ghi_tt(self, acc: str, ma: str, chu: str = "") -> None:
        """Bao TRANG THAI GAN NHAT cua acc ra bang Quan ly acc (neu App da cai hook)."""
        if not acc or self.ghi_trang_thai is None:
            return
        try:
            self.ghi_trang_thai(acc, ma, chu)
        except Exception:  # noqa: BLE001  (ghi trang thai hong khong duoc lam gay viec dang bai)
            pass

    def _bao_console(self, text: str) -> None:
        """In thang ra console: loi nang phai dap vao mat, khong chi nam nhat ky."""
        try:
            print(f"[{self.name}] {text}", flush=True)
        except Exception:
            pass

    def _acc_ok(self, acc: str) -> None:
        """Acc vua dang duoc -> quen cac lan hong truoc cua acc do."""
        if acc and int((self.acc_states.get(acc) or {}).get("loi") or 0):
            self.acc_states[acc] = _acc_state_sach({})
        self._ghi_tt(acc, TT_LIVE, "đăng bài được")

    def _acc_hong(self, acc: str, exc: Exception, nhan: str, ten: str) -> None:
        """MOT acc chiu, khong dang duoc bai nay. Ghi trang thai THEO ACC:

          * checkpoint / dang xuat -> dung RIENG acc do (tt), acc khac van dang;
          * loi thuong -> dem; du ACC_FAIL_LIMIT lan -> "bo" acc do (chi dang acc con lai).
        Trang co dung hay khong do _dung_neu_het_acc quyet (het acc dung duoc moi dung)."""
        loi = str(exc)
        acc_chu = f"acc {acc} " if acc else ""
        self.note(f"{nhan}{acc_chu}đăng {ten} HỎNG — {loi}", ok=False)
        if not acc:
            return
        st = _acc_state_sach(self.acc_states.get(acc) or {})
        st["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if CHECKPOINT_MARK in loi:
            st["tt"], st["ly_do"] = ACC_TT_CHECKPOINT, loi[:200]
            self._ghi_tt(acc, TT_CHECKPOINT, loi[:200])
            bao = (f"ACC {acc} BỊ CHECKPOINT — Facebook giữ acc lại để xác minh. ĐÃ DỪNG acc này; "
                   "các acc khác vẫn đăng. Đăng nhập tay gỡ checkpoint rồi bấm 'Mở lại acc'.")
        elif SPAM_MARK in loi:
            ngay = self.so_ngay_spam()
            den = datetime.now() + timedelta(days=ngay)
            st["tt"], st["ly_do"] = ACC_TT_GIOI_HAN, loi[:200]
            st["den"] = den.strftime("%Y-%m-%d %H:%M:%S")
            self._ghi_tt(acc, TT_HAN_CHE, f"bị chặn vì spam, nghỉ {ngay} ngày — {loi[:120]}")
            bao = (f"ACC {acc} BỊ FACEBOOK CHẶN VÌ SPAM — TẠM DỪNG {ngay} ngày, sẽ đăng lại "
                   f"lúc {den.strftime('%H:%M ngày %d/%m')}. Bài này CHƯA lên, video giữ nguyên.")
        elif GIOI_HAN_MARK in loi:
            den = datetime.now() + timedelta(hours=GIOI_HAN_GIO)
            st["tt"], st["ly_do"] = ACC_TT_GIOI_HAN, loi[:200]
            st["den"] = den.strftime("%Y-%m-%d %H:%M:%S")
            self._ghi_tt(acc, TT_HAN_CHE, f"hết hạn mức đăng, chờ tới "
                         f"{den.strftime('%H:%M %d/%m')} — {loi[:120]}")
            bao = (f"ACC {acc} BỊ GIỚI HẠN ĐĂNG (X: \"You've hit the daily post limit\") — TẠM DỪNG "
                   f"{GIOI_HAN_GIO} giờ, sẽ đăng bài lại lúc {den.strftime('%H:%M ngày %d/%m')}. "
                   "Bài này CHƯA lên, video giữ nguyên.")
        elif LOGOUT_MARK in loi:
            st["tt"], st["ly_do"] = ACC_TT_DANG_XUAT, loi[:200]
            self._ghi_tt(acc, TT_DANG_XUAT, loi[:200])
            bao = (f"ACC {acc} ĐÃ BỊ ĐĂNG XUẤT — cookie không còn dùng được. ĐÃ DỪNG acc này; "
                   "các acc khác vẫn đăng. Đăng nhập lại rồi bấm 'Mở lại acc'.")
        else:
            # Dem theo MOC GIO, khong theo tung bai: mot moc thu 3 bai deu hong thi acc
            # do chi bi tinh MOT lan (3 bai khac nhau hong thuong la loi BAI, khong phai acc).
            da_dem = self.__dict__.setdefault("_acc_da_dem", set())
            if acc in da_dem:
                self.save()
                return
            da_dem.add(acc)
            st["loi"] = int(st.get("loi") or 0) + 1
            if st["loi"] >= self.acc_fail_limit:
                st["tt"], st["ly_do"] = ACC_TT_BO, loi[:200]
                self._ghi_tt(acc, TT_LOI, f"đăng lỗi {st['loi']} lần — {loi[:120]}")
                bao = (f"acc {acc} lỗi {st['loi']} lần — BỎ QUA acc này, chỉ đăng bằng acc còn lại. "
                       "Bấm 'Mở lại acc' khi muốn cho acc này đăng tiếp.")
            else:
                bao = (f"acc {acc} lỗi lần {st['loi']}/{self.acc_fail_limit} — "
                       f"lỗi đủ {self.acc_fail_limit} lần sẽ bỏ qua acc này.")
        self.acc_states[acc] = st
        self.note(bao, ok=False)
        if st["tt"] != ACC_TT_OK:
            self._bao_console(bao)
        self.save()

    def _dung_neu_het_acc(self) -> bool:
        """Het acc dung duoc (tat ca checkpoint / dang xuat / bi bo) -> DUNG trang nay. Tra True neu vua dung."""
        if not self.accounts() or self.accounts_usable() or not self.config.enabled:
            return False
        if self.gioi_han_den() is not None:
            return False                      # chi TAM DUNG toi moc het gioi han, khong tat trang
        tt = {(self.acc_states.get(a) or {}).get("tt") for a in self.accounts()}
        if ACC_TT_BO in tt and not (tt & {ACC_TT_CHECKPOINT, ACC_TT_DANG_XUAT}):
            # Chi la LOI THUONG (khong phai checkpoint/dang xuat) -> KHONG tat trang o day.
            # Trang chi dung khi hong du SLOT_FAIL_LIMIT MOC lien tiep (xem _moc_hong);
            # dau moc sau, acc duoc mo lai de thu tiep (xem dang_mot_moc).
            return False
        self.config.enabled = False
        if tt <= {ACC_TT_CHECKPOINT, ACC_TT_DANG_XUAT}:
            bao = ("ĐÃ DỪNG trang này: TẤT CẢ acc đều bị checkpoint / đăng xuất. Đăng nhập tay gỡ "
                   "checkpoint rồi bật lại (bật lại sẽ tự mở lại các acc).")
        else:
            bao = (f"ĐÃ DỪNG trang này: tất cả acc đều lỗi (hỏng {self.acc_fail_limit} lần hoặc checkpoint). "
                   "Thử ĐĂNG TAY một video: tay đăng ĐƯỢC là lỗi tool (nhắn admin, kèm data/hoso-loi); "
                   "tay cũng KHÔNG được là acc bị Facebook chặn. Bật lại sẽ tự mở lại các acc.")
        self.note(bao, ok=False)
        self._bao_console(bao)
        self.save()
        return True

    def _sau_khi_hong(self, nhan: str, ten: str, exc: Exception) -> None:
        """Xu ly mot LUOT dang hong (moi acc dung duoc deu da thu).

        Loi cua tung ACC (checkpoint / dang xuat / dem hong) da ghi o _acc_hong. O day:
          * trang treo 0% -> dem rieng, du STUCK_LIMIT lan lien tiep la dung han;
          * moi luot hong -> bo qua luot nay cho luot tiep theo; hong du
            SLOT_FAIL_LIMIT luot lien tiep thi tam dung va chi nguoi dung cach
            phan biet: dang tay DUOC la loi tool (nhan admin), dang tay cung
            KHONG duoc la acc bi Facebook chan.
        """
        loi = str(exc)
        self.fail_count += 1
        self.note(f"{nhan}đăng {ten} HỎNG (mọi acc đã thử) — {loi} — {self.tally()}", ok=False)

        if STUCK_MARK in loi:
            self._stuck += 1
            self.note(
                f"Trang bị lỗi, không tải lên được phần trăm nào "
                f"(lần {self._stuck}/{STUCK_LIMIT}). Vui lòng thử up tay một video "
                "để xem trang có vào được không.", ok=False)
            if self._stuck >= STUCK_LIMIT and self.config.enabled:
                self.config.enabled = False
                self.note(
                    f"ĐÃ DỪNG tự động đăng: {STUCK_LIMIT} lần liên tiếp trang lỗi, "
                    "không upload được. Hãy thử up tay rồi bật lại.", ok=False)
        else:
            self._stuck = 0

        # Dem "hong" theo MOC GIO chu khong theo tung bai: mot moc thu 3 bai deu hong
        # moi tinh la MOT moc hong (xem dang_mot_moc / _moc_hong).
        self.save()

#: Ma trang thai acc dung chung voi core.trang_thai (cot "Trạng thái" o bang Quan ly acc).
TT_LIVE, TT_HAN_CHE, TT_CHECKPOINT = "live", "han_che", "checkpoint"
TT_DANG_XUAT, TT_LOI = "dang_xuat", "loi"

#: File liet ke cac cong viec (tab) dang co.
INDEX_NAME = "autoup-jobs.json"
#: So trang chay cung luc mac dinh. Moi trang la mot Firefox nen dung tham qua.
DEFAULT_PARALLEL = 3
#: Rao mac dinh giua cac trang DAT LICH (phut).
CACH_TAB_MAC_DINH = 3
#: Trang dat lich moi: gio bat dau chay + so phut gian cach kieu "cach N phut".
GIO_BAT_DAU_MAC_DINH = "09:00"
DELAY_LICH_MAC_DINH = 30
#: Gio dat lich video mac dinh cua mot trang dat lich moi (gio cua NUOC DO).
GIO_DAT_LICH_MAC_DINH = ("7:00", "9:00", "12:00", "15:00",
                         "18:00", "19:00", "20:00", "21:00")
#: Acc X thuong chi nhan video <= 2 phut 20 giay. Dai hon X bao "Some of your media failed
#: to load" (do that 29/09) -> tool BO QUA video do, chon video ke tiep.
X_VIDEO_TOI_DA_GIAY = 140
#: Tran tren, de khong ai go nham 500 roi treo may.
MAX_PARALLEL = 30
#: Ma gia cua luot "kham sang" trong tap _queued (cung mo Firefox nen tinh vao tran chay cung luc).
KHAM_ID = "__kham__"
#: Ma cua TAB MAC DINH moi loai -- tab dau tien, luon co, khong xoa duoc.
TAB_MAC_DINH = ""
#: Ten tab mac dinh theo loai trang.
TEN_TAB_MAC_DINH = {"page": "Công khai", "lich": "Đặt lịch", "group": "Nhóm",
                    "canhan": "Trang cá nhân"}


def mac_dinh_lich(c: "AutoUpConfig") -> None:
    """Mac dinh trang dat lich: bat dau 9h, chay kieu "cach N phut" = 30 phut, va dien san
    danh sach gio dat lich video (nguoi dung chot 2026-09-24)."""
    c.gio_bat_dau = GIO_BAT_DAU_MAC_DINH
    c.schedule_mode = "delay"
    c.delay_minutes = DELAY_LICH_MAC_DINH
    c.khung_lich = [{"chay": "", "dang": g} for g in GIO_DAT_LICH_MAC_DINH]


def khoa_nhom(kind: str, tab_id: str) -> str:
    """Khoa luu danh sach nhom: nhom RIENG tung tab (nguoi dung chot 01/10)."""
    return f"{kind}|{tab_id or TAB_MAC_DINH}"


def _clamp_parallel(value) -> int:
    """Gioi han so trang chay cung luc ve khoang cho phep."""
    try:
        so = int(value)
    except (TypeError, ValueError):
        return DEFAULT_PARALLEL
    return max(1, min(MAX_PARALLEL, so))


class AutoUpManager:
    """Nhieu cong viec dang bai cung luc -- moi tab trong giao dien la mot cai.

    Vi sao mot vong lap chung chu khong moi cong viec mot luong: cac cong viec
    deu mo trinh duyet, chay chong nhau la tranh nhau profile va tranh nhau man
    hinh. Vong lap nay chay tuan tu, cong viec nao den han thi lam, xong moi sang
    cong viec khac.

    Moi cong viec luu ra mot file rieng (``autoup-<id>.json``); file dau tien giu
    ten cu ``autoup.json`` de ban da chay tu truoc mo len khong mat gi.
    """

    def __init__(self, data_dir: str, log: Optional[Callable[[str], None]] = None,
                 platform: str = "fb"):
        self.data_dir = data_dir
        #: Nen tang cua MOI job trong manager nay ("fb" | "x").
        self.platform = platform or "fb"
        self.index_path = os.path.join(data_dir, INDEX_NAME)
        self._log = log or (lambda _m: None)
        self.jobs: list = []
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._pool = None
        self._guard = threading.Lock()
        #: App cai vao: ghi_trang_thai(acc_id, ma, chu) -> cot "Trạng thái" o bang Quan ly acc
        #: cua DUNG nen tang (fb/x/yt). _wire truyen tiep cho tung job.
        self.ghi_trang_thai: Optional[Callable[[str, str, str], None]] = None
        self._queued: set = set()       # da giao cho tho, chua chac da chay
        self._running: set = set()       # dang chay THAT su
        self._acc_locks: dict = {}
        self._claimed: dict = {}        # dau vet video -> cong viec dang giu
        #: So trang chay cung luc. Nhieu qua thi may khong ganh noi tung ay Firefox.
        self.max_parallel: int = DEFAULT_PARALLEL
        #: RAO giua cac trang DAT LICH: trang nay chay xong phai cach ngan nay phut
        #: moi toi trang ke. Chong ca dan acc cung nhay vao luc mo tool (hai trang
        #: dat cung "Gio bat dau chay" thi van bi giai ra).
        self.cach_tab_phut: int = CACH_TAB_MAC_DINH
        self._lich_chay_cuoi: str = ""      # luc trang lich gan nhat THAT SU bat dau dang
        self._lich_lan_giao: dict = {}      # job_id -> luc giao gan nhat (xoay vong)
        #: App cai vao: nhan mot cong viec, tra ve ham dang cho cong viec do.
        self.make_uploader: Optional[Callable] = None
        #: App cai vao: kham composer bang acc cua mot cong viec, khong dang gi.
        #: Nhan mot cong viec, tra ve (ok, chi_tiet).
        self.canary: Optional[Callable] = None
        #: Ngay da kham gan nhat ("YYYY-MM-DD") -- moi ngay chi kham mot lan.
        self.canary_day: str = ""
        #: Cac tab NGUOI DUNG TU TAO: [{"id","ten","kind"}]. Tab mac dinh (id rong)
        #: khong nam trong day -- no luon co, do ``cac_tab`` ghep vao dau danh sach.
        self.tabs: list = []
        #: Danh sach nhom theo tung tab: {"<kind>|<tab_id>": ["Nhom A", ...]}. Luu rieng
        #: chu khong suy tu job: tao nhom RONG xong tat tool thi nhom van con.
        self.nhom_ds: dict = {}
        #: Cau CTA + tag @followers theo NHOM trang: {"<kind>|<tab_id>|<nhom>": lam_sach_cta(...)}.
        #: Nhom "" = cac trang chua phan nhom (cung co CTA rieng).
        self.cta_nhom: dict = {}
        #: Hang cho comment link duoi bai -- CHI Facebook (X/YouTube khong co). App goi
        #: bat_comment(lay_acc) de bo comment chay nen cung vong doi voi manager.
        self.cho_comment = None
        if self.platform == "fb":
            from core import cho_comment as _cc
            self.cho_comment = _cc.HangCho(os.path.join(data_dir, "cho_comment.json"))
        self.bo_comment = None
        self.load()

    # ---- danh sach cong viec ----------------------------------------
    def job_file(self, job_id: str) -> str:
        # Cong viec dau tien dung dung ten file cu, de ban cu mo len van chay.
        if job_id == "1":
            return os.path.join(self.data_dir, STATE_NAME)
        return os.path.join(self.data_dir, f"autoup-{job_id}.json")

    def load(self) -> None:
        try:
            with open(self.index_path, encoding="utf-8") as fh:
                muc = json.load(fh)
        except (OSError, ValueError):
            muc = None                      # chua co file -> ban cu, se chuyen doi

        if isinstance(muc, dict):
            self.max_parallel = _clamp_parallel(muc.get("max_parallel"))
            try:
                self.cach_tab_phut = max(0, int(muc.get("cach_tab_phut",
                                                        CACH_TAB_MAC_DINH)))
            except (TypeError, ValueError):
                self.cach_tab_phut = CACH_TAB_MAC_DINH
            self.canary_day = str(muc.get("canary_day") or "")
            self.tabs = [{"id": str(t.get("id") or ""), "ten": str(t.get("ten") or ""),
                          "kind": loai_trang(t.get("kind"))}
                         for t in (muc.get("tabs") or [])
                         if isinstance(t, dict) and t.get("id")]
            self.nhom_ds = {}
            for k, v in (muc.get("nhom") or {}).items():
                loai, _, tab = str(k).partition("|")
                ds = self.nhom_ds.setdefault(f"{loai_trang(loai)}|{tab}", [])
                ds += [x for x in map(str, v or []) if x.strip() and x not in ds]
            self.cta_nhom = {str(k): lam_sach_cta(v) for k, v in (muc.get("cta_nhom") or {}).items()
                             if isinstance(v, dict)}
            muc = muc.get("jobs") or []
        if muc is None:
            # Chua co file danh sach: ban cu chi co mot cong viec trong autoup.json.
            muc = [{"id": "1", "name": "Trang 1"}]

        self.jobs = []
        for item in muc:
            ma = str(item.get("id") or "")
            if not ma:
                continue
            ten = str(item.get("name") or f"Trang {ma}")
            job = AutoUploader(self.data_dir, log=self._log, job_id=ma,
                               name=ten, path=self.job_file(ma),
                               platform=self.platform)
            # load() trong AutoUploader lay ten tu file cong viec; danh sach moi
            # la cai dung, nen dat lai sau khi doc file.
            job.name = ten
            self.jobs.append(job)
        self._wire()

    def save_index(self) -> None:
        os.makedirs(self.data_dir, exist_ok=True)
        data = {
            "max_parallel": self.max_parallel,
            "cach_tab_phut": self.cach_tab_phut,
            "canary_day": self.canary_day,
            "tabs": [dict(t) for t in self.tabs],
            "nhom": {k: list(v) for k, v in self.nhom_ds.items() if v},
            "cta_nhom": {k: dict(v) for k, v in self.cta_nhom.items()},
            "jobs": [{"id": j.job_id, "name": j.name} for j in self.jobs],
        }
        tmp = self.index_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.index_path)

    def _wire(self) -> None:
        for job in self.jobs:
            job.claim_check = (lambda key, j=job: self.try_claim(j, key))
            job.unclaim = (lambda key, j=job: self.release_key(j, key))
            job.acc_lock = self._acc_lock          # acc du phong cung duoc khoa
            job.bao_bat_dau_lich = self._lich_bat_rao
            # Manager nay co vong lap rieng va tu giao viec (khoa acc + tran chay cung
            # luc + rao lich) -> job khong tu mo luong tick rieng khi nguoi dung bat lai.
            job.co_vong_lap_ngoai = True
            job.ghi_trang_thai = self.ghi_trang_thai
            job.cho_comment = self.cho_comment
            job.lay_cta = (lambda j=job: self.cta_cua(j))
        if self.make_uploader is None:
            return
        for job in self.jobs:
            job.uploader = self.make_uploader(job)

    def _same_folder(self, job) -> list:
        """Cac cong viec KHAC dung chung thu muc voi cong viec nay."""
        thu_muc = os.path.normcase(os.path.abspath(job.config.folder or ""))
        if not thu_muc:
            return []
        ra = []
        for khac in self.jobs:
            if khac is job or not khac.config.folder:
                continue
            if os.path.normcase(os.path.abspath(khac.config.folder)) == thu_muc:
                ra.append(khac)
        return ra

    def try_claim(self, job, key: str) -> bool:
        """Xin giu mot video. True neu duoc. Kiem va giu trong CUNG mot nhip khoa.

        Hai tab tro vao cung mot thu muc la chuyen binh thuong (chia video cho hai
        fanpage). Khong giu cho thi ca hai deu lay video dau danh sach -> mot video
        len hai fanpage.
        """
        with self._guard:
            chu = self._claimed.get(key)
            if chu is not None and chu != job.job_id:
                return False
            for khac in self._same_folder(job):
                if key in khac._posted:
                    return False               # cung thu muc, no dang roi
            self._claimed[key] = job.job_id
            return True

    def release_key(self, job, key: str) -> None:
        with self._guard:
            if self._claimed.get(key) == job.job_id:
                del self._claimed[key]

    def _release(self, job) -> None:
        with self._guard:
            for k in [k for k, chu in self._claimed.items() if chu == job.job_id]:
                del self._claimed[k]

    def set_parallel(self, value: int) -> int:
        """Doi so trang chay cung luc. Ap dung NGAY cho lan giao viec ke tiep.

        KHONG tao pool moi: truoc day tao pool moi trong khi pool cu con chay not viec + hang
        cho -> dat 3 ma mo 5 Firefox (loi that 29/09). Gio tran do _phat_viec dem (_queued),
        pool tao mot lan du MAX_PARALLEL cho.
        """
        self.max_parallel = _clamp_parallel(value)
        self.save_index()
        return self.max_parallel

    def _con_cho(self) -> bool:
        """Con cho giao them trang khong (goi trong self._guard). Dem CA trang dang chay lan dang
        doi khoa acc -- moi trang da giao la mot Firefox sap/dang mo."""
        return len(self._queued) < max(1, int(self.max_parallel or 1))

    def set_uploader_factory(self, factory: Callable) -> None:
        self.make_uploader = factory
        self._wire()

    def get(self, job_id: str) -> Optional[AutoUploader]:
        for job in self.jobs:
            if job.job_id == job_id:
                return job
        return None

    def by_kind(self, kind: str, tab_id=None) -> list:
        """Cac trang thuoc mot loai: "page" (fanpage), "group" (nhom) hay "lich" (dat lich).

        ``tab_id=None`` -> HET cac tab cua loai do (vong lap dang bai dung cai nay, khong
        quan tam trang nam tab nao). Truyen tab_id -> chi cac trang trong dung tab do.
        """
        ds = [j for j in self.jobs if j.config.target_kind == kind]
        if tab_id is None:
            return ds
        return [j for j in ds if self.tab_cua(j) == (tab_id or TAB_MAC_DINH)]

    # ---- tab con (nguoi dung tu tao them) ----------------------------
    def cac_tab(self, kind: str) -> list:
        """[{"id","ten","kind"}] cua mot loai -- TAB MAC DINH luon dung dau, khong xoa duoc."""
        dau = {"id": TAB_MAC_DINH, "ten": TEN_TAB_MAC_DINH.get(kind, "Mặc định"), "kind": kind}
        return [dau] + [dict(t) for t in self.tabs if t.get("kind") == kind]

    def co_tab(self, tab_id: str, kind: str = "") -> bool:
        if not tab_id:
            return True                       # tab mac dinh luon co
        return any(t["id"] == tab_id and (not kind or t.get("kind") == kind)
                   for t in self.tabs)

    def tab_cua(self, job) -> str:
        """Tab that su cua mot trang. Tab da bi xoa -> ve TAB MAC DINH (khong mat trang)."""
        ma = str(getattr(job.config, "tab_id", "") or "")
        if ma and self.co_tab(ma, job.config.target_kind):
            return ma
        return TAB_MAC_DINH

    def them_tab(self, kind: str, ten: str) -> dict:
        """Them mot tab con moi (rong). Tra ve tab vua tao."""
        so = 1
        dang_co = {t["id"] for t in self.tabs}
        while f"t{so}" in dang_co:
            so += 1
        tab = {"id": f"t{so}", "ten": (ten or "").strip() or f"Tab {so}", "kind": kind}
        self.tabs.append(tab)
        self.save_index()
        return dict(tab)

    def doi_ten_tab(self, tab_id: str, ten: str) -> bool:
        ten = (ten or "").strip()
        if not tab_id or not ten:
            return False                      # tab mac dinh khong doi ten duoc
        for t in self.tabs:
            if t["id"] == tab_id:
                t["ten"] = ten
                self.save_index()
                return True
        return False

    def xoa_tab(self, tab_id: str) -> int:
        """Xoa tab, CHUYEN cac trang trong do ve tab mac dinh (nguoi dung chot 01/10).

        Tra ve so trang da chuyen. Tab mac dinh khong xoa duoc -> tra -1.
        """
        if not tab_id or not self.co_tab(tab_id):
            return -1
        kind = next((t.get("kind") for t in self.tabs if t["id"] == tab_id), "")
        chuyen = 0
        for job in self.jobs:
            if str(getattr(job.config, "tab_id", "") or "") == tab_id:
                job.config.tab_id = TAB_MAC_DINH
                job.config.nhom = ""          # nhom thuoc ve tab cu -> bo
                job.save()
                chuyen += 1
        self.tabs = [t for t in self.tabs if t["id"] != tab_id]
        self.nhom_ds.pop(khoa_nhom(kind, tab_id), None)
        self.save_index()
        return chuyen

    def dat_tab(self, job_id: str, tab_id: str) -> bool:
        """Chuyen mot trang sang tab khac (cung loai). Nhom cu khong con nghia -> bo."""
        job = self.get(job_id)
        if job is None or not self.co_tab(tab_id, job.config.target_kind):
            return False
        if self.tab_cua(job) == (tab_id or TAB_MAC_DINH):
            return False
        job.config.tab_id = tab_id or TAB_MAC_DINH
        job.config.nhom = ""
        job.save()
        return True

    # ---- chuyen trang giua Cong khai va Dat lich ---------------------
    def doi_loai(self, job_id: str, kind: str, tab_id: str = TAB_MAC_DINH,
                 chep: bool = False) -> str:
        """Chuyen (``chep`` = tao ban sao) mot trang giua "page" va "lich". "" = xong, khac = ly do.

        Giu acc, fanpage, thu muc video, cach dang, so bai da dang. TAT tu dong dang: hai loai
        dung gio khac nhau, nguoi dung phai xem lai gio roi moi bat.
        """
        job = self.get(job_id)
        if job is None:
            return "trang không còn trong danh sách"
        if {job.config.target_kind, kind} != {"page", "lich"} or not self.co_tab(tab_id, kind):
            return "chỉ chuyển được giữa Công khai và Đặt lịch"
        if chep:
            moi = self.add(job.name, kind=kind)
            moi.config = AutoUpConfig.from_dict(job.config.to_dict())
            self._sang_loai(moi.config, kind, tab_id)
            moi.save()
            return ""
        with self._guard:              # vong lap giao viec cung xet trong khoa nay
            # Dang dang do ma doi loai thi bai dang HEN GIO se bi dang NGAY.
            if job.busy or job._acc_dang or job_id in self._queued:
                return "đang đăng bài hoặc đang chờ tới lượt"
            tu = job.config.target_kind
            self._sang_loai(job.config, kind, tab_id)
        job.stop()
        job._lich_chay, job._lich_ngay_lech, job._slot_fails = None, 0, 0
        job.note(f"Chuyển từ {TEN_TAB_MAC_DINH[tu]} sang {TEN_TAB_MAC_DINH[kind]} — tự động đăng "
                 "đang tắt, xem lại giờ đăng rồi hãy bật.")
        job.save()
        return ""

    @staticmethod
    def _sang_loai(c: "AutoUpConfig", kind: str, tab_id: str) -> None:
        c.enabled = False
        c.target_kind, c.tab_id, c.nhom = kind, tab_id or TAB_MAC_DINH, ""
        if kind == "page":
            # Trang lich hay chay kieu "cach N phut": giu nguyen thi bat Cong khai la dang LIEN.
            c.schedule_mode = "list"
        elif not c.khung_lich:
            mac_dinh_lich(c)
        else:                          # truoc do da tung la trang dat lich
            c.schedule_mode = "list" if any(k.get("chay") for k in c.khung_lich) else "delay"

    # ---- nhom trang trong MOT tab ------------------------------------
    def cac_nhom(self, kind: str, tab_id: str = TAB_MAC_DINH) -> list:
        """Ten cac nhom cua mot tab, theo thu tu nguoi dung tao.

        Ghep them nhom chi con thay tren trang (file danh sach hong / sua tay) de
        khong co trang nao bi "mat tich" trong giao dien.
        """
        ds = list(self.nhom_ds.get(khoa_nhom(kind, tab_id)) or [])
        for job in self.by_kind(kind, tab_id):
            ten = str(getattr(job.config, "nhom", "") or "").strip()
            if ten and ten not in ds:
                ds.append(ten)
        return ds

    def them_nhom(self, kind: str, tab_id: str, ten: str) -> bool:
        ten = (ten or "").strip()
        if not ten:
            return False
        khoa = khoa_nhom(kind, tab_id)
        ds = list(self.nhom_ds.get(khoa) or [])
        if ten in ds:
            return False
        ds.append(ten)
        self.nhom_ds[khoa] = ds
        self.save_index()
        return True

    def doi_ten_nhom(self, kind: str, tab_id: str, cu: str, moi: str) -> bool:
        moi = (moi or "").strip()
        if not cu or not moi or moi == cu:
            return False
        khoa = khoa_nhom(kind, tab_id)
        ds = [moi if x == cu else x for x in self.cac_nhom(kind, tab_id)]
        self.nhom_ds[khoa] = list(dict.fromkeys(ds))
        cta = self.cta_nhom.pop(f"{khoa}|{cu}", None)
        if cta is not None:
            self.cta_nhom.setdefault(f"{khoa}|{moi}", cta)   # gop vao nhom da co: giu CTA cua no
        for job in self.by_kind(kind, tab_id):
            if str(getattr(job.config, "nhom", "") or "") == cu:
                job.config.nhom = moi
                job.save()
        self.save_index()
        return True

    def xoa_nhom(self, kind: str, tab_id: str, ten: str) -> int:
        """Bo mot nhom; cac trang trong nhom do ve "chua phan nhom" (KHONG xoa trang)."""
        khoa = khoa_nhom(kind, tab_id)
        self.nhom_ds[khoa] = [x for x in self.cac_nhom(kind, tab_id) if x != ten]
        if ten:
            self.cta_nhom.pop(f"{khoa}|{ten}", None)
        so = 0
        for job in self.by_kind(kind, tab_id):
            if str(getattr(job.config, "nhom", "") or "") == ten:
                job.config.nhom = ""
                job.save()
                so += 1
        self.save_index()
        return so

    def khoa_cta(self, job) -> str:
        return f"{khoa_nhom(job.config.target_kind, self.tab_cua(job))}|" \
               f"{str(getattr(job.config, 'nhom', '') or '').strip()}"

    def cta_cua(self, job) -> dict:
        """Cau CTA + tag cua NHOM chua trang (ban sao). Nhom chua dat -> CTA_MAC_DINH."""
        return dict(self.cta_nhom.get(self.khoa_cta(job)) or CTA_MAC_DINH)

    def dat_cta(self, job, cai) -> None:
        """Luu CTA cho CA NHOM chua trang: moi trang trong nhom dung chung."""
        self.cta_nhom[self.khoa_cta(job)] = lam_sach_cta(cai)
        self.save_index()

    def dat_nhom(self, job_id: str, ten: str) -> bool:
        """Dua mot trang vao nhom (ten rong = bo khoi nhom). Nhom chua co thi tu tao."""
        job = self.get(job_id)
        if job is None:
            return False
        ten = (ten or "").strip()
        if str(getattr(job.config, "nhom", "") or "") == ten:
            return False
        if ten:
            self.them_nhom(job.config.target_kind, self.tab_cua(job), ten)
        job.config.nhom = ten
        job.save()
        return True

    def add(self, name: str = "", kind: str = "page") -> AutoUploader:
        """Them mot trang moi. Ten trong thi tu dat theo so thu tu."""
        so = 1
        dang_co = {j.job_id for j in self.jobs}
        while str(so) in dang_co:
            so += 1
        ma = str(so)
        job = AutoUploader(self.data_dir, log=self._log, job_id=ma,
                           name=(name or f"Trang {ma}"), path=self.job_file(ma),
                           platform=self.platform)
        job.config.target_kind = kind if kind in ("group", "lich") + KIND_TRUC_TIEP else "page"
        if job.config.is_lich:
            mac_dinh_lich(job.config)
        self.jobs.append(job)
        job.save()
        self.save_index()
        self._wire()
        return job

    def remove(self, job_id: str) -> bool:
        """Bo mot trang. Xoa het cung duoc -- hai tab co danh sach rieng, ep phai
        con mot trang o tab nay la vo ly khi tab kia dang co day."""
        job = self.get(job_id)
        if job is None:
            return False
        self.jobs = [j for j in self.jobs if j.job_id != job_id]
        try:
            os.remove(job.path)
        except OSError:
            pass
        self.save_index()
        return True

    def rename(self, job_id: str, name: str) -> bool:
        job = self.get(job_id)
        if job is None or not name.strip():
            return False
        job.name = name.strip()
        job.save()
        self.save_index()
        return True

    # ---- vong lap ----------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        for job in self.jobs:
            job._stop.clear()
            # Mo tool giua ngay: cac moc da qua coi nhu xong, khong don bai cu.
            try:
                job.skip_past()
                # Kieu "delay": MO TOOL thi DEM NGUOC lai tu dau, KHONG dang ngay.
                job.begin_delay_countdown()
            except Exception:
                pass
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        if self.bo_comment is not None:
            self.bo_comment.start()

    def bat_comment(self, lay_acc: Callable, manager, truoc_khi_mo: Optional[Callable] = None) -> None:
        """Cai bo comment link bang TRINH DUYET cua acc (qua proxy acc, dung ten Page).

        ``lay_acc(acc_id)`` -> Account hoac None. Dung CHUNG khoa acc voi luot dang: khong bao gio
        mo 2 trinh duyet cua mot acc cung luc."""
        from core import cho_comment as _cc
        if self.cho_comment is None or self.bo_comment is not None:
            return
        mang = _cc.MangTrinhDuyet(manager, lay_acc, khoa_acc=self._acc_lock,
                                  truoc_khi_mo=truoc_khi_mo)
        self.bo_comment = _cc.BoComment(self.cho_comment, mang, bao=self._bao_comment, log=self._log)

    def _bao_comment(self, job_id, chu: str, ok: bool) -> None:
        job = self.get(str(job_id or ""))
        if job is None:
            self._log(chu)
            return
        # KHONG job.save() o day: save() khong co khoa, luong dang bai cua job co the dang ghi
        # cung file. Dong nhat ky hien ngay tren giao dien va duoc luu o lan job luu ke tiep;
        # trang thai comment da nam trong cho_comment.json.
        job.note(chu, ok=ok)

    def stop(self) -> None:
        self._stop.set()
        if self.bo_comment is not None:
            self.bo_comment.stop()
        # Bao cho tung cong viec biet: cai nao dang nghi giua hai lan thu lai thi
        # thoat ngay, khong ngoi cho het gio.
        for job in self.jobs:
            job._stop.set()

    @property
    def busy(self) -> bool:
        return any(j.busy for j in self.jobs)

    def _loop(self) -> None:
        """Chon cac cong viec den han roi giao cho tho lam, toi da N cai cung luc.

        Hai thu phai chan bang duoc:

        * HAI CONG VIEC DUNG CHUNG MOT ACC. Lenh dang bai nam trong thu muc
          profile cua acc (qlfp-upload.json), hai cong viec cung acc chay mot luc
          se de len lenh cua nhau -- video cua trang nay bay sang trang kia. Nen
          moi acc mot o khoa, cung acc thi phai xep hang.
        * MOT CONG VIEC bi giao hai lan. Giu danh sach dang chay va bo qua nhung
          cai da o trong do.
        """
        while not self._stop.wait(5):
            try:
                self._phat_viec()
            except Exception as exc:
                self._log(f"Lỗi vòng lặp: {exc}")

    def _phat_viec(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        if self._pool is None:
            # Du MAX_PARALLEL tho: so trang chay THAT do _con_cho() chot, khong do co pool.
            self._pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL,
                                            thread_name_prefix="autoup")
        if self.canary_due():
            with self._guard:
                duoc = self._con_cho()
                if duoc:
                    self._queued.add(KHAM_ID)        # kham cung mo mot Firefox -> tinh vao tran
            if duoc:
                # Danh dau TRUOC khi chay: kham hong cung khong duoc kham lai lien tuc.
                self.canary_day = datetime.now().strftime("%Y-%m-%d")
                self.save_index()
                self._pool.submit(self._kham)
        # Trang dat lich XOAY VONG: trang vua duoc giao xep xuong cuoi. Khong thi
        # trang dung dau ma khong co viec (thu muc rong) lan nao cung duoc hoi
        # truoc, trang sau khong bao gio toi luot (loi that 28/09).
        thu_tu = sorted(self.jobs, key=lambda j: self._lich_lan_giao.get(j.job_id, "")
                        if j.config.is_lich else "")
        da_giao_lich = False
        for job in thu_tu:
            if self._stop.is_set():
                return
            with self._guard:
                if job.job_id in self._queued:
                    continue
                # TRAN CUNG "Chay cung luc": du so trang da giao thi thoi, cho luot sau.
                if not self._con_cho():
                    return
                if job.config.is_lich:
                    # Moi nhip chi giao MOT trang dat lich; RAO kiem TRUOC is_due().
                    if da_giao_lich or self._lich_bi_rao(job):
                        continue
                if not job.is_due():
                    continue
                if job.config.is_lich:
                    # KHONG bat rao o day: giao roi chua chac co viec (thu muc rong ->
                    # khong mo trinh duyet). Rao bat khi trang THAT SU bat dau dang
                    # (_lich_bat_rao) -- truoc day trang rong chiem rao, bo doi trang khac.
                    da_giao_lich = True
                    self._lich_lan_giao[job.job_id] = datetime.now().strftime(
                        "%Y-%m-%d %H:%M:%S.%f")
                self._queued.add(job.job_id)
            self._pool.submit(self._lam, job)

    def _lich_bat_rao(self) -> None:
        """Mot trang dat lich vua THAT SU bat dau dang -> cac trang khac cho du rao."""
        with self._guard:
            self._lich_chay_cuoi = datetime.now().strftime(AutoUploader.STAMP)

    def _lich_bi_rao(self, job, now: Optional[datetime] = None) -> bool:
        """Trang DAT LICH nay con phai cho cho du ``cach_tab_phut`` khong.

        Muc dich: bat tool len mot phat ca chuc trang cung den han -> chuc Firefox
        mo mot luc. Rao lai thi cac trang giai deu ra, moi trang cach nhau ngan ay
        phut (ke ca khi hai trang dat cung mot "Gio bat dau chay").
        """
        if not job.config.is_lich or self.cach_tab_phut <= 0:
            return False
        if not self._lich_chay_cuoi:
            return False
        try:
            truoc = datetime.strptime(self._lich_chay_cuoi, AutoUploader.STAMP)
        except ValueError:
            return False
        return (now or datetime.now()) < truoc + timedelta(minutes=self.cach_tab_phut)

    def rao_con_giay(self, now: Optional[datetime] = None) -> int:
        """Con bao nhieu giay nua moi het rao giua cac trang (0 = chay duoc ngay)."""
        if self.cach_tab_phut <= 0 or not self._lich_chay_cuoi:
            return 0
        try:
            truoc = datetime.strptime(self._lich_chay_cuoi, AutoUploader.STAMP)
        except ValueError:
            return 0
        con = (truoc + timedelta(minutes=self.cach_tab_phut)
               - (now or datetime.now())).total_seconds()
        return max(0, int(con))

    def canary_due(self, now: Optional[datetime] = None) -> bool:
        """Hom nay da den luc kham trang buoi sang chua.

        Kham TRUOC moc dang som nhat CANARY_AHEAD phut: Facebook doi giao dien
        thi biet tu som, truoc khi hang chuc trang cung hong vao moc dau tien.
        Tool mo muon hon gio do thi kham ngay nhip dau. Moi ngay mot lan.
        """
        if self.canary is None:
            return False
        now = now or datetime.now()
        if self.canary_day == now.strftime("%Y-%m-%d"):
            return False
        bat = [j for j in self.jobs if j.config.enabled]
        if not bat:
            return False
        moc = [min(j.config.times) for j in bat
               if j.config.schedule_mode != "delay" and j.config.times]
        if not moc:
            return True                  # toan kieu "delay": kham ngay nhip dau
        try:
            gio, phut = min(moc).split(":")
            hen = now.replace(hour=int(gio), minute=int(phut), second=0,
                              microsecond=0) - timedelta(minutes=CANARY_AHEAD)
        except ValueError:
            return True
        return now >= hen

    def _kham(self) -> None:
        """Kham trang buoi sang bang MOT acc: mo composer, khong dang gi ca."""
        try:
            self._kham_that()
        finally:
            with self._guard:
                self._queued.discard(KHAM_ID)

    def _kham_that(self) -> None:
        job = next((j for j in self.jobs
                    if j.config.enabled and j.config.target_kind in ("page", "lich")
                    and not j.config.is_truc_tiep      # kham bang Business Suite
                    and j.accounts()), None)
        if job is None or self.canary is None:
            return
        try:
            with self._acc_lock(job.pick_account()):
                if self._stop.is_set():
                    return
                ok, chi_tiet = self.canary(job)
        except Exception as exc:
            ok, chi_tiet = False, str(exc)
        if ok:
            job.note(f"Khám sáng: composer bình thường ({chi_tiet}).", ok=True)
        else:
            bao = ("KHÁM SÁNG THẤY KHÁC LẠ — Facebook có thể vừa đổi giao diện: "
                   f"{chi_tiet}. Các mốc đăng hôm nay có thể hỏng; xem data/hoso-loi.")
            job.note(bao, ok=False)
            job._bao_console(bao)

    def _acc_lock(self, account_id: str) -> threading.Lock:
        """O khoa rieng cho tung acc. Acc rong cung co khoa rieng cua no."""
        key = account_id or "(chưa chọn acc)"
        with self._guard:
            khoa = self._acc_locks.get(key)
            if khoa is None:
                khoa = threading.Lock()
                self._acc_locks[key] = khoa
            return khoa

    def _lam(self, job) -> None:
        """Chay mot cong viec. Cung acc thi xep hang, khac acc thi chay song song.

        Acc khoa la acc LUOT NAY (job.pick_account) chu khong phai acc dau danh
        sach -- co the la acc2 khi dang luan phien. pick_account khong doi giua
        luot nen khoa dung acc ma buoc dang sap dung.
        """
        try:
            with self._acc_lock(job.pick_account()):
                if self._stop.is_set():
                    return
                with self._guard:
                    self._running.add(job.job_id)
                try:
                    job.tick()
                finally:
                    with self._guard:
                        self._running.discard(job.job_id)
        except Exception as exc:
            try:
                job.note(f"Lỗi khi chạy: {exc}", ok=False)
            except Exception:
                pass
        finally:
            self._release(job)
            with self._guard:
                self._queued.discard(job.job_id)
                self._running.discard(job.job_id)

    @property
    def running_ids(self) -> set:
        """Cac trang dang CHAY that su -- khong tinh cai dang xep hang."""
        with self._guard:
            return set(self._running)

    @property
    def waiting_ids(self) -> set:
        """Cac trang da den han, da nhan cho, nhung con doi den luot."""
        with self._guard:
            return set(self._queued) - set(self._running) - {KHAM_ID}
