"""
=============================================================================
GIAI ĐOẠN 4: LEECHER (NÚT TẢI VÀ CHIA SẺ ĐỒNG THỜI TRONG MẠNG P2P)
=============================================================================
Ý nghĩa & Vai trò:
- Leecher là nút mạng đang trong quá trình tải tệp về máy.
- Điểm cốt lõi tạo nên bản chất mạng P2P BitTorrent:
    + Vừa là CLIENT (kết nối tới các Seeder/Leecher khác để tải chunk còn thiếu).
    + Vừa là SERVER (mở cổng TCP lắng nghe và UPLOAD ngay các chunk mình ĐÃ TẢI XONG
      cho các Leecher khác cùng tải).
- Xử lý các tình huống thực tế của mạng phân tán:
    1. Churn (nút đối tác sập): Tự động phát hiện lỗi socket, timeout, đưa chunk vào
       hàng chờ tải lại từ nút khác.
    2. Data Corruption (dữ liệu độc hại / lỗi mạng): Sau khi nhận chunk, lập tức tính
       SHA-256 và so khớp với Metadata. Nếu sai thì HUỶ bỏ chunk rác, đưa vào danh sách
       tải lại từ Seeder chuẩn.
    3. Ghép nối hoàn tất (Assemble): Khi đủ tất cả các chunk, ráp thành file hoàn chỉnh.
=============================================================================
"""

import sys
import os
import time
import json
import socket
import threading
import random
import argparse
from typing import List, Dict, Set, Optional, Tuple

from src.common import (
    log, C, sha, file_sha256, bf_encode, bf_decode,
    tracker_call, ThreadedServer
)
from src.giai_doan_3_seeder import XuLyYeuCauChunk


