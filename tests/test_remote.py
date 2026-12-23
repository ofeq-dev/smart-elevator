"""The remote Allocator: newline-delimited JSON over TCP to a server running the same core."""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from elevator import remote
from elevator.core.allocators import EtdAllocator
from elevator.core.service import AllocatorService
from elevator.simulator import simulate
from tests.helpers import config, elevator, request
from tests.test_collective_control import busy_requests

ROOT = os.path.join(os.path.dirname(__file__), "..")


class ServiceTest(unittest.TestCase):
    """The transport-free part that runs on the ESP32."""

    def test_answers_requests_with_a_contract_response_and_nothing_else(self):
        service = AllocatorService(EtdAllocator())
        cfg = config(elevator("E1"), elevator("E2", initial_floor=10))
        self.assertIsNone(service.handle('{"config": %s}' % __import__("json").dumps(cfg)))
        self.assertIsNone(service.handle(
            '{"state": {"elevator_id": "E1", "time_s": 0, "floor": 0, "queue": []}}'))
        reply = service.handle('{"request": {"request_id": "R1", "time_s": 0, "src": 9, "dst": 2}}')
        self.assertEqual(reply, '{"request_id": "R1", "elevator_id": "E2"}')

    def test_bad_messages_get_an_error_reply(self):
        service = AllocatorService(EtdAllocator())
        self.assertIn("error", service.handle("not json"))
        self.assertIn("error", service.handle('{"launch": 1}'))


class LoopbackTest(unittest.TestCase):
    def setUp(self):
        self.server = remote.start_server(EtdAllocator, "127.0.0.1", 0)
        self.addCleanup(self.server.close)

    def test_remote_run_matches_local_run(self):
        cfg = config(*[elevator("E%d" % i, floors={"min": 0, "max": 12}, max_persons=6)
                       for i in range(1, 4)], floors={"min": 0, "max": 12}, seed=4)
        reqs = busy_requests(150, list(range(13)), seed=9, gap=2.0)
        local = simulate(cfg, reqs, EtdAllocator()).rows
        client = remote.RemoteAllocator("127.0.0.1", self.server.port)
        try:
            far = simulate(cfg, reqs, client).rows
        finally:
            client.close()
        self.assertEqual(far, local)
        self.assertEqual(len(client.latencies_s), len({r["request_id"] for r in far}))

    def test_cli_simulate_remote(self):
        with tempfile.TemporaryDirectory() as d:
            req = os.path.join(d, "requests.csv")
            with open(req, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,12,0\n")
            out = os.path.join(d, "out.csv")
            result = subprocess.run(
                [sys.executable, "-m", "elevator", "simulate", "--config",
                 os.path.join(ROOT, "contract", "example.config.json"), "--requests", req,
                 "--remote", "127.0.0.1:%d" % self.server.port, "--out", out],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("latency", result.stdout)


class FailureTest(unittest.TestCase):
    def test_connection_refused_fails_clearly(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(remote.RemoteError):
            remote.RemoteAllocator("127.0.0.1", port, timeout_s=1.0)

    def test_silent_server_times_out(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        held = []
        self.addCleanup(lambda: [conn.close() for conn, _ in held])
        threading.Thread(target=lambda: held.append(listener.accept()), daemon=True).start()
        client = remote.RemoteAllocator("127.0.0.1", listener.getsockname()[1], timeout_s=0.3)
        self.addCleanup(client.close)
        client.configure(config(elevator()))
        start = time.time()
        with self.assertRaises(remote.RemoteError):
            client.allocate(request("R1", 0.0, 0, 5))
        self.assertLess(time.time() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
