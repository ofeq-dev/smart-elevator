"""Reading and writing the class contract's files: config.json, requests.csv and output.csv."""
import csv
import json

from elevator.core.floors import served_floors

REQUESTS_HEADER = ["request_id", "time_s", "src", "dst"]
OUTPUT_HEADER = REQUESTS_HEADER + ["elevator_id", "event", "floor"]


class ContractError(Exception):
    """A file breaks the class contract. `problems` lists every violation found."""

    def __init__(self, problems):
        if isinstance(problems, str):
            problems = [problems]
        self.problems = list(problems)
        Exception.__init__(self, "; ".join(self.problems))


def load_config(path):
    """Load and validate a contract SimulationConfig."""
    with open(path, encoding="utf-8") as f:
        try:
            config = json.load(f)
        except ValueError as e:
            raise ContractError("%s: not valid JSON (%s)" % (path, e))
    validate_config(config)
    return config


# -- validation --------------------------------------------------------------------------

def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


INT, NUM, STR = "an integer", "a number", "a string"
_TYPES = {INT: _is_int, NUM: _is_num, STR: lambda x: isinstance(x, str)}

# field: (type, test on the value, description of the bound)
_ELEVATOR = {
    "id": (STR, lambda x: len(x) > 0, "non-empty"),
    "floors": ("floors", None, None),
    "initial_floor": (INT, None, None),
    "max_weight_kg": (NUM, lambda x: x > 0, "> 0"),
    "max_persons": (INT, lambda x: x >= 1, ">= 1"),
    "door_open_s": (NUM, lambda x: x >= 0, ">= 0"),
    "door_close_s": (NUM, lambda x: x >= 0, ">= 0"),
    "max_speed_floors_per_s": (NUM, lambda x: x > 0, "> 0"),
    "acceleration_floors_per_s2": (NUM, lambda x: x > 0, "> 0"),
    "boarding_time_s": ("boarding", None, None),
}
_BOARDING = {"mean": (NUM, lambda x: x > 0, "> 0"), "std": (NUM, lambda x: x >= 0, ">= 0"),
             "min": (NUM, lambda x: x >= 0, ">= 0")}
_METADATA = {
    "building_type": (STR, lambda x: x in ("office", "residential", "hotel", "hospital", "mixed"),
                      "one of office, residential, hotel, hospital, mixed"),
    "lobby_floor": (INT, None, None),
    "occupants": (INT, lambda x: x >= 0, ">= 0"),
    "timezone": (STR, None, None),
    "notes": (STR, None, None),
}


def _join(path, key):
    return "%s.%s" % (path, key) if path else key


class _Checker:
    def __init__(self):
        self.problems = []

    def add(self, path, message):
        self.problems.append("%s: %s" % (path or "(root)", message))

    def obj(self, path, value, fields, required):
        """A closed object: unknown keys and missing required keys are problems."""
        if not isinstance(value, dict):
            self.add(path, "must be an object")
            return False
        for key in value:
            if key not in fields:
                self.add(_join(path, key), "unknown key (the contract allows no extra keys)")
        for key in required:
            if key not in value:
                self.add(_join(path, key), "missing")
        for key, (kind, test, bound) in fields.items():
            if key in value:
                self.field(_join(path, key), value[key], kind, test, bound)
        return True

    def field(self, path, value, kind, test, bound):
        if kind in ("building", "metadata", "elevators"):
            return  # validated separately
        if kind == "floors":
            self.floors(path, value)
        elif kind == "boarding":
            self.obj(path, value, _BOARDING, list(_BOARDING))
        elif not _TYPES[kind](value):
            self.add(path, "must be %s" % kind)
        elif test is not None and not test(value):
            self.add(path, "must be %s" % bound)

    def floors(self, path, value):
        if isinstance(value, dict):
            if self.obj(path, value, {"min": (INT, None, None), "max": (INT, None, None)},
                        ["min", "max"]) and _is_int(value.get("min")) and \
                    _is_int(value.get("max")) and value["max"] < value["min"]:
                self.add(path, "max must be >= min")
        elif isinstance(value, list):
            if not value:
                self.add(path, "must list at least one floor")
            elif not all(_is_int(f) for f in value):
                self.add(path, "floors must be integers")
            elif len(set(value)) != len(value):
                self.add(path, "floors must not repeat")
        else:
            self.add(path, "must be a {min, max} range or a list of floors")


def _floor_set(value):
    """The floors a well-formed Floors value names, or None."""
    if isinstance(value, dict) and _is_int(value.get("min")) and _is_int(value.get("max")) \
            and set(value) == {"min", "max"}:
        return served_floors(value)
    if isinstance(value, list) and value and all(_is_int(f) for f in value):
        return set(value)
    return None


