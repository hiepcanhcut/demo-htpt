"""
=============================================================================
GIAI ĐOẠN 5: KIỂM TRA TÍNH TOÀN VẸN (SHA-256 HASH VERIFICATION)
=============================================================================
Ý nghĩa & Vai trò:
- Sau khi toàn bộ các chunk được tải từ nhiều nút phân tán (kể cả từ nút đối tác
  không đáng tin cậy) và ghép thành file cuối cùng, bước này chứng minh tính toàn vẹn
  toán học của file.
- Tính toán mã băm SHA-256 của file gốc ban đầu và file do Leecher ráp lại.
- So sánh từng ký tự:
    + Nếu trùng khớp 100%: Dữ liệu tải về chính xác tuyệt đối, không thiếu một byte nào.
    + Nếu sai lệch: Có chunk bị lỗi hoặc can thiệp trên đường truyền mạng.
=============================================================================
"""

import sys
import os
import argparse
from common import log, C, file_sha256


def kiem_tra_toan_ven(file_goc: str, file_tai_ve: str) -> bool:
    """
    So sánh SHA-256 của 2 tệp.
    """
    if not os.path.exists(file_goc):
        log(f"{C.RED}[LỖI] Không tìm thấy file gốc: {file_goc}{C.RESET}")
        return False

    if not os.path.exists(file_tai_ve):
        log(f"{C.RED}[LỖI] Không tìm thấy file tải về: {file_tai_ve}{C.RESET}")
        return False

    size_goc = os.path.getsize(file_goc)
    size_tai = os.path.getsize(file_tai_ve)

    log(f"{C.BOLD}{C.CYAN}--- BẮT ĐẦU KIỂM TRA TÍNH TOÀN VẸN DỮ LIỆU ---{C.RESET}")
    log(f"1. Tệp gốc:      {file_goc} ({size_goc:,} bytes)")
    log(f"2. Tệp tải về:   {file_tai_ve} ({size_tai:,} bytes)")

    log("Đang tính toán mã băm SHA-256...")
    hash_goc = file_sha256(file_goc)
    hash_tai = file_sha256(file_tai_ve)

    log(f"-> SHA-256 Gốc:     {C.YELLOW}{hash_goc}{C.RESET}")
    log(f"-> SHA-256 Tải về:  {C.YELLOW}{hash_tai}{C.RESET}")

    if hash_goc == hash_tai:
        log(f"{C.BOLD}{C.GREEN}[KẾT QUẢ: THÀNH CÔNG] Hai mã băm TRÙNG KHỚP HOÀN TOÀN (100%)!{C.RESET}")
        log(f"{C.GREEN}File tải về nguyên vẹn, không có bất kỳ byte nào bị hỏng hay mất mát.{C.RESET}")
        return True
    else:
        log(f"{C.BOLD}{C.RED}[KẾT QUẢ: THẤT BẠI] Mã băm KHÔNG TRÙNG KHỚP! Dữ liệu đã bị sai lệch.{C.RESET}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Kiểm tra SHA-256 giữa file gốc và file tải về")
    parser.add_argument("file_goc", nargs="?", default="test.bin", help="Đường dẫn file gốc (vd: test.bin)")
    parser.add_argument("file_tai_ve", nargs="?", default="down_L1.bin", help="Đường dẫn file tải về (vd: down_L1.bin)")

    args = parser.parse_args()
    thanh_cong = kiem_tra_toan_ven(args.file_goc, args.file_tai_ve)
    sys.exit(0 if thanh_cong else 1)


if __name__ == "__main__":
    main()
