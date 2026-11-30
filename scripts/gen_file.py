"""Tạo file ngẫu nhiên để thử nghiệm hệ thống P2P."""
import argparse
import os
import random

def main():
    p = argparse.ArgumentParser(description="Sinh file nhị phân ngẫu nhiên")
    p.add_argument("path", default="test.bin", nargs="?", help="Đường dẫn file đầu ra")
    p.add_argument("--mb", type=float, default=24, help="Dung lượng tệp (MB)")
    p.add_argument("--seed", type=int, default=42, help="Seed cố định để dữ liệu đồng nhất")
    args = p.parse_args()

    size = int(args.mb * 1024 * 1024)
    dir_name = os.path.dirname(os.path.abspath(args.path))
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)

    if args.seed is not None:
        rnd = random.Random(args.seed)
        data = rnd.randbytes(size)
    else:
        data = os.urandom(size)

    with open(args.path, "wb") as f:
        f.write(data)
    print(f"Đã ghi thành công {size:,} bytes -> {args.path}")

if __name__ == "__main__":
    main()
