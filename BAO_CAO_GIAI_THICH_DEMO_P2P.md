# BÁO CÁO GIẢI THÍCH HỆ THỐNG P2P BITTORRENT
### HƯỚNG DẪN DÀNH CHO NGƯỜI MỚI BẮT ĐẦU (TỪ SƠ CẤP ĐẾN BÁO CÁO GIẢNG VIÊN)

> **MỤC TIÊU:** Tài liệu này được biên tập để người chưa từng học mạng máy tính cũng có thể nắm rõ 100% nguyên lý hoạt động của hệ thống P2P BitTorrent, hiểu ý nghĩa từng cửa sổ khi chạy demo và tự tin thuyết trình, trả lời trôi chảy các câu hỏi của giảng viên.

---

## 1. Ý TƯỞNG CỐT LÕI: P2P BITTORRENT THỰC CHẤT LÀ GÌ?

Để hiểu đề tài này, bạn không cần phải là chuyên gia mạng. Hãy hình dung qua hai câu chuyện đời thường sau:

### 1.1. So sánh mô hình Client - Server truyền thống và P2P

| Tiêu chí | Mô hình Server - Client (VD: Google Drive, Fshare) | Mô hình Ngang hàng P2P (BitTorrent) |
| :--- | :--- | :--- |
| **Cách hoạt động** | Giống 1 thầy giáo đứng photocopy đề cương phát cho 100 sinh viên cả lớp. | Thầy giáo chia đề cương thành 96 trang nhỏ. Các bạn sinh viên tự photocopy chuyền tay nhau. |
| **Khi đông người tải** | Thầy giáo bị quá tải (nghẽn mạng, sập server), người đứng cuối phải chờ rất lâu. | Càng đông người tải thì mạng càng nhanh, vì mỗi người tải về đều biến thành 1 người phát. |
| **Chi phí máy chủ** | Rất tốn kém (phải mua server khủng, thuê băng thông lớn). | Chi phí gần như bằng 0 (tận dụng chính máy tính cá nhân của các thành viên). |
| **Độ bền vững** | Nếu máy chủ sập hoặc đứt mạng, toàn bộ người dùng không thể tải tiếp. | Một vài máy tắt đi không ảnh hưởng, các máy còn lại vẫn tự chia sẻ cho nhau bình thường. |

> **CỐT LÕI:** Quy tắc vàng của P2P: Bạn nhận được dữ liệu từ cộng đồng, đồng thời bạn cũng đóng góp băng thông của mình để chia sẻ lại dữ liệu đó cho người khác (Cơ chế có qua có lại - *Tit for Tat*).

---

## 2. TỪ ĐIỂN CÁC THUẬT NGỮ CẦN BIẾT

* **1. Chunk (Mảnh dữ liệu):** File lớn được cắt thành hàng chục hoặc hàng trăm mẩu nhỏ bằng nhau. Trong bài demo này: File `test.bin` (24 MB) được chia thành đúng 96 chunk (mỗi chunk nặng 256 KB).
* **2. Seeder (Người gieo hạt):** Người đã có trọn vẹn 100% file (96/96 chunk) ngay từ đầu và luôn sẵn sàng tải lên (upload) cho người khác.
* **3. Leecher (Người tải):** Người chưa có đủ file (ví dụ mới có 0% hoặc 30%), đang tích cực tải về các chunk còn thiếu, đồng thời tải lên (upload) các chunk mình đã có cho các bạn khác.
* **4. Tracker (Người điều phối):** Máy chủ đóng vai trò như *"Tổng đài / Cuốn danh bạ"*. Tracker **KHÔNG CHỨA FILE**, nó chỉ ghi chép: *"Ai đang online, IP là gì, và máy đó đang giữ những chunk nào"*.
* **5. Metadata (Siêu dữ liệu):** File mục lục dạng JSON (`test.meta.json`) chứa thông tin file, kích thước chunk và đặc biệt là *"mã băm SHA-256"* của từng chunk.
* **6. Bitfield (Bản đồ chunk):** Một chuỗi các số 0 và 1 (hoặc hex) đánh dấu xem máy này đang có những chunk nào. Ví dụ 1 nghĩa là đã có, 0 nghĩa là chưa có.
* **7. Churn (Biến động mạng):** Hiện tượng các máy tính trong mạng tự do bật/tắt, kết nối hoặc rớt mạng đột ngột mà không báo trước.
* **8. SHA-256 & Tính toàn vẹn:** Mỗi mẩu dữ liệu tải về đều có một *"dấu vân tay số"* (mã băm SHA-256). Nếu tính ra mã băm sai khác với file metadata dù chỉ 1 ký tự, chunk đó bị coi là hỏng/giả mạo và bị vứt bỏ ngay lập tức.

