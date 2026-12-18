"""Mo-dun KIỂM NHÃN AI (người dùng chốt 18/12): khách đăng tay, tool đi bật nhãn AI cho bài chưa có.

Mỗi acc: trang cá nhân trước, rồi từng fanpage acc quản lý (fbpage.list_managed_pages, qua proxy acc).
Mỗi trang: fbbusiness.kiem_nhan_ai mở Firefox của acc, agent lướt bài mới -> có nhãn thì bỏ qua, chưa
có thì Edit post -> bật nhãn -> lưu. Sổ core/nhan_ai nhớ bài đã kiểm để lần sau chỉ xét bài mới.

tham_so:
  khoa_acc: callable(acc_id) -> list[threading.Lock] — khoá của job đăng bài; đang bị giữ thì bỏ qua acc
            (không giành trình duyệt với lượt đăng).
  so_ghi:   đường dẫn sổ (test / chạy thử dùng file tạm).
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from core import fbbusiness, fbpage, nhan_ai
from core.modun import KetQua, Modun, NguCanh, dang_ky

MA = "kiem_nhan_ai"


def _dem(kq: dict) -> str:
    bat = sum(1 for v in kq.values() if v == "da_bat")
    san = sum(1 for v in kq.values() if v == "co_san")
    loi = sum(1 for v in kq.values() if v.startswith("loi"))
    s = f"kiểm {len(kq)}, bật {bat}, có sẵn {san}"
    return s + (f", lỗi {loi}" if loi else "")


def _mot_trang(nc: NguCanh, acc, page_id: str, ten: str, so: str) -> str:
    khoa = f"page:{page_id}" if page_id else f"acc:{acc.id}"
    kq = fbbusiness.kiem_nhan_ai(nc.manager, acc, page_id, da_kiem=nhan_ai.da_kiem(khoa, so),
                                 toi_da=nhan_ai.toi_da(khoa, so),
                                 log=lambda m: nc.log(f"{acc.id} · {ten}: {m}"))
    nhan_ai.ghi(khoa, kq, so)
    return f"{ten}: {_dem(kq) if kq else '0 bài mới'}"


def chay(nc: NguCanh, accs: list, tham_so: dict) -> KetQua:
    kq = KetQua()
    so = tham_so.get("so_ghi") or nhan_ai.DEFAULT_PATH
    lay_khoa = tham_so.get("khoa_acc") or (lambda _i: [])
    lock = threading.Lock()
    tom: dict = {}

    def mot(acc) -> None:
        if nc.manager.is_running(acc):
            with lock:
                kq.them_loi(acc.id, "đang mở trình duyệt — đóng rồi chạy lại")
            return
        giu = []
        for k in lay_khoa(str(acc.id)):
            if not k.acquire(blocking=False):
                for d in giu:
                    d.release()
                with lock:
                    kq.them_loi(acc.id, "đang bận đăng bài — chạy lại sau")
                return
            giu.append(k)
        dong = []
        try:
            try:
                dong.append(_mot_trang(nc, acc, "", "cá nhân", so))
            except Exception as exc:  # noqa: BLE001 — trang cá nhân hỏng vẫn đi tiếp các page
                dong.append(f"cá nhân: lỗi {str(exc)[:120]}")
            pages, loi = fbpage.list_managed_pages(acc.cookie)
            if loi and not pages:
                dong.append(f"fanpage: {loi}")
            for p in pages:
                ten = p.get("name") or p["id"]
                try:
                    dong.append(_mot_trang(nc, acc, p["id"], ten, so))
                except Exception as exc:  # noqa: BLE001 — một page hỏng không dừng page khác
                    dong.append(f"{ten}: lỗi {str(exc)[:120]}")
            with lock:
                kq.them_ok(acc.id)
                tom[str(acc.id)] = dong
            nc.log(f"{acc.id}: kiểm nhãn AI xong — " + " · ".join(dong))
        finally:
            for d in giu:
                d.release()
            try:
                nc.manager.close(acc, wait=6.0)
            except Exception:  # noqa: BLE001
                pass

    workers = max(1, min(int(nc.so_luong or 1), len(accs) or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(mot, accs))
    kq.du_lieu = tom
    kq.ghi_chu = " | ".join(f"{i}: " + " · ".join(d) for i, d in tom.items())
    return kq


dang_ky(Modun(ma=MA, ten="🤖 Kiểm nhãn AI", nhom="dang_bai", chay=chay,
              mo_ta="Lướt bài mới trên trang cá nhân và các fanpage của acc; bài video chưa có nhãn AI "
                    "thì sửa bài, bật nhãn rồi lưu."))
