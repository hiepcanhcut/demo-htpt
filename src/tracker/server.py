import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from giai_doan_2_tracker import QuanLyTracker, XuLyTracker
import giai_doan_2_tracker as tracker_module

def main():
    tracker_module.main()

if __name__ == "__main__":
    main()
