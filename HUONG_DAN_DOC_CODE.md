# HƯỚNG DẪN ĐỌC HIỂU VÀ GIẢI THÍCH MÃ NGUỒN P2P THEO TỪNG GIAI ĐOẠN

Tài liệu này được biên soạn để bạn nắm vững cấu trúc mã nguồn dự án **P2P File Sharing (BitTorrent Protocol Simulation)**, tự tin giải thích từng dòng code và cơ chế mạng phân tán khi báo cáo với giảng viên.

---

## 1. TỔNG QUAN VỀ KIẾN TRÚC MÃ NGUỒN ĐÃ CHIA NHỎ

Thay vì dồn toàn bộ 752 dòng vào một file duy nhất (`p2p.py`), mã nguồn đã được bóc tách thành các module độc lập tương ứng với **5 giai đoạn chuẩn trong giao thức P2P**:

```
├── common.py                <- Thư viện hàm dùng chung (SHA-256, Bitfield, Socket helper)
├── giai_doan_1_metadata.py   <- Giai đoạn 1: Băm nhỏ file & Tạo Metadata .torrent/.json
├── giai_doan_2_tracker.py    <- Giai đoạn 2: Quản lý bến điều phối Tracker (Port 9000)
├── giai_doan_3_seeder.py     <- Giai đoạn 3: Nút Seeder chia sẻ nguồn (Ports 9101, 9102)
├── giai_doan_4_leecher.py    <- Giai đoạn 4: Nút Leecher vừa tải vừa upload song song
└── giai_doan_5_verify.py     <- Giai đoạn 5: Xác minh toán học SHA-256 toàn vẹn tệp
```

---

## 2. CHI TIẾT TỪNG GIAI ĐOẠN VÀ CÂU HỎI THẦY THƯỜNG HỎI

### 📘 GIAI ĐOẠN 0: `common.py` (Hạ tầng cốt lõi)
- **Nhiệm vụ:** Chứa các hàm toán học và socket mà cả Seeder, Leecher, Tracker đều dùng.
- **Hàm then chốt cần chú ý:**
  1. `sha(data)`: Dùng thư viện chuẩn `hashlib.sha256(data).hexdigest()` để tạo mã băm 256-bit (64 ký tự hex).
  2. `bf_encode(bits)` & `bf_decode(hex_str)`: Mã hóa danh sách bool `[True, False, ...]` thành chuỗi Hexadecimal để gửi qua mạng siêu nhẹ (mỗi byte mạng đại diện cho 8 chunks).
  3. `tracker_call(ip, port, op, payload)`: Tạo socket TCP gửi yêu cầu JSON (`announce` hoặc `peers`) kèm dấu ngắt dòng `\n` và nhận JSON trả lời.

---

### 📘 GIAI ĐOẠN 1: `giai_doan_1_metadata.py` (Tạo file & Băm Chunk)
- **Nhiệm vụ:**
  - Tạo file mẫu nhị phân `test.bin` (24 MB) ngẫu nhiên.
  - Cắt thành 96 chunk (mỗi chunk 256 KB = 262,144 bytes).
  - Tính SHA-256 cho từng chunk và SHA-256 cho cả file.
  - Xuất ra `test.meta.json` (tương đương file `.torrent` ngoài đời thực).
- **Cách chạy kiểm tra:**
  ```bash
  python giai_doan_1_metadata.py --size 24 --piece-kb 256
  ```
- **Câu hỏi của Thầy & Cách trả lời:**
  - *Thầy hỏi:* "Tại sao phải cắt nhỏ thành các chunk 256 KB mà không gửi cả file 24 MB?"
  - *Trả lời:* "Dạ thưa thầy, chia nhỏ chunk giúp:
    1. Tải song song từ nhiều nguồn cùng lúc (multi-source download).
    2. Nếu mất mạng giữa chừng hoặc chunk bị lỗi, ta chỉ cần tải lại đúng chunk 256 KB đó chứ không phải tải lại toàn bộ file 24 MB."

---

### 📘 GIAI ĐOẠN 2: `giai_doan_2_tracker.py` (Trạm điều phối Tracker)
- **Nhiệm vụ:**
  - Lắng nghe cổng TCP `9000`.
  - Quản lý bộ nhớ RAM lưu danh sách các peer đang hoạt động kèm IP, Port và Bitfield (nút nào đang giữ những chunk nào).
  - Cơ chế **Reaper (Phát hiện nút chết - Churn)**: Một vòng lặp chạy ngầm (`daemon=True`), cứ 1 giây quét danh sách 1 lần. Nếu nút nào quá 4 giây không gửi nhịp tim (heartbeat) thì xóa khỏi mạng.
- **Cách chạy kiểm tra:**
  ```bash
  python giai_doan_2_tracker.py --port 9000
  ```
- **Câu hỏi của Thầy & Cách trả lời:**
  - *Thầy hỏi:* "Tracker có lưu dữ liệu tệp tin `test.bin` không?"
  - *Trả lời:* "Dạ không thưa thầy! Tracker là máy chủ điều phối chỉ lưu Metadata và danh bạ kết nối (IP, Cổng, Bitfield). Dữ liệu nhị phân thực tế chỉ truyền trực tiếp giữa các Peer với nhau (P2P)."