---

## 3. CÁCH CHẠY DEMO HỖ TRỢ THUYẾT TRÌNH BẰNG MIỆNG (KHUYÊN DÙNG)

Để tránh trường hợp code chạy quá nhanh khiến bạn không kịp nói, hệ thống đã trang bị file điều khiển:  
👉 **`chay_demo_thuyet_trinh.bat`** (hoặc chạy `python demo_thuyet_trinh.py`).

### Tính năng đặc biệt:
1. **Có tạm dừng trước mỗi tình huống:** Màn hình in sẵn **Lời thoại gợi ý** (script) để bạn đọc cho giảng viên nghe, sau đó bạn bấm **[ENTER]** thì code mới bắt đầu chạy!
2. **Có menu chọn chạy từng tình huống lẻ:** Nếu giảng viên yêu cầu: *"Em chạy lại cho thầy xem tình huống rớt mạng S2"*, bạn chỉ cần gõ số `5` để chạy riêng tình huống đó!

---

## 4. BẢN ĐỒ 7 TÌNH HUỐNG VÀ LỜI THOẠI THUYẾT TRÌNH MẪU

### Tình huống 1: Tạo Metadata và Đưa file lên chia sẻ
* **Lời thoại với giảng viên:**  
  *"Thưa thầy/cô, file gốc 24 MB đã được chia thành 96 chunk nhỏ (256 KB/chunk). Mỗi chunk được tính sẵn mã SHA-256 lưu trong file metadata. Bây giờ em khởi động Tracker (Port 9000) và 2 Seeder S1, S2 có đủ 100% file vào báo danh."*
* **Điều cần chỉ cho thầy/cô xem:** Log `[TRACKER]` nhận `REGISTER` và `JOIN` từ S1, S2. Seeder báo `READY`.

### Tình huống 2: Tải song song từ nhiều nguồn (Multi-source download)
* **Lời thoại với giảng viên:**  
  *"Tiếp theo, Leecher L1 tham gia mạng với 0 chunk. L1 hỏi Tracker và biết có S1 và S2. L1 sẽ đồng thời kết nối tới cả S1 và S2 để kéo chunk song song, giúp tối ưu băng thông và tăng tốc độ tải."*
* **Điều cần chỉ cho thầy/cô xem:** Log `[L1]` hiển thị các dòng `CHUNK #.. từ S1` và `từ S2` xen kẽ nhau liên tục.

### Tình huống 3: Vừa tải vừa chia sẻ (Peer upload cho Peer)
* **Lời thoại với giảng viên:**  
  *"Bây giờ L1 mới tải được khoảng 20% thì Leecher L2 mới tham gia vào mạng. Thầy/cô sẽ thấy bản chất cốt lõi của P2P: L1 không cần đợi tải đủ 100%, mà có mảnh nào đã kiểm tra hash xong là lập tức upload chia sẻ ngay cho L2!"*
* **Điều cần chỉ cho thầy/cô xem:** `[L1]` in dòng log màu vàng `UPLOAD Gửi chunk cho L2`. Cửa sổ `[L2]` in ra `CHUNK .. từ L1`.

### Tình huống 4 + 5: Máy nguồn bị tắt đột ngột (Churn) & Tự chuyển nguồn
* **Lời thoại với giảng viên:**  
  *"Bây giờ khi L1 đạt khoảng 40%, em sẽ mô phỏng việc Seeder S2 bị rớt mạng đột ngột (Kill S2). Hệ thống sẽ chứng minh tính chịu lỗi (Fault-tolerance): L1 tự trả chunk vào hàng đợi, Tracker sau 4s sẽ loại S2, và L1 tự động kéo nốt dữ liệu từ S1 và L2 mà không hề bị đứt đoạn."*
