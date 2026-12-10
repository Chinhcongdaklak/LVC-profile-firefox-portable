"""Mo-dun XOA PROFILE — nhom acc (22/11, nguoi dung: chuot phai duoi "Tao profile" them "Xoa profile").

KHAC "Xoa acc": GIU acc trong bang (cookie, mat khau, 2FA, proxy... con nguyen), CHI dong trinh duyet va
xoa thu muc profile tren dia (manager.delete). Lan sau Mo profile / dang bai se tu tao lai profile moi
(phien dang nhap trong profile cu mat -> phai dang nhap lai bang cookie/web). UI hoi truoc khi goi.
"""

from __future__ import annotations

import os

from core.modun import KetQua, Modun, NguCanh, dang_ky

MA = "xoa_profile"


def chay(nc: NguCanh, accs: list, tham_so: dict) -> KetQua:
    kq = KetQua()
    for a in accs:
        if not nc.manager.is_installed(a) and not os.path.isdir(nc.manager.account_dir(a)):
            kq.them_loi(a.id, "chưa có profile")
            continue
        nc.log(f"Đang xoá profile {a.id}...")
        try:
            nc.manager.delete(a, remove_folder=True)
        except Exception as exc:  # noqa: BLE001
            kq.them_loi(a.id, str(exc)[:160])
            continue
        if os.path.isdir(nc.manager.account_dir(a)):
            kq.them_loi(a.id, "không xoá hết được thư mục (file đang bị khoá?) — tắt trình duyệt rồi thử lại")
        else:
            kq.them_ok(a.id)
    kq.ghi_chu = f"đã xoá profile {kq.so_ok} acc (acc vẫn giữ trong bảng)"
    return kq


dang_ky(Modun(ma=MA, ten="🗑 Xoá profile", nhom="acc", chay=chay, can_profile=False,
              mo_ta="Xoá thư mục profile trên đĩa, GIỮ acc trong bảng (mở lại sẽ tự tạo profile mới)."))
