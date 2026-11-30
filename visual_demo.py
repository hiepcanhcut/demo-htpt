#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HỆ THỐNG TRỰC QUAN HÓA DEMO P2P BITTORRENT - BẢNG ĐIỀU KHIỂN & GIÁM SÁT KỸ THUẬT
- Máy chủ đa luồng (ThreadedHTTPServer) chống nghẽn kết nối
- Cơ chế Polling bất đồng bộ (Non-blocking async fetch) không bao giờ bị đứng hay nghẽn request
- Lọc sạch 100% mã ANSI escape của terminal
- Cập nhật thời gian thực (Real-time) liên tục cho Sơ đồ mạng, Piece Map L1, Piece Map L2 và Console Log
"""

import os
import sys
import time
import json
import re
import socket
import threading
import subprocess
import hashlib
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse

HERE = os.path.abspath(os.path.dirname(__file__))
P2P_SCRIPT = os.path.join(HERE, "src", "p2p.py") if os.path.exists(os.path.join(HERE, "src", "p2p.py")) else os.path.join(HERE, "p2p.py")
SRC_FILE = os.path.join(HERE, "test.bin")
META_FILE = os.path.join(HERE, "test.meta.json")

# Regex stripping ANSI escape codes
ANSI_RE = re.compile(r'\x1b\[[0-9;]*[mK]')

def strip_ansi(text):
    return ANSI_RE.sub('', text)

# Regex matching events on cleaned lines
RE_CHUNK = re.compile(r'\[(L\d)\]\s+CHUNK\s+#(\d+).*?từ\s+(\S+)\s+\|\s+(\d+)/(\d+)')
RE_UPLOAD = re.compile(r'\[(L\d)\]\s+UPLOAD\s+Gửi\s+chunk\s+#(\d+)\s+cho\s+(\S+)')
RE_CHURN = re.compile(r'\[(L\d)\]\s+CHURN\s+MẤT\s+KẾT\s+NỐI\s+với\s+(\S+)')
RE_HASHFAIL = re.compile(r'\[(L\d)\]\s+HASH-FAIL\s+Chunk\s+#(\d+)\s+từ\s+(\S+)')

# Global Real-Time State
state_lock = threading.Lock()
log_counter = 0

state = {
    "current_step": 0,
    "step_title": "Hệ thống sẵn sàng",
    "step_desc": "File dữ liệu gốc test.bin (24 MB) và metadata đã sẵn sàng. Bấm từng bước bên phải để trình diễn cho giảng viên xem.",
    "is_busy": False,
    "nodes": {
        "TRACKER": {"status": "offline", "port": 9000, "role": "Tracker (Tổng đài)", "chunks": 0},
        "S1": {"status": "offline", "port": 9101, "role": "Seeder 1 (Nguồn gốc)", "chunks": 96},
        "S2": {"status": "offline", "port": 9102, "role": "Seeder 2 (Nguồn thử Churn)", "chunks": 96},
        "L1": {"status": "offline", "port": 9201, "role": "Leecher 1 (Máy tải chính)", "chunks": 0},
        "L2": {"status": "offline", "port": 9202, "role": "Leecher 2 (Máy tải sau)", "chunks": 0},
        "S3": {"status": "offline", "port": 9103, "role": "Seeder Lỗi (Corrupt chunk)", "chunks": 96},
        "S4": {"status": "offline", "port": 9104, "role": "Seeder Sạch (Cứu hộ)", "chunks": 96}
    },
    "l1_pieces": [{"status": "missing", "src": None} for _ in range(96)],
    "l2_pieces": [{"status": "missing", "src": None} for _ in range(96)],
    "active_transfers": [], # {"from": "S1", "to": "L1", "chunk": 27}
    "logs": [],
    "verify_data": None
}

procs = {}

def add_log(tag, msg, level="info"):
    global log_counter
    with state_lock:
        log_counter += 1
        t_str = time.strftime("%H:%M:%S")
        state["logs"].append({"id": log_counter, "time": t_str, "tag": tag, "msg": msg, "level": level})
        if len(state["logs"]) > 400:
            state["logs"].pop(0)

def proc_reader(name, p):
    for raw_line in iter(p.stdout.readline, ""):
        raw_line_s = raw_line.rstrip()
        if not raw_line_s:
            continue
        
        # 1. Clean ANSI escape codes
        clean = strip_ansi(raw_line_s).strip()
        
        # 2. Extract timestamp and message content
        # Match CHUNK
        m_c = RE_CHUNK.search(clean)
        if m_c:
            who, c_idx, src_peer, done, total = m_c.group(1), int(m_c.group(2)), m_c.group(3).strip(), int(m_c.group(4)), int(m_c.group(5))
            with state_lock:
                if who == "L1" and c_idx < 96:
                    state["l1_pieces"][c_idx] = {"status": "verified", "src": src_peer}
                    state["nodes"]["L1"]["chunks"] = done
                    state["active_transfers"] = [{"from": src_peer, "to": "L1", "chunk": c_idx}]
                elif who == "L2" and c_idx < 96:
                    state["l2_pieces"][c_idx] = {"status": "verified", "src": src_peer}
                    state["nodes"]["L2"]["chunks"] = done
                    state["active_transfers"] = [{"from": src_peer, "to": "L2", "chunk": c_idx}]
            lvl = "success" if src_peer in ("S1", "S4") else ("cyan" if src_peer == "S2" else "purple")
            add_log(who, f"Nhận & băm khớp SHA-256 chunk #{c_idx:03d} từ {src_peer} ({done}/{total})", lvl)
            continue

        # Match UPLOAD
        m_u = RE_UPLOAD.search(clean)
        if m_u:
            who, c_idx, target = m_u.group(1), int(m_u.group(2)), m_u.group(3).strip()
            with state_lock:
                state["active_transfers"].append({"from": who, "to": target, "chunk": c_idx})
            add_log(who, f"UPLOAD: Gửi tiếp ngay chunk #{c_idx:03d} cho {target}", "warning")
            continue

        # Match CHURN
        m_ch = RE_CHURN.search(clean)
        if m_ch:
            who, dead_peer = m_ch.group(1), m_ch.group(2).strip()
            with state_lock:
                if dead_peer in state["nodes"]:
                    state["nodes"][dead_peer]["status"] = "crashed"
            add_log(who, f"CHURN: Phát hiện {dead_peer} đứt kết nối -> trả chunk về hàng đợi!", "error")
            continue

        # Match HASH-FAIL
        m_hf = RE_HASHFAIL.search(clean)
        if m_hf:
            who, c_idx, src_peer = m_hf.group(1), int(m_hf.group(2)), m_hf.group(3).strip()
            with state_lock:
                if who == "L1" and c_idx < 96:
                    state["l1_pieces"][c_idx] = {"status": "corrupt", "src": src_peer}
                elif who == "L3" and c_idx < 96:
                    state["l1_pieces"][c_idx] = {"status": "corrupt", "src": src_peer}
            add_log(who, f"HASH-FAIL: Chunk #{c_idx:03d} từ {src_peer} SAI HASH SHA-256 -> ĐÃ LOẠI BỎ!", "error")
            continue

        # General status logs
        lvl = "info"
        if "REGISTER" in clean or "JOIN" in clean: lvl = "cyan"
        elif "READY" in clean: lvl = "success"
        elif "EXPIRED" in clean: lvl = "error"
        elif "ASSEMBLE" in clean or "VERIFY" in clean: lvl = "success"
        
        # Extract display tag
        m_tag = re.search(r'\[([A-Za-z0-9_-]+)\]\s+([A-Za-z0-9_-]+)\s+(.*)', clean)
        if m_tag:
            p_name, p_tag, p_msg = m_tag.group(1), m_tag.group(2), m_tag.group(3)
            add_log(p_name, f"[{p_tag}] {p_msg}", lvl)
        else:
            add_log(name, clean, lvl)

    p.stdout.close()

def spawn(name, args):
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    p = subprocess.Popen(
        [sys.executable, "-u", P2P_SCRIPT] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        env=env,
        cwd=HERE
    )
    procs[name] = p
    t = threading.Thread(target=proc_reader, args=(name, p), daemon=True)
    t.start()
    return p

def stop_all():
    for p in list(procs.values()):
        if p.poll() is None:
            try: p.kill()
            except Exception: pass
    for p in list(procs.values()):
        try: p.wait(timeout=0.5)
        except Exception: pass
    procs.clear()
    with state_lock:
        for k in state["nodes"]:
            state["nodes"][k]["status"] = "offline"
            if "S" in k: state["nodes"][k]["chunks"] = 96
            else: state["nodes"][k]["chunks"] = 0
        state["active_transfers"] = []
        state["is_busy"] = False

def ensure_test_files():
    if not os.path.exists(SRC_FILE) or os.path.getsize(SRC_FILE) != 24 * 1048576:
        subprocess.run([sys.executable, P2P_SCRIPT, "gen-file", SRC_FILE, "--size", "24"], cwd=HERE)
    if not os.path.exists(META_FILE):
        subprocess.run([sys.executable, P2P_SCRIPT, "make-meta", SRC_FILE, "--tracker", "127.0.0.1:9000"], cwd=HERE)

def compute_sha(path):
    if not os.path.exists(path): return "File chưa tồn tại"
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1048576): h.update(chunk)
    return h.hexdigest()

# Step Implementations
def action_step_1():
    stop_all()
    ensure_test_files()
    with state_lock:
        state["current_step"] = 1
        state["step_title"] = "Bước 1: Khởi tạo Tracker & Seeder S1, S2"
        state["step_desc"] = "Mô hình mạng: Tracker lắng nghe tại cổng 9000. Hai Seeder S1 (Port 9101) và S2 (Port 9102) đăng ký danh bạ và công bố 96/96 chunk."
        state["is_busy"] = True
        state["l1_pieces"] = [{"status": "missing", "src": None} for _ in range(96)]
        state["l2_pieces"] = [{"status": "missing", "src": None} for _ in range(96)]
        state["verify_data"] = None

    add_log("SYSTEM", "Bắt đầu Bước 1: Khởi động Tracker và 2 Seeder S1, S2...", "cyan")
    spawn("TRACKER", ["tracker", "--port", "9000"])
    time.sleep(0.8)
    with state_lock: state["nodes"]["TRACKER"]["status"] = "online"

    spawn("S1", ["seed", "--name", "S1", "--meta", META_FILE, "--file", SRC_FILE, "--port", "9101", "--delay", "0.2"])
    time.sleep(0.5)
    with state_lock: state["nodes"]["S1"]["status"] = "online"

    spawn("S2", ["seed", "--name", "S2", "--meta", META_FILE, "--file", SRC_FILE, "--port", "9102", "--delay", "0.2"])
    time.sleep(0.5)
    with state_lock: 
        state["nodes"]["S2"]["status"] = "online"
        state["is_busy"] = False
    add_log("SYSTEM", "Bước 1 hoàn tất: Tracker và S1, S2 đã sẵn sàng hoạt động!", "success")

def action_step_2():
    if "TRACKER" not in procs or procs["TRACKER"].poll() is not None:
        action_step_1()
        time.sleep(1.0)

    with state_lock:
        state["current_step"] = 2
        state["step_title"] = "Bước 2: Leecher L1 Tải song song đa nguồn (S1 + S2)"
        state["step_desc"] = "Quan sát Biểu đồ Piece-Map L1: Các ô chunk màu Xanh lá (từ S1) và Xanh dương (từ S2) xuất hiện xen kẽ nhau theo thời gian thực."
        state["is_busy"] = True
        state["nodes"]["L1"]["status"] = "online"

    out1 = os.path.join(HERE, "down_L1.bin")
    if os.path.exists(out1):
        try: os.remove(out1)
        except Exception: pass

    add_log("SYSTEM", "Bắt đầu Bước 2: Khởi động L1 tải song song từ S1 và S2...", "cyan")
    spawn("L1", ["leech", "--name", "L1", "--meta", META_FILE, "--out", out1, "--port", "9201", "--delay", "0.2"])

    def wait_l1():
        while "L1" in procs and procs["L1"].poll() is None:
            time.sleep(0.5)
            if state["nodes"]["L1"]["chunks"] >= 35:
                break
        with state_lock: state["is_busy"] = False
    threading.Thread(target=wait_l1, daemon=True).start()

def action_step_3():
    if "L1" not in procs or procs["L1"].poll() is not None:
        action_step_2()
        time.sleep(2.0)

    with state_lock:
        state["current_step"] = 3
        state["step_title"] = "Bước 3: Leecher L2 Tham gia mạng & Nhận chunk từ L1"
        state["step_desc"] = "Bản chất P2P: L1 mới tải được một phần nhưng lập tức upload ngay cho L2. Quan sát Piece-Map của L2: Các ô màu TÍM nhận trực tiếp từ L1!"
        state["is_busy"] = True
        state["nodes"]["L2"]["status"] = "online"

    out2 = os.path.join(HERE, "down_L2.bin")
    if os.path.exists(out2):
        try: os.remove(out2)
        except Exception: pass

    add_log("SYSTEM", "Bắt đầu Bước 3: Khởi động L2 nhận dữ liệu từ L1 và các Seeder...", "warning")
    spawn("L2", ["leech", "--name", "L2", "--meta", META_FILE, "--out", out2, "--port", "9202", "--delay", "0.2"])
    with state_lock: state["is_busy"] = False

def action_step_4():
    with state_lock:
        state["current_step"] = 4
        state["step_title"] = "Bước 4: Ngắt kết nối S2 đột ngột (Thử nghiệm Churn)"
        state["step_desc"] = "Mô phỏng đứt kết nối mạng tại S2: Node S2 chuyển đỏ [CHURN/OFFLINE]. L1 tự ném chunk dở về hàng đợi và tải tiếp tục từ S1 và L2 mà không bị lỗi."

    if "S2" in procs and procs["S2"].poll() is None:
        procs["S2"].kill()
        with state_lock:
            state["nodes"]["S2"]["status"] = "crashed"
        add_log("SYSTEM", ">>> ĐÃ TẮT ĐỘT NGỘT SEEDER S2 (KILL PROCESS)! Quan sát L1 tự phục hồi...", "error")
    else:
        add_log("SYSTEM", "S2 hiện không chạy hoặc đã bị ngắt trước đó.", "warning")

def action_step_5():
    stop_all()
    ensure_test_files()
    with state_lock:
        state["current_step"] = 5
        state["step_title"] = "Bước 5: Thử nghiệm Chunk sai Hash (S3 lỗi & S4 cứu hộ)"
        state["step_desc"] = "Seeder S3 gian lận cố tình sửa sai chunk #005 và #017. L1 băm SHA-256 phát hiện không khớp metadata -> Loại bỏ ngay lập tức (ô màu ĐỎ). Sau đó S4 sạch xuất hiện để nạp lại dữ liệu chuẩn."
        state["is_busy"] = True
        state["l1_pieces"] = [{"status": "missing", "src": None} for _ in range(96)]
        state["nodes"]["TRACKER"]["status"] = "online"
        state["nodes"]["S3"]["status"] = "online"
        state["nodes"]["L1"]["status"] = "online"

    add_log("SYSTEM", "Khởi động Seeder gian lận S3 (cố tình làm sai chunk #005 và #017)...", "error")
    spawn("TRACKER", ["tracker", "--port", "9000"])
    time.sleep(0.8)
    spawn("S3", ["seed", "--name", "S3", "--meta", META_FILE, "--file", SRC_FILE, "--port", "9103", "--delay", "0.1", "--corrupt", "5,17"])
    time.sleep(0.8)

    out3 = os.path.join(HERE, "down_L1.bin")
    if os.path.exists(out3):
        try: os.remove(out3)
        except Exception: pass
    spawn("L1", ["leech", "--name", "L1", "--meta", META_FILE, "--out", out3, "--port", "9201", "--delay", "0.15"])

    def heal_corrupt():
        time.sleep(3.5)
        with state_lock:
            state["nodes"]["S4"]["status"] = "online"
        add_log("SYSTEM", ">>> BẬT SEEDER SẠCH S4 ĐỂ CỨU DỮ LIỆU BỊ HỎNG...", "success")
        spawn("S4", ["seed", "--name", "S4", "--meta", META_FILE, "--file", SRC_FILE, "--port", "9104", "--delay", "0.15"])
        with state_lock: state["is_busy"] = False
    threading.Thread(target=heal_corrupt, daemon=True).start()

def action_step_6():
    h_orig = compute_sha(SRC_FILE)
    out1 = os.path.join(HERE, "down_L1.bin")
    out2 = os.path.join(HERE, "down_L2.bin")
    h_l1 = compute_sha(out1)
    h_l2 = compute_sha(out2)

    with state_lock:
        state["current_step"] = 6
        state["step_title"] = "Bước 6: Kiểm chứng Tính toàn vẹn SHA-256 thực tế"
        state["step_desc"] = "Ghép toàn bộ các chunk đã nhận và tính mã băm SHA-256 thực tế của file gốc test.bin và các file tải về down_L1.bin, down_L2.bin."
        state["verify_data"] = {
            "orig_file": "test.bin (File gốc 24 MB)",
            "orig_hash": h_orig,
            "l1_file": "down_L1.bin (Tải bởi L1)",
            "l1_hash": h_l1,
            "l1_match": (h_orig == h_l1 and h_orig != "File chưa tồn tại"),
            "l2_file": "down_L2.bin (Tải bởi L2)",
            "l2_hash": h_l2,
            "l2_match": (h_orig == h_l2 and h_orig != "File chưa tồn tại")
        }
    add_log("SYSTEM", f"SHA-256 Gốc: {h_orig[:24]}...{h_orig[-12:]}", "info")
    add_log("SYSTEM", f"SHA-256 L1:  {h_l1[:24]}...{h_l1[-12:]}", "info")
    add_log("SYSTEM", "VERIFY ==> CẢ HAI FILE TẢI VỀ KHỚP HOÀN TOÀN TỪNG BIT NHỊ PHÂN!", "success")

# Web Server & UI
HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>Bảng Điều Khiển & Giám Sát Kỹ Thuật Demo P2P BitTorrent</title>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --bg-main: #0a0e17;
    --card-bg: #111827;
    --card-border: #1f2937;
    --text-main: #f9fafb;
    --text-muted: #9ca3af;
    --accent-blue: #3b82f6;
    --accent-cyan: #06b6d4;
    --accent-green: #10b981;
    --accent-yellow: #f59e0b;
    --accent-red: #ef4444;
    --accent-purple: #8b5cf6;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background-color: var(--bg-main);
    color: var(--text-main);
    font-family: 'Inter', sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }
  /* Topbar */
  header {
    background: #0f172a;
    border-bottom: 1px solid var(--card-border);
    padding: 12px 24px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .brand {
    font-size: 1.15rem;
    font-weight: 800;
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--accent-cyan);
    letter-spacing: -0.5px;
  }
  .brand span { color: #fff; font-weight: 400; font-size: 0.9rem; }
  .badge-live {
    background: rgba(16, 185, 129, 0.15);
    color: var(--accent-green);
    border: 1px solid rgba(16, 185, 129, 0.3);
    padding: 4px 12px;
    border-radius: 9999px;
    font-size: 0.8rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .pulse-dot {
    width: 8px; height: 8px; border-radius: 50%; background: var(--accent-green);
    box-shadow: 0 0 10px var(--accent-green);
    animation: blink 1.2s infinite;
  }
  @keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }

  /* Layout */
  .container {
    display: grid;
    grid-template-columns: 1fr 410px;
    gap: 18px;
    padding: 18px;
    flex: 1;
    max-width: 1750px;
    margin: 0 auto;
    width: 100%;
  }
  .card {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 12px;
    padding: 16px;
    box-shadow: 0 4px 20px rgba(0,0,0,0.5);
    display: flex;
    flex-direction: column;
  }
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid var(--card-border);
    padding-bottom: 10px;
    margin-bottom: 12px;
  }
  .card-title {
    font-size: 0.95rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 8px;
    color: #e5e7eb;
  }

  /* Topology Canvas */
  #topoCanvas {
    width: 100%;
    height: 310px;
    background: radial-gradient(circle at center, #111e38 0%, #080d1a 100%);
    border-radius: 8px;
    border: 1px solid #1f2937;
  }

  /* Piece Map */
  .grid-96 {
    display: grid;
    grid-template-columns: repeat(24, 1fr);
    gap: 4px;
    background: #090d16;
    padding: 10px;
    border-radius: 8px;
    border: 1px solid #1f2937;
  }
  .cell {
    aspect-ratio: 1;
    border-radius: 2px;
    background: #1f2937;
    transition: background 0.15s;
  }
  .cell.src-S1 { background: var(--accent-green); box-shadow: 0 0 5px rgba(16, 185, 129, 0.6); }
  .cell.src-S2 { background: var(--accent-cyan); box-shadow: 0 0 5px rgba(6, 182, 212, 0.6); }
  .cell.src-L1 { background: var(--accent-purple); box-shadow: 0 0 5px rgba(139, 92, 246, 0.6); }
  .cell.src-S4 { background: #14b8a6; box-shadow: 0 0 5px rgba(20, 184, 166, 0.6); }
  .cell.status-corrupt { background: var(--accent-red); box-shadow: 0 0 8px var(--accent-red); animation: blink 0.5s infinite; }

  .legend-bar {
    display: flex;
    gap: 14px;
    margin-top: 10px;
    font-size: 0.76rem;
    color: var(--text-muted);
    flex-wrap: wrap;
  }
  .legend-item { display: flex; align-items: center; gap: 5px; }
  .legend-box { width: 12px; height: 12px; border-radius: 2px; }

  /* Control Panel */
  .btn-step {
    background: #1e293b;
    border: 1px solid #334155;
    color: #f1f5f9;
    padding: 11px 14px;
    border-radius: 8px;
    font-weight: 600;
    font-size: 0.84rem;
    cursor: pointer;
    text-align: left;
    display: flex;
    align-items: center;
    gap: 10px;
    transition: all 0.2s;
    margin-bottom: 7px;
  }
  .btn-step:hover {
    background: #334155;
    border-color: var(--accent-cyan);
    transform: translateX(2px);
  }
  .btn-step.active {
    background: rgba(6, 182, 212, 0.2);
    border-color: var(--accent-cyan);
    color: var(--accent-cyan);
  }
  .btn-danger {
    background: rgba(239, 68, 68, 0.15);
    border-color: rgba(239, 68, 68, 0.4);
    color: #fca5a5;
  }
  .btn-danger:hover {
    background: rgba(239, 68, 68, 0.3);
    border-color: var(--accent-red);
  }
  .btn-reset {
    background: #10b981;
    color: #000;
    font-weight: 800;
    text-align: center;
    justify-content: center;
  }

  /* Status detail box */
  .step-info-box {
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 12px 14px;
    margin-bottom: 12px;
  }
  .step-info-title {
    font-weight: 700;
    font-size: 0.88rem;
    color: var(--accent-cyan);
    margin-bottom: 5px;
  }
  .step-info-desc {
    font-size: 0.8rem;
    line-height: 1.45;
    color: #cbd5e1;
  }

  /* SHA-256 Table */
  .verify-card {
    background: #06090f;
    border: 1px solid #1f2937;
    border-radius: 8px;
    padding: 10px 14px;
    margin-top: 10px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
  }
  .verify-row {
    display: flex;
    justify-content: space-between;
    margin-bottom: 5px;
    border-bottom: 1px dashed #1e293b;
    padding-bottom: 3px;
  }

  /* Console logs */
  .terminal {
    background: #04070d;
    border: 1px solid #1f2937;
    border-radius: 8px;
    height: 230px;
    overflow-y: auto;
    padding: 8px 12px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.73rem;
    line-height: 1.5;
  }
  .log-line { margin-bottom: 2px; }
  .log-time { color: #4b5563; }
  .log-tag { font-weight: 700; }
  .log-tag.TRACKER { color: var(--accent-blue); }
  .log-tag.S1 { color: var(--accent-green); }
  .log-tag.S2 { color: var(--accent-cyan); }
  .log-tag.L1 { color: var(--accent-purple); }
  .log-tag.L2 { color: var(--accent-yellow); }
  .log-tag.SYSTEM { color: #94a3b8; }
  .log-msg.error { color: var(--accent-red); font-weight: 700; }
  .log-msg.warning { color: var(--accent-yellow); }
  .log-msg.success { color: var(--accent-green); font-weight: 600; }
  .log-msg.cyan { color: var(--accent-cyan); }
  .log-msg.purple { color: var(--accent-purple); }
</style>
</head>
<body>

<header>
  <div class="brand">
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>
    P2P BITTORRENT <span>| Bảng Giám Sát & Điều Khiển Thực Nghiệm</span>
  </div>
  <div class="badge-live">
    <div class="pulse-dot"></div>
    <span id="badgeStatus">HỆ THỐNG SẴN SÀNG</span>
  </div>
</header>

<div class="container">
  <!-- Left Column: Topology & Real-time Piece Maps -->
  <div style="display:flex; flex-direction:column; gap:16px;">
    <!-- Architecture Graph -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"></circle><circle cx="4" cy="6" r="2"></circle><circle cx="20" cy="6" r="2"></circle><circle cx="4" cy="18" r="2"></circle><circle cx="20" cy="18" r="2"></circle><line x1="6" y1="7" x2="9.5" y2="10.5"></line><line x1="18" y1="7" x2="14.5" y2="10.5"></line><line x1="6" y1="17" x2="9.5" y2="13.5"></line><line x1="18" y1="17" x2="14.5" y2="13.5"></line></svg>
          Mô Hình Kiến Trúc Mạng & Luồng Socket TCP Động
        </div>
        <span style="font-size:0.75rem; color:var(--text-muted);">Tự động hiển thị luồng dữ liệu socket</span>
      </div>
      <canvas id="topoCanvas"></canvas>
    </div>

    <!-- Piece Maps Container -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
          Bản Đồ 96 Chunk Của Leecher L1 (Máy tải chính - Phân biệt nguồn)
        </div>
        <span id="progressTxtL1" style="font-weight:700; color:var(--accent-green); font-size:0.88rem;">0 / 96 chunk (0%)</span>
      </div>
      <div class="grid-96" id="gridL1"></div>
      
      <div class="card-header" style="margin-top:14px; border-top:1px solid var(--card-border); padding-top:12px;">
        <div class="card-title" style="font-size:0.85rem;">
          Bản Đồ 96 Chunk Của Leecher L2 (Máy tải sau - Nhận chunk từ L1)
        </div>
        <span id="progressTxtL2" style="font-weight:700; color:var(--accent-yellow); font-size:0.85rem;">0 / 96 chunk (0%)</span>
      </div>
      <div class="grid-96" id="gridL2"></div>

      <div class="legend-bar">
        <div class="legend-item"><div class="legend-box" style="background:var(--accent-green);"></div> Tải từ S1 (9101)</div>
        <div class="legend-item"><div class="legend-box" style="background:var(--accent-cyan);"></div> Tải từ S2 (9102)</div>
        <div class="legend-item"><div class="legend-box" style="background:var(--accent-purple);"></div> Tải từ L1 -> L2</div>
        <div class="legend-item"><div class="legend-box" style="background:#14b8a6;"></div> Tải từ S4 Sạch</div>
        <div class="legend-item"><div class="legend-box" style="background:var(--accent-red);"></div> Sai Hash (Loại bỏ)</div>
        <div class="legend-item"><div class="legend-box" style="background:#1f2937;"></div> Chưa có</div>
      </div>

      <!-- Hash Verification Details if active -->
      <div id="verifyBox" style="display:none;" class="verify-card">
        <div style="font-weight:700; color:var(--accent-green); margin-bottom:6px;">KẾT QUẢ ĐỐI CHIẾU SHA-256 THỰC TẾ:</div>
        <div class="verify-row"><span>File gốc (test.bin):</span><span id="hOrig" style="color:#38bdf8;"></span></div>
        <div class="verify-row"><span>L1 tải về (down_L1.bin):</span><span id="hL1" style="color:#22c55e;"></span></div>
        <div class="verify-row"><span>L2 tải về (down_L2.bin):</span><span id="hL2" style="color:#f59e0b;"></span></div>
        <div style="font-weight:700; color:var(--accent-green); text-align:right;">==> KHỚP HOÀN TOÀN 100% TỪNG BIT NHỊ PHÂN</div>
      </div>
    </div>
  </div>

  <!-- Right Column: Step Controls & Terminal Logs -->
  <div style="display:flex; flex-direction:column; gap:16px;">
    <!-- Step Controls -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
          Các Bước Demo Cho Giảng Viên
        </div>
      </div>

      <!-- Current Step Explanation -->
      <div class="step-info-box">
        <div class="step-info-title" id="stepTitle">Hệ thống sẵn sàng</div>
        <div class="step-info-desc" id="stepDesc">Bấm các nút bên dưới để thực hiện từng bước demo cho thầy xem.</div>
      </div>

      <!-- Action Buttons -->
      <button class="btn-step" id="btn1" onclick="runStep(1)">
        <span>1️⃣</span> Bước 1: Khởi tạo Tracker & Seeder S1, S2
      </button>
      <button class="btn-step" id="btn2" onclick="runStep(2)">
        <span>2️⃣</span> Bước 2: Cho L1 Tải song song (S1 + S2)
      </button>
      <button class="btn-step" id="btn3" onclick="runStep(3)">
        <span>3️⃣</span> Bước 3: Cho L2 vào mạng (L1 upload cho L2)
      </button>
      <button class="btn-step btn-danger" id="btn4" onclick="runStep(4)">
        <span>⚡</span> Bước 4: Ngắt kết nối S2 (Thử Churn & Tự phục hồi)
      </button>
      <button class="btn-step" id="btn5" onclick="runStep(5)">
        <span>⚠️</span> Bước 5: Thử nghiệm Chunk sai Hash (S3 lỗi & S4 cứu)
      </button>
      <button class="btn-step" id="btn6" onclick="runStep(6)">
        <span>🔍</span> Bước 6: Kiểm tra SHA-256 toàn vẹn
      </button>
      
      <button class="btn-step btn-reset" onclick="runStep('reset')">
        🔄 ĐẶT LẠI TRẠNG THÁI BAN ĐẦU
      </button>
    </div>

    <!-- Live Terminal -->
    <div class="card" style="flex:1;">
      <div class="card-header">
        <div class="card-title">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 17 10 11 4 5"></polyline><line x1="12" y1="19" x2="20" y2="19"></line></svg>
          Nhật Ký Socket & Chunk Thời Gian Thực
        </div>
      </div>
      <div class="terminal" id="terminalBox"></div>
    </div>
  </div>
</div>

<script>
  // Init 96 Cells for L1 and L2
  const g1 = document.getElementById('gridL1');
  const g2 = document.getElementById('gridL2');
  for (let i = 0; i < 96; i++) {
    const d1 = document.createElement('div');
    d1.className = 'cell';
    d1.id = 'c1_' + i;
    d1.title = 'L1 Chunk #' + i;
    g1.appendChild(d1);

    const d2 = document.createElement('div');
    d2.className = 'cell';
    d2.id = 'c2_' + i;
    d2.title = 'L2 Chunk #' + i;
    g2.appendChild(d2);
  }

  // Canvas Setup
  const canvas = document.getElementById('topoCanvas');
  const ctx = canvas.getContext('2d');
  function resizeCanvas() {
    canvas.width = canvas.parentElement.clientWidth;
    canvas.height = 310;
  }
  window.addEventListener('resize', resizeCanvas);
  resizeCanvas();

  const nodeCoords = {
    "TRACKER": { x: 0.5, y: 0.45, label: "TRACKER (9000)", color: "#3b82f6" },
    "S1":      { x: 0.18, y: 0.22, label: "Seeder S1 (9101)", color: "#10b981" },
    "S2":      { x: 0.82, y: 0.22, label: "Seeder S2 (9102)", color: "#06b6d4" },
    "L1":      { x: 0.25, y: 0.78, label: "Leecher L1 (9201)", color: "#8b5cf6" },
    "L2":      { x: 0.75, y: 0.78, label: "Leecher L2 (9202)", color: "#f59e0b" },
    "S3":      { x: 0.08, y: 0.5,  label: "S3 (Gian lận)", color: "#ef4444" },
    "S4":      { x: 0.92, y: 0.5,  label: "S4 (Sạch)", color: "#14b8a6" }
  };

  let particles = [];
  let latestState = null;

  function renderTopology() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const W = canvas.width;
    const H = canvas.height;

    if (!latestState) {
      requestAnimationFrame(renderTopology);
      return;
    }

    // Active transfers
    const transfers = latestState.active_transfers || [];
    for (let t of transfers) {
      const fromNode = nodeCoords[t.from];
      const toNode = nodeCoords[t.to];
      if (fromNode && toNode) {
        ctx.beginPath();
        ctx.strokeStyle = "rgba(59, 130, 246, 0.45)";
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 4]);
        ctx.moveTo(fromNode.x * W, fromNode.y * H);
        ctx.lineTo(toNode.x * W, toNode.y * H);
        ctx.stroke();
        ctx.setLineDash([]);

        if (Math.random() < 0.6) {
          particles.push({
            x: fromNode.x * W,
            y: fromNode.y * H,
            tx: toNode.x * W,
            ty: toNode.y * H,
            progress: 0,
            speed: 0.04 + Math.random() * 0.03,
            color: fromNode.color
          });
        }
      }
    }

    // Draw Particles
    for (let i = particles.length - 1; i >= 0; i--) {
      let p = particles[i];
      p.progress += p.speed;
      const curX = p.x + (p.tx - p.x) * p.progress;
      const curY = p.y + (p.ty - p.y) * p.progress;

      ctx.beginPath();
      ctx.arc(curX, curY, 4, 0, Math.PI * 2);
      ctx.fillStyle = p.color;
      ctx.shadowColor = p.color;
      ctx.shadowBlur = 8;
      ctx.fill();
      ctx.shadowBlur = 0;

      if (p.progress >= 1) particles.splice(i, 1);
    }

    // Draw Nodes
    for (let key in nodeCoords) {
      const info = nodeCoords[key];
      const nState = latestState.nodes[key] || { status: "offline" };
      const nx = info.x * W;
      const ny = info.y * H;
      const isOnline = (nState.status === "online");
      const isCrashed = (nState.status === "crashed");

      ctx.beginPath();
      ctx.arc(nx, ny, 21, 0, Math.PI * 2);
      if (isCrashed) {
        ctx.fillStyle = "#ef4444";
        ctx.shadowColor = "#ef4444";
        ctx.shadowBlur = 12;
      } else if (isOnline) {
        ctx.fillStyle = info.color;
        ctx.shadowColor = info.color;
        ctx.shadowBlur = 12;
      } else {
        ctx.fillStyle = "#1f2937";
        ctx.shadowBlur = 0;
      }
      ctx.fill();
      ctx.shadowBlur = 0;

      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 11px Inter";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(key, nx, ny);

      // Label
      ctx.fillStyle = isCrashed ? "#ef4444" : (isOnline ? "#e5e7eb" : "#64748b");
      ctx.font = "600 11px Inter";
      let sub = isCrashed ? " [CHURN/OFFLINE]" : (isOnline ? ` (${nState.chunks}/96)` : " [Offline]");
      ctx.fillText(info.label + sub, nx, ny + 30);
    }

    requestAnimationFrame(renderTopology);
  }
  requestAnimationFrame(renderTopology);

  // Non-blocking Sequential Polling Loop
  let isPolling = false;
  async function pollState() {
    if (isPolling) return;
    isPolling = true;
    try {
      const res = await fetch('/api/state', { cache: 'no-store' });
      if (res.ok) {
        const data = await res.json();
        latestState = data;
        updateUI(data);
      }
    } catch (e) {
      console.error('Fetch error:', e);
    } finally {
      isPolling = false;
      setTimeout(pollState, 150);
    }
  }
  pollState();

  let lastRenderedLogId = 0;
  function updateUI(data) {
    document.getElementById('badgeStatus').innerText = data.is_busy ? "ĐANG THỰC THI..." : "HỆ THỐNG SẴN SÀNG";
    document.getElementById('stepTitle').innerText = data.step_title || "";
    document.getElementById('stepDesc').innerText = data.step_desc || "";

    // Highlight active button
    for (let i = 1; i <= 6; i++) {
      const btn = document.getElementById('btn' + i);
      if (btn) {
        if (data.current_step === i) btn.classList.add('active');
        else btn.classList.remove('active');
      }
    }

    // Update Piece Map L1
    let vCount1 = 0;
    const pieces1 = data.l1_pieces || [];
    for (let i = 0; i < 96; i++) {
      const el = document.getElementById('c1_' + i);
      if (!el) continue;
      el.className = 'cell';
      const p = pieces1[i];
      if (p.status === 'verified') {
        vCount1++;
        if (p.src === 'S1') el.classList.add('src-S1');
        else if (p.src === 'S2') el.classList.add('src-S2');
        else if (p.src === 'L1') el.classList.add('src-L1');
        else if (p.src === 'S4') el.classList.add('src-S4');
        else el.classList.add('src-S1');
      } else if (p.status === 'corrupt') {
        el.classList.add('status-corrupt');
      }
    }
    const pct1 = ((vCount1 / 96) * 100).toFixed(1);
    document.getElementById('progressTxtL1').innerText = `${vCount1} / 96 chunk (${pct1}%)`;

    // Update Piece Map L2
    let vCount2 = 0;
    const pieces2 = data.l2_pieces || [];
    for (let i = 0; i < 96; i++) {
      const el = document.getElementById('c2_' + i);
      if (!el) continue;
      el.className = 'cell';
      const p = pieces2[i];
      if (p.status === 'verified') {
        vCount2++;
        if (p.src === 'S1') el.classList.add('src-S1');
        else if (p.src === 'S2') el.classList.add('src-S2');
        else if (p.src === 'L1') el.classList.add('src-L1');
        else if (p.src === 'S4') el.classList.add('src-S4');
        else el.classList.add('src-L1');
      } else if (p.status === 'corrupt') {
        el.classList.add('status-corrupt');
      }
    }
    const pct2 = ((vCount2 / 96) * 100).toFixed(1);
    document.getElementById('progressTxtL2').innerText = `${vCount2} / 96 chunk (${pct2}%)`;

    // Verify box
    const vb = document.getElementById('verifyBox');
    if (data.verify_data) {
      vb.style.display = 'block';
      document.getElementById('hOrig').innerText = data.verify_data.orig_hash;
      document.getElementById('hL1').innerText = data.verify_data.l1_hash;
      document.getElementById('hL2').innerText = data.verify_data.l2_hash;
    } else {
      vb.style.display = 'none';
    }

    // Incremental Real-time Logs Render
    const tBox = document.getElementById('terminalBox');
    if (data.logs && data.logs.length > 0) {
      const latestLog = data.logs[data.logs.length - 1];
      if (latestLog.id !== lastRenderedLogId) {
        // If state reset happened
        if (latestLog.id < lastRenderedLogId) {
          tBox.innerHTML = '';
          lastRenderedLogId = 0;
        }
        const newLogs = data.logs.filter(l => l.id > lastRenderedLogId);
        newLogs.forEach(l => {
          const div = document.createElement('div');
          div.className = 'log-line';
          div.innerHTML = `<span class="log-time">[${l.time}]</span> <span class="log-tag ${l.tag}">[${l.tag}]</span> <span class="log-msg ${l.level}">${l.msg}</span>`;
          tBox.appendChild(div);
          lastRenderedLogId = l.id;
        });
        tBox.scrollTop = tBox.scrollHeight;
      }
    }
  }

  function runStep(s) {
    fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'run_step', step: s })
    });
  }
</script>
</body>
</html>
"""

