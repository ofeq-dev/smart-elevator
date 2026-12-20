"""Metrics computed from contract ``output.csv`` rows alone.

Any team's output can therefore be scored the same way.

Per request (contract section 12):
    wait    = PICKUP - ASSIGN
    ride    = DROPOFF - PICKUP
    total   = DROPOFF - ASSIGN   (the objective)
"""


def per_request(rows):
    times = {}
    for r in rows:
        times.setdefault(r["request_id"], {})[r["event"]] = r["time_s"]
    out = {}
    for rid, ev in times.items():
        if "ASSIGN" in ev and "PICKUP" in ev and "DROPOFF" in ev:
            out[rid] = {"wait": ev["PICKUP"] - ev["ASSIGN"],
                        "ride": ev["DROPOFF"] - ev["PICKUP"],
                        "total": ev["DROPOFF"] - ev["ASSIGN"]}
    return out


def summarize(rows, stops=None):
    req = per_request(rows)
    assigned = {r["request_id"] for r in rows if r["event"] == "ASSIGN"}
    s = {"requests": len(assigned), "served": len(req)}
    for key in ("wait", "ride", "total"):
        vals = sorted(v[key] for v in req.values())
        s["mean_" + key] = _mean(vals)
        s["p90_" + key] = _pct(vals, 0.9)
        s["max_" + key] = vals[-1] if vals else 0.0
    s["sum_total"] = sum(v["total"] for v in req.values())
    if stops is not None:
        s["stops"] = len(stops)
    return s


def _mean(vals):
    return sum(vals) / len(vals) if vals else 0.0


def _pct(vals, q):
    if not vals:
        return 0.0
    i = min(len(vals) - 1, int(round(q * (len(vals) - 1))))
    return vals[i]


COLUMNS = [("served", "served", "%d"), ("mean_wait", "wait", "%.1f"),
           ("mean_ride", "ride", "%.1f"), ("mean_total", "total", "%.1f"),
           ("p90_total", "p90", "%.1f"), ("max_total", "max", "%.1f"),
           ("stops", "stops", "%d")]


def table(results):
    """Plain-text table: ``results`` maps a method name to its summary."""
    head = "%-10s" % "method" + "".join("%9s" % c[1] for c in COLUMNS)
    lines = [head, "-" * len(head)]
    for name, s in results.items():
        lines.append("%-10s" % name + "".join(
            "%9s" % (fmt % s[k] if k in s else "-") for k, _, fmt in COLUMNS))
    return "\n".join(lines)