def validate_config(config):
    """Check a SimulationConfig against the contract schema and its section 13 rules.
    Raises ContractError listing every problem."""
    c = _Checker()
    building_fields = {"name": (STR, lambda x: len(x) > 0, "non-empty"),
                       "address": (STR, None, None), "floors": ("floors", None, None),
                       "metadata": ("metadata", None, None), "elevators": ("elevators", None, None)}
    c.obj("", config, {"seed": (INT, None, None), "building": ("building", None, None)},
          ["seed", "building"])
    building = config.get("building") if isinstance(config, dict) else None
    if isinstance(building, dict):
        for key in building:
            if key not in building_fields:
                c.add(_join("building", key), "unknown key (the contract allows no extra keys)")
        for key in ("name", "floors", "elevators"):
            if key not in building:
                c.add(_join("building", key), "missing")
        if "name" in building:
            c.field("building.name", building["name"], *building_fields["name"])
        if "address" in building:
            c.field("building.address", building["address"], STR, None, None)
        if "floors" in building:
            c.floors("building.floors", building["floors"])
        metadata = building.get("metadata", {})
        if "metadata" in building:
            c.obj("building.metadata", metadata, _METADATA, [])
        elevators = building.get("elevators")
        if "elevators" in building:
            if not isinstance(elevators, list) or not elevators:
                c.add("building.elevators", "must be a list of at least one elevator")
                elevators = []
            for i, e in enumerate(elevators):
                c.obj("building.elevators[%d]" % i, e, _ELEVATOR, list(_ELEVATOR))
        _section_13(c, building, metadata if isinstance(metadata, dict) else {}, elevators or [])
    elif "building" in (config if isinstance(config, dict) else {}):
        c.add("building", "must be an object")
    if c.problems:
        raise ContractError(c.problems)


def _section_13(c, building, metadata, elevators):
    """Rules the schema cannot express (contract section 13)."""
    all_floors = _floor_set(building.get("floors"))
    seen = set()
    for i, e in enumerate(elevators):
        if not isinstance(e, dict):
            continue
        path = "building.elevators[%d]" % i
        eid = e.get("id")
        if isinstance(eid, str):
            if eid in seen:
                c.add(path + ".id", "duplicate elevator id %r" % eid)
            seen.add(eid)
        mine = _floor_set(e.get("floors"))
        if mine is not None and all_floors is not None and not mine <= all_floors:
            c.add(path + ".floors", "floors %s are not building floors"
                  % sorted(mine - all_floors))
        if mine is not None and _is_int(e.get("initial_floor")) and e["initial_floor"] not in mine:
            c.add(path + ".initial_floor", "%d is not one of this elevator's floors"
                  % e["initial_floor"])
        b = e.get("boarding_time_s")
        if isinstance(b, dict) and _is_num(b.get("min")) and _is_num(b.get("mean")) \
                and b["min"] > b["mean"]:
            c.add(path + ".boarding_time_s.min", "must be <= mean")
    lobby = metadata.get("lobby_floor")
    if _is_int(lobby) and all_floors is not None and lobby not in all_floors:
        c.add("building.metadata.lobby_floor", "%d is not a building floor" % lobby)


def _read_csv(path, header):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        found = next(reader, None)
        if found != header:
            raise ContractError("%s: header must be %s, found %s"
                                % (path, ",".join(header), ",".join(found or [])))
        return [row for row in reader if row]


def read_requests(path, config=None):
    """Read a contract requests.csv into Request dicts, checking the contract's rules: sorted by
    time_s then request_id, unique ids, time_s >= 0, src != dst, and (given the config) at
    least one elevator serving both floors. Raises ContractError listing every problem."""
    requests, problems, seen, previous = [], [], set(), None
    serves = None
    if config is not None:
        serves = [served_floors(e["floors"]) for e in config["building"]["elevators"]]
    for n, row in enumerate(_read_csv(path, REQUESTS_HEADER), start=2):
        where = "%s line %d" % (path, n)
        try:
            rid, t, src, dst = row
            r = {"request_id": rid, "time_s": float(t), "src": int(src), "dst": int(dst)}
        except ValueError:
            problems.append("%s: bad row %r" % (where, row))
            continue
        if rid in seen:
            problems.append("%s: duplicate request_id %s" % (where, rid))
        seen.add(rid)
        if r["time_s"] < 0:
            problems.append("%s: time_s must be >= 0" % where)
        if previous is not None and (r["time_s"], rid) < previous:
            problems.append("%s: rows must be sorted by time_s, then request_id" % where)
        previous = (r["time_s"], rid)
        if r["src"] == r["dst"]:
            problems.append("%s: src and dst are both %d" % (where, r["src"]))
        elif serves is not None and not any(r["src"] in f and r["dst"] in f for f in serves):
            problems.append("%s: no elevator serves both %d and %d" % (where, r["src"], r["dst"]))
        requests.append(r)
    if problems:
        raise ContractError(problems)
    return requests


def format_time(t):
    return "%.2f" % t


def write_requests(path, requests):
    """Write a contract requests.csv (rows already sorted by time_s, then request_id)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(REQUESTS_HEADER)
        for r in requests:
            w.writerow([r["request_id"], format_time(r["time_s"]), r["src"], r["dst"]])


def write_output(path, rows):
    """Write contract output.csv rows (already in output order)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUTPUT_HEADER)
        for r in rows:
            w.writerow([r["request_id"], format_time(r["time_s"]), r["src"], r["dst"],
                        r["elevator_id"], r["event"], r["floor"]])