* **Điều cần chỉ cho thầy/cô xem:** `[L1]` báo `CHURN MẤT KẾT NỐI với S2 -> trả chunk về hàng đợi`. Tracker báo `EXPIRED S2 ... NGỪNG HOẠT ĐỘNG`. Quá trình tải vẫn hoàn tất 100%.

### Tình huống 6: Phát hiện và loại bỏ chunk sai/hỏng (Hash-fail)
* **Lời thoại với giảng viên:**  
  *"Cuối cùng, em kiểm thử cơ chế bảo mật tính toàn vẹn: Một seeder gian lận (S3) cố tình gửi chunk 5 và 17 bị sai nội dung. Leecher L3 tải về, băm SHA-256 thấy không khớp metadata sẽ LOẠI BỎ NGAY LẬP TỨC. Sau đó em bật nguồn sạch S4, L3 sẽ tải lại đúng chunk và hoàn tất file an toàn."*
* **Điều cần chỉ cho thầy/cô xem:** `[L3]` in ra dòng đỏ `HASH-FAIL Chunk #005 ... SAI HASH -> LOẠI BỎ`.

### Tình huống 7: Ghép file và đối chiếu SHA-256 toàn file
* **Lời thoại với giảng viên:**  
  *"Sau khi gom đủ 96 chunk, hệ thống tự động ghép lại theo thứ tự 0 đến 95. Em tiến hành băm SHA-256 toàn bộ file tải về và so sánh với file gốc."*
* **Điều cần chỉ cho thầy/cô xem:** Bảng so sánh 2 chuỗi SHA-256 khớp từng ký tự, dòng chữ xanh lá `VERIFY ==> KHỚP HOÀN TOÀN`.

---

## 5. BÍ KÍP TRẢ LỜI CÂU HỎI VẤN ĐÁP CỦA GIẢNG VIÊN

> **Câu 1: Tracker có nguy cơ bị nghẽn cổ chai (Bottleneck) khi có hàng ngàn máy cùng tải không?**  
> *Trả lời:* Dạ thưa thầy/cô, KHÔNG. Vì Tracker chỉ quản lý danh bạ (IP, cổng và chuỗi bitfield dạng text rất nhẹ), hoàn toàn không truyền tải file nhị phân. Dữ liệu nặng hàng GB chỉ chạy trực tiếp giữa các Peer với nhau (*Data Plane tách biệt với Control Plane*).

> **Câu 2: Làm sao Tracker biết máy nào đang có chunk nào?**  
> *Trả lời:* Dạ, mỗi Peer gửi chuỗi Bitfield (mảng bit 0/1) lên Tracker mỗi 1 giây (Heartbeat). Nhìn vào Bitfield, Tracker biết chính xác máy đó đang có những chunk nào để chỉ đường cho các Leecher khác.

> **Câu 3: Nếu một máy trong mạng cố tình gửi dữ liệu giả mạo/chứa mã độc thì hệ thống xử lý thế nào?**  
> *Trả lời:* Dạ, giao thức chia nhỏ file thành các chunk và gắn mã băm SHA-256 cho từng chunk trong Metadata. Ngay khi tải xong 1 chunk, Leecher sẽ băm lại và so sánh ngay với Metadata. Nếu sai 1 bit cũng vứt bỏ ngay lập tức và đưa nguồn đó vào Cooldown, nên kẻ gian không thể đầu độc file.

> **Câu 4: Khi đang tải dở mà máy nguồn bị rút mạng (Churn), tại sao ứng dụng không bị crash?**  
> *Trả lời:* Dạ, chương trình sử dụng cơ chế Cooldown và hàng đợi (Queue). Khi mất kết nối TCP với S2, chunk đang tải dở được ném ngược lại vào hàng đợi để các luồng khác bốc tiếp. Đồng thời nguồn S2 bị khóa tạm thời 5 giây để tránh thử lại liên tục gây nghẽn.

> **Câu 5: Tại sao trong lệnh chạy lại có tham số `--delay 0.2`?**  
> *Trả lời:* Dạ, trong code `p2p.py` em thiết lập mỗi chunk gửi đi có một khoảng trễ nhân tạo (delay = 0.2s). Nếu không có độ trễ này, mạng nội bộ (localhost) sẽ truyền 24MB chỉ trong 0.1 giây, mắt người không thể quan sát được quá trình đa luồng xen kẽ và không kịp thao tác `Ctrl+C` để kiểm thử Churn.
