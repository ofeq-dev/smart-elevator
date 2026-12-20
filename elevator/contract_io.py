"""Read, write and validate the class contract's files (see ``contract/CONTRACT.md``).

- ``config.json``    SimulationConfig (sections 3-7). Every object is closed.
- ``requests.csv``   request_id,time_s,src,dst (section 11).
- ``output.csv``     request_id,time_s,src,dst,elevator_id,event,floor (section 12).

The validator follows ``contract/elevator-contract.schema.json`` plus the rules
the schema cannot express (section 13), using only the standard library.
"""

import csv
import json
import math

from .core.allocators import floors_of

REQUEST_HEADER = ["request_id", "time_s", "src", "dst"]
OUTPUT_HEADER = ["request_id", "time_s", "src", "dst", "elevator_id", "event", "floor"]
EVENTS = ("ASSIGN", "PICKUP", "DROPOFF")
BUILDING_TYPES = ("office", "residential", "hotel", "hospital", "mixed")


class ContractError(ValueError):
    """A file breaks the contract. ``problems`` lists every issue found."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ---------------------------------------------------------------- config

def load_config(path):
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    validate_config(config)
    return config


def validate_config(config):
    """Raise ``ContractError`` unless ``config`` is a valid SimulationConfig."""
    p = []
    if not _obj(config, "config", {"seed", "building"}, {"seed", "building"}, p):
        raise ContractError(p)
    if not _is_int(config["seed"]):
        p.append("seed: must be an integer")
    b = config["building"]
    if _obj(b, "building", {"name", "address", "floors", "metadata", "elevators"},
            {"name", "floors", "elevators"}, p):
        if not isinstance(b["name"], str) or not b["name"]:
            p.append("building.name: must be a non-empty string")
        if "address" in b and not isinstance(b["address"], str):
            p.append("building.address: must be a string")
        building_floors = _floors(b["floors"], "building.floors", p)
        if "metadata" in b:
            _metadata(b["metadata"], building_floors, p)
        els = b["elevators"]
        if not isinstance(els, list) or not els:
            p.append("building.elevators: must be a non-empty array")
        else:
            seen = set()
            for i, e in enumerate(els):
                _elevator(e, "building.elevators[%d]" % i, building_floors, seen, p)
    if p:
        raise ContractError(p)


def _metadata(m, building_floors, p):
    keys = {"building_type", "lobby_floor", "occupants", "timezone", "notes"}
    if not _obj(m, "building.metadata", keys, set(), p):
        return
    if "building_type" in m and m["building_type"] not in BUILDING_TYPES:
        p.append("building.metadata.building_type: must be one of %s" % ", ".join(BUILDING_TYPES))
    if "lobby_floor" in m:
        if not _is_int(m["lobby_floor"]):
            p.append("building.metadata.lobby_floor: must be an integer")
        elif building_floors is not None and m["lobby_floor"] not in building_floors:
            p.append("building.metadata.lobby_floor: not a floor of the building")
    if "occupants" in m and (not _is_int(m["occupants"]) or m["occupants"] < 0):
        p.append("building.metadata.occupants: must be an integer >= 0")
    for k in ("timezone", "notes"):
        if k in m and not isinstance(m[k], str):
            p.append("building.metadata.%s: must be a string" % k)


def _elevator(e, where, building_floors, seen, p):
    keys = {"id", "floors", "initial_floor", "max_weight_kg", "max_persons",
            "door_open_s", "door_close_s", "max_speed_floors_per_s",
            "acceleration_floors_per_s2", "boarding_time_s"}
    if not _obj(e, where, keys, keys, p):
        return
    if not isinstance(e["id"], str) or not e["id"]:
        p.append(where + ".id: must be a non-empty string")
    elif e["id"] in seen:
        p.append(where + ".id: duplicate elevator id %r" % e["id"])
    else:
        seen.add(e["id"])
    floors = _floors(e["floors"], where + ".floors", p)
    if floors is not None and building_floors is not None and not set(floors) <= set(building_floors):
        p.append(where + ".floors: not a subset of the building's floors")
    if not _is_int(e["initial_floor"]):
        p.append(where + ".initial_floor: must be an integer")
    elif floors is not None and e["initial_floor"] not in floors:
        p.append(where + ".initial_floor: not one of the elevator's floors")
    _num(e["max_weight_kg"], where + ".max_weight_kg", p, gt=0)
    if not _is_int(e["max_persons"]) or e["max_persons"] < 1:
        p.append(where + ".max_persons: must be an integer >= 1")
    _num(e["door_open_s"], where + ".door_open_s", p, ge=0)
    _num(e["door_close_s"], where + ".door_close_s", p, ge=0)
    _num(e["max_speed_floors_per_s"], where + ".max_speed_floors_per_s", p, gt=0)
    _num(e["acceleration_floors_per_s2"], where + ".acceleration_floors_per_s2", p, gt=0)
    bt = e["boarding_time_s"]
    w = where + ".boarding_time_s"
    if _obj(bt, w, {"mean", "std", "min"}, {"mean", "std", "min"}, p):
        ok = _num(bt["mean"], w + ".mean", p, gt=0)
        ok = _num(bt["std"], w + ".std", p, ge=0) and ok
        ok = _num(bt["min"], w + ".min", p, ge=0) and ok
        if ok and bt["min"] > bt["mean"]:
            p.append(w + ": min must be <= mean")


def _floors(f, where, p):
    if isinstance(f, dict):
        if not _obj(f, where, {"min", "max"}, {"min", "max"}, p):
            return None
        if not _is_int(f["min"]) or not _is_int(f["max"]):
            p.append(where + ": min and max must be integers")
            return None
        if f["max"] < f["min"]:
            p.append(where + ": max must be >= min")
            return None
        return floors_of(f)
    if isinstance(f, list):
        if not f or not all(_is_int(x) for x in f) or len(set(f)) != len(f):
            p.append(where + ": must be a non-empty list of distinct integers")
            return None
        return floors_of(f)
    p.append(where + ": must be {min, max} or a list of floors")
    return None


def _obj(o, where, allowed, required, p):
    if not isinstance(o, dict):
        p.append(where + ": must be an object")
        return False
    ok = True
    for k in sorted(set(o) - allowed):
        p.append("%s: unknown key %r (the contract forbids extra keys)" % (where, k))
        ok = False
    for k in sorted(required - set(o)):
        p.append("%s: missing required key %r" % (where, k))
        ok = False
    return ok


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _num(x, where, p, gt=None, ge=None):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        p.append(where + ": must be a number")
        return False
    if gt is not None and not x > gt:
        p.append("%s: must be > %s" % (where, gt))
        return False
    if ge is not None and not x >= ge:
        p.append("%s: must be >= %s" % (where, ge))
        return False
    return True


# -------------------------------------------------------------- requests

def read_requests(path, config=None):
    """Read ``requests.csv``. With ``config``, also apply the section 13 request rules."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != REQUEST_HEADER:
        raise ContractError(["requests.csv: header must be exactly " + ",".join(REQUEST_HEADER)])
    out = []
    p = []
    for n, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        if len(row) != 4:
            p.append("requests.csv line %d: expected 4 fields" % n)
            continue
        try:
            out.append({"request_id": row[0], "time_s": float(row[1]),
                        "src": int(row[2]), "dst": int(row[3])})
        except ValueError:
            p.append("requests.csv line %d: time_s must be a number, src/dst integers" % n)
    if p:
        raise ContractError(p)
    validate_requests(out, config)
    return out


