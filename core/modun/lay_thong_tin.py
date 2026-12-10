"""Mo-dun LAY THONG TIN ACC Facebook: TEN + AVATAR + NGAY SINH + GIOI TINH (mot nut, 27/11).

Hai duong khac han nhau (xem core/fbthongtin.py de biet vi sao):
  * TEN + AVATAR: HTTP bang cookie rieng cua acc, QUA PROXY CUA ACC -> nhanh, song song,
    khong mo trinh duyet.
  * NGAY SINH + GIOI TINH: BUOC phai mo trinh duyet (trang ho so "Chi tiet ve ban") -> tuan tu.

tham_so:
  ngay_sinh (mac dinh True)  — co mo trinh duyet lay ngay sinh + gioi tinh khong.
  avatar    (mac dinh True)  — co tai avatar khong (acc da co file thi bo qua).
  lam_moi   (mac dinh False) — True thi lay lai ca acc DA CO; False chi lay phan con thieu.
  so_luong  — so acc lay ten/avatar cung luc (mac dinh theo o "Luong").
  toi_da_ngay_sinh (0 = khong gioi han) — tran so acc mo browser MOT luot.
  tu_dong   (mac dinh False) — che do tu dong: acc da thu mo trinh duyet THU_TOI_DA lan ma van
             thieu (acc an ngay sinh/gioi tinh) thi thoi, khong mo mai.
"""

from __future__ import annotations

from core import fbthongtin as tt
from core.modun import KetQua, Modun, NguCanh, dang_ky

MA = "lay_thong_tin"

#: Che do tu dong: so lan mo trinh duyet toi da cho MOT acc ma van thieu ngay sinh / gioi tinh.
THU_TOI_DA = 2
KHOA_THU = "ho_so_thu"


def so_lan_thu(acc) -> int:
    try:
        return int((getattr(acc, "extra", None) or {}).get(KHOA_THU) or 0)
    except (TypeError, ValueError):
        return 0


def chay(nc: NguCanh, accs: list, tham_so: dict) -> KetQua:
    kq = KetQua()
    lay_ns = bool(tham_so.get("ngay_sinh", True))
    lam_moi = bool(tham_so.get("lam_moi", False))
    so_luong = int(tham_so.get("so_luong", 0) or nc.so_luong or 1)
    tran_ns = int(tham_so.get("toi_da_ngay_sinh", 0) or 0)
    lay_avatar = bool(tham_so.get("avatar", True))
    tu_dong = bool(tham_so.get("tu_dong", False))

    doi = False  # co gi moi thi moi luu store

    # ---- 1) TEN qua cookie (song song, khong mo trinh duyet)
    can_ten = list(accs) if lam_moi else tt.thieu_ten(accs)
    so_ten = 0
    if can_ten:
        nc.log(f"Lấy tên {len(can_ten)} acc bằng cookie (không mở trình duyệt)…")
        theo_id = {str(a.id): a for a in can_ten}
        items = [(str(a.id), a.cookie or "", a.get_proxy()) for a in can_ten]
        for r in tt.lay_ten_nhieu(items, workers=so_luong):
            acc = theo_id.get(r["id"])
            if acc is None:
                continue
            if r["ten"]:
                if tt.dat_ten(acc, r["ten"]):
                    doi = True
                so_ten += 1
                nc.log(f"{r['id']}: tên = {r['ten']}")
            else:
                kq.them_loi(r["id"], f"tên: {r['loi']}")
    else:
        nc.log("Mọi acc đã có tên — không cần lấy lại.")

    # ---- 1b) AVATAR qua cookie + proxy cua acc (song song, khong mo trinh duyet)
    so_av = 0
    if lay_avatar and nc.manager is not None:
        from core import avatar
        can_av = [a for a in accs if not avatar.co_avatar(str(a.id))
                  and tt.co_c_user(a.cookie or "")]
        if can_av:
            nc.log(f"Tải avatar {len(can_av)} acc bằng cookie (không mở trình duyệt)…")
            so_av = int(avatar.tai_nhieu(nc.manager, can_av, workers=so_luong,
                                         log=nc.log).get("ok", 0))

    # ---- 2) NGAY SINH + GIOI TINH qua trinh duyet (tuan tu — moi acc mot Firefox)
    so_ns = 0
    so_gt = 0
    bo_qua_tran = 0
    if lay_ns:
        can_ns = list(accs) if lam_moi else tt.thieu_ho_so(accs)
        if tu_dong:
            can_ns = [a for a in can_ns if so_lan_thu(a) < THU_TOI_DA]
        # Cookie chet thi mo browser cung vo ich -> bo qua cho nhanh.
        can_ns = [a for a in can_ns if tt.co_c_user(a.cookie or "")]
        if tran_ns > 0 and len(can_ns) > tran_ns:
            bo_qua_tran = len(can_ns) - tran_ns
            can_ns = can_ns[:tran_ns]
        if can_ns:
            nc.log(f"Lấy ngày sinh + giới tính {len(can_ns)} acc — phải mở trình duyệt, "
                   f"chạy lần lượt…")
        for acc in can_ns:
            r = tt.lay_bang_trinh_duyet(nc.manager, acc, log=nc.log)
            if tu_dong:                      # dem lan thu: acc an thong tin thi khong mo mai
                acc.extra[KHOA_THU] = so_lan_thu(acc) + 1
                doi = True
            if r["ngay_sinh"]:
                if tt.dat_ngay_sinh(acc, r["ngay_sinh"]):
                    doi = True
                so_ns += 1
                nc.log(f"{acc.id}: ngày sinh = {r['ngay_sinh']}")
            elif not tt.ngay_sinh_cua(acc):
                kq.them_loi(str(acc.id), f"ngày sinh: {r['loi']}")
            # Trang nay cung hien ten -> acc nao HTTP khong lay duoc thi vot o day.
            if r["ten"] and tt.dat_ten(acc, r["ten"]):
                doi = True
                so_ten += 1
            # Gioi tinh: trang co hien thi tien the lay luon (khong hien thi de nguoi dung dat tay).
            if r.get("gioi_tinh") and tt.dat_gioi_tinh(acc, r["gioi_tinh"]):
                doi = True
                so_gt += 1
                nc.log(f"{acc.id}: giới tính = {r['gioi_tinh']}")

    if doi and nc.store is not None:
        nc.store.save()

    for acc in accs:
        if tt.ten_cua(acc) or tt.ngay_sinh_cua(acc):
            kq.them_ok(str(acc.id))
    phan = [f"tên {so_ten}"]
    if lay_avatar:
        phan.append(f"avatar {so_av}")
    if lay_ns:
        phan.append(f"ngày sinh {so_ns}")
        phan.append(f"giới tính {so_gt}")
    kq.ghi_chu = "Đã lấy " + " · ".join(phan) + f" trên {len(accs)} acc"
    if bo_qua_tran:
        kq.ghi_chu += f" (còn {bo_qua_tran} acc để lượt sau)"
    kq.du_lieu = {"so_ten": so_ten, "so_ngay_sinh": so_ns, "so_gioi_tinh": so_gt, "so_avatar": so_av,
                  "con_lai": bo_qua_tran}
    return kq


dang_ky(Modun(ma=MA, ten="🪪 Lấy thông tin acc (tên · ngày sinh · giới tính · avatar)",
              nhom="acc", chay=chay,
              mo_ta="Tên + avatar lấy bằng cookie qua proxy của acc (nhanh); ngày sinh + giới "
                    "tính phải mở trình duyệt đọc trang hồ sơ."))
