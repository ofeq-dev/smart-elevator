"""PROTOTYPE. Real race data for the design variants: python3 -m presentation.prototype.data"""
import json
from elevator import contract_io, generator, metrics
from elevator.methods import parse_method
from elevator.simulator import simulate
from elevator.viewer import build_payload

def payload():
    config = contract_io.load_config("scenarios/office.config.json")
    reqs = generator.generate(config, "up_peak", 1200, rate_pct=12.0)
    runs = [(n, simulate(config, reqs, parse_method(n)[1])) for n in ("nearest", "eta", "etd")]
    p = build_payload(config, runs)
    r = lambda x: None if x is None else round(x, 2)
    for run in p["runs"]:
        run["passengers"] = [[q["src"], q["dst"], r(q["t0"]), r(q["pick"]), r(q["drop"]), q["eid"]]
                             for q in run["passengers"]]
        for e in run["elevators"].values():
            e["moves"] = [[r(m[0]), r(m[1]), m[2], m[3]] for m in e["moves"]]
            e["stops"] = [[s["floor"], r(s["arrive"]), r(s["open"]), r(s["close"])] for s in e["stops"]]
    return p, reqs, runs

if __name__ == "__main__":
    p, reqs, runs = payload()
    print(len(json.dumps(p)), len(reqs), p["end"])
    for run in p["runs"]:
        ps = run["passengers"]
        t = 1000
        riders = {}
        for s, d, t0, a, b, e in ps:
            if a <= t < b: riders.setdefault(e, []).append(d)
        w = {}
        for s, d, t0, a, b, e in ps:
            if t0 <= t < a: w[s] = w.get(s, 0) + 1
        print(run["name"], "wait", w, {k: sorted(v) for k, v in sorted(riders.items())},
              "mean", sum(q[4]-q[2] for q in ps)/len(ps), "end", max(q[4] for q in ps),
              "arrived by t", sum(q[4]<=t for q in ps))
        print("  queue every 100s", [sum(q[2]<=u<q[3] and q[0]==0 for q in ps) for u in range(0,1600,100)])