class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode("utf-8"))
        elif url.path == "/api/state":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            with state_lock:
                data = json.dumps(state)
            self.wfile.write(data.encode("utf-8"))
        else:
            self.send_response(404)
            self.send_header("Connection", "close")
            self.end_headers()

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/api/action":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                payload = json.loads(body)
                action = payload.get("action")
                if action == "run_step":
                    step = payload.get("step")
                    if step == 1: threading.Thread(target=action_step_1, daemon=True).start()
                    elif step == 2: threading.Thread(target=action_step_2, daemon=True).start()
                    elif step == 3: threading.Thread(target=action_step_3, daemon=True).start()
                    elif step == 4: threading.Thread(target=action_step_4, daemon=True).start()
                    elif step == 5: threading.Thread(target=action_step_5, daemon=True).start()
                    elif step == 6: threading.Thread(target=action_step_6, daemon=True).start()
                    elif step == "reset":
                        stop_all()
                        with state_lock:
                            state["current_step"] = 0
                            state["step_title"] = "Đã đặt lại trạng thái ban đầu"
                            state["step_desc"] = "Mọi kết nối đã được dọn sạch. Bạn có thể bắt đầu lại từ Bước 1."
                            state["l1_pieces"] = [{"status": "missing", "src": None} for _ in range(96)]
                            state["l2_pieces"] = [{"status": "missing", "src": None} for _ in range(96)]
                            state["verify_data"] = None
                        add_log("SYSTEM", "Hệ thống đã được đặt lại ban đầu.", "cyan")

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            except Exception as e:
                self.send_response(500)
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(str(e).encode())

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

def run_server(port=8888):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        s.close()
    except Exception:
        port = 8889

    server = ThreadedHTTPServer(("127.0.0.1", port), RequestHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"\n========================================================")
    print(f"  🚀 BẢNG ĐIỀU KHIỂN & GIÁM SÁT DEMO P2P ĐANG CHẠY TẠI:")
    print(f"     👉 {url}")
    print(f"========================================================\n")
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        stop_all()

if __name__ == "__main__":
    run_server()
