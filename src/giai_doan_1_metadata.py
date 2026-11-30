#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GIAI ĐOẠN 1: CHUẨN BỊ FILE DỮ LIỆU & TẠO METADATA (SIÊU DỮ LIỆU)
Nhiệm vụ:
  1. Tạo file dữ liệu mẫu ngẫu nhiên (VD: test.bin 24 MB)
  2. Cắt nhỏ file thành 96 chunk (mỗi chunk 256 KB)
  3. Băm SHA-256 từng chunk độc lập để lấy "dấu vân tay" của từng mảnh
  4. Băm SHA-256 toàn bộ file để lấy mã băm tổng
  5. Đóng gói tất cả vào file JSON (test.meta.json) để chia sẻ cho các Peer
"""

import os
import sys
import json
import time
import hashlib
import argparse
from src.common import DEFAULT_CHUNK, sha, file_sha256, mb, COL

def tao_file_mau(ten_file: str, dung_luong_mb: float = 24.0):
    """
    Tạo một file dữ liệu nhị phân ngẫu nhiên bằng os.urandom.
    Mỗi lần ghi 1 MB cho đến khi đủ dung lượng yêu cầu.
    """
    tong_byte = int(dung_luong_mb * 1048576)
    con_lai = tong_byte
    print(f"[*] Đang tạo file ngẫu nhiên '{ten_file}' ({mb(tong_byte)})...")
    with open(ten_file, "wb") as f:
        while con_lai > 0:
            ghi = min(con_lai, 1 << 20)  # Ghi từng block 1 MB
            f.write(os.urandom(ghi))
            con_lai -= ghi
    print(f"{COL['green']}[OK] Đã tạo thành công: {ten_file} ({mb(tong_byte)}){COL['reset']}")

def tao_metadata(ten_file: str, chunk_size: int = DEFAULT_CHUNK, dia_chi_tracker: str = "127.0.0.1:9000", file_meta_out: str = None):
    """
    Đọc file dữ liệu, cắt thành từng chunk 'chunk_size', băm SHA-256 từng chunk,
    và ghi toàn bộ thông tin vào file metadata dạng JSON.
    """
    if not os.path.exists(ten_file):
        print(f"{COL['red']}[LỖI] File '{ten_file}' không tồn tại! Hãy tạo file trước.{COL['reset']}")
        return None

    kich_thuoc_file = os.path.getsize(ten_file)
    danh_sach_hash_chunk = []
    hasher_toan_file = hashlib.sha256()

    print(f"[*] Đang cắt file và băm SHA-256 từng chunk ({chunk_size} byte/chunk)...")
    with open(ten_file, "rb") as f:
        while True:
            chunk_data = f.read(chunk_size)
            if not chunk_data:
                break
            # Cập nhật mã băm toàn file
            hasher_toan_file.update(chunk_data)
            # Tính mã băm riêng cho từng chunk này
            danh_sach_hash_chunk.append(sha(chunk_data))

    hash_toan_file = hasher_toan_file.hexdigest()
    
    # Cấu trúc file metadata chuẩn P2P
    metadata = {
        "file_name": os.path.basename(ten_file),
        "file_id": hash_toan_file[:16],            # ID ngắn gọn định danh file (16 ký tự đầu)
        "file_size": kich_thuoc_file,              # Kích thước file tính bằng byte
        "chunk_size": chunk_size,                  # Kích thước 1 chunk (262144 byte = 256 KB)
        "num_chunks": len(danh_sach_hash_chunk),   # Tổng số chunk (VD: 96 chunk)
        "chunk_hashes": danh_sach_hash_chunk,      # Mảng 96 mã băm SHA-256 của từng chunk
        "file_hash": hash_toan_file,               # Mã băm SHA-256 của toàn bộ file gốc
        "tracker": dia_chi_tracker,                # Địa chỉ IP:Port của Tracker quản lý file này
        "created": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    out_path = file_meta_out or (os.path.splitext(ten_file)[0] + ".meta.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    in_tom_tat_metadata(metadata, out_path)
    return metadata

def in_tom_tat_metadata(meta: dict, path: str):
    """In ra tóm tắt nội dung file metadata để kiểm tra."""
    print(f"\n{COL['green']}{COL['bold']}[META] ĐÃ TẠO FILE METADATA THÀNH CÔNG: {path}{COL['reset']}")
    print(f"  • Tên file dữ liệu: {meta['file_name']}")
    print(f"  • File ID         : {meta['file_id']}")
    print(f"  • Dung lượng tổng : {meta['file_size']} byte ({mb(meta['file_size'])})")
    print(f"  • Kích thước chunk: {meta['chunk_size']} byte (256 KB)")
    print(f"  • Tổng số chunk   : {meta['num_chunks']} chunk")
    print(f"  • SHA-256 toàn file: {meta['file_hash']}")
    print(f"  • Địa chỉ Tracker : {meta['tracker']}")
    print(f"  • 3 mã băm chunk đầu tiên:")
    for i in range(min(3, meta["num_chunks"])):
        print(f"      Chunk #{i:03d}: {meta['chunk_hashes'][i]}")
    print(f"  ... (đủ {meta['num_chunks']} hash chunk trong file metadata)\n")

def doc_metadata(path: str) -> dict:
    """Đọc file metadata JSON từ đĩa."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Giai đoạn 1: Chuẩn bị file và tạo Metadata P2P")
    parser.add_argument("--gen", action="store_true", help="Tạo file dữ liệu mẫu")
    parser.add_argument("--file", default="test.bin", help="Tên file dữ liệu (mặc định: test.bin)")
    parser.add_argument("--size", type=float, default=24.0, help="Dung lượng MB (mặc định: 24 MB)")
    parser.add_argument("--tracker", default="127.0.0.1:9000", help="Địa chỉ Tracker (mặc định: 127.0.0.1:9000)")
    args = parser.parse_args()

    # Nếu file chưa có hoặc có tham số --gen thì tạo file
    if args.gen or not os.path.exists(args.file):
        tao_file_mau(args.file, args.size)

    # Tạo metadata
    tao_metadata(args.file, DEFAULT_CHUNK, args.tracker)
