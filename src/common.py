#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
COMMON.PY - CÁC HÀM TIỆN ÍCH DÙNG CHUNG TRONG MẠNG P2P BITTORRENT
Bao gồm:
  1. Cấu hình màu ANSI cho log Terminal
  2. Hàm tính mã băm SHA-256 (từng chunk và toàn file)
  3. Mã hóa / Giải mã Bitfield (biểu diễn danh sách chunk đã có)
  4. Giao tiếp Socket TCP với Tracker
  5. ThreadedServer đa luồng
"""

import os
import sys
import time
import json
import socket
import hashlib
import threading
import socketserver

# Cấu hình hằng số mạng
HEARTBEAT = 1.0       # Chu kỳ peer gửi báo cáo (heartbeat) lên Tracker (1s/lần)
PEER_TIMEOUT = 4.0    # Tracker coi peer là "chết / rớt mạng" nếu quá 4s không báo cáo
SOCK_TIMEOUT = 3.0    # Timeout kết nối socket khi tải chunk từ peer khác (3s)
COOLDOWN = 5.0        # Sau khi một peer bị lỗi, tạm dừng 5s rồi mới thử kết nối lại
DEFAULT_CHUNK = 256 * 1024  # Kích thước mỗi chunk mặc định: 256 KB

# Bật màu ANSI trên Windows Terminal
if os.name == "nt":
    os.system("")

COL = dict(
    red="\033[91m", green="\033[92m", yellow="\033[93m", blue="\033[94m",
    magenta="\033[95m", cyan="\033[96m", grey="\033[90m", bold="\033[1m",
    reset="\033[0m"
)
_log_lock = threading.Lock()

def log(name, tag, msg, color="reset"):
    """In log có màu sắc, định dạng thời gian chuẩn: HH:MM:SS.mmm [TÊN_PEER] [TAG] Nội dung"""
    t = time.time()
    ts = time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % (int(t * 1000) % 1000)
    with _log_lock:
        print("%s%s%s %s[%s] %-10s%s%s" % (
            COL["grey"], ts, COL["reset"],
            COL[color], name, tag, msg, COL["reset"]
        ), flush=True)

def sha(data: bytes) -> str:
    """Tính mã băm SHA-256 của một khối dữ liệu (dùng để kiểm tra từng chunk)"""
    return hashlib.sha256(data).hexdigest()

def file_sha256(path: str) -> str:
    """Tính mã băm SHA-256 của toàn bộ file trên ổ đĩa (đọc từng block 1MB)"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()

def mb(x) -> str:
    """Đổi byte sang MB hiển thị cho gọn"""
    return "%.1f MB" % (x / 1048576.0)

# ============================================================================
# BITFIELD: MÃ HÓA DANH SÁCH CHUNK ĐÃ SỞ HỮU THÀNH CHUỖI HEX
# ============================================================================
def bf_encode(have: set, n: int) -> str:
    """
    Chuyển tập hợp các index chunk đã có thành chuỗi Hex để gửi qua mạng.
    Ví dụ có 8 chunk, máy đang có chunk 0, 1, 2 -> bytearray = 00000111 (nhị phân) -> hex
    """
    b = bytearray((n + 7) // 8)
    for i in have:
        b[i // 8] |= 1 << (i % 8)
    return b.hex()

def bf_decode(h: str, n: int) -> set:
    """Giải mã chuỗi Hex nhận từ mạng thành tập hợp các index chunk mà peer đó có."""
    b = bytes.fromhex(h)
    return {i for i in range(n) if (b[i // 8] >> (i % 8)) & 1}

# ============================================================================
# GIAO TIẾP VỚI TRACKER QUA SOCKET TCP (1 REQUEST JSON / 1 KẾT NỐI)
# ============================================================================
def tracker_call(addr: str, req: dict, timeout=2.0) -> dict:
    """Gửi 1 dòng JSON lên Tracker và nhận lại 1 dòng JSON phản hồi."""
    host, port = addr.rsplit(":", 1)
    with socket.create_connection((host, int(port)), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall((json.dumps(req) + "\n").encode("utf-8"))
        line = s.makefile("rb").readline()
        if not line:
            raise ConnectionError("Tracker đã đóng kết nối")
        return json.loads(line.decode("utf-8"))

class ThreadedServer(socketserver.ThreadingTCPServer):
    """Server TCP đa luồng, mỗi kết nối client được xử lý ở 1 thread riêng biệt."""
    allow_reuse_address = True
    daemon_threads = True
