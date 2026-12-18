"""Mo-dun KIỂM NHÃN AI (người dùng chốt 18/12): khách đăng tay, tool đi bật nhãn AI cho bài chưa có.

Chạy trên ĐÚNG các trang người dùng chọn ở tab Auto fanpage (chuột phải trang): fanpage của trang
Công khai / Đặt lịch, trang cá nhân của acc ở tab Trang cá nhân. Mỗi trang: fbbusiness.kiem_nhan_ai mở
Firefox của acc, agent lướt bài mới -> có nhãn thì bỏ qua, chưa có thì Edit post -> bật nhãn -> lưu.
Sổ core/nhan_ai nhớ bài đã kiểm để lần sau chỉ xét bài mới.

tham_so:
  trang:    [{"job", "acc", "page" ("" = trang cá nhân), "ten"}] — cùng acc chạy lần lượt.
  khoa_acc: callable(acc_id) -> list[threading.Lock] — khoá của job đăng bài; đang bị giữ thì bỏ qua acc
            (không giành trình duyệt với lượt đăng).
  so_ghi:   đường dẫn sổ (test / chạy thử dùng file tạm).
KetQua.du_lieu = {job: "kiểm 5, bật 2, có sẵn 3" | "lỗi: ..." | "bỏ qua: ..."}.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from core import fbbusiness, nhan_ai
from core.modun import KetQua, Modun, NguCanh, dang_ky

MA = "kiem_nhan_ai"


def _dem(kq: dict) -> str:
    if not kq:
        return "0 bài mới"
    bat = sum(1 for v in kq.values() if v == "da_bat")
    san = sum(1 for v in kq.values() if v == "co_san")
    loi = sum(1 for v in kq.values() if v.startswith("loi"))
    s = f"kiểm {len(kq)}, bật {bat}, có sẵn {san}"
    return s + (f", lỗi {loi}" if loi else "")


def chay(nc: NguCanh, accs: list, tham_so: dict) -> KetQua:
    kq = KetQua()
    so = tham_so.get("so_ghi") or nhan_ai.DEFAULT_PATH
    lay_khoa = tham_so.get("khoa_acc") or (lambda _i: [])
    theo_acc: dict = {}
    for t in tham_so.get("trang") or []:
        theo_acc.setdefault(str(t["acc"]), []).append(t)
    lock = threading.Lock()

    def ghi(job: str, chu: str) -> None:
        with lock:
            kq.du_lieu[job] = chu

    def mot(acc) -> None:
        trang = theo_acc.get(str(acc.id)) or []
        if not trang:
            return

        def bo_qua(ly_do: str) -> None:
            for t in trang:
                ghi(t["job"], f"bỏ qua: {ly_do}")
            with lock:
                kq.them_loi(acc.id, ly_do)

        if nc.manager.is_running(acc):
            bo_qua("acc đang mở trình duyệt — đóng rồi chạy lại")
            return
        giu = []
        for k in lay_khoa(str(acc.id)):
            if not k.acquire(blocking=False):
                for d in giu:
                    d.release()
                bo_qua("acc đang bận đăng bài — chạy lại sau")
                return
            giu.append(k)
        try:
            for t in trang:
                page = str(t.get("page") or "")
                khoa = f"page:{page}" if page else f"acc:{acc.id}"
                ten = t.get("ten") or page or "trang cá nhân"
                try:
                    ra = fbbusiness.kiem_nhan_ai(nc.manager, acc, page, da_kiem=nhan_ai.da_kiem(khoa, so),
                                                 toi_da=nhan_ai.toi_da(khoa, so),
                                                 log=lambda m, ten=ten: nc.log(f"{ten} ({acc.id}): {m}"))
                    nhan_ai.ghi(khoa, ra, so)
                    ghi(t["job"], _dem(ra))
                except Exception as exc:  # noqa: BLE001 — một trang hỏng không dừng trang khác
                    ghi(t["job"], f"lỗi: {str(exc)[:160]}")
                nc.log(f"Kiểm nhãn AI — {ten} ({acc.id}): {kq.du_lieu.get(t['job'])}")
            with lock:
                kq.them_ok(acc.id)
        finally:
            for d in giu:
                d.release()
            try:
                nc.manager.close(acc, wait=6.0)
            except Exception:  # noqa: BLE001
                pass

    accs = [a for a in accs if str(a.id) in theo_acc]
    if accs:
        with ThreadPoolExecutor(max_workers=max(1, min(int(nc.so_luong or 1), len(accs)))) as pool:
            list(pool.map(mot, accs))
    so_loi = sum(1 for v in kq.du_lieu.values() if not v.startswith("kiểm") and v != "0 bài mới")
    kq.ghi_chu = f"{len(kq.du_lieu)} trang" + (f", {so_loi} trang lỗi / bỏ qua" if so_loi else "")
    return kq


dang_ky(Modun(ma=MA, ten="🤖 Kiểm nhãn AI", nhom="dang_bai", chay=chay,
              mo_ta="Ở tab Auto fanpage, chuột phải trang: lướt bài mới của fanpage / trang cá nhân; bài "
                    "video chưa có nhãn AI thì sửa bài, bật nhãn rồi lưu."))
