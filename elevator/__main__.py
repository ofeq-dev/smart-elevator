"""Command line: python -m elevator <command> ..."""
import argparse
import subprocess
import sys

from elevator import contract_io, generator, metrics, remote, viewer
from elevator.methods import METHODS, make_allocator, parse_method
from elevator.simulator import simulate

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


def format_table(results):
    """results: list of (name, metrics.score dict) -> aligned text table."""
    def num(x):
        return "-" if x is None else "%.1f" % x
    header = ["method", "served", "journey mean", "p90", "max", "wait mean", "transit mean",
              "re-requests", "stops"]
    rows = [header]
    for name, m in results:
        rows.append([name, "%d/%d" % (m["served"], m["requested"]), num(m["journey_mean"]),
                     num(m["journey_p90"]), num(m["journey_max"]), num(m["wait_mean"]),
                     num(m["transit_mean"]), str(m["re_requests"]), str(sum(m["stops"].values()))])
    widths = [max(len(r[i]) for r in rows) for i in range(len(header))]
    return "\n".join("  ".join(c.ljust(w) if i == 0 else c.rjust(w)
                                for i, (c, w) in enumerate(zip(r, widths))) for r in rows)


def cmd_compare(args):
    config = contract_io.load_config(args.config)
    requests = contract_io.read_requests(args.requests, config)
    runs, results = [], []
    for spec in args.methods.split(","):
        name, allocator = parse_method(spec.strip())
        run = simulate(config, requests, allocator)
        runs.append((name, run))
        results.append((name, metrics.score(run.rows)))
    print("%d requests, %s; times in seconds (journey = first call to arrival)"
          % (len(requests), config["building"]["name"]))
    print(format_table(results))
    if args.html:
        viewer.write_html(args.html, config, runs)
        print("race -> %s" % args.html)


def cmd_generate(args):
    config = contract_io.load_config(args.config)
    try:
        requests = generator.generate(config, args.profile, args.duration,
                                      rate_pct=None if args.per_minute else args.rate_pct,
                                      per_minute=args.per_minute)
    except ValueError as e:
        raise SystemExit("generate: %s" % e)
    generator.write(args.out, requests)
    print("generated %d requests (%s, %g s, seed %d) -> %s"
          % (len(requests), args.profile, args.duration, config["seed"], args.out))


def cmd_benchmark(args):
    from elevator import benchmark
    seeds = list(range(1, args.seeds + 1))
    results = benchmark.run(seeds=seeds, duration_s=args.duration)
    text = benchmark.markdown(results)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print("tables -> %s" % args.out)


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


def cmd_deploy(args):
    import os
    import shutil
    from elevator import deploy
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    missing = deploy.missing(root)
    for name in missing:
        sys.stderr.write("missing %s: copy firmware/wifi_secrets.example.py to it and fill "
                         "in your Wi-Fi network\n" % name)
    cmds = deploy.commands(args.port, root)
    if args.dry_run:
        print("\n".join(" ".join(c) for c in cmds))
        return
    if missing:
        sys.exit(1)
    if not shutil.which("mpremote"):
        sys.exit("mpremote not found: pip install mpremote")
    deploy.run(cmds, root)
    print("deployed %d files to %s; open the serial console (mpremote connect %s repl) "
          "to read the board's IP address" % (len(deploy.board_files(root)), args.port,
                                                args.port))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m elevator",
                                     description="Smart elevator allocation (class contract).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="check files against the class contract")
    p.add_argument("--config", required=True, help="contract config.json")
    p.add_argument("--requests", help="contract requests.csv, checked against the config")
    p.set_defaults(run=cmd_validate)

    p = sub.add_parser("generate", help="generate a requests.csv from a traffic profile")
    p.add_argument("--config", required=True, help="contract config.json (its seed is used)")
    p.add_argument("--profile", default="workday",
                   help="up_peak, lunch, down_peak, interfloor or workday")
    p.add_argument("--duration", type=float, default=3600.0, help="seconds of traffic")
    p.add_argument("--rate-pct", type=float, default=12.0,
                   help="arrivals as %% of occupants per 5 minutes")
    p.add_argument("--per-minute", type=float, help="arrivals per minute (overrides --rate-pct)")
    p.add_argument("--out", required=True, help="where to write requests.csv")
    p.set_defaults(run=cmd_generate)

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

    p = sub.add_parser("compare", help="run several methods on the same requests")
    p.add_argument("--config", required=True, help="contract config.json")
    p.add_argument("--requests", required=True, help="contract requests.csv")
    p.add_argument("--methods", default="nearest,eta,etd",
                   help="comma-separated; etd:2 is ETD with wait weight 2")
    p.add_argument("--html", help="write the race replay page")
    p.set_defaults(run=cmd_compare)

    p = sub.add_parser("benchmark", help="regenerate the results tables (docs/RESULTS.md)")
    p.add_argument("--seeds", type=int, default=5, help="seeds 1..N")
    p.add_argument("--duration", type=float, default=3600.0)
    p.add_argument("--out", help="write the tables to this Markdown file")
    p.set_defaults(run=cmd_benchmark)

    p = sub.add_parser("serve", help="serve an Allocator over TCP (the ESP32 protocol)")
    p.add_argument("--method", default="etd", help="allocation method: %s" % ", ".join(METHODS))
    p.add_argument("--wait-weight", type=float, default=1.0)
    p.add_argument("--ride-weight", type=float, default=1.0)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=3333)
    p.set_defaults(run=cmd_serve)

    p = sub.add_parser("deploy", help="copy the firmware to an ESP32 with mpremote")
    p.add_argument("--port", required=True, help="the board's serial port, e.g. /dev/ttyUSB0")
    p.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    p.set_defaults(run=cmd_deploy)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except contract_io.ContractError as e:
        sys.stderr.write("contract errors:\n" + "".join("  %s\n" % p for p in e.problems))
        sys.exit(1)
    except remote.RemoteError as e:
        sys.exit("remote error: %s" % e)
    except subprocess.CalledProcessError as e:
        sys.exit("deploy failed: %s" % " ".join(e.cmd))


if __name__ == "__main__":
    main()
