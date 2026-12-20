"""Command line: python -m elevator <command> ...

  validate  --config C [--requests R]
  generate  --config C --traffic T --out requests.csv
  simulate  --config C --requests R [--method etd] [--out output.csv] [--stops stops.csv] [--html run.html]
  compare   --config C --requests R [--methods nearest,eta,etd] [--html race.html]
"""

import argparse
import csv
import json
import sys

from . import contract_io, generator, metrics
from .core import allocators
from .simulator import simulate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m elevator", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="check files against the class contract")
    v.add_argument("--config", required=True)
    v.add_argument("--requests")

    g = sub.add_parser("generate", help="write requests.csv from a traffic profile")
    g.add_argument("--config", required=True)
    g.add_argument("--traffic", required=True)
    g.add_argument("--out", required=True)

    s = sub.add_parser("simulate", help="run one method")
    s.add_argument("--config", required=True)
    s.add_argument("--requests", required=True)
    s.add_argument("--method", default="etd", choices=sorted(allocators.METHODS))
    s.add_argument("--out", help="output.csv (contract format)")
    s.add_argument("--stops", help="stops.csv: one line per stop (not part of the contract)")
    s.add_argument("--html", help="write the GUI replay page")

    c = sub.add_parser("compare", help="run several methods on the same requests")
    c.add_argument("--config", required=True)
    c.add_argument("--requests", required=True)
    c.add_argument("--methods", default="nearest,eta,etd")
    c.add_argument("--html", help="write a side-by-side replay page")
    c.add_argument("--json", help="write the summaries as JSON")

    a = ap.parse_args(argv)
    try:
        return COMMANDS[a.cmd](a)
    except (contract_io.ContractError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


def cmd_validate(a):
    config = contract_io.load_config(a.config)
    print("config OK: %d elevators" % len(config["building"]["elevators"]))
    if a.requests:
        reqs = contract_io.read_requests(a.requests, config)
        print("requests OK: %d rows" % len(reqs))
    return 0


def cmd_generate(a):
    config = contract_io.load_config(a.config)
    reqs = generator.generate(config, generator.load_traffic(a.traffic))
    contract_io.write_requests(a.out, reqs)
    print("wrote %d requests to %s" % (len(reqs), a.out))
    return 0


def _run(config, reqs, method):
    return simulate(config, reqs, allocators.make(method))


def cmd_simulate(a):
    config = contract_io.load_config(a.config)
    reqs = contract_io.read_requests(a.requests, config)
    sim = _run(config, reqs, a.method)
    if a.out:
        contract_io.write_output(a.out, sim.rows)
    if a.stops:
        write_stops(a.stops, sim.stops)
    if a.html:
        from . import viewer
        viewer.write_html(a.html, config, {a.method: sim})
    print(metrics.table({a.method: metrics.summarize(sim.rows, sim.stops)}))
    if sim.retries:
        print("re-requests after a full car: %d" % sim.retries)
    return 0


def cmd_compare(a):
    config = contract_io.load_config(a.config)
    reqs = contract_io.read_requests(a.requests, config)
    sims = {}
    summaries = {}
    for m in [x.strip() for x in a.methods.split(",") if x.strip()]:
        if m not in allocators.METHODS:
            raise ValueError("unknown method %r (choose from %s)" % (m, ", ".join(sorted(allocators.METHODS))))
        sims[m] = _run(config, reqs, m)
        summaries[m] = metrics.summarize(sims[m].rows, sims[m].stops)
    print(metrics.table(summaries))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(summaries, f, indent=2)
    if a.html:
        from . import viewer
        viewer.write_html(a.html, config, sims)
    return 0


STOP_HEADER = ["time_s", "elevator_id", "floor", "arrive_s", "depart_s", "boarded", "alighted", "load"]


def write_stops(path, stops):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(STOP_HEADER)
        for s in stops:
            w.writerow(["%.2f" % s["time_s"], s["elevator_id"], s["floor"], "%.2f" % s["arrive_s"],
                        "%.2f" % s["depart_s"] if s["depart_s"] is not None else "",
                        " ".join(s["boarded"]), " ".join(s["alighted"]), s["load"]])


COMMANDS = {"validate": cmd_validate, "generate": cmd_generate,
            "simulate": cmd_simulate, "compare": cmd_compare}

if __name__ == "__main__":
    sys.exit(main())
