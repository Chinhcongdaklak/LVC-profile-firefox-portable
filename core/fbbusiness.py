"""Dang video len fanpage bang cach dieu khien business.facebook.com.

Ba manh ghep, moi manh giai quyet mot thu JavaScript hoac Python don le khong
lam duoc:

  * ``core/assets/fbupload_agent.js`` chay TRONG trang, tim o chon file va bam
    vao no, roi dien mo ta. Duoc nap bang process script -- khong dung
    ``Cu.Sandbox`` vi kieu do da lam crash tab truoc day.
  * ``core/winfile.py`` go duong dan vao hop thoai "Open" cua Windows. Trang web
    khong voi toi hop thoai cua he dieu hanh duoc, chi con cach dieu khien tu
    ngoai.
  * File nay dieu phoi: dat lenh, mo trinh duyet, cho hop thoai, doi ket qua.

Trao doi voi agent qua ba file trong thu muc profile:
    qlfp-upload.json          tool ghi   -> lenh
    qlfp-upload-result.json   agent ghi  -> tien do / ket qua
    qlfp-upload-dump.json     agent ghi  -> ban do cac nut tren trang
"""

from __future__ import annotations

import json
import os
import time
from typing import Callable, Optional

from . import procutil, winfile  # noqa: F401

CMD_NAME = "qlfp-upload.json"
RESULT_NAME = "qlfp-upload-result.json"
DUMP_NAME = "qlfp-upload-dump.json"


class BusinessError(Exception):
    """Khong dang duoc qua Business Suite."""


class BusinessStuck(BusinessError):
    """Trang mo len nhung khong tai len duoc phan tram nao -- coi nhu trang hong."""


def _path(profile_dir: str, name: str) -> str:
    return os.path.join(profile_dir, name)


def clear(profile_dir: str) -> None:
    """Xoa lenh va ket qua cu. Phai goi TRUOC khi mo trinh duyet."""
    for name in (CMD_NAME, RESULT_NAME, DUMP_NAME):
        try:
            os.remove(_path(profile_dir, name))
        except OSError:
            pass


def put_command(profile_dir: str, **command) -> None:
    os.makedirs(profile_dir, exist_ok=True)
    with open(_path(profile_dir, CMD_NAME), "w", encoding="utf-8") as fh:
        json.dump(command, fh, ensure_ascii=False)


