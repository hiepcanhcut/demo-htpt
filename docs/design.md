# Thiết Kế Hệ Thống P2P File Sharing (BitTorrent Protocol)

Nhóm: **E23HTTT03**

## 1. Kiến Trúc Mạng

```text
                    +-------------------------------+
                    |            TRACKER            |
                    |  TCP Socket, Cổng 9000        |
                    |  - Danh bạ peer (in-memory)   |
                    |  - Bitfield sở hữu chunk      |
                    |  - Cơ chế Reaper phát hiện    |
                    |    peer chết sau 4 giây       |
                    +---^-----------^-----------^---+
                        |           |           |
             announce/peers |           |           | announce/peers
                        |           |           |
          +-------------+--+   +----+--------+  +--+-------------+
          |   SEEDER S1    |   |  SEEDER S2  |  |   LEECHER L1    |
          | (Cổng 9101)    |   | (Cổng 9102) |  | (Cổng 9201)     |
          | Có 100% chunks |   | Có 100%     |  | Vừa tải về      |
          +-------^--------+   +------^------+  | vừa upload ngay |
                  |                   |         +-------+--------+
                  +-------------------+                 |
                            TCP: {"op": "get", "piece": i}
                                                        v
                                                 LEECHER L2 (9202)
```

## 2. Các Đặc Tả Kỹ Thuật

- **Chunking:** File kích thước 24 MB chia đều thành 96 chunk (mỗi chunk đúng 256 KB = 262,144 bytes).
- **Metadata Index:** File `test.meta.json` lưu trữ kích thước file, SHA-256 từng chunk và SHA-256 toàn bộ file.
- **Bitfield:** Mã hóa dạng chuỗi Hexadecimal đại diện cho mảng nhị phân `[0, 1, 1, ...]`.
- **Độ tin cậy & Churn:** Khi mất kết nối tới một Peer, Leecher tự động đưa chunk đó trở lại hàng chờ và áp dụng thời gian chờ (cooldown 3.0s) trước khi thử lại nút khác.
