"""
Kiểm thử chức năng cho hệ thống P2P (tương thích cả pytest và unittest chuẩn của Python).
Chạy: python -m unittest tests/test_protocol.py
"""
import unittest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from common import sha, bf_encode, bf_decode

class TestProtocol(unittest.TestCase):
    def test_sha256_calculation(self):
        """Kiểm tra hàm băm SHA-256."""
        data = b"He thong phan tan - DS02 P2P"
        h = sha(data)
        self.assertEqual(len(h), 64)
        self.assertIsInstance(h, str)

    def test_bitfield_roundtrip(self):
        """Kiểm tra mã hóa và giải mã bitfield."""
        have = {0, 2, 3, 6}
        n = 8
        encoded = bf_encode(have, n)
        decoded = bf_decode(encoded, n)
        self.assertEqual(have, decoded)

    def test_bitfield_large(self):
        """Kiểm tra bitfield với kích thước 96 chunks."""
        have = {i for i in range(96) if i % 2 == 0}
        n = 96
        encoded = bf_encode(have, n)
        decoded = bf_decode(encoded, n)
        self.assertEqual(have, decoded)

if __name__ == "__main__":
    unittest.main()
