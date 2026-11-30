#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DS02 - Hệ thống chia sẻ file P2P mô phỏng BitTorrent
Chỉ dùng thư viện chuẩn của Python 3.8+ (không cần cài thêm gì).

Các lệnh:
  gen-file   Tạo file thử nghiệm ngẫu nhiên
  make-meta  Tạo file metadata (chunk size, số chunk, hash từng chunk, hash tổng, tracker)
  tracker    Chạy TRACKER
  seed       Chạy SEEDER (có file đầy đủ)
  leech      Chạy LEECHER (tải song song, vừa tải vừa upload chunk đã có)
  verify     So sánh SHA-256 file gốc và file tải về
  auto       Tự chạy toàn bộ 7 tình huống trong một cửa sổ (để tập dượt)
"""
import argparse
import hashlib
import json
import os
import random
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
from collections import defaultdict

HEARTBEAT = 1.0       # peer báo cáo với tracker mỗi 1s
PEER_TIMEOUT = 4.0    # tracker coi peer "chết" nếu quá 4s không báo cáo
SOCK_TIMEOUT = 3.0    # timeout khi tải chunk từ peer khác
COOLDOWN = 5.0        # sau khi một nguồn lỗi, 5s sau mới thử lại
DEFAULT_CHUNK = 256 * 1024

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
if os.name == "nt":
    os.system("")  # bật màu ANSI trên Windows

COL = dict(red="\033[91m", green="\033[92m", yellow="\033[93m", blue="\033[94m",
           magenta="\033[95m", cyan="\033[96m", grey="\033[90m", bold="\033[1m",
           reset="\033[0m")
_log_lock = threading.Lock()


def log(name, tag, msg, color="reset"):
    t = time.time()
    ts = time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % (int(t * 1000) % 1000)
    with _log_lock:
        print("%s%s%s %s[%s] %-10s%s%s" % (COL["grey"], ts, COL["reset"], COL[color],
                                            name, tag, msg, COL["reset"]), flush=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mb(x):
    return "%.1f MB" % (x / 1048576.0)


# ----------------------------------------------------------------------------
# Bitfield: tập chunk -> chuỗi hex (gửi qua tracker)
# ----------------------------------------------------------------------------
def bf_encode(have, n):
    b = bytearray((n + 7) // 8)
    for i in have:
        b[i // 8] |= 1 << (i % 8)
    return b.hex()


def bf_decode(h, n):
    b = bytes.fromhex(h)
    return {i for i in range(n) if (b[i // 8] >> (i % 8)) & 1}


# ----------------------------------------------------------------------------
# Giao tiếp với tracker (1 request JSON / 1 kết nối)
# ----------------------------------------------------------------------------
def tracker_call(addr, req, timeout=2.0):
    host, port = addr.rsplit(":", 1)
    with socket.create_connection((host, int(port)), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall((json.dumps(req) + "\n").encode())
        line = s.makefile("rb").readline()
        if not line:
            raise ConnectionError("tracker đóng kết nối")
        return json.loads(line)


# ----------------------------------------------------------------------------
# TRACKER
# ----------------------------------------------------------------------------
class TrackerState:
    def __init__(self):
        self.files = {}
        self.lock = threading.Lock()

    def announce(self, req):
        fid, n = req["file_id"], int(req["num_chunks"])
        key = "%s:%d" % (req["host"], req["port"])
        have = bf_decode(req["bitfield"], n)
        with self.lock:
            f = self.files.get(fid)
            if f is None:
                f = {"name": req["file_name"], "n": n, "hash": req["file_hash"], "peers": {}}
                self.files[fid] = f
                log("TRACKER", "REGISTER", "Đăng ký file hợp lệ: '%s' id=%s | %d chunk | SHA-256=%s..."
                    % (f["name"], fid, n, f["hash"][:16]), "yellow")
            elif f["n"] != n or f["hash"] != req["file_hash"]:
                log("TRACKER", "REJECT", "Từ chối %s: metadata không khớp file đã đăng ký" % req["name"], "red")
                return {"ok": False, "error": "metadata mismatch"}
            p = f["peers"].get(key)
            role = req["role"]
            if p is None:
                f["peers"][key] = p = {"name": req["name"], "host": req["host"], "port": req["port"],
                                       "have": have, "last": time.time(), "alive": True, "role": role}
                log("TRACKER", "JOIN", "%s (%s) %s đã tham gia, đang có %d/%d chunk"
                    % (p["name"], role, key, len(have), n), "yellow")
                return {"ok": True}
            if not p["alive"]:
                p["alive"] = True
                log("TRACKER", "ALIVE", "%s báo cáo lại -> hoạt động trở lại" % p["name"], "yellow")
            if role != p["role"]:
                p["role"] = role
                log("TRACKER", "ROLE", "%s đã tải đủ chunk -> trở thành seeder" % p["name"], "yellow")
            prev = len(p["have"])
            p["have"], p["last"] = have, time.time()
            if len(have) != prev and (len(have) % 8 == 0 or len(have) == n):
                log("TRACKER", "UPDATE", "%s cập nhật: %d/%d chunk đã xác thực"
                    % (p["name"], len(have), n), "yellow")
        return {"ok": True}

    def peers(self, fid):
        with self.lock:
            f = self.files.get(fid)
            if not f:
                return {"ok": False, "peers": []}
            return {"ok": True, "peers": [
                {"name": p["name"], "host": p["host"], "port": p["port"], "role": p["role"],
                 "bitfield": bf_encode(p["have"], f["n"])}
                for p in f["peers"].values() if p["alive"]]}

    def reaper(self):
        while True:
            time.sleep(0.5)
            now = time.time()
            with self.lock:
                for f in self.files.values():
                    for p in f["peers"].values():
                        if p["alive"] and now - p["last"] > PEER_TIMEOUT:
                            p["alive"] = False
                            log("TRACKER", "EXPIRED", "%s quá hạn báo cáo (%.1fs) -> đánh dấu NGỪNG HOẠT ĐỘNG, "
                                "không phân phối cho peer khác" % (p["name"], now - p["last"]), "red")


class TrackerHandler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(5)
            req = json.loads(self.rfile.readline())
            st = self.server.state
            if req["op"] == "announce":
                res = st.announce(req)
            elif req["op"] == "peers":
                res = st.peers(req["file_id"])
            else:
                res = {"ok": False}
            self.wfile.write((json.dumps(res) + "\n").encode())
        except (OSError, ValueError, KeyError):
            pass


class ThreadedServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def cmd_tracker(a):
    srv = ThreadedServer(("0.0.0.0", a.port), TrackerHandler)
    srv.state = TrackerState()
    threading.Thread(target=srv.state.reaper, daemon=True).start()
    log("TRACKER", "READY", "Tracker lắng nghe tại cổng %d (heartbeat %.0fs, timeout %.0fs)"
        % (a.port, HEARTBEAT, PEER_TIMEOUT), "yellow")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        os._exit(0)


# ----------------------------------------------------------------------------
# NODE: phần phục vụ chunk cho peer khác (dùng chung cho seeder và leecher)
# ----------------------------------------------------------------------------
class Node:
    def __init__(self, name, meta, host, port, path, have, delay, corrupt=()):
        self.name, self.meta, self.host, self.port = name, meta, host, port
        self.path, self.have, self.delay = path, have, delay
        self.corrupt = set(corrupt)
        self.lock = threading.RLock()
        self.n = meta["num_chunks"]
        self.cs = meta["chunk_size"]
        self.size = meta["file_size"]

    def chunk_len(self, i):
        return min(self.cs, self.size - i * self.cs)

    def read_chunk(self, i, path):
        with open(path, "rb") as f:
            f.seek(i * self.cs)
            return f.read(self.chunk_len(i))


class PeerHandler(socketserver.StreamRequestHandler):
    def _reply(self, obj, data=b""):
        self.wfile.write((json.dumps(obj) + "\n").encode() + data)

    def handle(self):
        node = self.server.node
        try:
            self.request.settimeout(10)
            req = json.loads(self.rfile.readline())
            if req.get("op") != "get" or req.get("file_id") != node.meta["file_id"]:
                return self._reply({"ok": False, "error": "yêu cầu không hợp lệ"})
            i = int(req["index"])
            with node.lock:
                has, path, cur = (i in node.have), node.path, len(node.have)
            if not has:
                return self._reply({"ok": False, "error": "chưa có chunk"})
            if node.delay:
                time.sleep(node.delay)
            data = node.read_chunk(i, path)
            if i in node.corrupt:
                data = bytes([data[0] ^ 0xFF]) + data[1:]
                log(node.name, "INJECT", "Chunk #%03d bị CỐ TÌNH làm sai dữ liệu trước khi gửi cho %s"
                    % (i, req.get("from", "?")), "magenta")
            self._reply({"ok": True, "index": i, "size": len(data)}, data)
            if i not in node.corrupt:
                log(node.name, "UPLOAD", "Gửi chunk #%03d cho %s (mình đang có %d/%d chunk)"
                    % (i, req.get("from", "?"), cur, node.n), "blue")
        except (OSError, ValueError, KeyError):
            pass


def start_peer_server(node):
    srv = ThreadedServer(("0.0.0.0", node.port), PeerHandler)
    srv.node = node
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def announce(node, tracker):
    with node.lock:
        bf = bf_encode(node.have, node.n)
        role = "seeder" if len(node.have) == node.n else "leecher"
    return tracker_call(tracker, {
        "op": "announce", "file_id": node.meta["file_id"], "file_name": node.meta["file_name"],
        "num_chunks": node.n, "file_hash": node.meta["file_hash"], "name": node.name,
        "role": role, "host": node.host, "port": node.port, "bitfield": bf})


def heartbeat_loop(node, tracker):
    failed = False
    while True:
        try:
            announce(node, tracker)
            if failed:
                log(node.name, "TRACKER", "Đã kết nối lại tracker", "green")
            failed = False
        except (OSError, ValueError):
            if not failed:
                log(node.name, "TRACKER", "Không liên lạc được tracker %s (sẽ thử lại)" % tracker, "red")
            failed = True
        time.sleep(HEARTBEAT)


# ----------------------------------------------------------------------------
# Các lệnh tiện ích: gen-file, make-meta, verify
# ----------------------------------------------------------------------------
def load_meta(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def cmd_gen_file(a):
    total = int(a.size * 1048576)
    with open(a.out, "wb") as f:
        left = total
        while left > 0:
            k = min(left, 1 << 20)
            f.write(os.urandom(k))
            left -= k
    print("Đã tạo %s (%s)" % (a.out, mb(total)))


def cmd_make_meta(a):
    size = os.path.getsize(a.file)
    hashes, whole = [], hashlib.sha256()
    with open(a.file, "rb") as f:
        while True:
            d = f.read(a.chunk_size)
            if not d:
                break
            whole.update(d)
            hashes.append(sha(d))
    meta = {
        "file_name": os.path.basename(a.file),
        "file_id": whole.hexdigest()[:16],
        "file_size": size,
        "chunk_size": a.chunk_size,
        "num_chunks": len(hashes),
        "chunk_hashes": hashes,
        "file_hash": whole.hexdigest(),
        "tracker": a.tracker,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    out = a.out or (os.path.splitext(a.file)[0] + ".meta.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print_meta_summary(meta, out)


def print_meta_summary(meta, path):
    print("%s[META] Đã tạo metadata: %s%s" % (COL["green"], path, COL["reset"]))
    print("  Tên file      : %s" % meta["file_name"])
    print("  File ID       : %s" % meta["file_id"])
    print("  Kích thước    : %d byte (%s)" % (meta["file_size"], mb(meta["file_size"])))
    print("  Kích thước chunk: %d byte" % meta["chunk_size"])
    print("  Số chunk (numChunks): %d" % meta["num_chunks"])
    print("  Hash tổng SHA-256   : %s" % meta["file_hash"])
    print("  Tracker       : %s" % meta["tracker"])
    for i in range(min(3, meta["num_chunks"])):
        print("  Hash chunk #%03d: %s" % (i, meta["chunk_hashes"][i]))
    print("  ... (đủ %d hash chunk trong file metadata)" % meta["num_chunks"])


def cmd_verify(a):
    h1, h2 = file_sha256(a.original), file_sha256(a.downloaded)
    print("SHA-256 file gốc     (%s):\n  %s" % (a.original, h1))
    print("SHA-256 file tải về  (%s):\n  %s" % (a.downloaded, h2))
    if h1 == h2:
        print("%s==> KHỚP HOÀN TOÀN (file tải về giống hệt file gốc)%s" % (COL["green"], COL["reset"]))
        return 0
    print("%s==> KHÔNG KHỚP!%s" % (COL["red"], COL["reset"]))
    return 1


# ----------------------------------------------------------------------------
# SEEDER
# ----------------------------------------------------------------------------
def cmd_seed(a):
    meta = load_meta(a.meta)
    tracker = a.tracker or meta["tracker"]
    if os.path.getsize(a.file) != meta["file_size"] or file_sha256(a.file) != meta["file_hash"]:
        log(a.name, "ERROR", "File '%s' không khớp metadata, dừng." % a.file, "red")
        sys.exit(1)
    n = meta["num_chunks"]
    corrupt = {int(x) for x in a.corrupt.split(",") if x.strip()} if a.corrupt else set()
    node = Node(a.name, meta, a.host, a.port, a.file, set(range(n)), a.delay, corrupt)
    start_peer_server(node)
    threading.Thread(target=heartbeat_loop, args=(node, tracker), daemon=True).start()
    log(a.name, "READY", "Seeder sẵn sàng tại %s:%d | %d/%d chunk | tracker %s"
        % (a.host, a.port, n, n, tracker), "cyan")
    if corrupt:
        log(a.name, "INJECT", "CHẾ ĐỘ LỖI: sẽ gửi sai dữ liệu các chunk %s" % sorted(corrupt), "magenta")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log(a.name, "STOP", "Bị tắt đột ngột (Ctrl+C)", "red")
        os._exit(0)


# ----------------------------------------------------------------------------
# LEECHER
# ----------------------------------------------------------------------------
class Leecher:
    def __init__(self, a, meta):
        self.a, self.meta, self.name = a, meta, a.name
        self.n = meta["num_chunks"]
        self.tracker = a.tracker or meta["tracker"]
        self.part = a.out + ".part"
        open(self.part, "wb").close()
        self.node = Node(a.name, meta, a.host, a.port, self.part, set(), a.delay)
        self.lock = self.node.lock
        self.wlock = threading.Lock()
        self.key = "%s:%d" % (a.host, a.port)
        self.inprog, self.bad = set(), defaultdict(set)
        self.peers, self.workers, self.cool = {}, {}, {}
        self.src = defaultdict(int)
        self.bytes = 0
        self.last_progress = time.time()

    # --- chọn chunk còn thiếu mà nguồn này có (ngẫu nhiên -> tải đan xen nhiều nguồn)
    def pick(self, key, info):
        have = self.node.have
        cand = [i for i in info["have"]
                if i not in have and i not in self.inprog and key not in self.bad[i]]
        return random.choice(cand) if cand else None

    def fetch(self, info, idx):
        with socket.create_connection((info["host"], info["port"]), timeout=SOCK_TIMEOUT) as s:
            s.settimeout(SOCK_TIMEOUT)
            s.sendall((json.dumps({"op": "get", "file_id": self.meta["file_id"], "index": idx,
                                   "from": self.name}) + "\n").encode())
            f = s.makefile("rb")
            line = f.readline()
            if not line:
                raise ConnectionError("nguồn đóng kết nối")
            hdr = json.loads(line)
            if not hdr.get("ok"):
                raise ValueError(hdr.get("error", "lỗi"))
            data = f.read(hdr["size"])
            if len(data) < hdr["size"]:
                raise ConnectionError("nhận thiếu dữ liệu (nguồn bị ngắt giữa chừng)")
            return data

    def worker(self, key):
        n, hashes = self.n, self.meta["chunk_hashes"]
        while True:
            with self.lock:
                if len(self.node.have) == n:
                    return
                info = self.peers.get(key)
                if info is None:
                    return
                idx = self.pick(key, info)
                if idx is not None:
                    self.inprog.add(idx)
            if idx is None:
                time.sleep(0.2)
                continue
            try:
                data = self.fetch(info, idx)
            except (OSError, ValueError) as e:
                with self.lock:
                    self.inprog.discard(idx)
                    self.cool[key] = time.time() + COOLDOWN
                log(self.name, "CHURN", "MẤT KẾT NỐI với %s khi đang tải chunk #%03d (%s) -> trả chunk về "
                    "hàng đợi, chuyển sang nguồn còn sống" % (info["name"], idx, type(e).__name__), "red")
                return
            got = sha(data)
            if got != hashes[idx]:
                with self.lock:
                    self.bad[idx].add(key)
                    self.inprog.discard(idx)
                log(self.name, "HASH-FAIL", "Chunk #%03d từ %s SAI HASH (nhận %s..., metadata %s...) -> LOẠI BỎ, "
                    "đưa lại hàng đợi, sẽ tải từ nguồn khác" % (idx, info["name"], got[:10], hashes[idx][:10]),
                    "magenta")
                continue
            with self.wlock:
                with open(self.part, "r+b") as f:
                    f.seek(idx * self.meta["chunk_size"])
                    f.write(data)
            with self.lock:
                self.node.have.add(idx)
                self.inprog.discard(idx)
                self.src[info["name"]] += 1
                self.bytes += len(data)
                done, nbytes = len(self.node.have), self.bytes
                self.last_progress = time.time()
            log(self.name, "CHUNK", "#%03d OK (hash khớp) từ %-3s | %3d/%d chunk (%5.1f%%) | đã ghi %s/%s"
                % (idx, info["name"], done, n, 100.0 * done / n, mb(nbytes), mb(self.meta["file_size"])), "green")
            try:
                announce(self.node, self.tracker)
            except (OSError, ValueError):
                pass

    def refresh(self):
        res = tracker_call(self.tracker, {"op": "peers", "file_id": self.meta["file_id"]})
        listed = {}
        for p in res.get("peers", []):
            key = "%s:%d" % (p["host"], p["port"])
            if key == self.key:
                continue
            listed[key] = {"name": p["name"], "host": p["host"], "port": p["port"],
                           "have": bf_decode(p["bitfield"], self.n)}
        with self.lock:
            for k in set(self.peers) - set(listed):
                log(self.name, "TRACKER", "Tracker không còn liệt kê %s (đã ngừng hoạt động)"
                    % self.peers[k]["name"], "yellow")
            for k, v in listed.items():
                if k not in self.peers:
                    log(self.name, "PEER", "Phát hiện nguồn %s (%s) đang có %d/%d chunk"
                        % (v["name"], k, len(v["have"]), self.n), "cyan")
            self.peers = listed
        now = time.time()
        for k in listed:
            t = self.workers.get(k)
            if (t is None or not t.is_alive()) and self.cool.get(k, 0) < now:
                t = threading.Thread(target=self.worker, args=(k,), daemon=True)
                self.workers[k] = t
                t.start()

    def assemble(self):
        n, cs = self.n, self.meta["chunk_size"]
        log(self.name, "ASSEMBLE", "Ghép %d chunk theo thứ tự chỉ số 0..%d -> %s" % (n, n - 1, self.a.out), "green")
        whole = hashlib.sha256()
        with open(self.part, "rb") as src, open(self.a.out, "wb") as dst:
            for i in range(n):
                d = src.read(self.node.chunk_len(i))
                assert sha(d) == self.meta["chunk_hashes"][i], "chunk %d hỏng khi ghép" % i
                dst.write(d)
                whole.update(d)
        got, exp = whole.hexdigest(), self.meta["file_hash"]
        log(self.name, "VERIFY", "SHA-256 file ghép : %s" % got, "green")
        log(self.name, "VERIFY", "SHA-256 metadata  : %s" % exp, "green")
        if got == exp:
            log(self.name, "VERIFY", "==> KHỚP với bản gốc. File hoàn chỉnh: %s (%s)"
                % (self.a.out, mb(os.path.getsize(self.a.out))), "green")
        else:
            log(self.name, "VERIFY", "==> KHÔNG KHỚP!", "red")
        return got == exp

    def run(self):
        start_peer_server(self.node)
        threading.Thread(target=heartbeat_loop, args=(self.node, self.tracker), daemon=True).start()
        log(self.name, "START", "Leecher tại %s:%d | cần %d chunk (%s) | tracker %s"
            % (self.a.host, self.a.port, self.n, mb(self.meta["file_size"]), self.tracker), "green")
        t0, last_wait, tracker_down = time.time(), 0, False
        while len(self.node.have) < self.n:
            try:
                self.refresh()
                tracker_down = False
            except (OSError, ValueError):
                if not tracker_down:
                    log(self.name, "TRACKER", "Không liên lạc được tracker, đang thử lại...", "red")
                tracker_down = True
            now = time.time()
            if now - self.last_progress > 3 and now - last_wait > 3:
                with self.lock:
                    miss = [i for i in range(self.n) if i not in self.node.have]
                    busy = bool(self.inprog)
                if not busy:
                    log(self.name, "WAIT", "Chưa có nguồn hợp lệ cho %d chunk còn thiếu (ví dụ %s) - đang chờ "
                        "nguồn mới..." % (len(miss), miss[:5]), "yellow")
                    last_wait = now
            if now - t0 > self.a.timeout:
                log(self.name, "ERROR", "Quá thời gian chờ %ds, dừng." % self.a.timeout, "red")
                sys.exit(1)
            time.sleep(0.4)
        dt = time.time() - t0
        log(self.name, "DONE", "Đã có đủ %d/%d chunk trong %.1fs. Nguồn: %s"
            % (self.n, self.n, dt, ", ".join("%s=%d" % kv for kv in sorted(self.src.items()))), "green")
        ok = self.assemble()
        with self.lock:
            self.node.path = self.a.out
        try:
            announce(self.node, self.tracker)
        except (OSError, ValueError):
            pass
        log(self.name, "HOÀN TẤT", "Tải xong. " + ("Thoát." if self.a.exit_when_done
                                                  else "Tiếp tục seed cho peer khác (Ctrl+C để dừng)."), "green")
        if self.a.exit_when_done:
            time.sleep(1.0)  # cho peer khác kịp lấy nốt chunk
            sys.exit(0 if ok else 1)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            log(self.name, "STOP", "Dừng (Ctrl+C)", "red")
            os._exit(0)


def cmd_leech(a):
    Leecher(a, load_meta(a.meta)).run()


# ----------------------------------------------------------------------------
# AUTO: tự chạy cả 7 tình huống để tập dượt (mỗi tiến trình vẫn là process riêng)
# ----------------------------------------------------------------------------
def cmd_auto(a):
    here = os.path.abspath(__file__)
    os.makedirs(a.dir, exist_ok=True)
    src = os.path.join(a.dir, "demo_file.bin")
    meta_path = os.path.join(a.dir, "demo_file.meta.json")
    tracker = "127.0.0.1:%d" % a.port
    procs, progress, flags = {}, defaultdict(int), set()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")

    def reader(name, p):
        for line in p.stdout:
            line = line.rstrip()
            print(line, flush=True)
            m = re.search(r"\|\s*(\d+)/(\d+) chunk", line)
            if m and "CHUNK" in line:
                progress[name] = int(m.group(1))
            if "HASH-FAIL" in line:
                flags.add(name + ":hashfail")

    def spawn(name, args):
        p = subprocess.Popen([sys.executable, "-u", here] + args, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", env=env)
        procs[name] = p
        threading.Thread(target=reader, args=(name, p), daemon=True).start()
        return p

    def wait_for(cond, timeout=120):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if cond():
                return True
            time.sleep(0.1)
        return False

    def banner(s):
        print("\n%s%s%s\n%s  %s%s\n%s%s%s" % (COL["bold"], "=" * 78, COL["reset"], COL["bold"], s, COL["reset"],
                                             COL["bold"], "=" * 78, COL["reset"]), flush=True)

    def stop_all():
        for p in procs.values():
            if p.poll() is None:
                p.kill()
        for p in procs.values():
            p.wait()
        procs.clear()

    d = a.delay
    try:
        banner("TÌNH HUỐNG 1: Tạo metadata và đưa file lên chia sẻ từ seeder")
        if not os.path.exists(src) or abs(os.path.getsize(src) - a.size * 1048576) > 1:
            cmd_gen_file(argparse.Namespace(out=src, size=a.size))
        cmd_make_meta(argparse.Namespace(file=src, chunk_size=DEFAULT_CHUNK, tracker=tracker, out=meta_path))
        meta = load_meta(meta_path)
        n = meta["num_chunks"]
        spawn("TRACKER", ["tracker", "--port", str(a.port)])
        time.sleep(1)
        spawn("S1", ["seed", "--name", "S1", "--meta", meta_path, "--file", src, "--port", "9101", "--delay", str(d)])
        spawn("S2", ["seed", "--name", "S2", "--meta", meta_path, "--file", src, "--port", "9102", "--delay", str(d)])
        time.sleep(2.5)

        banner("TÌNH HUỐNG 2: L1 tải song song từ S1 và S2")
        out1 = os.path.join(a.dir, "down_L1.bin")
        spawn("L1", ["leech", "--name", "L1", "--meta", meta_path, "--out", out1, "--port", "9201",
                     "--delay", str(d), "--exit-when-done"])
        wait_for(lambda: progress["L1"] >= n * 0.15)

        banner("TÌNH HUỐNG 3: L1 chưa tải xong (%d/%d) -> L2 vào, nhận chunk từ L1" % (progress["L1"], n))
        out2 = os.path.join(a.dir, "down_L2.bin")
        spawn("L2", ["leech", "--name", "L2", "--meta", meta_path, "--out", out2, "--port", "9202",
                     "--delay", str(d), "--exit-when-done"])
        wait_for(lambda: progress["L1"] >= n * 0.40)

        banner("TÌNH HUỐNG 4+5: TẮT ĐỘT NGỘT S2 khi đang truyền -> L1/L2 tự chuyển nguồn")
        procs["S2"].kill()
        print("%s>>> Đã kill S2 (giống Ctrl+C đột ngột)%s" % (COL["red"], COL["reset"]), flush=True)
        wait_for(lambda: procs["L1"].poll() is not None and procs["L2"].poll() is not None, 180)

        banner("TÌNH HUỐNG 7: Đối chiếu SHA-256 file gốc và file tải về")
        r1, r2 = cmd_verify(argparse.Namespace(original=src, downloaded=out1)), \
            cmd_verify(argparse.Namespace(original=src, downloaded=out2))
        stop_all()

        banner("TÌNH HUỐNG 6: Chunk bị sửa/sai hash -> phát hiện, loại bỏ, tải lại chunk đúng")
        bad = "5,17" if n > 17 else "1"
        spawn("TRACKER", ["tracker", "--port", str(a.port)])
        time.sleep(1)
        spawn("S3", ["seed", "--name", "S3", "--meta", meta_path, "--file", src, "--port", "9103",
                     "--delay", str(d / 2), "--corrupt", bad])
        time.sleep(1.5)
        out3 = os.path.join(a.dir, "down_L3_hashfail.bin")
        spawn("L3", ["leech", "--name", "L3", "--meta", meta_path, "--out", out3, "--port", "9203",
                     "--delay", str(d), "--exit-when-done"])
        wait_for(lambda: "L3:hashfail" in flags, 60)
        time.sleep(4)
        print("%s>>> Bật thêm nguồn SẠCH S4%s" % (COL["green"], COL["reset"]), flush=True)
        spawn("S4", ["seed", "--name", "S4", "--meta", meta_path, "--file", src, "--port", "9104",
                     "--delay", str(d)])
        wait_for(lambda: procs["L3"].poll() is not None, 120)
        r3 = cmd_verify(argparse.Namespace(original=src, downloaded=out3))
        print("\n%sKẾT QUẢ AUTO: L1=%s L2=%s L3=%s%s" % (
            COL["bold"], "OK" if r1 == 0 else "FAIL", "OK" if r2 == 0 else "FAIL",
            "OK" if r3 == 0 else "FAIL", COL["reset"]))
        return 0 if (r1 == 0 and r2 == 0 and r3 == 0) else 1
    finally:
        stop_all()


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="DS02 - P2P file sharing mô phỏng BitTorrent")
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("gen-file")
    p.add_argument("out")
    p.add_argument("--size", type=float, default=24, help="MB (mặc định 24)")
    p.set_defaults(fn=cmd_gen_file)

    p = sp.add_parser("make-meta")
    p.add_argument("file")
    p.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK)
    p.add_argument("--tracker", default="127.0.0.1:9000")
    p.add_argument("-o", "--out")
    p.set_defaults(fn=cmd_make_meta)

    p = sp.add_parser("tracker")
    p.add_argument("--port", type=int, default=9000)
    p.set_defaults(fn=cmd_tracker)

    p = sp.add_parser("seed")
    p.add_argument("--name", required=True)
    p.add_argument("--meta", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--host", default="127.0.0.1", help="IP mà peer khác dùng để kết nối tới máy này")
    p.add_argument("--tracker", help="ghi đè địa chỉ tracker trong metadata")
    p.add_argument("--delay", type=float, default=0.2, help="giây trễ mỗi chunk gửi đi (làm chậm để dễ demo)")
    p.add_argument("--corrupt", default="", help="danh sách chunk cố tình gửi sai, ví dụ 5,17")
    p.set_defaults(fn=cmd_seed)

    p = sp.add_parser("leech")
    p.add_argument("--name", required=True)
    p.add_argument("--meta", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--tracker")
    p.add_argument("--delay", type=float, default=0.2)
    p.add_argument("--timeout", type=int, default=300, help="tối đa bao nhiêu giây chờ tải xong")
    p.add_argument("--exit-when-done", action="store_true", help="tải xong thì thoát (mặc định: tiếp tục seed)")
    p.set_defaults(fn=cmd_leech)

    p = sp.add_parser("verify")
    p.add_argument("original")
    p.add_argument("downloaded")
    p.set_defaults(fn=cmd_verify)

    p = sp.add_parser("auto")
    p.add_argument("--dir", default="demo_data")
    p.add_argument("--size", type=float, default=24)
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--delay", type=float, default=0.2)
    p.set_defaults(fn=cmd_auto)

    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
