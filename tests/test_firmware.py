"""The ESP32 firmware's TCP server loop (firmware/server.py).

It must run on the PC (CPython) and on the board (MicroPython). A simulation through it must
match the local run exactly.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest

from elevator import remote
from elevator.core.allocators import EtdAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator
from tests.test_collective_control import busy_requests
from tests.test_micropython import problems_in

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SERVER = os.path.join(ROOT, "firmware", "server.py")
sys.path.insert(0, os.path.join(ROOT, "firmware"))


def building():
    return config(*[elevator("E%d" % i, floors={"min": 0, "max": 9}, max_persons=6)
                    for i in (1, 2)], floors={"min": 0, "max": 9}, seed=5)


def run_remote(port, cfg, reqs):
    client = remote.RemoteAllocator("127.0.0.1", port, timeout_s=10)
    try:
        return simulate(cfg, reqs, client).rows
    finally:
        client.close()


def wait_for_port(port, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("server never listened on %d" % port)


def stop(proc):
    """Kill a server process, wait for it and close its pipes."""
    proc.kill()
    proc.communicate()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class PortabilityTest(unittest.TestCase):
    def test_server_uses_only_what_micropython_has(self):
        with open(SERVER, encoding="utf-8") as f:
            found = problems_in(f.read(), "firmware/server.py", extra_allowed={"socket", "sys"})
        self.assertEqual(found, [], "\n".join(found))


class CPythonServerTest(unittest.TestCase):
    def test_listen_then_serve_answers_like_the_local_allocator(self):
        import server
        sock = server.listen("127.0.0.1", 0)
        port = sock.getsockname()[1]
        threading.Thread(target=server.serve_forever, args=(sock, EtdAllocator),
                         daemon=True).start()
        try:
            cfg, reqs = building(), busy_requests(80, list(range(10)), seed=3, gap=3.0)
            self.assertEqual(run_remote(port, cfg, reqs),
                             simulate(cfg, reqs, EtdAllocator()).rows)
        finally:
            sock.close()

    def test_each_connection_gets_a_fresh_allocator(self):
        import server
        made = []

        def make():
            made.append(1)
            return EtdAllocator()

        sock = server.listen("127.0.0.1", 0)
        port = sock.getsockname()[1]
        threading.Thread(target=server.serve_forever, args=(sock, make), daemon=True).start()
        try:
            cfg, reqs = building(), busy_requests(10, list(range(10)), seed=4, gap=3.0)
            first = run_remote(port, cfg, reqs)
            second = run_remote(port, cfg, reqs)
            self.assertEqual(first, second)
            self.assertEqual(len(made), 2)
        finally:
            sock.close()

    def test_script_runs_with_a_port_argument(self):
        port = free_port()
        proc = subprocess.Popen([sys.executable, SERVER, "--port", str(port)], cwd=ROOT,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(stop, proc)
        wait_for_port(port)
        cfg, reqs = building(), busy_requests(20, list(range(10)), seed=6, gap=3.0)
        self.assertEqual(run_remote(port, cfg, reqs), simulate(cfg, reqs, EtdAllocator()).rows)


    def test_script_runs_from_the_repo_root_with_a_relative_path(self):
        port = free_port()
        proc = subprocess.Popen([sys.executable, "firmware/server.py", "--port", str(port)],
                                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(stop, proc)
        wait_for_port(port)
        cfg, reqs = building(), busy_requests(5, list(range(10)), seed=8, gap=3.0)
        self.assertEqual(run_remote(port, cfg, reqs), simulate(cfg, reqs, EtdAllocator()).rows)

class StreamConn:
    """A MicroPython-style socket: readline/write on the socket itself, no makefile."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.written = []
        self.closed = False

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def write(self, data):
        self.written.append(data)

    def close(self):
        self.closed = True


class MicroPythonSocketTest(unittest.TestCase):
    def test_handle_reads_the_socket_directly_when_it_has_readline(self):
        # MicroPython's makefile() wraps the same fd in a second object; when the garbage
        # collector finalises it, the connection dies mid-run (EBADF). So never call it there.
        import server
        cfg = building()
        conn = StreamConn([(json.dumps({"config": cfg}) + "\n").encode(),
                           b'{"request": {"request_id": "R1", "time_s": 0, "src": 0, "dst": 3}}\n'])
        server.handle(conn, EtdAllocator())
        self.assertEqual(len(conn.written), 1)
        self.assertEqual(json.loads(conn.written[0].decode())["request_id"], "R1")
        self.assertTrue(conn.closed)


@unittest.skipUnless(shutil.which("micropython"), "micropython not installed")
class MicroPythonServerTest(unittest.TestCase):
    def test_runs_under_micropython_and_matches_the_local_run(self):
        port = free_port()
        env = dict(os.environ, MICROPYPATH=":.frozen:" + ROOT)
        proc = subprocess.Popen(["micropython", SERVER, "--port", str(port)], cwd=ROOT,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(stop, proc)
        wait_for_port(port)
        cfg, reqs = building(), busy_requests(40, list(range(10)), seed=7, gap=3.0)
        self.assertEqual(run_remote(port, cfg, reqs), simulate(cfg, reqs, EtdAllocator()).rows)


if __name__ == "__main__":
    unittest.main()
