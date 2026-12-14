"""Bảng link bài web của một trang: ghép VIDEO với LINK, gắn link lên caption / comment.

Link web chỉ là số (vd ``https://newstoday.moicaucachep.com/6022/12/``), domain mỗi người một
khác, KHÔNG chứa mã hay tên bài -> tool không đoán được từ link. Người dùng dán bảng
``khoá | link`` (hoặc 2 cột copy từ Excel); ``khoá`` là MÃ ở đầu tên file (``H121201``) hoặc
một ĐOẠN TÊN video. Ghép lúc ĐĂNG chứ không lúc dán: video thả vào thư mục sau này mà mã đã
có trong bảng thì tự có link.

Toàn hàm thuần (chỉ đọc file .txt đi kèm), không gọi mạng.
"""
from __future__ import annotations

import os
import random
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Optional, Union

MAU_MAC_DINH = "👉 {link}"

#: Link: http(s) tới hết khoảng trắng hoặc dấu | (người dùng hay dán "link|mã" dính liền).
_LINK = re.compile(r"https?://[^\s|]+", re.IGNORECASE)
#: Ký tự ngăn cách quanh khoá: | tab dấu cách , ;
_NGAN = " \t|,;"
#: Link người dùng ghi trong .txt (kiểu 1): chỉ ký tự URL ASCII -> "link👈", "(link)" không dính đuôi.
_LINK_TXT = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+", re.IGNORECASE)
#: Dấu câu dính cuối link trong câu văn ("Read more: <link>.") -- không thuộc link.
_DUOI_CAU = ".,;:!?)]}'\""


@dataclass(frozen=True)
class Dong:
    khoa: str
    link: str


@dataclass
class BangDoc:
    dong: list = field(default_factory=list)
    #: Dòng bỏ qua: [(dòng gốc, lý do)] -- hiện trong hộp xem trước cho người dùng sửa.
    bo: list = field(default_factory=list)


@dataclass(frozen=True)
class Ghep:
    link: str
    #: "ten_file" (khoá trùng nguyên tên file) | "ma" | "ten" | "trung" (2 khoá ngang nhau,
    #: link khác nhau -> không dùng) | "" (không có).
    cach: str
    khoa: str = ""


def chuan(s: str) -> str:
    """Bỏ dấu tiếng Việt, đ -> d, chữ thường, mọi thứ không phải chữ/số -> MỘT dấu cách."""
    s = str(s or "").replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"[\W_]+", " ", s.lower()).strip()


def la_ma(khoa: str) -> bool:
    """Khoá là MÃ (một cụm liền, có chữ số: H121201, 94006_g2241_H03) hay ĐOẠN TÊN video."""
    k = str(khoa or "").strip()
    return bool(k) and not re.search(r"\s", k) and any(c.isdigit() for c in k)


def doc_bang(text: Optional[str]) -> BangDoc:
    """Đọc ô dán. Nhận "khoá | link", "khoá<TAB>link", "khoá link", và cả cột link đứng trước.

    Khoá lặp lại (không phân biệt hoa thường/dấu) -> dòng SAU thắng: dán lại bảng mới hay sửa
    tay một video (ghi thêm dòng "tên file | link") là đè lên dòng cũ.
    """
    kq = BangDoc()
    theo_khoa: dict = {}
    for goc in str(text or "").splitlines():
        dong = goc.strip()
        if not dong or dong.startswith("#"):
            continue
        m = _LINK.search(dong)
        if not m:
            kq.bo.append((dong, "không có link (http...)"))
            continue
        link = m.group(0)
        khoa = dong[:m.start()].strip(_NGAN) or dong[m.end():].strip(_NGAN)
        if not chuan(khoa):
            kq.bo.append((dong, "thiếu mã/tên video trước link"))
            continue
        k = chuan(khoa)
        theo_khoa.pop(k, None)              # dòng sau thắng, và đứng ở vị trí mới
        theo_khoa[k] = Dong(khoa, link)
    kq.dong = list(theo_khoa.values())
    return kq


def _chu_kem(video_path: str) -> str:
    from . import fbupload
    p = fbupload.caption_file(video_path)
    return fbupload.doc_chu(p) if os.path.isfile(p) else ""


def link_trong_chu(chu: Optional[str]) -> str:
    """Link http(s) ĐẦU TIÊN trong chữ (vd file .txt của video), bỏ dấu câu dính đuôi. "" = không có."""
    m = _LINK_TXT.search(str(chu or ""))
    return m.group(0).rstrip(_DUOI_CAU) if m else ""


