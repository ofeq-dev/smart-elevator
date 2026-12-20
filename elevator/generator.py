"""Request generator: contract config + traffic profile -> ``requests.csv`` rows.

The contract's config has no traffic fields and its objects are closed, so the
demand pattern lives in a separate ``traffic.json``::

    {
      "duration_s": 3600,
      "segments": [
        {"from_s": 0, "to_s": 1200, "rate_pct_pop_per_5min": 12,
         "mix": {"up_from_lobby": 0.85, "down_to_lobby": 0.10, "interfloor": 0.05}}
      ],
      "population": {"1": 60, "2": 60}          (optional; default: occupants spread evenly)
    }

Arrivals follow a time-varying Poisson process, simulated by thinning (Lewis &
Shedler 1979). Every random value comes from ``config["seed"]``, so the same
files always give the same requests.
"""

import json
import random

from .core.allocators import floors_of

MIX_KEYS = ("up_from_lobby", "down_to_lobby", "interfloor")

# Mixes from the focus paper (Smith & Peters 2002, section 4) and Peters & Smith 2010.
PRESETS = {
    "up_peak": {"up_from_lobby": 0.85, "down_to_lobby": 0.10, "interfloor": 0.05},
    "lunch": {"up_from_lobby": 0.40, "down_to_lobby": 0.40, "interfloor": 0.20},
    "down_peak": {"up_from_lobby": 0.0, "down_to_lobby": 1.0, "interfloor": 0.0},
    "interfloor": {"up_from_lobby": 0.0, "down_to_lobby": 0.0, "interfloor": 1.0},
}


def load_traffic(path):
    with open(path, encoding="utf-8") as f:
        traffic = json.load(f)
    validate_traffic(traffic)
    return traffic


def validate_traffic(traffic):
    problems = []
    segs = traffic.get("segments")
    if not isinstance(segs, list) or not segs:
        problems.append("traffic.segments: must be a non-empty list")
        segs = []
    for i, s in enumerate(segs):
        w = "traffic.segments[%d]" % i
        if not (0 <= s.get("from_s", -1) < s.get("to_s", -1)):
            problems.append(w + ": need 0 <= from_s < to_s")
        if s.get("rate_pct_pop_per_5min", -1) < 0:
            problems.append(w + ": rate_pct_pop_per_5min must be >= 0")
        mix = s.get("mix")
        if isinstance(mix, str):
            if mix not in PRESETS:
                problems.append(w + ": unknown mix preset %r" % mix)
        elif not isinstance(mix, dict) or set(mix) - set(MIX_KEYS) or sum(mix.values()) <= 0:
            problems.append(w + ": mix must be a preset name or weights over " + ", ".join(MIX_KEYS))
    if problems:
        raise ValueError("; ".join(problems))


def generate(config, traffic):
    """Return request dicts sorted by (time_s, request_id), as the contract requires."""
    rng = random.Random(config["seed"])
    b = config["building"]
    meta = b.get("metadata", {})
    floors = floors_of(b["floors"])
    lobby = meta.get("lobby_floor", 0 if 0 in floors else floors[0])
    served = [set(floors_of(e["floors"])) for e in b["elevators"]]
    pop = _population(traffic, floors, lobby, meta.get("occupants"))
    total = float(sum(pop.values()))
    if total <= 0:
        return []
    others = sorted(pop)
    weights = [pop[f] for f in others]

    segs = sorted(traffic["segments"], key=lambda s: s["from_s"])
    duration = traffic.get("duration_s", max(s["to_s"] for s in segs))
    rates = [s["rate_pct_pop_per_5min"] / 100.0 * total / 300.0 for s in segs]
    lam_max = max(rates) if rates else 0.0
    if lam_max <= 0:
        return []

    out = []
    t = 0.0
    n = 0
    while True:
        t += rng.expovariate(lam_max)
        if t >= duration:
            break
        k = _segment_at(segs, t)
        if k < 0 or rng.random() * lam_max > rates[k]:  # thinning
            continue
        src, dst = _trip(rng, _mix(segs[k]["mix"]), lobby, others, weights, served)
        if src is None:
            continue
        n += 1
        out.append({"request_id": "R%d" % n, "time_s": round(t, 2), "src": src, "dst": dst})
    out.sort(key=lambda r: (r["time_s"], r["request_id"]))
    return out


def _population(traffic, floors, lobby, occupants):
    given = traffic.get("population")
    if given:
        return {int(f): float(n) for f, n in given.items() if int(f) != lobby}
    upper = [f for f in floors if f != lobby]
    per = (occupants if occupants else 50 * len(upper)) / float(len(upper) or 1)
    return {f: per for f in upper}


def _segment_at(segs, t):
    for i, s in enumerate(segs):
        if s["from_s"] <= t < s["to_s"]:
            return i
    return -1


def _mix(mix):
    return PRESETS[mix] if isinstance(mix, str) else mix


def _trip(rng, mix, lobby, others, weights, served):
    kinds = [k for k in MIX_KEYS if mix.get(k, 0) > 0]
    for _ in range(20):  # redraw trips no elevator can serve
        kind = rng.choices(kinds, [mix[k] for k in kinds])[0]
        if kind == "up_from_lobby":
            src, dst = lobby, rng.choices(others, weights)[0]
        elif kind == "down_to_lobby":
            src, dst = rng.choices(others, weights)[0], lobby
        else:
            if len(others) < 2:
                continue
            src, dst = rng.choices(others, weights, k=2)
            if src == dst:
                continue
        if any(src in s and dst in s for s in served):
            return src, dst
    return None, None
