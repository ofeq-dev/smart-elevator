"""The benchmark behind docs/RESULTS.md: every building x Traffic profile x seed x method.

For each building, profile and seed, the config's seed is replaced by the run's seed and one
request list is generated, so every method sees exactly the same Requests and boarding draws.
"""
import copy
import math
import os

from elevator import contract_io, generator, metrics
from elevator.methods import parse_method
from elevator.simulator import simulate

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BUILDINGS = [("Contract example (2 Elevators, one express)",
              os.path.join(ROOT, "contract", "example.config.json"), 3),
             ("Office (13 floors, 4 Elevators)",
              os.path.join(ROOT, "scenarios", "office.config.json"), 12)]
PROFILES = ["up_peak", "lunch", "down_peak", "interfloor", "workday"]
SEEDS = [1, 2, 3, 4, 5]
METHODS = ["nearest", "eta", "etd", "etd:2"]
PROFILE_NAMES = {"up_peak": "Up-peak", "lunch": "Lunch", "down_peak": "Down-peak",
                 "interfloor": "Inter-floor", "workday": "Workday"}
KEYS = ["journey_mean", "journey_p90", "wait_mean", "transit_mean", "re_requests"]


def _mean_sd(values):
    m = sum(values) / len(values)
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1)) if len(values) > 1 else 0.0
    return (m, sd)


def run(buildings=BUILDINGS, profiles=PROFILES, seeds=SEEDS, methods=METHODS, duration_s=3600):
    """buildings: (name, config path, rate as % of occupants per 5 min).
    Returns one dict per (building, profile, method) with (mean, SD) over seeds of each KEY."""
    results = []
    for bname, path, rate in buildings:
        base = contract_io.load_config(path)
        for profile in profiles:
            per_method = {m: [] for m in methods}
            for seed in seeds:
                cfg = copy.deepcopy(base)
                cfg["seed"] = seed
                requests = generator.generate(cfg, profile, duration_s, rate_pct=rate)
                for spec in methods:
                    _, allocator = parse_method(spec)
                    per_method[spec].append(metrics.score(simulate(cfg, requests, allocator).rows))
            for spec in methods:
                runs = per_method[spec]
                r = {"building": bname, "profile": profile, "method": parse_method(spec)[0],
                     "rate_pct": rate, "requests": sum(x["requested"] for x in runs) / len(runs),
                     "runs": runs}
                for k in KEYS:
                    r[k] = _mean_sd([x[k] for x in runs])
                results.append(r)
    return results


def markdown(results):
    """Two tables per building: Journey time, then waiting / transit / Re-requests."""
    out = []
    buildings = []
    for r in results:
        if r["building"] not in buildings:
            buildings.append(r["building"])
    for b in buildings:
        rows = [r for r in results if r["building"] == b]
        methods = []
        profiles = []
        for r in rows:
            if r["method"] not in methods:
                methods.append(r["method"])
            if r["profile"] not in profiles:
                profiles.append(r["profile"])
        cell = {(r["profile"], r["method"]): r for r in rows}
        best = {p: min(methods, key=lambda m: cell[(p, m)]["journey_mean"][0]) for p in profiles}
        seeds = len(rows[0]["runs"])
        out.append("### %s, %g%% of occupants per 5 minutes" % (b, rows[0]["rate_pct"]))
        out.append("")
        out.append("Mean **Journey time**, s: mean ± SD over %d seeds [mean 90th percentile]. "
                   "Best per row in bold." % seeds)
        out.append("")
        out.append("| Traffic | " + " | ".join(methods) + " |")
        out.append("|---|" + "---:|" * len(methods))
        for p in profiles:
            cells = []
            for m in methods:
                r = cell[(p, m)]
                text = "%.1f ± %.1f [%.0f]" % (r["journey_mean"][0], r["journey_mean"][1],
                                              r["journey_p90"][0])
                cells.append("**%s**" % text if m == best[p] else text)
            name = "%s (%d calls)" % (PROFILE_NAMES.get(p, p), round(cell[(p, methods[0])]["requests"]))
            out.append("| %s | %s |" % (name, " | ".join(cells)))
        out.append("")
        out.append("Mean **Waiting time** / mean **Transit time**, s, and **Re-requests** per run.")
        out.append("")
        out.append("| Traffic | " + " | ".join(methods) + " |")
        out.append("|---|" + "---:|" * len(methods))
        for p in profiles:
            cells = ["%.1f / %.1f / %.0f" % (cell[(p, m)]["wait_mean"][0],
                                             cell[(p, m)]["transit_mean"][0],
                                             cell[(p, m)]["re_requests"][0]) for m in methods]
            out.append("| %s | %s |" % (PROFILE_NAMES.get(p, p), " | ".join(cells)))
        out.append("")
    return "\n".join(out)