def validate_requests(requests, config=None):
    p = []
    ids = set()
    prev = None
    for r in requests:
        rid = r["request_id"]
        if not rid:
            p.append("request with empty request_id")
        if rid in ids:
            p.append("%s: duplicate request_id" % rid)
        ids.add(rid)
        if r["time_s"] < 0 or not math.isfinite(r["time_s"]):
            p.append("%s: time_s must be a finite number >= 0" % rid)
        if r["src"] == r["dst"]:
            p.append("%s: src equals dst" % rid)
        key = (r["time_s"], rid)
        if prev is not None and key < prev:
            p.append("%s: rows must be sorted by time_s, then request_id" % rid)
        prev = key
    if config is not None:
        served = [set(floors_of(e["floors"])) for e in config["building"]["elevators"]]
        for r in requests:
            if not any(r["src"] in s and r["dst"] in s for s in served):
                p.append("%s: no elevator stops at both %d and %d" % (r["request_id"], r["src"], r["dst"]))
    if p:
        raise ContractError(p)


def write_requests(path, requests):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(REQUEST_HEADER)
        for r in requests:
            w.writerow([r["request_id"], _fmt(r["time_s"]), r["src"], r["dst"]])


# ---------------------------------------------------------------- output

def write_output(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUTPUT_HEADER)
        for r in rows:
            w.writerow([r["request_id"], _fmt(r["time_s"]), r["src"], r["dst"],
                        r["elevator_id"], r["event"], r["floor"]])


def read_output(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != OUTPUT_HEADER:
        raise ContractError(["output.csv: header must be exactly " + ",".join(OUTPUT_HEADER)])
    out = []
    for row in rows[1:]:
        if not row:
            continue
        if row[5] not in EVENTS:
            raise ContractError(["output.csv: unknown event %r" % row[5]])
        out.append({"request_id": row[0], "time_s": float(row[1]), "src": int(row[2]),
                    "dst": int(row[3]), "elevator_id": row[4], "event": row[5],
                    "floor": int(row[6])})
    return out


def _fmt(x):
    return "%.2f" % x