class Leecher:
    """
    Lớp quản lý vòng đời và hoạt động của một nút Leecher P2P.
    """
    def __init__(self, ten_peer: str, file_meta: str, file_dau_ra: str,
                 dia_chi_tracker: Tuple[str, int] = ("127.0.0.1", 9000),
                 cong_upload: int = 9201, so_luong_worker: int = 4,
                 cooldown_churn: float = 3.0, delay_upload: float = 0.0):
        self.ten_peer = ten_peer
        self.file_meta = file_meta
        self.file_dau_ra = file_dau_ra
        self.dia_chi_tracker = dia_chi_tracker
        self.cong_upload = cong_upload
        self.so_luong_worker = so_luong_worker
        self.cooldown_churn = cooldown_churn
        self.delay_upload = delay_upload

        # Đọc thông tin tệp từ Metadata
        with open(file_meta, "r", encoding="utf-8") as f:
            self.meta = json.load(f)

        self.tong_so_chunk = len(self.meta["pieces"])
        self.file_tam = self.file_dau_ra + ".part"

        # Khởi tạo file tạm .part có kích thước bằng đúng file gốc
        if not os.path.exists(self.file_tam):
            with open(self.file_tam, "wb") as f:
                f.truncate(self.meta["file_size"])

        # Quản lý trạng thái các chunk (Dùng Lock để an toàn đa luồng)
        self.khoa = threading.Lock()
        self.da_co_chunk: List[bool] = [False] * self.tong_so_chunk
        self.dang_tai_chunk: Set[int] = set()

        # Quản lý danh sách Peer từ Tracker
        self.danh_sach_peer: List[dict] = []
        # Ghi nhận thời gian cooldown cho các peer bị lỗi kết nối (Churn)
        self.peer_cooldown: Dict[str, float] = {}

        self.dang_chay = True
        self.so_chunk_da_xong = 0

    def bitfield_hien_tai(self) -> str:
        """Sinh chuỗi bitfield thể hiện các chunk nút này đang sở hữu."""
        with self.khoa:
            return bf_encode(self.da_co_chunk)

    def tim_chunk_can_tai(self) -> Optional[Tuple[int, dict]]:
        """
        Chiến lược chọn chunk:
        - Tìm các chunk mình chưa có và chưa có ai đang tải.
        - Lọc các Peer có chunk đó (dựa vào bitfield của họ) và không bị cooldown.
        - Trả về (chiso_chunk, thong_tin_peer).
        """
        with self.khoa:
            chunk_tiem_nang = []
            thoi_gian_hien_tai = time.time()

            for i in range(self.tong_so_chunk):
                if not self.da_co_chunk[i] and i not in self.dang_tai_chunk:
                    # Tìm peer có chunk này
                    peer_hop_le = []
                    for p in self.danh_sach_peer:
                        # Bỏ qua chính mình
                        if p.get("port") == self.cong_upload:
                            continue
                        
                        khoa_peer = f"{p['ip']}:{p['port']}"
                        if self.peer_cooldown.get(khoa_peer, 0) > thoi_gian_hien_tai:
                            continue # Peer đang bị tạm khóa do lỗi kết nối trước đó

                        # Kiểm tra xem peer này đã có chunk i chưa
                        bf = bf_decode(p.get("bitfield", ""), self.tong_so_chunk)
                        if bf[i]:
                            peer_hop_le.append(p)

                    if peer_hop_le:
                        chunk_tiem_nang.append((i, peer_hop_le))

            if not chunk_tiem_nang:
                return None

            # Chọn ngẫu nhiên 1 chunk trong danh sách hợp lệ để tránh xung đột
            chiso_chon, danh_sach_peer_chon = random.choice(chunk_tiem_nang)
            peer_chon = random.choice(danh_sach_peer_chon)
            
            # Đánh dấu đang tải
            self.dang_tai_chunk.add(chiso_chon)
            return (chiso_chon, peer_chon)

    def tai_mot_chunk(self, chiso: int, thong_tin_peer: dict) -> bool:
        """
        Kết nối TCP tới Peer để tải 1 chunk cụ thể.
        Sau khi nhận dữ liệu: KIỂM TRA MÃ HASH SHA-256 NGAY LẬP TỨC.
        """
        ip = thong_tin_peer["ip"]
        port = thong_tin_peer["port"]
        ten_peer_nguon = thong_tin_peer.get("name", f"{ip}:{port}")
        khoa_peer = f"{ip}:{port}"

        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(4.0) # Timeout 4 giây
            s.connect((ip, port))

            # Gửi yêu cầu lấy chunk
            yeu_cau = json.dumps({"op": "get", "piece": chiso}).encode() + b"\n"
            s.sendall(yeu_cau)

            # Đọc phản hồi header JSON từ Peer
            bo_dem = b""
            while b"\n" not in bo_dem:
                du_lieu = s.recv(1024)
                if not du_lieu:
                    break
                bo_dem += du_lieu

            if b"\n" not in bo_dem:
                raise Exception("Không nhận được phản hồi hợp lệ từ Peer")

            dong_header, phan_du = bo_dem.split(b"\n", 1)
            header = json.loads(dong_header.decode())

            if not header.get("ok"):
                raise Exception(f"Peer từ chối gửi chunk: {header.get('error')}")

            kich_thuoc_can_nhan = header["length"]
            du_lieu_chunk = phan_du

            # Đọc cho đến khi nhận đủ kích thước chunk
            while len(du_lieu_chunk) < kich_thuoc_can_nhan:
                goi_tin = s.recv(min(65536, kich_thuoc_can_nhan - len(du_lieu_chunk)))
                if not goi_tin:
                    break
                du_lieu_chunk += goi_tin

            s.close()

            if len(du_lieu_chunk) != kich_thuoc_can_nhan:
                raise Exception(f"Dữ liệu không trọn vẹn: nhận {len(du_lieu_chunk)}/{kich_thuoc_can_nhan} bytes")

            # =========================================================
            # KIỂM TRA TÍNH TOÀN VẸN (HASH VERIFICATION)
            # =========================================================
            hash_thuc_te = sha(du_lieu_chunk)
            hash_ky_vong = self.meta["pieces"][chiso]

            if hash_thuc_te != hash_ky_vong:
                log(f"{C.RED}[{self.ten_peer}] PHÁT HIỆN DỮ LIỆU LỖI! Chunk #{chiso:03d} từ {ten_peer_nguon} sai mã Hash SHA-256! HUỶ BỎ!{C.RESET}")
                # Cooldown peer gửi dữ liệu sai
                self.peer_cooldown[khoa_peer] = time.time() + 10.0
                return False

            # Ghi dữ liệu chunk vào đúng vị trí trong file tạm .part
            vi_tri_ghi = chiso * self.meta["piece_length"]
            with open(self.file_tam, "r+b") as f:
                f.seek(vi_tri_ghi)
                f.write(du_lieu_chunk)

            # Cập nhật trạng thái thành công
            with self.khoa:
                self.da_co_chunk[chiso] = True
                self.so_chunk_da_xong += 1
                phan_tram = (self.so_chunk_da_xong / self.tong_so_chunk) * 100
                da_ghi_mb = (self.so_chunk_da_xong * self.meta["piece_length"]) / (1024 * 1024)
                tong_mb = self.meta["file_size"] / (1024 * 1024)

            log(f"{C.GREEN}[{self.ten_peer}] CHUNK #{chiso:03d} OK (hash khớp) từ {ten_peer_nguon} | "
                f"{self.so_chunk_da_xong}/{self.tong_so_chunk} chunk ({phan_tram:5.1f}%) | "
                f"đã ghi {da_ghi_mb:.1f} MB/{tong_mb:.1f} MB{C.RESET}")
            return True

        except Exception as e:
            # Phát hiện Churn / Socket Error -> Ghi nhận Cooldown
            self.peer_cooldown[khoa_peer] = time.time() + self.cooldown_churn
            log(f"{C.YELLOW}[{self.ten_peer}] Mất kết nối tới {ten_peer_nguon} khi tải chunk #{chiso:03d} ({e}). Tạm ngưng nút này {self.cooldown_churn:.1f}s{C.RESET}")
            return False

    def luong_tai_worker(self, id_worker: int):
        """Tiểu trình công nhân: liên tục tìm và tải các chunk còn thiếu."""
        while self.dang_chay:
            # Kiểm tra xem đã tải xong toàn bộ file chưa
            with self.khoa:
                if self.so_chunk_da_xong >= self.tong_so_chunk:
                    break

            chon = self.tim_chunk_can_tai()
            if not chon:
                time.sleep(0.1) # Hàng đợi tạm thời trống hoặc chờ peer mới
                continue

            chiso_chunk, thong_tin_peer = chon
            thanh_cong = self.tai_mot_chunk(chiso_chunk, thong_tin_peer)

            # Xoá khỏi danh sách đang tải
            with self.khoa:
                self.dang_tai_chunk.discard(chiso_chunk)

    def luong_hoi_tracker(self):
        """Định kỳ hỏi Tracker để cập nhật danh sách các Peer mới tham gia mạng."""
        while self.dang_chay and self.so_chunk_da_xong < self.tong_so_chunk:
            try:
                # 1. Báo cáo bitfield hiện tại của mình cho Tracker
                bf = self.bitfield_hien_tai()
                tracker_call(self.dia_chi_tracker[0], self.dia_chi_tracker[1], "announce", {
                    "name": self.ten_peer,
                    "port": self.cong_upload,
                    "bitfield": bf
                })

                # 2. Lấy danh sách toàn bộ các peer hiện có
                tra_ve = tracker_call(self.dia_chi_tracker[0], self.dia_chi_tracker[1], "peers", {})
                if tra_ve and tra_ve.get("ok"):
                    with self.khoa:
                        self.danh_sach_peer = tra_ve.get("peers", [])
            except Exception as e:
                log(f"{C.RED}[{self.ten_peer}] Không kết nối được Tracker ({e}){C.RESET}")

            time.sleep(1.0) # 1 giây hỏi 1 lần

    def ghep_file_hoan_chinh(self):
        """Đổi tên file tạm .part thành file hoàn chỉnh."""
        if os.path.exists(self.file_dau_ra):
            os.remove(self.file_dau_ra)
        os.rename(self.file_tam, self.file_dau_ra)
        log(f"{C.BOLD}{C.GREEN}[{self.ten_peer}] HOÀN TẤT TẢI VỀ TOÀN BỘ 100%! Đã lưu file: {self.file_dau_ra}{C.RESET}")

    def chay(self):
        """Khởi chạy Leecher: Mở Server Upload + Khởi chạy Client Tải về song song."""
        log(f"{C.BOLD}{C.CYAN}[{self.ten_peer}] Khởi động Leecher tại cổng Upload {self.cong_upload}...{C.RESET}")

        # 1. Khởi chạy Server Upload (Chia sẻ ngay dữ liệu cho peer khác)
        server_upload = ThreadedServer(("0.0.0.0", self.cong_upload), XuLyYeuCauChunk)
        server_upload.file_path = self.file_tam # Chia sẻ từ file tạm
        server_upload.piece_length = self.meta["piece_length"]
        server_upload.piece_count = self.tong_so_chunk
        server_upload.peer_name = self.ten_peer
        server_upload.corrupt_piece = -1
        server_upload.sim_delay = self.delay_upload

        luong_upload = threading.Thread(target=server_upload.serve_forever, daemon=True)
        luong_upload.start()

        # 2. Khởi chạy luồng giao tiếp Tracker
        luong_tk = threading.Thread(target=self.luong_hoi_tracker, daemon=True)
        luong_tk.start()

        # 3. Khởi chạy các luồng Worker tải song song
        cac_worker = []
        for i in range(self.so_luong_worker):
            t = threading.Thread(target=self.luong_tai_worker, args=(i,), daemon=True)
            t.start()
            cac_worker.append(t)

        # Chờ đến khi tất cả chunk được tải xong
        for t in cac_worker:
            t.join()

        self.dang_chay = False
        server_upload.shutdown()

        # Ghép thành file chính thức
        self.ghep_file_hoan_chinh()


