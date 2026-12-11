"""Mo hinh du lieu acc va noi luu tru (JSON)."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Iterator, Optional

from .config import ACCOUNTS_PATH
from .proxy import Proxy

STATUSES = ("Chưa rõ", "Live", "Checkpoint", "Die")

#: Gia tri Account.pro_mode. Chi PRO_BAT moi duoc coi la "da bat"; moi gia tri khac = chua bat.
PRO_BAT = "bat"
PRO_CHUA = "chua"


def da_bat_pro(account) -> bool:
    """Acc da o che do chuyen nghiep (theo cot 'Chuyen nghiep' da luu)?"""
    return (getattr(account, "pro_mode", "") or "") == PRO_BAT


def nhan_pro(account) -> str:
    """Chu hien o cot 'Chuyen nghiep': 'Bật' / 'Chưa bật'."""
    return "Bật" if da_bat_pro(account) else "Chưa bật"

_INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_folder_name(account_id: str) -> str:
    """Bien id acc thanh ten thu muc hop le tren Windows."""
    name = _INVALID_NAME.sub("_", (account_id or "").strip()).rstrip(". ")
    return name or "unnamed"


#: Dau ngan cach chac chan la "danh sach": xuong dong, phay, cham phay, tab.
_LIST_SEPARATORS = re.compile(r"[\r\n,;\t|]+")
#: UID Facebook -- chuoi so dai. Dung de doan xem khoang trang la ngan cach
#: danh sach hay chi la khoang trang giua cac tu trong mot cum tu.
_LOOKS_LIKE_UID = re.compile(r"^\d{5,}$")


def split_terms(keyword: str) -> list[str]:
    """Tach o tim kiem thanh cac tu khoa rieng.

    Quy tac de go mot cum tu van tim dung nhu truoc:
      * co xuong dong / phay / cham phay / tab  -> chac chan la danh sach, tach ra;
      * cac phan cach nhau bang khoang trang MA TAT CA deu la UID (chuoi so dai)
        -> cung la danh sach, tach ra;
      * con lai giu nguyen ca chuoi lam MOT tu khoa, de "cong test facebook" van
        tim dung cum do chu khong phai moi acc co chu "test".
    """
    raw = (keyword or "").strip().lower()
    if not raw:
        return []
    if _LIST_SEPARATORS.search(raw):
        return [p.strip() for p in _LIST_SEPARATORS.split(raw) if p.strip()]
    parts = raw.split()
    if len(parts) > 1 and all(_LOOKS_LIKE_UID.match(p) for p in parts):
        return parts
    return [raw]


@dataclass
class Identity:
    """Mui gio va ngon ngu cua mot profile, suy ra tu quoc gia cua IP proxy."""

    timezone: str = ""            # ten IANA, vi du "Europe/Berlin"
    accept_languages: str = ""    # vi du "de-DE, de, en-US, en"
    country: str = ""             # ma 2 chu
    city: str = ""
    ip: str = ""                  # IP thoat luc do duoc
    checked_at: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.timezone or self.accept_languages)

    def summary(self) -> str:
        bits = [b for b in (self.city, self.country) if b]
        parts = [p for p in (", ".join(bits), self.timezone) if p]
        return " · ".join(parts)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Optional[dict]) -> "Identity":
        if not raw:
            return cls()
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**known)


@dataclass
class Account:
    id: str = ""
    password: str = ""
    recovery_mail: str = ""
    #: Mat khau cua chinh mail khoi phuc.
    recovery_mail_password: str = ""
    #: Mail khoi phuc CUA mail khoi phuc -- chuoi khoi phuc thuong di ba tang.
    recovery_mail_backup: str = ""
    twofa: str = ""
    cookie: str = ""
    proxy: dict = field(default_factory=dict)
    #: Mui gio / ngon ngu khop theo IP proxy (xem lop Identity).
    identity: dict = field(default_factory=dict)
    #: Tu do lai danh tinh moi khi doi proxy.
    auto_identity: bool = True
    group: str = ""
    status: str = "Chưa rõ"
    note: str = ""
    #: Cac truong phu (token, email, phone, user_agent, dob...) khong co cot rieng.
    #: Giu o day de nhap hang loat khong lam mat du lieu.
    extra: dict = field(default_factory=dict)
    #: Ket qua lan test proxy gan nhat: "Live", "Die" hoac rong (chua test).
    #: Cot "Trang thai" uu tien hien gia tri nay -- xem App._row_values.
    proxy_status: str = ""
    #: Thoi diem test proxy gan nhat (chi de xem lai, khong dung de tinh toan).
    proxy_checked: str = ""
    #: Thoi diem dang nhap bang cookie thanh cong gan nhat. Rong = chua chay.
    #: Dung de to mau dong trong bang, va luu lai de tat tool mo lai van con.
    cookie_ok: str = ""
    #: Che do chuyen nghiep: PRO_BAT ("bat") = da bat; con lai ("chua" hoac rong) = chua bat.
    #: Tao fanpage: da bat -> bo qua buoc kiem/bat; chua bat -> bat truoc roi moi tao.
    #: enable_professional xong thi dat "bat" -> cot "Chuyen nghiep" o tab acc cap nhat.
    pro_mode: str = ""
    created_at: str = ""
    last_opened: str = ""

    @property
    def folder(self) -> str:
        return safe_folder_name(self.id)

    def get_proxy(self) -> Proxy:
        return Proxy.from_dict(self.proxy)

    def set_proxy(self, value: Proxy) -> None:
        self.proxy = value.to_dict() if value.enabled else {}

    def get_identity(self) -> Identity:
        return Identity.from_dict(self.identity)

    def set_identity(self, value: Optional[Identity]) -> None:
        self.identity = value.to_dict() if value and value.enabled else {}

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Account":
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        known.setdefault("id", "")
        if not isinstance(known.get("proxy"), dict):
            known["proxy"] = {}
        if not isinstance(known.get("identity"), dict):
            known["identity"] = {}
        if not isinstance(known.get("extra"), dict):
            known["extra"] = {}
        cls._migrate_extra(known)
        return cls(**known)

    #: Truoc day cot Email / Pass Email khi nhap hang loat bi do vao tui phu
    #: ``extra`` -- ma bang chi tiet lai doc truong that, nen nhap xong khong
    #: thay dau. Doc file cu thi keo chung ve dung cho.
    _EXTRA_MOVED = {
        "email": "recovery_mail",
        "pass_email": "recovery_mail_password",
        "recovery_mail_pass": "recovery_mail_password",
    }

    @classmethod
    def _migrate_extra(cls, known: dict) -> None:
        extra = known.get("extra") or {}
        for source, target in cls._EXTRA_MOVED.items():
            value = str(extra.get(source) or "").strip()
            if value and not str(known.get(target) or "").strip():
                known[target] = value
                extra.pop(source, None)


#: So lan / khoang cach thu lai khi OneDrive, phan mem diet virus dang giu file trong choc lat.
_SO_LAN_THU = 10
_CHO_THU = 0.2


def _thu_lai(viec):
    for con in range(_SO_LAN_THU - 1, -1, -1):
        try:
            return viec()
        except PermissionError:
            if not con:
                raise
            time.sleep(_CHO_THU)


def _doc_json(duong: str):
    """Doc JSON. Noi dung hong -> ValueError; bi khoa -> OSError (hai viec KHAC nhau)."""
    def doc():
        with open(duong, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return _thu_lai(doc)


def _ghi_json(duong: str, payload: dict) -> None:
    """Ghi nguyen khoi: file tam -> ep xuong dia -> os.replace. Mat dien giua chung van con file cu.

    Khong dung shutil.move: tren Windows, dich da ton tai thi no CHEP DE tung phan -> tat may dung
    luc do la file cut.
    """
    temp = f"{duong}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(temp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        _thu_lai(lambda: os.replace(temp, duong))
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def _cat_rieng(duong: str) -> str:
    """Doi ten file hong de giu lai, tra duong dan moi."""
    goc = f"{duong}.hong-{time.strftime('%Y%m%d-%H%M%S')}"
    moi, n = goc, 1
    while os.path.exists(moi):
        n += 1
        moi = f"{goc}-{n}"
    _thu_lai(lambda: os.replace(duong, moi))
    return moi


class AccountStore:
    """Danh sach acc, luu ra file JSON canh tool."""

    def __init__(self, path: str = ACCOUNTS_PATH):
        self.path = path
        # Nhieu tac vu acc chay song song (khoa per-acc o UI) -> save() co the bi goi
        # tu nhieu luong. Khoa ghi de hai luong khong dam nhau file tam .tmp.
        self._save_lock = threading.Lock()
        self.accounts: list[Account] = []
        # Danh sach nhom nguoi dung tu tao. Phai luu rieng chu khong suy ra tu acc,
        # neu khong nhom vua tao ma chua co acc nao se bien mat ngay.
        self.group_names: list[str] = []
        #: Loi can bao nguoi dung luc mo tool (file hong, da khoi phuc...). Rong = binh thuong.
        self.canh_bao = ""
        self.load()

    # ---- doc/ghi ------------------------------------------------------
    def load(self) -> None:
        """Doc danh sach. File hong / mat -> lay tu ban sao ``.bak``; KHONG BAO GIO am tham mo len
        danh sach rong, vi lan luu ke tiep se ghi de mat het acc. File dang bi chuong trinh khac
        khoa -> nem OSError (tool khong mo con hon mat du lieu).
        """
        self.accounts, self.group_names, self.canh_bao = [], [], ""
        ban_sao = self.path + ".bak"
        ten = os.path.basename(self.path)
        co_file = os.path.isfile(self.path)
        if co_file:
            try:
                self._nap(_doc_json(self.path))
            except ValueError:
                giu = _cat_rieng(self.path)
                self.canh_bao = f"File {ten} bị hỏng. Bản hỏng được giữ lại ở:\n{giu}\n\n"
            else:
                if not os.path.isfile(ban_sao):
                    self._luu_ban_sao()
                return
        if not os.path.isfile(ban_sao):
            if co_file:
                self.canh_bao += ("Không có bản sao để khôi phục nên danh sách acc đang trống. "
                                  "Đừng xoá file trên.")
            return
        try:
            self._nap(_doc_json(ban_sao))
        except ValueError:
            giu = _cat_rieng(ban_sao)
            self.canh_bao += (f"Bản sao cũng hỏng, được giữ lại ở:\n{giu}\n\n"
                              "Danh sách acc đang trống. Đừng xoá các file này.")
            return
        self.canh_bao = ((self.canh_bao or f"Không thấy file {ten}.\n\n")
                         + f"Đã khôi phục {len(self.accounts)} acc từ bản sao lưu gần nhất.")
        self.save()

    def _nap(self, raw) -> None:
        """Do JSON da doc vao bo nho. Sai cau truc -> ValueError, khong doi gi."""
        items = raw.get("accounts") if isinstance(raw, dict) else raw
        stored = raw.get("groups") or [] if isinstance(raw, dict) else []
        if not isinstance(items, list) or not isinstance(stored, list):
            raise ValueError("sai cấu trúc")
        self.accounts = [Account.from_dict(item) for item in items if isinstance(item, dict)]
        self.group_names = [
            str(name).strip() for name in stored if str(name).strip()
        ]

    def _luu_ban_sao(self, payload: Optional[dict] = None) -> None:
        """Ghi ``.bak``. Hong cung khong sao: file chinh da luu xong."""
        try:
            _ghi_json(self.path + ".bak", payload or self._payload())
        except OSError:
            pass

    def _payload(self) -> dict:
        return {
            "version": 1,
            "groups": self.group_names,
            "accounts": [a.to_dict() for a in self.accounts],
        }

    def save(self) -> None:
        with self._save_lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            payload = self._payload()
            _ghi_json(self.path, payload)
            self._luu_ban_sao(payload)

    # ---- truy van -----------------------------------------------------
    def __iter__(self) -> Iterator[Account]:
        return iter(self.accounts)

    def __len__(self) -> int:
        return len(self.accounts)

    def get(self, account_id: str) -> Optional[Account]:
        for account in self.accounts:
            if account.id == account_id:
                return account
        return None

    def groups(self) -> list[str]:
        """Nhom nguoi dung tu tao, cong them nhom cu con dinh tren acc.

        Phan sau de khong mat nhom o file accounts.json cu (chua co khoa
        ``groups``) va o cac acc nhap hang loat kem ten nhom moi.
        """
        in_use = {a.group.strip() for a in self.accounts if a.group.strip()}
        return sorted(set(self.group_names) | in_use, key=str.lower)

    def count_in_group(self, name: str) -> int:
        return sum(1 for a in self.accounts if a.group.strip() == name.strip())

    # ---- nhom ---------------------------------------------------------
    def add_group(self, name: str) -> str:
        name = (name or "").strip()
        if not name:
            raise ValueError("Tên nhóm không được để trống.")
        for existing in self.groups():
            if existing.lower() == name.lower():
                raise ValueError(f"Nhóm '{existing}' đã có rồi.")
        self.group_names.append(name)
        self.save()
        return name

    def rename_group(self, old: str, new: str) -> int:
        """Doi ten nhom va keo theo moi acc dang o nhom do. Tra ve so acc bi doi."""
        old, new = (old or "").strip(), (new or "").strip()
        if not new:
            raise ValueError("Tên nhóm không được để trống.")
        if old == new:
            return 0
        for existing in self.groups():
            if existing.lower() == new.lower() and existing != old:
                raise ValueError(f"Nhóm '{existing}' đã có rồi.")
        self.group_names = [new if g == old else g for g in self.group_names]
        if new not in self.group_names:
            self.group_names.append(new)
        moved = 0
        for account in self.accounts:
            if account.group.strip() == old:
                account.group = new
                moved += 1
        self.save()
        return moved

    def remove_group(self, name: str) -> int:
        """Xoa nhom; acc trong nhom do tro thanh khong nhom. Tra ve so acc anh huong."""
        name = (name or "").strip()
        self.group_names = [g for g in self.group_names if g != name]
        cleared = 0
        for account in self.accounts:
            if account.group.strip() == name:
                account.group = ""
                cleared += 1
        self.save()
        return cleared

    def assign_group(self, account_ids: list[str], name: str) -> int:
        """Chuyen cac acc sang mot nhom. ``name`` rong nghia la bo khoi nhom."""
        name = (name or "").strip()
        if name and name not in self.groups():
            self.group_names.append(name)
        wanted = set(account_ids)
        moved = 0
        for account in self.accounts:
            if account.id in wanted and account.group != name:
                account.group = name
                moved += 1
        self.save()
        return moved

    def search(self, keyword: str = "", group: str = "", status: str = "") -> list[Account]:
        """Loc danh sach acc. ``keyword`` co the la NHIEU tu khoa cung luc.

        Dan mot danh sach UID (xuong dong, dau phay hay cach nhau bang khoang
        trang) thi tra ve tat ca acc khop BAT KY UID nao trong do -- xem
        ``split_terms`` de biet luc nao mot chuoi duoc coi la nhieu tu khoa.
        """
        terms = split_terms(keyword)
        result = []
        for account in self.accounts:
            if group and account.group != group:
                continue
            if status and account.status != status:
                continue
            if terms:
                haystack = " ".join([
                    account.id, account.recovery_mail, account.group,
                    account.note, account.get_proxy().as_text(),
                ]).lower()
                if not any(term in haystack for term in terms):
                    continue
            result.append(account)
        return result

    # ---- thay doi -----------------------------------------------------
    def add(self, account: Account) -> Account:
        if not account.id.strip():
            raise ValueError("ID acc không được để trống.")
        if self.get(account.id):
            raise ValueError(f"ID '{account.id}' đã tồn tại trong danh sách.")
        account.created_at = account.created_at or time.strftime("%Y-%m-%d %H:%M")
        self.accounts.append(account)
        self.save()
        return account

    def update(self, original_id: str, account: Account) -> Account:
        for index, existing in enumerate(self.accounts):
            if existing.id == original_id:
                if account.id != original_id and self.get(account.id):
                    raise ValueError(f"ID '{account.id}' đã tồn tại trong danh sách.")
                account.created_at = existing.created_at
                account.last_opened = existing.last_opened
                self.accounts[index] = account
                self.save()
                return account
        raise KeyError(original_id)

    def remove(self, account_id: str) -> None:
        self.accounts = [a for a in self.accounts if a.id != account_id]
        self.save()

    def mark_opened(self, account_id: str) -> None:
        account = self.get(account_id)
        if account:
            account.last_opened = time.strftime("%Y-%m-%d %H:%M")
            self.save()

    def import_lines(
        self,
        text: str,
        separator: str = "|",
        fields: Optional[list[str]] = None,
        group: str = "",
        ua_loai: Optional[list[str]] = None,
    ) -> tuple[int, list[str]]:
        """Nhap hang loat theo dinh dang cot nguoi dung chon.

        ``fields`` la thu tu y nghia cua tung cot, vi du
        ``["id", "password", "recovery_mail", "twofa", "proxy"]``. Khoa rong ("")
        nghia la bo qua cot do. ``group`` (neu co) ep tat ca acc vao mot nhom.

        ``ua_loai`` (neu co): danh sach category User Agent nguoi dung tich luc
        import (vd ``["TV"]``). Moi acc MOI se duoc gan mot UA ngau nhien lay tu
        cac category do -- tru khi dong nhap da co san cot UA (cot UA thang).

        Tra ve ``(so acc them duoc, danh sach loi)``.
        """
        from . import proxy as proxy_module

        ua_loai = [l for l in (ua_loai or []) if l]

        fields = fields or ["id", "password", "recovery_mail", "twofa", "proxy", "group"]
        # Nhan moi truong chu cua Account, thay vi mot danh sach viet cung: them
        # truong moi ma quen sua cho nay thi nhap hang loat se im lang bo qua cot
        # do -- dung la loi da tung xay ra voi hai o mail khoi phuc.
        text_keys = {
            name for name, spec in Account.__dataclass_fields__.items()
            if spec.type in ("str", str) and name not in {"created_at", "last_opened"}
        }
        group = (group or "").strip()
        if group and group not in self.groups():
            self.group_names.append(group)

        added = 0
        errors: list[str] = []
        for number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split(separator)]

            account = Account()
            bad = False
            for index, key in enumerate(fields):
                if not key or index >= len(parts):
                    continue
                value = parts[index]
                if not value:
                    continue
                if key == "proxy":
                    try:
                        account.set_proxy(proxy_module.parse(value))
                    except ValueError as exc:
                        errors.append(f"Dòng {number}: {exc}")
                        bad = True
                        break
                elif key.startswith("x:"):
                    account.extra[key[2:]] = value  # truong phu (token, email...)
                elif key in text_keys:
                    setattr(account, key, value)
                elif key == "cookie":
                    account.cookie = value
            if bad:
                continue

            if group:
                account.group = group  # nhom da chon ep len tat ca
            if ua_loai and not (account.extra.get("user_agent") or "").strip():
                from . import useragent
                ua = useragent.chon_theo_cac_loai(ua_loai)
                if ua:
                    account.extra["user_agent"] = ua
            if not account.id:
                errors.append(f"Dòng {number}: thiếu ID acc")
                continue
            try:
                self.add(account)
                added += 1
            except ValueError as exc:
                errors.append(f"Dòng {number}: {exc}")
        return added, errors

    def update_lines(
        self,
        text: str,
        separator: str = "|",
        fields: Optional[list[str]] = None,
    ) -> tuple[int, list[str]]:
        """Sua hang loat (custom): khop tung dong voi acc CO SAN theo cot Uid,
        THAY gia tri cac cot nguoi dung da chon. Khac import_lines: khong them
        acc moi.

        O trong va cot "(bo qua)" thi giu nguyen gia tri cu -- dan mot cot Uid
        + mot cot Pass la chi doi pass, khong dung vao thu khac.

        Tra ve ``(so acc da sua, danh sach loi)``.
        """
        from . import proxy as proxy_module

        fields = fields or ["id", "password"]
        text_keys = {
            name for name, spec in Account.__dataclass_fields__.items()
            if spec.type in ("str", str) and name not in {"created_at", "last_opened"}
        }
        try:
            id_index = fields.index("id")
        except ValueError:
            return 0, ["Định dạng phải có một cột Uid để biết sửa acc nào."]

        updated = 0
        errors: list[str] = []
        for number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split(separator)]
            acc_id = parts[id_index] if id_index < len(parts) else ""
            if not acc_id:
                errors.append(f"Dòng {number}: thiếu Uid")
                continue
            account = self.get(acc_id)
            if account is None:
                errors.append(f"Dòng {number}: không có acc {acc_id} trong bảng")
                continue

            changed = False
            bad = False
            for index, key in enumerate(fields):
                if not key or key == "id" or index >= len(parts):
                    continue
                value = parts[index]
                if not value:
                    continue                 # o trong -> giu nguyen
                if key == "proxy":
                    try:
                        account.set_proxy(proxy_module.parse(value))
                        changed = True
                    except ValueError as exc:
                        errors.append(f"Dòng {number}: {exc}")
                        bad = True
                        break
                elif key.startswith("x:"):
                    account.extra[key[2:]] = value
                    changed = True
                elif key == "group":
                    account.group = value
                    if value not in self.groups():
                        self.group_names.append(value)
                    changed = True
                elif key in text_keys:
                    setattr(account, key, value)
                    changed = True
            if bad:
                continue
            if changed:
                updated += 1
        if updated:
            self.save()
        return updated, errors
