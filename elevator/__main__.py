"""Command line: python -m elevator <command> ..."""
import argparse
import sys

from elevator import contract_io
from elevator.core.allocators import EtaAllocator, NearestAllocator
from elevator.simulator import simulate

METHODS = {"nearest": NearestAllocator, "eta": EtaAllocator}


def make_allocator(name):
    if name not in METHODS:
        raise SystemExit("unknown method %r; choose from %s" % (name, ", ".join(METHODS)))
    return METHODS[name]()


def cmd_simulate(args):
    allocator = make_allocator(args.method)
    config = contract_io.load_config(args.config)
    requests = contract_io.read_requests(args.requests)
    rows = simulate(config, requests, allocator).rows
    contract_io.write_output(args.out, rows)
    print("simulated %d requests with %s -> %s" % (len(requests), args.method, args.out))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m elevator",
                                     description="Smart elevator allocation (class contract).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("simulate", help="run a request list through the building")
    p.add_argument("--config", required=True, help="contract config.json")
    p.add_argument("--requests", required=True, help="contract requests.csv")
    p.add_argument("--method", default="nearest", help="allocation method: %s" % ", ".join(METHODS))
    p.add_argument("--out", required=True, help="where to write the contract output.csv")
    p.set_defaults(run=cmd_simulate)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except contract_io.ContractError as e:
        sys.exit("contract error: %s" % e)


if __name__ == "__main__":
    main()
