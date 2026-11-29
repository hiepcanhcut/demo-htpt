# DS02 – P2P file sharing mô phỏng BitTorrent

Chỉ cần **Python 3.8+**, không cần cài thêm thư viện.

## 🚀 Cách chạy Demo trực quan có giao diện đồ họa Web (Khuyên dùng)
Nhấp đúp chuột vào file:
```
chay_demo_truc_quan.bat
```
*(Hoặc chạy lệnh: `python visual_demo.py`)*

Trình duyệt sẽ tự động mở tại `http://127.0.0.1:8888` gồm:
- **Mô hình kiến trúc mạng động:** Hiển thị Tracker và các Seeder/Leecher kèm các gói tin chuyển động thời gian thực.
- **Bản đồ 96 Chunk Piece-Map:** Phân biệt màu sắc chunk theo nguồn cấp (S1: Xanh lá, S2: Xanh dương, L1->L2: Tím, Lỗi: Đỏ).
- **Bộ điều khiển 6 bước thực nghiệm:** Cho phép sinh viên chủ động bấm từng bước để giải thích trực tiếp với giảng viên.

---

## Tập dượt nhanh trên Terminal (1 cửa sổ, tự chạy cả 7 tình huống)
```
python p2p.py auto
```
Dùng để kiểm tra trước giờ demo. Khi demo thật cho giảng viên, dùng các cửa sổ riêng như bên dưới.

## Chuẩn bị (làm 1 lần)
```
python p2p.py gen-file test.bin --size 24
python p2p.py make-meta test.bin --tracker 127.0.0.1:9000
```
24 MB / 256 KB = 96 chunk. Tải mất khoảng 10 giây (do mỗi chunk gửi có độ trễ 0.2s, chỉnh bằng `--delay`).

Mở 5 terminal, đặt tên: **TRACKER, S1, S2, L1, L2**, xếp cạnh nhau.

## Tình huống 1 – Tạo metadata, seeder chia sẻ
- Đã có `test.meta.json` ở bước chuẩn bị. Mở file để chỉ: tên file, `chunk_size`, `num_chunks`, `chunk_hashes`, `file_hash`, `tracker`.
```
TRACKER: python p2p.py tracker --port 9000
S1:      python p2p.py seed --name S1 --meta test.meta.json --file test.bin --port 9101
S2:      python p2p.py seed --name S2 --meta test.meta.json --file test.bin --port 9102
```
Log tracker: `REGISTER`, `JOIN S1/S2 ... 96/96 chunk`. Log seeder: `READY`.

## Tình huống 2 – Tải song song từ ≥ 2 peer
```
L1: python p2p.py leech --name L1 --meta test.meta.json --out down_L1.bin --port 9201
```
Log L1: các dòng `CHUNK #.. từ S1` / `từ S2` xen kẽ, % tăng đều.

## Tình huống 3 – Peer tải dở upload cho peer thứ ba
Khi L1 đạt khoảng 15–30%:
```
L2: python p2p.py leech --name L2 --meta test.meta.json --out down_L2.bin --port 9202
```
Log L1: `UPLOAD Gửi chunk #.. cho L2 (mình đang có x/96 chunk)` trong khi vẫn đang `CHUNK`. Log L2: có `CHUNK ... từ L1`. Tracker: `UPDATE L1 ...`.

## Tình huống 4 + 5 – Tắt đột ngột nguồn, tự chuyển nguồn
Khi L1 đạt khoảng 40%: sang cửa sổ **S2** bấm **Ctrl+C**.
- Log L1: `CHURN MẤT KẾT NỐI với S2 khi đang tải chunk #.. -> trả chunk về hàng đợi`
- Sau khoảng 4s, tracker: `EXPIRED S2 ... NGỪNG HOẠT ĐỘNG`, L1: `Tracker không còn liệt kê S2`
- L1 vẫn tải tiếp từ S1 (và L2), không cần khởi động lại.

## Tình huống 6 – Chunk sai hash
Dùng tên file đích riêng. Tắt hết tiến trình cũ, chạy lại TRACKER, rồi:
```
S3 (lỗi):  python p2p.py seed --name S3 --meta test.meta.json --file test.bin --port 9103 --corrupt 5,17
L3:        python p2p.py leech --name L3 --meta test.meta.json --out down_L3_hashfail.bin --port 9203
```
- S3: `INJECT Chunk #005 bị CỐ TÌNH làm sai dữ liệu`
- L3: `HASH-FAIL Chunk #005 ... SAI HASH -> LOẠI BỎ`, sau đó `WAIT` (chưa có nguồn đúng cho chunk 5, 17).

Bật thêm nguồn sạch:
```
S4: python p2p.py seed --name S4 --meta test.meta.json --file test.bin --port 9104
```
L3 tải lại chunk 5, 17 từ S4 và hoàn tất.

## Tình huống 7 – Ghép file, so hash tổng
Khi L1 tải xong, log có `ASSEMBLE` (ghép theo thứ tự chỉ số) và `VERIFY ==> KHỚP`. Dừng các tiến trình đang giữ file (Ctrl+C), rồi đặt hash cạnh nhau:
```
python p2p.py verify test.bin down_L1.bin
```
Kiểm chứng bên ngoài (Windows): `certutil -hashfile test.bin SHA256` và `certutil -hashfile down_L1.bin SHA256`. Linux/Mac: `sha256sum test.bin down_L1.bin`.

## Giải thích thiết kế (để trả lời giảng viên)
- **Metadata**: JSON gồm `file_id`, `file_size`, `chunk_size`, `num_chunks`, `chunk_hashes` (SHA-256 từng chunk), `file_hash`, `tracker`.
- **Tracker**: lưu danh sách peer và bitfield chunk của từng peer. Peer báo cáo (heartbeat) mỗi 1s và sau mỗi chunk xác thực xong. Quá 4s không báo cáo thì bị đánh dấu ngừng hoạt động.
- **Peer**: mỗi peer vừa là server (trả chunk qua TCP) vừa là client. Leecher chỉ công bố chunk đã qua kiểm tra hash.
- **Tải song song**: mỗi nguồn có một luồng tải riêng, chunk được chọn ngẫu nhiên nên tải đan xen giữa các nguồn.
- **Churn**: lỗi kết nối hoặc timeout thì chunk được trả về hàng đợi, nguồn đó nghỉ 5s, các luồng khác tiếp tục.
- **Toàn vẹn**: mỗi chunk nhận về được băm và so với metadata. Sai thì bỏ, đánh dấu nguồn đó không được dùng cho chunk đó nữa. Cuối cùng ghép theo thứ tự chỉ số và so SHA-256 toàn file.

## Tùy chọn hữu ích
- `--delay 0.3`: làm chậm hơn nếu cần thêm thời gian thao tác.
- Demo trên nhiều máy: thêm `--host <IP máy đó>` cho seed/leech và dùng `--tracker <IP tracker>:9000` khi `make-meta`.
- Mỗi lần demo dùng tên `--out` khác nhau.
