"""Generate request sequences for elevator simulation."""

import random

from elevator.contract_io import write_requests as _write_requests
from elevator.core.floors import served_floors


# Profile mixes: (up_from_lobby, down_to_lobby, interfloor)
_PROFILES = {
    "up_peak": (0.85, 0.10, 0.05),
    "lunch": (0.40, 0.40, 0.20),
    "down_peak": (0.0, 1.0, 0.0),
    "interfloor": (0.0, 0.0, 1.0),
    "workday": (0.85, 0.10, 0.05),  # placeholder, handled specially
}


def generate(config, profile, duration_s, rate_pct=None, per_minute=None):
    """Generate a list of request dicts."""
    rng = random.Random(config["seed"])

    building = config["building"]
    metadata = building.get("metadata", {})
    lobby = metadata.get("lobby_floor", 0)
    all_floors = served_floors(building["floors"])
    others = sorted(all_floors - {lobby})

    elevators = building["elevators"]
    serves = [served_floors(e["floors"]) for e in elevators]

    # Arrival rate lambda
    if per_minute is not None:
        lam = per_minute / 60.0
    elif rate_pct is not None:
        occupants = metadata.get("occupants")
        if occupants is None:
            raise ValueError("rate_pct requires occupants to be set in metadata (--per-minute)")
        lam = rate_pct / 100.0 * occupants / 300.0
    else:
        raise ValueError("must specify rate_pct or per_minute")

    # Get profile mix
    if profile not in _PROFILES:
        raise ValueError("unknown profile %r" % profile)

    up, down, inter = _PROFILES[profile]

    # Arrival times
    t = 0.0
    requests = []

    while True:
        t += rng.expovariate(lam)
        if t >= duration_s:
            break

        # For workday, use time-based mixing
        if profile == "workday":
            third = duration_s / 3.0
            if t < third:
                up, down, inter = _PROFILES["up_peak"]
            elif t < 2 * third:
                up, down, inter = _PROFILES["lunch"]
            else:
                up, down, inter = _PROFILES["down_peak"]

        # Pick trip type
        r = rng.random()
        if r < up:
            trip_type = "up"
        elif r < up + down:
            trip_type = "down"
        else:
            trip_type = "interfloor"

        # Try to pick servable floors
        for _ in range(100):
            if trip_type == "up":
                src, dst = lobby, rng.choice(others)
            elif trip_type == "down":
                src, dst = rng.choice(others), lobby
            else:  # interfloor
                src, dst = rng.sample(others, 2)

            # Check if servable by any elevator
            if any(src in f and dst in f for f in serves):
                break
        else:
            raise ValueError("no elevator serves both %d and %d after 100 tries" % (src, dst))

        requests.append({"time_s": round(t, 2), "src": src, "dst": dst})

    # Number requests and sort
    for i, r in enumerate(requests):
        r["request_id"] = "R%d" % (i + 1)
    # The contract orders rows by time_s, then request_id as text: with times rounded to
    # 0.01 s, R10 can share a time with R9 and must come first.
    requests.sort(key=lambda r: (r["time_s"], r["request_id"]))
    return requests


def write(path, requests):
    """Write requests to a CSV file."""
    _write_requests(path, requests)
