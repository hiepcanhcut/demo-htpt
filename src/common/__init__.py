import sys
import os

# Nối đường dẫn thư mục gốc vào sys.path để import trực tiếp
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from common import *
