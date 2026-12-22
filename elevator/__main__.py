"""Command line: python -m elevator <command> ..."""
import argparse
import sys

from elevator import contract_io, remote, viewer
from elevator.core.allocators import EtaAllocator, EtdAllocator, NearestAllocator
from elevator.simulator import simulate

METHODS = {"nearest": NearestAllocator, "eta": EtaAllocator, "etd": EtdAllocator}


def make_allocator(name, wait_weight=1.0, ride_weight=1.0):
    if name not in METHODS:
        raise SystemExit("unknown method %r; choose from %s" % (name, ", ".join(METHODS)))
    if name == "etd":
        return EtdAllocator(wait_weight=wait_weight, ride_weight=ride_weight)
    return METHODS[name]()


def cmd_simulate(args):
    if args.remote:
        host, _, port = args.remote.rpartition(":")
        allocator = remote.RemoteAllocator(host, int(port), timeout_s=args.timeout)
        method = "remote allocator at %s" % args.remote
    else:
        allocator = make_allocator(args.method, args.wait_weight, args.ride_weight)
        method = args.method
    config = contract_io.load_config(args.config)
    requests = contract_io.read_requests(args.requests, config)
    try:
        run = simulate(config, requests, allocator)
    finally:
        if args.remote:
            allocator.close()
    contract_io.write_output(args.out, run.rows)
    if args.html:
        viewer.write_html(args.html, config, [(args.method if not args.remote else "remote", run)])
        print("replay -> %s" % args.html)
    print("simulated %d requests with %s -> %s" % (len(requests), method, args.out))
    if args.remote and allocator.latencies_s:
        lat = sorted(allocator.latencies_s)
        print("latency per request: mean %.1f ms, max %.1f ms (simulation clock paused)"
              % (1000 * sum(lat) / len(lat), 1000 * lat[-1]))


def cmd_validate(args):
    config = contract_io.load_config(args.config)
    checked = args.config
    if args.requests:
        n = len(contract_io.read_requests(args.requests, config))
        checked += " and %s (%d requests)" % (args.requests, n)
    print("valid: %s" % checked)


def cmd_serve(args):
    server = remote.Server(lambda: make_allocator(args.method, args.wait_weight,
                                                  args.ride_weight), args.host, args.port)
    print("serving %s on %s:%d (Ctrl+C to stop)" % (args.method, args.host, server.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m elevator",
                                     description="Smart elevator allocation (class contract).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="check files against the class contract")
    p.add_argument("--config", required=True, help="contract config.json")
    p.add_argument("--requests", help="contract requests.csv, checked against the config")
    p.set_defaults(run=cmd_validate)

    p = sub.add_parser("simulate", help="run a request list through the building")
    p.add_argument("--config", required=True, help="contract config.json")
    p.add_argument("--requests", required=True, help="contract requests.csv")
    p.add_argument("--method", default="nearest", help="allocation method: %s" % ", ".join(METHODS))
    p.add_argument("--wait-weight", type=float, default=1.0,
                   help="ETD: weight of the new Passenger's waiting time (alpha)")
    p.add_argument("--ride-weight", type=float, default=1.0,
                   help="ETD: weight of the new Passenger's transit time (beta)")
    p.add_argument("--remote", metavar="HOST:PORT",
                   help="use a remote Allocator (e.g. the ESP32) instead of --method")
    p.add_argument("--timeout", type=float, default=5.0, help="remote reply timeout, seconds")
    p.add_argument("--out", required=True, help="where to write the contract output.csv")
    p.add_argument("--html", help="also write a self-contained replay page")
    p.set_defaults(run=cmd_simulate)

    p = sub.add_parser("serve", help="serve an Allocator over TCP (the ESP32 protocol)")
    p.add_argument("--method", default="etd", help="allocation method: %s" % ", ".join(METHODS))
    p.add_argument("--wait-weight", type=float, default=1.0)
    p.add_argument("--ride-weight", type=float, default=1.0)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=3333)
    p.set_defaults(run=cmd_serve)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except contract_io.ContractError as e:
        sys.stderr.write("contract errors:\n" + "".join("  %s\n" % p for p in e.problems))
        sys.exit(1)
    except remote.RemoteError as e:
        sys.exit("remote error: %s" % e)


if __name__ == "__main__":
    main()