def tim_link(video_path: str, bang: Union[str, Iterable[Dong], None],
             chu_kem: Optional[str] = None) -> Ghep:
    """Link của một video. ``bang``: chữ trong ô dán, hoặc danh sách ``Dong`` đã đọc.

    Thứ tự (người dùng chốt 13/12 hai kiểu nhập link):
    1. Dòng bảng có khoá trùng NGUYÊN tên file (sửa tay trong hộp xem trước).
    2. Kiểu 1: link ghi sẵn trong file .txt của video -> "txt".
    3. Kiểu 2: khoá phải khớp TRỌN RANH GIỚI trong tên file (không đuôi) hoặc trong file .txt:
       ``H121201`` khớp ``H121201_01 ...`` nhưng KHÔNG khớp ``H1212010``; khoá DÀI NHẤT thắng.
    """
    ds = doc_bang(bang).dong if bang is None or isinstance(bang, str) else list(bang)
    ten = chuan(os.path.splitext(os.path.basename(video_path))[0])
    for d in reversed(ds):
        if chuan(d.khoa) == ten:
            # File tên đúng bằng mã (H121201.mp4) vẫn là "theo mã"; "ten_file" là dòng sửa tay.
            return Ghep(d.link, "ma" if la_ma(d.khoa) else "ten_file", d.khoa)
    if chu_kem is None:
        chu_kem = _chu_kem(video_path)
    trong_txt = link_trong_chu(chu_kem)
    if trong_txt:
        return Ghep(trong_txt, "txt")
    if not ds:
        return Ghep("", "")
    noi = (f" {ten} ", f" {chuan(chu_kem)} ")
    khop = [d for d in ds if any(f" {chuan(d.khoa)} " in h for h in noi)]
    if not khop:
        return Ghep("", "")
    dai = max(len(chuan(d.khoa)) for d in khop)
    dau = [d for d in khop if len(chuan(d.khoa)) == dai]
    if len({d.link for d in dau}) > 1:
        return Ghep("", "trung", ", ".join(d.khoa for d in dau))
    d = dau[-1]
    return Ghep(d.link, "ma" if la_ma(d.khoa) else "ten", d.khoa)


def _chen(mau: Optional[str], link: str) -> str:
    """Chèn link vào mẫu. Dùng replace chứ không format: mẫu có {..} khác không làm vỡ."""
    mau = MAU_MAC_DINH if mau is None else str(mau)
    if "{link}" in mau:
        return mau.replace("{link}", link).strip()
    return f"{mau.strip()} {link}".strip()


def gan_caption(caption: str, link: str, mau: Optional[str] = None) -> str:
    """Đặt link lên DÒNG ĐẦU caption (người dùng chốt 12/12). Gọi SAU spintax: link có {..}
    không bị xào.

    Caption đã chứa link (ghi sẵn trong .txt) thì không gắn hai lần mà chuyển CẢ DÒNG có link lên
    đầu, giữ nguyên chữ người dùng viết trên dòng đó (người dùng chốt 13/12)."""
    caption = caption or ""
    if not link:
        return caption
    dong = caption.splitlines()
    for i, d in enumerate(dong):
        if link not in d:
            continue
        if not any(x.strip() for x in dong[:i]):
            return caption                                  # đã ở dòng đầu
        con = re.sub(r"\n{3,}", "\n\n", "\n".join(dong[:i] + dong[i + 1:])).strip()
        return f"{d.strip()}\n\n{con}" if con else d.strip()
    dau = _chen(mau, link)
    return f"{dau}\n\n{caption}" if caption.strip() else dau


def chu_comment(link: str, mau: Optional[str] = None) -> str:
    """Nội dung comment chứa link. Không có link -> ""."""
    return _chen(mau, link) if link else ""


# ------------------------------------------------------------------ câu CTA (chữ đứng trước link)
CTA_NGAU_NHIEN, CTA_THU_TU = "ngau_nhien", "thu_tu"


def ds_cta(chu: Optional[str]) -> list:
    """Danh sách câu CTA người dùng gõ: mỗi dòng một câu, bỏ dòng trống và dòng ``#`` ghi chú."""
    ds = (d.strip() for d in str(chu or "").splitlines())
    return [d for d in ds if d and not d.startswith("#")]


def chon_cta(ds: list, cach: str, so: int, rng=random) -> str:
    """Câu CTA cho MỘT bài -- dùng chung cho caption và comment (người dùng chốt 13/12).

    ``so``: con trỏ của trang (số bài đã đăng được) khi đi theo thứ tự."""
    if not ds:
        return MAU_MAC_DINH
    if cach == CTA_THU_TU:
        return ds[int(so or 0) % len(ds)]
    return rng.choice(ds)


# ------------------------------------------------------------------ hộp xem trước (ui/bang_link_dialog)
@dataclass
class XemTruoc:
    #: [(đường dẫn video, Ghep)] theo thứ tự video.
    hang: list
    #: Dòng dán bị bỏ: [(dòng, lý do)].
    bo: list
    co: int = 0
    trung: int = 0
    thieu: int = 0

    def tom_tat(self) -> str:
        chu = (f"{len(self.hang)} video: {self.co} có link, {self.trung} trùng khoá, "
               f"{self.thieu} chưa có link.")
        if self.bo:
            chu += f" {len(self.bo)} dòng dán bị bỏ."
        return chu


def xem_truoc(videos: Iterable[str], bang: Optional[str]) -> XemTruoc:
    """Ghép thử MỌI video trong thư mục với bảng -- để người dùng sửa trước khi lưu."""
    doc = doc_bang(bang)
    kq = XemTruoc(hang=[], bo=list(doc.bo))
    for v in videos:
        g = tim_link(v, doc.dong)
        kq.hang.append((v, g))
        if g.link:
            kq.co += 1
        elif g.cach == "trung":
            kq.trung += 1
        else:
            kq.thieu += 1
    return kq


def them_dong_tay(bang: Optional[str], video_path: str, link: str) -> str:
    """Sửa tay link của MỘT video: ghi thêm dòng "tên file | link" (khoá trùng tên file thắng hết)."""
    link = str(link or "").strip()
    m = _LINK.fullmatch(link)
    if not m:
        raise ValueError("link phải bắt đầu bằng http:// hoặc https:// và không có dấu cách")
    ten = os.path.splitext(os.path.basename(video_path))[0]
    cu = str(bang or "").rstrip()
    return f"{cu}\n{ten} | {link}" if cu else f"{ten} | {link}"
