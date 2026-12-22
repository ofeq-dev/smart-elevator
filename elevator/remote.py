"""The remote Allocator (PC side) and a loopback server that stands in for the ESP32.

The simulator is event-driven, so its clock does not move while it waits for a reply: link
latency cannot change the results. Latency is recorded separately.
"""
import json
import socket
import threading
import time

from elevator.core.service import AllocatorService, dumps


class RemoteError(Exception):
    """The remote Allocator could not be reached or did not answer properly."""


class RemoteAllocator:
    """The Allocator interface, forwarded over TCP as newline-delimited JSON."""

    def __init__(self, host, port, timeout_s=5.0):
        self.address = "%s:%d" % (host, port)
        self.latencies_s = []
        try:
            self.sock = socket.create_connection((host, port), timeout=timeout_s)
        except OSError as e:
            raise RemoteError("cannot connect to %s: %s" % (self.address, e))
        self.sock.settimeout(timeout_s)
        # Small messages, one reply each: don't let Nagle's algorithm hold them back.
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.reader = self.sock.makefile("r", encoding="utf-8", newline="\n")

    def send(self, message):
        try:
            self.sock.sendall((dumps(message) + "\n").encode("utf-8"))
        except OSError as e:
            raise RemoteError("lost connection to %s: %s" % (self.address, e))

    def configure(self, config):
        self.send({"config": config})

    def on_state(self, state):
        self.send({"state": state})

    def allocate(self, request):
        start = time.perf_counter()
        self.send({"request": request})
        try:
            line = self.reader.readline()
        except (socket.timeout, OSError) as e:
            raise RemoteError("no reply from %s for %s: %s"
                              % (self.address, request["request_id"], e))
        self.latencies_s.append(time.perf_counter() - start)
        if not line:
            raise RemoteError("%s closed the connection" % self.address)
        reply = json.loads(line)
        if "error" in reply:
            raise RemoteError("%s: %s" % (self.address, reply["error"]))
        return reply

    def close(self):
        try:
            self.reader.close()
            self.sock.close()
        except OSError:
            pass


class Server:
    """A TCP server running AllocatorService; one fresh Allocator per connection."""

    def __init__(self, make_allocator, host, port):
        self.make_allocator = make_allocator
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((host, port))
        self.listener.listen(4)
        self.port = self.listener.getsockname()[1]
        self.closed = False

    def serve_forever(self):
        while not self.closed:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve_one, args=(conn,), daemon=True).start()

    def serve_one(self, conn):
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        service = AllocatorService(self.make_allocator())
        with conn, conn.makefile("r", encoding="utf-8", newline="\n") as lines:
            for line in lines:
                reply = service.handle(line)
                if reply is not None:
                    conn.sendall((reply + "\n").encode("utf-8"))

    def close(self):
        self.closed = True
        self.listener.close()


def start_server(make_allocator, host="127.0.0.1", port=3333):
    """Start a Server in a background thread and return it."""
    server = Server(make_allocator, host, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
