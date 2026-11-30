# Kế Hoạch & Kịch Bản Demo Hệ Thống Chia Sẻ File P2P (DS02)

Nhóm học phần: **E23HTTT03**  
Thành viên:
1. **Lê Đăng Hiệp** (B23DCDT086) - Trưởng nhóm
2. **Đinh Đức Nghĩa** (B23DCCE072)
3. **Lê Đức Mạnh** (B23DCCE063)

---

## 1. Kịch Bản Demo Chi Tiết (7 Bước Hoàn Chỉnh)

| Bước | Tình huống | Thao tác trên Web Dashboard / CLI | Hiện tượng quan sát |
|:---:|:---|:---|:---|
| **0** | **Khởi tạo Metadata** | Nhấn `Bước 0: Khởi tạo file mẫu 24MB` | Sinh file `test.bin` (24 MB), cắt 96 chunk (mỗi chunk 256 KB) và xuất `test.meta.json`. |
| **1** | **Khởi động Tracker** | Nhấn `Bước 1: Bật Tracker (Port 9000)` | Tracker lắng nghe cổng 9000, sẵn sàng nhận `announce` và `peers`. |
| **2** | **Bật Seeder S1 & S2** | Nhấn `Bước 2: Bật Seeder S1 & S2` | S1 (cổng 9101) và S2 (cổng 9102) đăng ký 96/96 chunk lên Tracker. |
| **3** | **Leecher L1 tải song song** | Nhấn `Bước 3: Leecher L1 tải song song` | L1 hỏi Tracker, mở 4 luồng worker tải đồng thời từ cả S1 và S2. Các ô chunk xanh dần. |
| **4** | **Leecher L2 tham gia (Swarm)** | Nhấn `Bước 4: Leecher L2 tham gia mạng` | L2 vừa tải từ Seeder, vừa tải trực tiếp các chunk mà L1 đã có (chứng minh P2P swarm). |
| **5** | **Thử nghiệm Churn & Phục hồi** | Nhấn `Bước 5: Thử nghiệm Churn (Tắt S1)` | Tắt đột ngột nút S1; L1 bắt lỗi timeout socket, đưa chunk vào hàng đợi và chuyển sang lấy từ S2/L2. |
| **6** | **Kiểm tra toàn vẹn SHA-256** | Nhấn `Bước 6: Kiểm tra SHA-256` | So sánh mã băm của file gốc và file tải về; thông báo TRÙNG KHỚP 100%. |

---

## 2. Phân Vai Trình Bày Nhóm

- **Lê Đăng Hiệp:** Trình bày kiến trúc tổng thể, giao thức P2P, cơ chế tải song song (Bước 2 & Bước 3), biểu đồ tương tác mạng động.
- **Đinh Đức Nghĩa:** Trình bày cơ chế Tracker, băm nhỏ Metadata (Bước 0 & Bước 1), cơ chế Churn và chịu lỗi phục hồi tự động (Bước 5).
- **Lê Đức Mạnh:** Trình bày cơ chế Swarm sharing giữa các Leecher (Bước 4), kiểm tra toàn vẹn toán học SHA-256 (Bước 6) và tổng kết báo cáo.