def main():
    parser = argparse.ArgumentParser(description="P2P Leecher (Tải và chia sẻ song song)")
    parser.add_argument("--name", default="L1", help="Tên hiển thị của Leecher (vd: L1, L2)")
    parser.add_argument("--meta", default="test.meta.json", help="Tệp metadata .json")
    parser.add_argument("--out", default="down_L1.bin", help="Tên tệp đầu ra sau khi tải xong")
    parser.add_argument("--tracker", default="127.0.0.1:9000", help="Địa chỉ Tracker (IP:Port)")
    parser.add_argument("--port", type=int, default=9201, help="Cổng upload của Leecher")
    parser.add_argument("--workers", type=int, default=4, help="Số luồng worker tải song song")
    parser.add_argument("--delay", type=float, default=0.0, help="Độ trễ upload nhân tạo (giây)")

    args = parser.parse_args()
    tk_ip, tk_port = args.tracker.split(":")

    leecher = Leecher(
        ten_peer=args.name,
        file_meta=args.meta,
        file_dau_ra=args.out,
        dia_chi_tracker=(tk_ip, int(tk_port)),
        cong_upload=args.port,
        so_luong_worker=args.workers,
        delay_upload=args.delay
    )
    leecher.chay()


if __name__ == "__main__":
    main()
