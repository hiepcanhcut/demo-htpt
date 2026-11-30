#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GIAI ĐOẠN 2: TRACKER - MÁY CHỦ QUẢN LÝ DANH BẠ PEER & PHÁT HIỆN CHURN
Nhiệm vụ:
  1. Đóng vai trò "Tổng đài danh bạ" (KHÔNG LƯU FILE DỮ LIỆU)
  2. Tiếp nhận đăng ký từ Seeder và Leecher qua bản tin JSON 'announce'
  3. Quản lý Bitfield: Ghi nhận máy nào đang có những chunk nào
  4. Trả về danh sách Peer đang hoạt động (Alive) khi có Leecher yêu cầu qua bản tin 'peers'
  5. Luồng ngầm Reaper: Quét mỗi 0.5s, nếu máy nào quá 4s không gửi Heartbeat thì đánh dấu EXPIRED (Churn)
"""

import os
import sys
import time
import json
import threading
import argparse
import socketserver
from common import (
    HEARTBEAT, PEER_TIMEOUT, ThreadedServer,
    bf_encode, bf_decode, log, COL
)

class QuanLyTracker:
    """Quản lý trạng thái tập trung trong bộ nhớ RAM của Tracker."""
    def __init__(self):
        self.files = {}          # Dictionary: file_id -> thông tin file & danh sách peers
        self.lock = threading.Lock() # Khóa đồng bộ đa luồng để tránh xung đột dữ liệu

    def xu_ly_announce(self, req: dict) -> dict:
        """
        Xử lý khi có một Peer (Seeder hoặc Leecher) gửi bản tin 'announce' lên Tracker.
        Bản tin gồm: file_id, num_chunks, file_hash, host, port, bitfield, role.
        """
        fid = req["file_id"]
        num_chunks = int(req["num_chunks"])
        key = f"{req['host']}:{req['port']}"
        chunk_da_co = bf_decode(req["bitfield"], num_chunks)

        with self.lock:
            # 1. Nếu file này chưa từng đăng ký ở Tracker thì đăng ký mới
            file_info = self.files.get(fid)
            if file_info is None:
                file_info = {
                    "name": req["file_name"],
                    "n": num_chunks,
                    "hash": req["file_hash"],
                    "peers": {}
                }
                self.files[fid] = file_info
                log("TRACKER", "REGISTER", f"Đăng ký file mới: '{file_info['name']}' (ID: {fid}) | {num_chunks} chunk", "yellow")
            
            # Kiểm tra xem metadata có khớp với file đã lưu không
            elif file_info["n"] != num_chunks or file_info["hash"] != req["file_hash"]:
                log("TRACKER", "REJECT", f"Từ chối {req['name']}: Metadata không khớp file đã đăng ký", "red")
                return {"ok": False, "error": "metadata mismatch"}

            # 2. Cập nhật thông tin Peer trong danh bạ
            peer = file_info["peers"].get(key)
            role = req["role"]
            
            # Trường hợp Peer mới tham gia mạng lần đầu (JOIN)
            if peer is None:
                file_info["peers"][key] = peer = {
                    "name": req["name"],
                    "host": req["host"],
                    "port": req["port"],
                    "have": chunk_da_co,
                    "last": time.time(),
                    "alive": True,
                    "role": role
                }
                log("TRACKER", "JOIN", f"{peer['name']} ({role}) {key} đã tham gia mạng, có {len(chunk_da_co)}/{num_chunks} chunk", "yellow")
                return {"ok": True}

            # Trường hợp Peer sống lại sau khi tưởng là đã chết
            if not peer["alive"]:
                peer["alive"] = True
                log("TRACKER", "ALIVE", f"{peer['name']} đã gửi lại tín hiệu -> Kích hoạt trở lại!", "yellow")

            # Trường hợp Leecher tải đủ 100% chunk và thăng cấp thành Seeder
            if role != peer["role"]:
                peer["role"] = role
                log("TRACKER", "ROLE", f"{peer['name']} đã tải đủ 100% chunk -> Thăng cấp thành SEEDER!", "yellow")

            # Cập nhật danh sách chunk sở hữu và thời điểm điểm danh mới nhất
            so_chunk_cu = len(peer["have"])
            peer["have"] = chunk_da_co
            peer["last"] = time.time()

            # In log cập nhật tiến độ định kỳ
            if len(chunk_da_co) != so_chunk_cu and (len(chunk_da_co) % 8 == 0 or len(chunk_da_co) == num_chunks):
                log("TRACKER", "UPDATE", f"{peer['name']} cập nhật: Đã có {len(chunk_da_co)}/{num_chunks} chunk chuẩn", "yellow")

        return {"ok": True}

    def tra_ve_danh_sach_peers(self, fid: str) -> dict:
        """
        Khi một Leecher cần tải file, nó gửi yêu cầu 'peers' kèm file_id.
        Tracker lọc và chỉ trả về các máy ĐANG HOẠT ĐỘNG (alive == True).
        """
        with self.lock:
            file_info = self.files.get(fid)
            if not file_info:
                return {"ok": False, "peers": []}
            
            danh_sach = [
                {
                    "name": p["name"],
                    "host": p["host"],
                    "port": p["port"],
                    "role": p["role"],
                    "bitfield": bf_encode(p["have"], file_info["n"])
                }
                for p in file_info["peers"].values() if p["alive"]
            ]
            return {"ok": True, "peers": danh_sach}

    def luong_quet_churn(self):
        """
        Luồng chạy ngầm liên tục mỗi 0.5s để phát hiện máy rớt mạng (Churn).
        Nếu máy nào quá PEER_TIMEOUT (4 giây) không gửi Heartbeat thì gạch tên!
        """
        while True:
            time.sleep(0.5)
            hien_tai = time.time()
            with self.lock:
                for file_info in self.files.values():
                    for peer in file_info["peers"].values():
                        if peer["alive"] and (hien_tai - peer["last"] > PEER_TIMEOUT):
                            peer["alive"] = False
                            qua_han = hien_tai - peer["last"]
                            log("TRACKER", "EXPIRED", f"{peer['name']} quá hạn báo cáo ({qua_han:.1f}s > 4.0s) -> ĐÁNH DẤU RỚT MẠNG (CHURN), không chia sẻ cho peer khác nữa!", "red")

class XuLyKetNoiTracker(socketserver.StreamRequestHandler):
    """Xử lý từng kết nối TCP Socket gửi tới cổng của Tracker."""
    def handle(self):
        try:
            self.request.settimeout(5.0)
            dong_yeu_cau = self.rfile.readline()
            if not dong_yeu_cau:
                return
            req = json.loads(dong_yeu_cau.decode("utf-8"))
            tracker = self.server.quan_ly

            if req.get("op") == "announce":
                res = tracker.xu_ly_announce(req)
            elif req.get("op") == "peers":
                res = tracker.tra_ve_danh_sach_peers(req["file_id"])
            else:
                res = {"ok": False, "error": "Lệnh không hợp lệ"}

            self.wfile.write((json.dumps(res) + "\n").encode("utf-8"))
        except (OSError, ValueError, KeyError):
            pass

def chay_tracker(port: int = 9000):
    """Hàm khởi động máy chủ Tracker."""
    server = ThreadedServer(("0.0.0.0", port), XuLyKetNoiTracker)
    server.quan_ly = QuanLyTracker()
    
    # Bật luồng ngầm quét Churn
    t_reaper = threading.Thread(target=server.quan_ly.luong_quet_churn, daemon=True)
    t_reaper.start()

    log("TRACKER", "READY", f"Tracker đang lắng nghe tại 0.0.0.0:{port} (Heartbeat={HEARTBEAT}s, Timeout={PEER_TIMEOUT}s)", "yellow")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Đã dừng Tracker.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Giai đoạn 2: Tracker quản lý danh bạ P2P")
    parser.add_argument("--port", type=int, default=9000, help="Cổng lắng nghe (mặc định: 9000)")
    args = parser.parse_args()
    chay_tracker(args.port)
