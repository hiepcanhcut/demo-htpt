# DS02 – Hệ thống chia sẻ file P2P mô phỏng BitTorrent

Bài tập lớn môn **Hệ thống phân tán** — Nhóm học phần: **E23HTTT03**

Tệp tin được chia nhỏ thành các chunk có mã băm SHA-256 và được tải **song song từ nhiều peer**. Peer đang tải vẫn **upload** ngay những chunk mình đã có cho peer khác. **Tracker chỉ quản lý metadata và danh sách peer, không bao giờ gửi nội dung file.**

---

## 👥 Thành viên nhóm thực hiện

| STT | Họ và Tên | Mã Sinh Viên (MSV) | Lớp Sinh Hoạt | Vai Trò |
|:---:|:---|:---:|:---:|:---|
| **1** | **Lê Đăng Hiệp** | **B23DCDT086** | **E23HTTT03** | Trưởng nhóm / Phát triển & Trình diễn |
| **2** | **Đinh Đức Nghĩa** | **B23DCCE072** | **E23HTTT03** | Thành viên / Phát triển & Kiểm thử |
| **3** | **Lê Đức Mạnh** | **B23DCCE063** | **E23HTTT03** | Thành viên / Phát triển & Báo cáo |

---

## 🎯 Tính năng

- **Tạo metadata:** file_name, file_size, piece_length, tổng số chunk, SHA-256 từng chunk, SHA-256 cả file, tracker address.
- **Đăng ký và nhịp tim:** Seeder đăng ký file lên tracker (`announce`). Peer định kỳ báo cáo bitfield chunk đang có.
- **Tải song song từ nhiều peer:** Leecher mở nhiều luồng tải song song từ $\ge 2$ peer (Seeder S1, Seeder S2, Leecher khác).
- **Upload trong khi đang tải (Tit-for-Tat / Swarm):** Leecher vừa nhận chunk nào lập tức mở cổng upload phục vụ các peer khác trong mạng.
- **Kiểm tra hash tức thời & chống dữ liệu hỏng:** Kiểm tra SHA-256 ngay khi nhận chunk; từ chối chunk hỏng và tạm khóa peer gửi dữ liệu sai (`peer_cooldown`).
- **Phục hồi khi nút rời mạng (Churn Recovery):** Tracker quét và loại bỏ peer chết sau 4 giây; Leecher tự bắt lỗi socket timeout để chuyển sang nguồn khác mà không bị đứt đoạn.
- **Ghép nối và kiểm tra toàn vẹn:** Tự động ghép nối các chunk theo đúng vị trí offset trên đĩa thành file hoàn chỉnh và so khớp SHA-256 100% với file gốc.
- **Giao diện Web Dashboard trực quan:** Điều khiển từng bước, trực quan hóa biểu đồ mạng động, trạng thái 96 chunk thời gian thực và nhật ký socket chi tiết.

---

## 🏛️ Kiến trúc hệ thống

```text
              TRACKER (TCP: 9000)  -- chỉ quản lý metadata & danh sách peer
             /         |          \
      announce      announce     announce / get_peers
           /           |            \
      SEEDER S1 <---> SEEDER S2 <---> LEECHER L1 <---> LEECHER L2
      (Port 9101)    (Port 9102)     (Port 9201)      (Port 9202)
      (100% chunks)  (100% chunks)   (Vừa tải vừa upload song song)
```

---

## 📂 Cấu trúc thư mục

```text
├── chay_demo_truc_quan.bat      # Script 1-click khởi động giao diện Web Dashboard trực quan
├── visual_demo.py               # Web Server Dashboard điều khiển demo trực quan (Port 8888)
├── p2p.py                       # Engine mô phỏng P2P cốt lõi (tích hợp đầy đủ các kịch bản)
│
├── common.py                    # Thư viện dùng chung (SHA-256, Bitfield encoding, Socket helper)
├── giai_doan_1_metadata.py      # Giai đoạn 1: Sinh file mẫu 24 MB & tạo test.meta.json
├── giai_doan_2_tracker.py       # Giai đoạn 2: Tracker server điều phối (Port 9000)
├── giai_doan_3_seeder.py        # Giai đoạn 3: Nút Seeder chia sẻ nguồn (Ports 9101, 9102)
├── giai_doan_4_leecher.py       # Giai đoạn 4: Nút Leecher tải và upload song song (Ports 9201, 9202)
├── giai_doan_5_verify.py        # Giai đoạn 5: Xác minh toán học SHA-256 toàn vẹn tệp
│
├── test.bin                     # Tệp thử nghiệm gốc (24 MB)
├── test.meta.json               # Tệp Metadata chứa danh sách hash của 96 chunks
├── .gitignore                   # Cấu hình Git bỏ qua file rác và file tạm
└── README.md                    # Tài liệu hướng dẫn & báo cáo dự án
```

---

## ⚙️ Yêu cầu môi trường

- **Python $\ge$ 3.10** (Khuyến nghị 3.10 – 3.14).
- Toàn bộ dự án **chỉ sử dụng thư viện chuẩn của Python** (`socket`, `threading`, `hashlib`, `json`, `socketserver`, `http.server`, `os`, `sys`). Không cần cài đặt thêm thư viện ngoài (`requirements.txt`).
- Hệ điều hành: Windows, macOS hoặc Linux.

---

## 🚀 Hướng dẫn chạy chương trình

### Cách 1: Chạy giao diện Web Dashboard trực quan (Khuyên dùng khi báo cáo)

Nhấp đúp chuột vào file:
👉 **`chay_demo_truc_quan.bat`**

Hoặc chạy lệnh từ terminal:
```bash
python visual_demo.py
```

Mở trình duyệt truy cập: **`http://127.0.0.1:8888`**

Giao diện trực quan cho phép bấm chạy từng tình huống độc lập:
1. **Bước 0:** Khởi tạo tệp mẫu 24 MB & Metadata.
2. **Bước 1:** Khởi động Tracker Server (Port 9000).
3. **Bước 2:** Bật Seeder S1 (Port 9101) & Seeder S2 (Port 9102).
4. **Bước 3:** Bật Leecher L1 tải song song từ cả S1 và S2.
5. **Bước 4:** Bật Leecher L2 (Tải từ cả Seeder lẫn Leecher L1).
6. **Bước 5:** Mô phỏng Churn (Seeder S1 ngắt kết nối đột ngột, L1 tự phục hồi).
7. **Bước 6:** Kiểm tra tính toàn vẹn SHA-256 của toàn bộ tệp sau tải.

---

### Cách 2: Chạy thủ công từng module (CLI)

Mở từng cửa sổ dòng lệnh riêng biệt:

```bash
# 1. Bật Tracker điều phối
python giai_doan_2_tracker.py --port 9000

# 2. Khởi tạo Seeder S1
python giai_doan_3_seeder.py --name S1 --port 9101

# 3. Khởi tạo Leecher L1 tải file
python giai_doan_4_leecher.py --name L1 --port 9201

# 4. Khởi tạo Leecher L2 tham gia mạng (vừa tải từ S1 vừa tải từ L1)
python giai_doan_4_leecher.py --name L2 --port 9202

# 5. So sánh kiểm tra SHA-256 toàn vẹn
python giai_doan_5_verify.py test.bin down_L1.bin
```
