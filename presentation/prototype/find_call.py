"""PROTOTYPE. Real calls where the three methods, given the same building state, all disagree."""
import copy, json, sys
from elevator import contract_io, generator
from elevator.methods import make_allocator
from elevator.simulator import simulate

def scan(profile="up_peak", duration=1200, host="etd"):
    config = contract_io.load_config("scenarios/office.config.json")
    a = make_allocator(host); etd = make_allocator("etd"); real = a.allocate; out = []
    def allocate(r):
        etd.models = a.models
        rid, cars = r["request_id"], []
        for e in a.candidates(r):
            m = a.models[e]; plan, p = m.with_request(r); before = m.predict(m.plan)
            wait = p.pickup[rid] - r["time_s"]; ride = p.dropoff[rid] - p.pickup[rid]
            total = etd.cost(e, r, plan, p)
            cars.append({"id": e, "floor": m.state["floor"], "queue": list(m.state["queue"]),
                "dist": abs(m.state["floor"] - r["src"]), "wait": wait, "ride": ride,
                "delay": sum(p.dropoff[k] - t for k, t in before.dropoff.items()), "cost": total,
                "delays": {k: p.dropoff[k] - t for k, t in before.dropoff.items()},
                "onboard": copy.deepcopy(m.onboard), "waiting": copy.deepcopy(m.waiting),
                "before": [(s.floor, t) for s, t in zip(m.plan, before.open_at)],
                "after": [(s.floor, t) for s, t in zip(plan, p.open_at)]})
        out.append((dict(r), cars)); return real(r)
    a.allocate = allocate
    simulate(config, generator.generate(config, profile, duration, rate_pct=12.0), a)
    return out

if __name__ == "__main__":
    for r, cars in scan():
        pick = lambda k: min(cars, key=lambda c: c[k])["id"]
        n, e, d = pick("dist"), pick("wait"), pick("cost")
        if len({n, e, d}) < 3 or r["src"] != 0: continue
        ds = sorted(c["dist"] for c in cars); ws = sorted(c["wait"] for c in cars); cs = sorted(c["cost"] for c in cars)
        people = sum(len(c["onboard"]) + len(c["waiting"]) for c in cars)
        if ds[0] == ds[1] or ws[1]-ws[0] < 3 or cs[1]-cs[0] < 5: continue
        print(r["request_id"], "t=%.0f 0->%d people %d" % (r["time_s"], r["dst"], people), "N", n, "A", e, "D", d)
        for c in cars:
            print("   %s at %d queue %s on %s wait %s | dist %d wait %.0f ride %.0f delay %.0f = %.0f" % (c["id"], c["floor"], c["queue"], [x[1] for x in c["onboard"]], [(x[1], x[2]) for x in c["waiting"]], c["dist"], c["wait"], c["ride"], c["delay"], c["cost"]))
