import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import argparse
import giai_doan_3_seeder as seeder_module
import giai_doan_4_leecher as leecher_module
import giai_doan_1_metadata as meta_module

def main():
    parser = argparse.ArgumentParser(description="P2P Peer CLI (Seeder / Leecher)")
    subparsers = parser.add_subparsers(dest="command", help="Chế độ hoạt động")

    # Lệnh seed
    seed_parser = subparsers.add_parser("seed", help="Chạy chế độ Seeder chia sẻ file")
    seed_parser.add_argument("file", help="Tệp cần chia sẻ")
    seed_parser.add_argument("--peer-id", default="S1", help="ID của Seeder")
    seed_parser.add_argument("--port", type=int, default=9101, help="Cổng upload")

    # Lệnh download
    down_parser = subparsers.add_parser("download", help="Chạy chế độ Leecher tải file")
    down_parser.add_argument("--peer-id", default="L1", help="ID của Leecher")
    down_parser.add_argument("--port", type=int, default=9201, help="Cổng upload của Leecher")
    down_parser.add_argument("--meta", default="test.meta.json", help="Tệp metadata")
    down_parser.add_argument("--out", default="down_L1.bin", help="Tệp kết quả đầu ra")

    args = parser.parse_args()

    if args.command == "seed":
        seeder = seeder_module.NutMangPeer(
            ten_peer=args.peer_id,
            duong_dan_file=args.file,
            cong_upload=args.port
        )
        seeder.chay()
    elif args.command == "download":
        leecher = leecher_module.Leecher(
            ten_peer=args.peer_id,
            file_meta=args.meta,
            file_dau_ra=args.out,
            cong_upload=args.port
        )
        leecher.chay()
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
