# Kế Hoạch Kiểm Thử Hệ Thống P2P (Test Plan)

Chạy kiểm thử: `python -m pytest`

## Danh Sách Ca Kiểm Thử (Test Cases)

| Mã | Tên Kiểm Thử | Mục đích kiểm tra | Kết quả kỳ vọng |
|:---:|:---|:---|:---|
| **F1** | `test_metadata_structure` | Kiểm tra cấu trúc Metadata JSON | Có đủ trường file_size, piece_length, pieces hash |
| **F2** | `test_sha256_calculation` | Kiểm tra độ chính xác mã băm SHA-256 | Độ dài 64 ký tự hex, băm dữ liệu đồng nhất |
| **F3** | `test_bitfield_encode_decode` | Kiểm tra hàm mã hóa và giải mã bitfield | Mã hóa chuỗi nhị phân sang hex và khôi phục 100% |
| **F4** | `test_corrupt_chunk_detection` | Phát hiện chunk bị cố tình sửa đổi dữ liệu | Leecher phát hiện hash không khớp và từ chối ghi |
| **F5** | `test_file_assembly` | Ghép các chunk vào đúng offset tệp | Kích thước file khớp chính xác byte gốc |