def read_result(profile_dir: str) -> Optional[dict]:
    try:
        with open(_path(profile_dir, RESULT_NAME), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def read_dump(profile_dir: str) -> Optional[dict]:
    try:
        with open(_path(profile_dir, DUMP_NAME), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


#: Giao dien Facebook dang o thu tieng KHAC vi/en -> cac buoc dang bai do sai nut.
#: Nguoi goi bat dau hieu nay de doi ngon ngu roi dang lai (nhu reauth khi logout).
LANG_MARK = "NGÔN NGỮ LẠ"
LANG_STATE = "lang-unsupported"


#: Trinh duyet da bi dong/chet giua chung (nguoi dung tat, Not Responding, crash).
BROWSER_GONE = "browser-gone"


def app_dir_cua(manager, account) -> str:
    """Thu muc app cua acc, "" neu manager khong co (manager gia trong thuoc).

    Tra "" thi phan canh tien trinh tu tat -- khong duoc lam vo nguoi goi.
    """
    try:
        return manager.app_dir(account) or ""
    except Exception:  # noqa: BLE001
        return ""


def wait_state(profile_dir: str, states, timeout: float = 90.0,
               app_dir: str = "") -> Optional[dict]:
    """Doi agent bao mot trong cac trang thai ``states``. None neu het gio.

    Co ``app_dir`` thi con canh TIEN TRINH FIREFOX cua profile do: da thay no
    chay roi ma sau do BIEN MAT (nguoi dung tat, Not Responding bi kill, crash)
    thi tra ve ngay BROWSER_GONE -- khong ngoi cho het timeout.

    Truoc day khong canh: tat Firefox luc dang video la tool treo "dang dang"
    them 15 phut (timeout mac dinh) roi moi bao "trang khong phan hoi".
    """
    muon = set(states)
    deadline = time.time() + timeout
    canh_ff = procutil.CanhTrinhDuyet(app_dir)
    ke_tiep = 0.0
    while time.time() < deadline:
        ket_qua = read_result(profile_dir)
        if ket_qua and ket_qua.get("state") in muon:
            return ket_qua
        # Quet tien trinh kha nang -> 3 giay mot lan la du nhay (procutil cache 1.5s).
        if app_dir and time.time() >= ke_tiep:
            ke_tiep = time.time() + 3.0
            if canh_ff.da_dong():
                return {"state": BROWSER_GONE,
                        "detail": "trình duyệt đã đóng giữa chừng "
                                  "(bị tắt tay, Not Responding, hoặc tự thoát)"}
        time.sleep(0.4)
    return None


#: Trang thai bao "chuyen cua ACC" chu khong phai tool hong. Chu HOA co chu y:
#: autoup nhan ra qua chuoi loi de dung han thay vi thu lai vo ich.
ACC_STATES = {
    "checkpoint": "ACC BỊ CHECKPOINT — Facebook giữ acc lại để xác minh",
    "logged-out": "ACC ĐÃ BỊ ĐĂNG XUẤT — cookie không còn dùng được",
}
#: Facebook che TIEU DE (ten video) qua dai -> nut "Đăng" khong bao gio sang.
#: Loi cua BAI chu khong phai cua acc/trang: bo qua bai do, dang bai ke tiep.
TITLE_LONG_STATE = "title-too-long"
#: Facebook chan dang vi SPAM ("chúng tôi giới hạn tần suất bạn đăng bài").
#: Loi cua ACC chu khong phai bai: cho acc do nghi vai ngay roi dang tiep.
SPAM_STATE = "spam-limit"


def _ho_so(manager, account, label: str, note_text: str) -> None:
    """Thu bang chung mot lan hong. Goi TRUOC khi dong trinh duyet.

    Facebook doi giao dien thi cai ton thoi gian nhat la mo xem trang moi trong
    ra sao -- luu san anh man hinh + ban do trang thi lan sau chi viec mo
    data/hoso-loi ra xem. Hong cung mac ke: viec phu khong duoc keo do viec chinh.
    """
    from . import evidence
    try:
        evidence.capture(manager.profile_dir(account), manager.app_dir(account),
                         label, note_text,
                         files=[CMD_NAME, RESULT_NAME, DUMP_NAME])
    except Exception:
        pass


def firefox_pids(app_dir: str) -> set:
    """Cac tien trinh Firefox cua profile nay -- de tim dung hop thoai cua no."""
    return {p.pid for p in procutil.find_under(app_dir, "firefox.exe")}


def upload(
    manager,
    account,
    page_id: str,
    video_path: str,
    caption: str = "",
    publish: bool = True,
    log: Optional[Callable[[str], None]] = None,
    timeout: float = 900.0,
    stuck_timeout: float = 60.0,
    lich: Optional[dict] = None,
    lich_thu: bool = False,
    thu_mat_tieu_diem: bool = False,
) -> str:
    """Mo Business Suite cua fanpage roi nap video vao composer.

    ``lich_thu=True`` (chi dung de KIEM): dien ngay/gio trong hop lich, xac minh, roi
    DUNG — khong bam Dang, khong tao bai nao. Agent bao "schedule-dry".

    ``lich`` = {"ngay": "25/09/2026", "gio": "20:00"} (gio theo MUI GIO PAGE):
    thay vi dang ngay, agent bat che do "Đặt lịch", dien ngay/gio roi bam.
    Khong bat duoc che do dat lich -> LOI (khong bao gio dang ngay thay the:
    dang sai gio con te hon khong dang).

    Tra ve mot chuoi mo ta ket qua. Nem BusinessError neu hong.
    """
    from . import autoup, fblocale, fbupload

    noi = log or (lambda _m: None)
    if not os.path.isfile(video_path):
        raise BusinessError(f"Không thấy file: {video_path}")

    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    # doneTimeout: agent cho toi ngan nay giay cho Facebook nhan xong bai. Video
    # nang day len lau, cat ngan qua la tat trinh duyet giua chung.
    # mime PHAI gui kem: composer moi (Bulk upload reels, 9/2026) loc file theo
    # kieu "video/*" -- gan file kieu application/octet-stream thi trang lang
    # thinh bo qua, danh sach trong tron va phan tram dung im o 0% mai.
    put_command(profile, action="upload", path=os.path.abspath(video_path),
                caption=caption, publish=bool(publish),
                mime=fbupload.mime_of(video_path),
                lich=(dict(lich) if lich else None), lichThu=bool(lich_thu and lich), thuMatTieuDiem=bool(lich_thu and lich and thu_mat_tieu_diem),
                doneTimeout=int(max(60, timeout - 120)),
                stuckTimeout=int(stuck_timeout),
                readyTimeout=int(max(120, timeout / 3)))

    noi("mở Business Suite...")
    manager.launch(account, url=autoup.business_url(page_id))

    HONG = {"no-file-input", "no-path", "bad-path", "no-such-file",
            "file-api-error", "attach-error", "file-read-error", "ask-file-error",
            "caption-failed", "no-publish-button", "publish-error", TITLE_LONG_STATE,
            # Khong bat duoc che do dat lich -> HONG. Tuyet doi khong dang ngay
            # thay the: bai se len sai gio, hong ca lich cua nguoi dung.
            "schedule-failed",
            "check-timeout", "error"}
    TREO = "upload-stuck"
    XONG = {"publish-done", "publish-timeout"} if publish else {"caption-filled"}
    if lich_thu and lich:
        XONG = {"schedule-dry"}
    HONG = HONG | {LANG_STATE}

    nhan_hoso = f"fanpage-{page_id}"
    try:
        xong = wait_state(profile, XONG | HONG | {TREO} | set(ACC_STATES),
                          timeout=timeout, app_dir=app_dir_cua(manager, account))
        if xong is None:
            _ho_so(manager, account, nhan_hoso, "trang không phản hồi")
            raise BusinessError("Trang Business Suite không phản hồi.")
        state = xong.get("state")
        if state == BROWSER_GONE:
            # Dung NGAY, khong cho het timeout roi moi bao.
            raise BusinessError("Trình duyệt đã đóng giữa chừng — "
                                + (xong.get("detail") or "") + ". Bài này chưa đăng.")
        if state == LANG_STATE:
            raise BusinessError(f"{LANG_MARK}: giao diện đang là "
                                f"'{xong.get('detail') or '?'}' — phải đổi sang tiếng Anh "
                                "rồi mới đăng được.")
        if state in ACC_STATES:
            # Chuyen cua acc: khong thu ho so (khong phai giao dien doi).
            raise BusinessError(ACC_STATES[state] + " — "
                                + (xong.get("detail") or ""))
        if state == TREO:
            _ho_so(manager, account, nhan_hoso, "treo 0%: "
                   + (xong.get("detail") or ""))
            raise BusinessStuck(
                "Trang bị lỗi, không tải lên được phần trăm nào — "
                + (xong.get("detail") or ""))
        if state == SPAM_STATE:
            # Facebook chan dang vi spam: KHONG phai loi tool, khong thu ho so.
            raise BusinessError(f"{autoup.SPAM_MARK}: {xong.get('detail') or ''}")
        if state == TITLE_LONG_STATE:
            # Khong thu ho so loi: giao dien khong hong, chi la BAI nay khong dang duoc.
            raise BusinessError(
                f"{autoup.TIEU_DE_DAI_MARK}: Facebook báo "
                f"\"{xong.get('detail') or ''}\" — nút Đăng không bật.")
        if state in HONG:
            _ho_so(manager, account, nhan_hoso,
                   f"{state}: {xong.get('detail') or ''}")
            raise BusinessError(f"{state}: {xong.get('detail') or ''}".strip(": "))
        # Chong dang trung: da bam "Dang" nhung dong ho cho khong thay xac nhan
        # -> Facebook gan nhu da nhan bai (chi cham). Nem loi se khien upload_now
        # thu lai va dang trung 2-3 lan. Coi la DA DANG.
        if state == "publish-timeout":
            _ho_so(manager, account, nhan_hoso, "publish-timeout (coi như đã đăng): "
                   + (xong.get("detail") or ""))
            noi("đã bấm Đăng (chờ xác nhận lâu) — coi như đã đăng, không đăng lại")
    finally:
        # Dong DUNG trinh duyet cua acc nay, khong dung toi acc khac: close() chi
        # ket lieu tien trinh chay tu thu muc app cua chinh acc do.
        noi("đóng trình duyệt")
        try:
            manager.close(account, wait=15.0)
        except OSError:
            pass

    if lich_thu and lich:
        return "THỬ: đã điền đủ ngày/giờ đặt lịch — không bấm Đăng"
    if publish:
        if lich:
            noi("Facebook đã nhận lịch")
            return f"đã đặt lịch đăng {lich.get('ngay', '')} {lich.get('gio', '')}".strip()
        noi("Facebook đã nhận bài")
        return "đã đăng lên fanpage"
    noi("đã nạp video vào composer")
    return "đã nạp vào composer, chưa bấm Đăng"


def upload_group(
    manager,
    account,
    group_id: str,
    video_path: str,
    caption: str = "",
    kind: str = "video",
    publish: bool = True,
    log: Optional[Callable[[str], None]] = None,
    timeout: float = 900.0,
    medias: Optional[list] = None,
    random_bg: bool = True,
    *,
    dich: str = "",
    url: str = "",
    nhan_ai: bool = False,
    lich: Optional[dict] = None,
    lich_thu: bool = False,
) -> str:
    """Dang video vao mot nhom Facebook bang acc da chon.

    ``lich`` (chi khi dang thang len fanpage / trang ca nhan): hen gio nhu ``upload``; hen khong duoc
    thi "schedule-failed", KHONG dang ngay thay the. ``lich_thu`` (chi de KIEM): dien gio hen, doi
    Facebook ghi dung gio roi DUNG -- khong bam Schedule, khong dang gi.

    ``dich`` = "canhan" / "page": dang THANG len trang ca nhan / trang fanpage (xem
    ``upload_truc_tiep``) -- cung o soan bai, khong qua Business Suite.

    Khac fanpage: nhom khong qua Business Suite ma dang thang tren trang nhom.
    Cac buoc do agent lam (xem core/assets/fbupload_agent.js): bam o soan bai ->
    gan video vao o chon file co san trong hop thoai -> dien mo ta -> bam Dang.

    ``medias``: danh sach duong dan (anh + video) de GOP nhieu media vao MOT bai.
    Rong -> dang mot file ``video_path`` nhu cu.
    """
    from . import autoup, fblocale, fbupload

    noi = log or (lambda _m: None)
    if not os.path.isfile(video_path):
        raise BusinessError(f"Không thấy file: {video_path}")

    media_items = []
    for p in (medias or []):
        if p and os.path.isfile(p):
            media_items.append({"path": os.path.abspath(p), "mime": fbupload.mime_of(p)})

    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    put_command(profile, action="group", path=os.path.abspath(video_path),
                caption=caption, kind=kind, dich=dich or None,
                lich=(dict(lich) if lich else None), lichThu=bool(lich_thu and lich),
                nhanAi=bool(nhan_ai), ma=str(int(time.time() * 1000)),
                mime=fbupload.mime_of(video_path),
                medias=media_items if len(media_items) > 1 else None,
                randomBg=bool(random_bg) and kind == "text",
                publish=bool(publish),
                publishWait=int(max(60, timeout / 3)),
                doneTimeout=int(max(60, timeout - 180)))

    if dich == "canhan":
        thoat = fblocale.bo_quyen_page(profile)
        noi("mở trang cá nhân..." + (f" (thoát quyền page {thoat})" if thoat else ""))
    elif dich == "page":
        dat_quyen_page(profile, group_id)
        noi(f"chuyển sang quyền page {group_id}, mở trang fanpage...")
    else:
        noi("mở trang nhóm...")
    manager.launch(account, url=url or autoup.group_url(group_id))

    HONG = {SPAM_STATE,
            "no-composer", "no-file-input", "no-path", "bad-path", "no-such-file",
            "file-api-error", "attach-error", "file-read-error", "ask-file-error",
            "caption-failed", "no-publish-button", "publish-error", TITLE_LONG_STATE,
            "video-slow", "click-error", "error", "group-join-pending",
            "audience-failed", "ai-label-failed", "schedule-failed"}
    XONG = {"publish-done", "publish-timeout"} if publish else {"caption-filled"}
    if lich_thu and lich:
        XONG = {"schedule-thu-ok"}
    HONG = HONG | {LANG_STATE}

    nhan_hoso = {"canhan": "canhan", "page": f"pagett-{group_id}"}.get(dich, f"nhom-{group_id}")
    try:
        xong = wait_state(profile, XONG | HONG | set(ACC_STATES), timeout=timeout,
                          app_dir=app_dir_cua(manager, account))
        if xong is None:
            _ho_so(manager, account, nhan_hoso, "trang không phản hồi")
            raise BusinessError("Trang nhóm không phản hồi.")
        state = xong.get("state")
        if state == BROWSER_GONE:
            raise BusinessError("Trình duyệt đã đóng giữa chừng — "
                                + (xong.get("detail") or "") + ". Bài này chưa đăng.")
        if state == LANG_STATE:
            raise BusinessError(f"{LANG_MARK}: giao diện đang là "
                                f"'{xong.get('detail') or '?'}' — phải đổi sang tiếng Anh "
                                "rồi mới đăng được.")
        if state in ACC_STATES:
            raise BusinessError(ACC_STATES[state] + " — "
                                + (xong.get("detail") or ""))
        if state == "group-join-pending":
            # Acc chua vao nhom -> agent da tu bam "Tham gia nhom" nhung nhom CAN DUYET.
            _ho_so(manager, account, nhan_hoso, xong.get("detail") or "")
            raise BusinessError(
                "ACC CHƯA VÀO NHÓM — đã tự bấm 'Tham gia nhóm' nhưng nhóm CẦN DUYỆT; "
                "chờ nhóm duyệt rồi tool sẽ đăng ở lượt sau.")
        if state == TITLE_LONG_STATE:
            # Khong thu ho so loi: giao dien khong hong, chi la BAI nay khong dang duoc.
            raise BusinessError(
                f"{autoup.TIEU_DE_DAI_MARK}: Facebook báo "
                f"\"{xong.get('detail') or ''}\" — nút Đăng không bật.")
        if state in HONG:
            _ho_so(manager, account, nhan_hoso,
                   f"{state}: {xong.get('detail') or ''}")
            raise BusinessError(f"{state}: {xong.get('detail') or ''}".strip(": "))
        # QUAN TRONG - chong dang trung: 'publish-timeout' nghia la agent DA BAM
        # "Dang" nhung khong kip thay hop soan dong. Thuc te Facebook GAN NHU LUON
        # da dang bai (chi la dong hop cham). Neu nem loi o day thi upload_now se
        # THU LAI va dang lai -> ra 2-3 bai trung. Nen coi day la DA DANG, khong
        # nem loi, de bai duoc danh dau da dang + khong lap lai.
        if state == "publish-timeout":
            _ho_so(manager, account, nhan_hoso, "publish-timeout (coi như đã đăng): "
                   + (xong.get("detail") or ""))
            noi("đã bấm Đăng (hộp soạn đóng chậm) — coi như đã đăng, không đăng lại")
    finally:
        noi("đóng trình duyệt")
        try:
            manager.close(account, wait=15.0)
        except OSError:
            pass
        if dich:
            # Lenh con sot se tu chay lai (DANG TRUNG) lan sau mo trinh duyet -> xoa ngay;
            # quyen Page cung tra ve ca nhan de khong anh huong viec khac cua acc.
            clear(profile)
            if dich == "page":
                fblocale.bo_quyen_page(profile)

    if lich_thu and lich:
        noi("THỬ hẹn giờ xong — không bấm Schedule, không đăng gì")
        return f"THỬ hẹn giờ: {xong.get('detail') or ''}"
    if not publish:                       # test: chi nap composer, khong bam Dang
        noi("đã nạp bài vào composer nhóm (chưa đăng)")
        return "đã nạp vào composer nhóm, chưa đăng"
    if lich:
        noi("Facebook đã nhận lịch")
        return f"đã đặt lịch đăng {lich.get('ngay', '')} {lich.get('gio', '')}".strip()
    if dich == "canhan":
        noi("đã đăng lên trang cá nhân")
        return "đã đăng lên trang cá nhân"
    if dich == "page":
        noi("đã đăng thẳng lên fanpage")
        return "đã đăng thẳng lên fanpage"
    noi("đã đăng vào nhóm")
    return "đã đăng vào nhóm"


def dat_quyen_page(profile_dir: str, page_id: str) -> bool:
    """Chuyen acc sang QUYEN PAGE bang cookie ``i_user`` = id page (Firefox phai dang DONG).

    Facebook dat ``i_user`` khi "dung Facebook voi tu cach Trang"; ghi san cookie nay thi
    mo len la dang o trang Page -- khong phai bam nut "Chuyen" (nut do do theo CHU).
    """
    from . import cookies as cookie_module
    page_id = str(page_id or "").strip()
    if not page_id.isdigit():
        return False
    import time as _t
    ck = cookie_module.Cookie(name="i_user", value=page_id, host=".facebook.com", path="/",
                              expiry=int(_t.time()) + 365 * 86400, secure=True,
                              http_only=True, same_site=0)
    try:
        cookie_module.write_to_profile(profile_dir, [ck])
        return True
    except (cookie_module.CookieError, OSError):
        return False


def id_trang_moi(account, page_id: str, get=None) -> str:
    """ID TRANG (profile id 6159...) cua fanpage -- cai ma cookie ``i_user`` can.

    Nguoi dung thuong nhap ID Business Suite (vd 1290010457538820); Facebook chuyen huong
    facebook.com/<id do> ve /people/<ten>/<profile id>/ -> doc o URL cuoi. "" = khong ra.
    """
    import re

    from . import autoup, fbthongtin
    goi = get or fbthongtin._get_that
    try:
        cuoi, html = goi(autoup.page_url(page_id), account.cookie or "",
                         account.get_proxy())[:2]
    except Exception:  # noqa: BLE001
        return ""
    # Trang khong cho khach xem: FB da ve login nhung next= van mang dung ID trang.
    from urllib.parse import unquote
    m = re.search(r"/login/?[^?]*[?]next=https://www[.]facebook[.]com/([0-9]{10,})/?$", unquote(cuoi))
    if m:
        return m.group(1)
    if "login" in cuoi or "checkpoint" in cuoi:
        return ""
    m = (re.search(r"/people/[^/]+/(\d+)", cuoi) or re.search(r"profile\.php\?id=(\d+)", cuoi)
         or re.search(r'"userID":"(\d{6,})"', html or ""))
    return m.group(1) if m else ""


#: Trang ca nhan cua acc dang dang nhap.
CANHAN_URL = "https://www.facebook.com/me"


def upload_truc_tiep(manager, account, dich: str, page_id: str, video_path: str,
                     caption: str = "", kind: str = "video", publish: bool = True,
                     log: Optional[Callable[[str], None]] = None, timeout: float = 900.0,
                     medias: Optional[list] = None, nhan_ai: bool = True,
                     lich: Optional[dict] = None, lich_thu: bool = False) -> str:
    """Dang THANG (khong qua Business Suite) len trang ca nhan (``dich="canhan"``) hoac
    trang fanpage (``dich="page"``, acc chuyen sang quyen page truoc).

    ``lich`` = {"ngay": "dd/mm/yyyy", "gio": "HH:MM", "hom_nay"} -> HEN GIO thay vi dang ngay.
    Trang ca nhan chi hen gio duoc khi acc DA DANH DAU Chuyen nghiep (nguoi dung chot 15/12): chan
    TRUOC khi mo trinh duyet. ``lich_thu``: xem ``upload_group``."""
    from .store import da_bat_pro
    if dich != "page" and lich and not da_bat_pro(account):
        raise BusinessError("Hẹn giờ trên trang cá nhân chỉ dùng cho acc đã đánh dấu "
                            "Chuyên nghiệp: Bật (bảng acc → Sửa → Chuyên nghiệp (cột)).")
    if dich == "page":
        if not str(page_id or "").strip():
            raise BusinessError("Chưa nhập ID fanpage.")
        pid = id_trang_moi(account, page_id)
        if not pid:
            raise BusinessError(f"Không tìm ra ID trang của fanpage {page_id} — "
                                "kiểm tra lại ID/link fanpage và phiên đăng nhập của acc.")
        url = f"https://www.facebook.com/profile.php?id={pid}"
    else:
        dich, pid, url = "canhan", "", CANHAN_URL
    return upload_group(manager, account, pid, video_path, caption=caption, kind=kind,
                        publish=publish, log=log, timeout=timeout, medias=medias,
                        random_bg=False, dich=dich, url=url, nhan_ai=nhan_ai, lich=lich,
                        lich_thu=lich_thu)


class ChuaThayBai(BusinessError):
    """Trang Page chưa có bài mang link/caption này (chưa lên sóng, video chưa xử lý xong)."""


#: Agent ghi đuôi này vào "comment-done" khi comment có tag @followers (khớp fbupload_agent.js).
DAU_TAG = "[tag @followers]"


def comment_bai(manager, account, page_id: str = "", *, link: str, dau: str, chu: str,
                co_link: bool = True, thu: bool = False, tag: bool = False,
                log: Optional[Callable[[str], None]] = None,
                timeout: float = 240.0, pid: str = "", canhan: bool = False) -> str:
    """Comment ``chu`` dưới bài vừa đăng trên fanpage, ĐỨNG TÊN PAGE, bằng trình duyệt của acc.

    ``canhan`` (người dùng chốt 15/12): bài trên TRANG CÁ NHÂN -> không tìm id trang, không cookie
    ``i_user``; trả quyền cá nhân rồi mở facebook.com/me, comment đứng tên chính acc.

    Không Graph, không lấy token (lấy token từng làm acc bị checkpoint, xem page_thong_ke): mở
    Firefox của acc qua proxy của acc với cookie ``i_user`` = id trang, agent tìm trên trang Page
    bài có ``dau`` (chữ đã chuẩn hoá, link_bai.chuan) hoặc ``link``, rồi gõ comment.

    Bài cần comment: có ``dau`` (vài chữ đầu bài, cho_comment.dau_hieu) VÀ, khi ``co_link``, có link.

    ``tag``: gõ @followers trước ``chu`` (người dùng chốt 13/12). Facebook giới hạn (không hiện gợi
    ý / không nhận) thì agent bỏ tag, vẫn comment ``chu``.

    Trả "xong" / "xong_tag" (comment có tag) / "da_co" (link đã có sẵn dưới bài -- không comment
    trùng) / "THỬ: ..." khi ``thu`` (tìm bài và ô bình luận; có ``tag`` thì gõ thử cả tag + ``chu`` rồi
    xoá ô; không bao giờ gửi). Ném ChuaThayBai hoặc
    BusinessError.
    """
    from . import fblocale

    noi = log or (lambda _m: None)
    # Tìm id trang TRƯỚC khi đụng vào trình duyệt: không ra thì thôi, không tắt gì của acc.
    pid = "" if canhan else (str(pid or "").strip() or id_trang_moi(account, page_id))
    if not pid and not canhan:
        raise BusinessError(f"Không tìm ra ID trang của fanpage {page_id} — kiểm tra lại "
                            "ID fanpage và phiên đăng nhập của acc.")
    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    # ma: agent nhớ trong sessionStorage -> trang tự tải lại sau khi gửi thì không gõ lần hai.
    put_command(profile, action="comment", link=link, dau=dau, chu=chu, coLink=bool(co_link),
                thu=bool(thu), tag=bool(tag), ma=str(int(time.time() * 1000)))
    if canhan:
        fblocale.bo_quyen_page(profile)      # acc có thể đang kẹt quyền Page -> comment nhầm tên
        noi("mở trang cá nhân để comment link (đứng tên acc)...")
        manager.launch(account, url=CANHAN_URL)
    else:
        dat_quyen_page(profile, pid)
        noi(f"mở trang fanpage (quyền page {pid}) để comment link...")
        manager.launch(account, url=f"https://www.facebook.com/profile.php?id={pid}")

    XONG = {"comment-done", "comment-exists", "comment-thu"}
    KHONG_THAY = "comment-no-post"
    HONG = {"comment-no-box", "comment-type-failed", "comment-failed", "error", LANG_STATE}
    nhan_hoso = "comment-canhan" if canhan else f"comment-{pid}"
    try:
        xong = wait_state(profile, XONG | HONG | {KHONG_THAY} | set(ACC_STATES), timeout=timeout,
                          app_dir=app_dir_cua(manager, account))
        if xong is None:
            _ho_so(manager, account, nhan_hoso, "trang không phản hồi")
            raise BusinessError("Trang fanpage không phản hồi.")
        state, chi_tiet = xong.get("state"), xong.get("detail") or ""
        if state == BROWSER_GONE:
            raise BusinessError(f"Trình duyệt đã đóng giữa chừng — {chi_tiet}.")
        if state in ACC_STATES:
            raise BusinessError(f"{ACC_STATES[state]} — {chi_tiet}")
        if state == LANG_STATE:
            raise BusinessError(f"{LANG_MARK}: giao diện đang là '{chi_tiet or '?'}' — phải đổi "
                                "sang tiếng Anh hoặc tiếng Việt.")
        if state == KHONG_THAY:
            # Chuyện thường (bài chưa lên sóng) -> không chụp hồ sơ lỗi mỗi lượt thử lại.
            raise ChuaThayBai(chi_tiet)
        if state in HONG:
            _ho_so(manager, account, nhan_hoso, f"{state}: {chi_tiet}")
            raise BusinessError(f"{state}: {chi_tiet}".strip(": "))
    finally:
        noi("đóng trình duyệt")
        try:
            manager.close(account, wait=15.0)
        except OSError:
            pass
        # Lệnh còn sót sẽ tự chạy lại lần sau mở trình duyệt; quyền Page trả về cá nhân.
        clear(profile)
        fblocale.bo_quyen_page(profile)

    if state == "comment-thu":
        return chi_tiet if chi_tiet.startswith("THỬ") else f"THỬ: {chi_tiet}"
    if state == "comment-exists":
        noi("link đã có sẵn dưới bài — không comment lại")
        return "da_co"
    noi(f"đã comment ({chi_tiet})")
    return "xong_tag" if DAU_TAG in chi_tiet else "xong"


def kiem_nhan_ai(manager, account, page_id: str = "", *, da_kiem: list, toi_da: int,
                 log: Optional[Callable[[str], None]] = None, pid: str = "",
                 timeout: Optional[float] = None) -> dict:
    """Bật nhãn AI cho bài video chưa có nhãn trên trang cá nhân (``page_id`` rỗng) hoặc fanpage.

    Người dùng chốt 18/12: khách đăng tay, tool đi lại từng bài. Không Graph, không token: Firefox của
    acc qua proxy của acc; fanpage thì cookie ``i_user`` = id trang để đứng tên Page (chỉ khi đứng tên
    Page mới có "Edit post"). Agent (action "nhanai") lướt dòng thời gian từ bài mới nhất, dừng khi đủ
    ``toi_da`` bài mới hoặc gặp bài trong ``da_kiem``.

    Trả ``{id bài: "da_bat" | "co_san" | "khong_video" | "loi: ..."}``. Ném BusinessError khi cả trang hỏng.
    """
    from . import fblocale

    noi = log or (lambda _m: None)
    pid = "" if not page_id else (str(pid or "").strip() or id_trang_moi(account, page_id))
    if page_id and not pid:
        raise BusinessError(f"Không tìm ra ID trang của fanpage {page_id} — kiểm tra lại "
                            "ID fanpage và phiên đăng nhập của acc.")
    url = f"https://www.facebook.com/profile.php?id={pid}" if pid else CANHAN_URL
    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    put_command(profile, action="nhanai", ma=str(int(time.time() * 1000)), url=url,
                daKiem=[str(i) for i in da_kiem], toiDa=int(toi_da))
    if pid:
        dat_quyen_page(profile, pid)
    else:
        fblocale.bo_quyen_page(profile)
    noi(f"mở {'fanpage ' + pid if pid else 'trang cá nhân'} để kiểm nhãn AI...")
    manager.launch(account, url=url)

    HONG = {"error", LANG_STATE}
    nhan_hoso = f"nhanai-{pid or 'canhan'}"
    try:
        # Mỗi bài cần sửa: mở menu, sửa, lưu, tải lại dòng thời gian -> chừng một phút.
        xong = wait_state(profile, {"nhanai-done"} | HONG | set(ACC_STATES),
                          timeout=timeout or 180.0 + 60.0 * int(toi_da),
                          app_dir=app_dir_cua(manager, account))
        if xong is None:
            _ho_so(manager, account, nhan_hoso, "trang không phản hồi")
            raise BusinessError("Trang không phản hồi khi kiểm nhãn AI.")
        state, chi_tiet = xong.get("state"), xong.get("detail") or ""
        if state == BROWSER_GONE:
            raise BusinessError(f"Trình duyệt đã đóng giữa chừng — {chi_tiet}.")
        if state in ACC_STATES:
            raise BusinessError(f"{ACC_STATES[state]} — {chi_tiet}")
        if state == LANG_STATE:
            raise BusinessError(f"{LANG_MARK}: giao diện đang là '{chi_tiet or '?'}' — phải đổi "
                                "sang tiếng Anh hoặc tiếng Việt.")
        if state in HONG:
            _ho_so(manager, account, nhan_hoso, f"{state}: {chi_tiet}")
            raise BusinessError(f"{state}: {chi_tiet}".strip(": "))
    finally:
        noi("đóng trình duyệt")
        try:
            manager.close(account, wait=15.0)
        except OSError:
            pass
        clear(profile)
        fblocale.bo_quyen_page(profile)
    try:
        kq = json.loads(chi_tiet)
    except ValueError:
        raise BusinessError(f"agent trả kết quả lạ: {chi_tiet[:120]}") from None
    return {str(k): str(v) for k, v in (kq if isinstance(kq, dict) else {}).items()}


def health_check(manager, account, page_id: str, timeout: float = 150.0) -> tuple:
    """Kham composer: mo len xem cac bo phan quen thuoc con khong. KHONG dang gi.

    Tra ve ``(ok, chi_tiet)``. Chay moi sang truoc moc dang dau tien de biet
    Facebook vua doi giao dien -- truoc khi hang chuc trang cung hong.
    """
    from . import autoup

    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    put_command(profile, action="health")
    manager.launch(account, url=autoup.business_url(page_id))
    try:
        r = wait_state(profile, {"healthy", "unhealthy", "error"}
                       | set(ACC_STATES), timeout=timeout)
        if r is None:
            _ho_so(manager, account, f"kham-{page_id}", "khám trang: không phản hồi")
            return False, "trang không phản hồi"
        state, detail = r.get("state"), r.get("detail") or ""
        if state == "healthy":
            return True, detail
        if state in ACC_STATES:
            return False, f"{ACC_STATES[state]} — {detail}"
        _ho_so(manager, account, f"kham-{page_id}", f"{state}: {detail}")
        return False, f"{state}: {detail}"
    finally:
        try:
            manager.close(account, wait=15.0)
        except OSError:
            pass


def dump_page(manager, account, page_id: str, timeout: float = 150.0) -> dict:
    """Mo composer roi bao agent ghi ban do cac nut ra file. Dung khi do giao dien.

    Facebook doi giao dien luon; co cai nay thi lan sau xem lai duoc trang co gi
    ma khong phai doan.
    """
    from . import autoup

    profile = manager.profile_dir(account)
    manager.close(account, wait=10.0)
    clear(profile)
    put_command(profile, action="dump")
    manager.launch(account, url=autoup.business_url(page_id))
    if wait_state(profile, {"dumped", "error"}, timeout=timeout) is None:
        raise BusinessError("Agent không ghi được bản đồ trang.")
    ban_do = read_dump(profile)
    if ban_do is None:
        raise BusinessError("Không đọc được file bản đồ trang.")
    return ban_do
