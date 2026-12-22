import socket
import sys

repo_root = str(__file__).rsplit("/firmware/", 1)[0] if "/firmware/" in __file__ else ".."
sys.path.insert(0, repo_root)

from elevator.core.service import AllocatorService
from elevator.core.allocators import EtdAllocator


def listen(host, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    addr_info = socket.getaddrinfo(host, port)
    sock.bind(addr_info[0][-1])
    sock.listen(2)
    return sock


def serve_forever(sock, make_allocator):
    while True:
        try:
            conn, _ = sock.accept()
        except OSError:
            return
        handle(conn, make_allocator())


def handle(conn, allocator):
    service = AllocatorService(allocator)
    stream = conn.makefile("rwb", 0)
    try:
        while True:
            line = stream.readline()
            if not line:
                break
            reply = service.handle(line.decode())
            if reply is not None:
                stream.write((reply + "\n").encode())
    finally:
        conn.close()


if __name__ == "__main__":
    port = 3333
    for i, arg in enumerate(sys.argv[1:]):
        if arg.startswith("--port"):
            if i + 1 < len(sys.argv[1:]):
                next_arg = sys.argv[i + 2]
                if not next_arg.startswith("--"):
                    port = int(next_arg.strip())
            break
    serve_forever(listen("0.0.0.0", port), EtdAllocator)