---

### 📘 GIAI ĐOẠN 3: `giai_doan_3_seeder.py` (Nút phát Seeder)
- **Nhiệm vụ:**
  - Khởi tạo nút mạng đã sở hữu 100% dữ liệu (96/96 chunk).
  - Mở Server TCP lắng nghe yêu cầu `{"op": "get", "piece": index}` từ các Leecher. Đọc đúng byte offset `index * 256KB` từ đĩa và gửi đi.
  - Định kỳ mỗi 1 giây gửi `announce` lên Tracker để duy trì trạng thái online.
  - Hỗ trợ cờ `--corrupt`: Cố tình gửi sai dữ liệu ở 1 chunk nào đó để demo khả năng phát hiện lỗi của Leecher.
- **Cách chạy kiểm tra:**
  ```bash
  python giai_doan_3_seeder.py --name S1 --port 9101
  ```
- **Câu hỏi của Thầy & Cách trả lời:**
  - *Thầy hỏi:* "Làm sao Seeder đọc đúng vị trí chunk khi có nhiều client hỏi cùng lúc?"
  - *Trả lời:* "Dạ, lớp `XuLyYeuCauChunk` sử dụng kiến trúc đa luồng `socketserver.ThreadingMixIn`. Khi nhận yêu cầu chunk thứ $i$, hệ thống dùng `f.seek(i * 262144)` để nhảy trực tiếp tới vị trí dữ liệu trong file và đọc đúng độ dài chunk gửi trả."

---

### 📘 GIAI ĐOẠN 4: `giai_doan_4_leecher.py` (Nút vừa tải vừa chia sẻ)
- **Nhiệm vụ:**
  - **Hai vai song song:**
    1. **Client:** Chạy 4 luồng Worker kết nối đến các Seeder và Leecher khác để tải các chunk còn thiếu.
    2. **Server:** Mở ngay 1 cổng upload (vd: 9201). Vừa tải xong chunk nào lập tức chia sẻ ngay chunk đó cho các bạn khác (tit-for-tat / swarm sharing).
  - **Cơ chế xác thực tức thời:** Nhận chunk về là tính ngay SHA-256. Nếu khớp mới ghi vào file `.part`. Nếu sai (do seeder xấu gửi độc hại) lập tức vứt bỏ và tải lại từ seeder chuẩn.
  - **Cơ chế chịu lỗi Churn:** Khi kết nối bị đứt (timeout), Leecher đưa nút đó vào danh sách `peer_cooldown` tạm ngưng vài giây, đưa chunk trở lại hàng đợi để luồng khác lấy từ nguồn khác.
- **Cách chạy kiểm tra:**
  ```bash
  python giai_doan_4_leecher.py --name L1 --port 9201 --workers 4
  ```
- **Câu hỏi của Thầy & Cách trả lời:**
  - *Thầy hỏi:* "Tại sao Leecher tải về file `.part` trước mà không ghi thẳng vào file `.bin`?"
  - *Trả lời:* "Dạ, vì các chunk được tải về ngẫu nhiên không theo thứ tự (chunk 50 có thể về trước chunk 1). Dùng file tạm `.part` với `f.truncate(file_size)` cho phép ta ghi bất kỳ chunk nào vào đúng vị trí offset của nó. Khi đủ 100% mới đổi tên thành `.bin` hoàn chỉnh."

---

### 📘 GIAI ĐOẠN 5: `giai_doan_5_verify.py` (Kiểm tra toàn vẹn)
- **Nhiệm vụ:**
  - Đọc file gốc `test.bin` và file tải về `down_L1.bin`.
  - Tính SHA-256 toàn bộ file và so sánh.
- **Cách chạy kiểm tra:**
  ```bash
  python giai_doan_5_verify.py test.bin down_L1.bin
  ```

---

## 3. BẢNG TỔNG HỢP CÁC LỆNH DEMO NHANH BẰNG TAY (CLI)

Nếu thầy yêu cầu mở từng cửa sổ terminal để chạy từng giai đoạn:

| Bước | Lệnh Terminal | Giải thích |
|---|---|---|
| **1** | `python giai_doan_1_metadata.py` | Tạo file 24MB và file `test.meta.json` |
| **2** | `python giai_doan_2_tracker.py` | Bật Tracker ở cổng 9000 |
| **3** | `python giai_doan_3_seeder.py --name S1 --port 9101` | Bật Seeder S1 có đủ file |
| **4** | `python giai_doan_4_leecher.py --name L1 --port 9201` | Bật Leecher L1 tải từ S1 |
| **5** | `python giai_doan_4_leecher.py --name L2 --port 9202` | Bật Leecher L2 (sẽ tải cả từ S1 lẫn L1) |
| **6** | `python giai_doan_5_verify.py test.bin down_L1.bin` | So sánh mã SHA-256 hoàn tất |
