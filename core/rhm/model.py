# -*- coding: utf-8 -*-
# CHEP NGUYEN tu tool LVC Read Hotmail (D:\congcode\LVC readrehotmail) — chi doi duong import.
# Sua o tool goc roi chay lai scratch port_rhm.py, dung sua tay o day.
"""Cấu trúc dữ liệu chung cho mọi cách đọc mail."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MailMessage:
    """Một email đã chuẩn hóa, dùng chung cho cả 4 tab."""
    uid: str = ""
    date: str = ""
    from_name: str = ""
    from_addr: str = ""
    subject: str = ""
    body_text: str = ""   # text thuần (để tách OTP + xem nhanh)
    body_html: str = ""   # HTML gốc (để hiển thị đẹp nếu có)
    code: str = ""        # mã OTP tách được từ mail này (nếu có)

    @property
    def sender(self) -> str:
        if self.from_name and self.from_addr:
            return f"{self.from_name} <{self.from_addr}>"
        return self.from_addr or self.from_name


@dataclass
class ReadResult:
    """Kết quả một lần đọc: danh sách mail + mã tổng + thông tin lỗi/nguồn."""
    ok: bool = True
    error: str = ""
    code: str = ""                       # mã OTP nổi bật nhất (nếu lấy OTP)
    messages: list[MailMessage] = field(default_factory=list)
    source: str = ""                     # tên cách đọc (Graph/IMAP/...)
    new_refresh_token: str = ""          # refresh_token mới MS xoay vòng (nếu khác) -> lưu lại
