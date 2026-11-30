#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GIAI ĐOẠN 3: SEEDER - MÁY CHỦ CHIA SẺ FILE HOÀN CHỈNH
Nhiệm vụ:
  1. Nạp file dữ liệu gốc và kiểm tra khớp với file metadata
  2. Sở hữu toàn bộ 100% chunk (đủ 96/96 chunk)
  3. Mở một Server TCP (VD: Port 9101, 9102) lắng nghe các yêu cầu xin chunk từ Leecher
  4. Đọc dữ liệu từ đĩa và truyền qua TCP Socket kèm log UPLOAD
  5. Luồng gửi Heartbeat định kỳ 1.0s lên Tracker để duy trì trạng thái Online trong danh bạ
  6. Hỗ trợ chế độ thử nghiệm '--corrupt': Cố tình làm sai dữ liệu của một số chunk (VD: chunk 5, 17) để kiểm thử tính năng bảo mật
"""

import os
import sys
import time
import json
import threading
import argparse
import socketserver
from src.common import (
    HEARTBEAT, ThreadedServer, bf_encode,
    file_sha256, tracker_call, log, COL
)
from src.giai_doan_1_metadata import doc_metadata

class NutMangPeer:
    """Đại diện cho phần phục vụ dữ liệu (Server) của một Peer trong mạng."""
    def __init__(self, ten, meta, host, port, duong_dan_file, chunk_da_co, do_tre=0.2, corrupt=()):
        self.name = ten
        self.meta = meta
        self.host = host
        self.port = port
        self.path = duong_dan_file
        self.have = set(chunk_da_co)        # Tập hợp các index chunk đang sở hữu
        self.delay = do_tre                 # Giây trễ nhân tạo trước khi gửi mỗi chunk
        self.corrupt = set(corrupt)         # Danh sách các chunk cố tình sửa sai để thử nghiệm
        self.lock = threading.RLock()
        self.n = meta["num_chunks"]
        self.cs = meta["chunk_size"]
        self.size = meta["file_size"]

    def do_dai_chunk(self, i: int) -> int:
        """Tính kích thước của chunk thứ i (chunk cuối cùng có thể nhỏ hơn 256KB)."""
        return min(self.cs, self.size - i * self.cs)

    def doc_chunk_tu_dia(self, i: int) -> bytes:
        """Nhảy đến vị trí byte tương ứng và đọc dữ liệu chunk từ đĩa cứng."""
        with open(self.path, "rb") as f:
            f.seek(i * self.cs)
            return f.read(self.do_dai_chunk(i))

class XuLyYeuCauChunk(socketserver.StreamRequestHandler):
    """
    Xử lý khi có một Leecher kết nối tới cổng TCP của Seeder để xin chunk.
    Giao thức:
      1. Leecher gửi 1 dòng JSON: {"op": "get", "file_id": ..., "index": 5, "from": "L1"}
      2. Seeder kiểm tra mình có chunk đó không.
      3. Seeder trả về: 1 dòng JSON header {"ok": true, "index": 5, "size": 262144} + khối byte dữ liệu thô.
    """
    def _tra_ve(self, obj: dict, data: bytes = b""):
        self.wfile.write((json.dumps(obj) + "\n").encode("utf-8") + data)

    def handle(self):
        node = self.server.node
        try:
            self.request.settimeout(10.0)
            dong_yeu_cau = self.rfile.readline()
            if not dong_yeu_cau:
                return
            req = json.loads(dong_yeu_cau.decode("utf-8"))

            # Kiểm tra yêu cầu hợp lệ và đúng file_id
            if req.get("op") != "get" or req.get("file_id") != node.meta["file_id"]:
                return self._tra_ve({"ok": False, "error": "Yêu cầu không hợp lệ"})

            i = int(req["index"])
            with node.lock:
                co_chunk = (i in node.have)
                tong_co = len(node.have)

            if not co_chunk:
                return self._tra_ve({"ok": False, "error": "Máy chưa có chunk này"})

            # Tạo độ trễ nhân tạo nếu có cấu hình (để mắt người kịp quan sát demo)
            if node.delay:
                time.sleep(node.delay)

            # Đọc dữ liệu chunk từ file trên đĩa
            data = node.doc_chunk_tu_dia(i)

            # NẾU NẰM TRONG DANH SÁCH THỬ NGHIỆM LỖI (--corrupt): CỐ TÌNH ĐẢO BIT ĐỂ GÂY SAI HASH
            if i in node.corrupt:
                data = bytes([data[0] ^ 0xFF]) + data[1:]  # Đảo byte đầu tiên
                log(node.name, "INJECT", f"Chunk #{i:03d} bị CỐ TÌNH làm sai lệch dữ liệu trước khi gửi cho {req.get('from', '?')}", "magenta")

            # Gửi dữ liệu qua kết nối TCP cho Leecher
            self._tra_ve({"ok": True, "index": i, "size": len(data)}, data)

            if i not in node.corrupt:
                log(node.name, "UPLOAD", f"Gửi chunk #{i:03d} cho {req.get('from', '?')} (mình đang có {tong_co}/{node.n} chunk)", "blue")

        except (OSError, ValueError, KeyError):
            pass

def gui_bao_cao_len_tracker(node: NutMangPeer, tracker_addr: str):
    """Gửi bản tin JSON announce điểm danh với Tracker."""
    with node.lock:
        bf = bf_encode(node.have, node.n)
        role = "seeder" if len(node.have) == node.n else "leecher"
    
    return tracker_call(tracker_addr, {
        "op": "announce",
        "file_id": node.meta["file_id"],
        "file_name": node.meta["file_name"],
        "num_chunks": node.n,
        "file_hash": node.meta["file_hash"],
        "name": node.name,
        "role": role,
        "host": node.host,
        "port": node.port,
        "bitfield": bf
    })

def luong_heartbeat(node: NutMangPeer, tracker_addr: str):
    """Luồng ngầm gửi heartbeat đều đặn mỗi 1 giây để Tracker không coi là đã chết."""
    da_bao_loi = False
    while True:
        try:
            gui_bao_cao_len_tracker(node, tracker_addr)
            if da_bao_loi:
                log(node.name, "TRACKER", "Đã kết nối lại Tracker thành công!", "green")
            da_bao_loi = False
        except (OSError, ValueError):
            if not da_bao_loi:
                log(node.name, "TRACKER", f"Không liên lạc được Tracker tại {tracker_addr} (sẽ tự thử lại)", "red")
            da_bao_loi = True
        time.sleep(HEARTBEAT)

def khoi_dong_seeder(ten: str, meta_path: str, file_path: str, port: int, host: str = "127.0.0.1", delay: float = 0.2, corrupt_str: str = ""):
    """Khởi động tiến trình Seeder hoàn chỉnh."""
    meta = doc_metadata(meta_path)
    tracker = meta["tracker"]

    # Kiểm tra tính toàn vẹn của file trước khi chia sẻ
    if not os.path.exists(file_path):
        log(ten, "ERROR", f"File '{file_path}' không tồn tại!", "red")
        sys.exit(1)
    if os.path.getsize(file_path) != meta["file_size"] or file_sha256(file_path) != meta["file_hash"]:
        log(ten, "ERROR", f"File '{file_path}' bị sai lệch hash so với metadata!", "red")
        sys.exit(1)

    n = meta["num_chunks"]
    corrupt_chunks = {int(x) for x in corrupt_str.split(",") if x.strip()} if corrupt_str else set()

    # Tạo nút mạng có đầy đủ 100% chunk (0 đến n-1)
    node = NutMangPeer(ten, meta, host, port, file_path, set(range(n)), delay, corrupt_chunks)
    
    # Bật Server TCP lắng nghe tải lên
    server = ThreadedServer(("0.0.0.0", port), XuLyYeuCauChunk)
    server.node = node
    t_server = threading.Thread(target=server.serve_forever, daemon=True)
    t_server.start()

    # Bật luồng gửi Heartbeat lên Tracker
    t_hb = threading.Thread(target=luong_heartbeat, args=(node, tracker), daemon=True)
    t_hb.start()

    log(ten, "READY", f"Seeder sẵn sàng tại {host}:{port} | Sở hữu: {n}/{n} chunk | Tracker: {tracker}", "cyan")
    if corrupt_chunks:
        log(ten, "INJECT", f"CHẾ ĐỘ THỬ NGHIỆM LỖI: Sẽ cố tình gửi sai các chunk: {sorted(corrupt_chunks)}", "magenta")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log(ten, "STOP", "Seeder đã bị tắt đột ngột (Ctrl+C)", "red")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Giai đoạn 3: Seeder chia sẻ file P2P")
    parser.add_argument("--name", required=True, help="Tên Seeder (VD: S1, S2)")
    parser.add_argument("--port", type=int, required=True, help="Cổng TCP (VD: 9101, 9102)")
    parser.add_argument("--meta", default="test.meta.json", help="File metadata (test.meta.json)")
    parser.add_argument("--file", default="test.bin", help="File dữ liệu gốc (test.bin)")
    parser.add_argument("--host", default="127.0.0.1", help="Địa chỉ IP (mặc định: 127.0.0.1)")
    parser.add_argument("--delay", type=float, default=0.2, help="Độ trễ mỗi chunk gửi đi (giây)")
    parser.add_argument("--corrupt", default="", help="Danh sách chunk cố tình gửi sai (VD: 5,17)")
    args = parser.parse_args()

    khoi_dong_seeder(args.name, args.meta, args.file, args.port, args.host, args.delay, args.corrupt)
