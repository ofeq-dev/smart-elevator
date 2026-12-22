"""Event-driven building simulator. Talks to the Allocator only through contract messages."""
import math
import random

from elevator.core.floors import served_floors
from elevator.core.kinematics import distance_at, travel_time

EVENT_ORDER = {"ASSIGN": 0, "PICKUP": 1, "DROPOFF": 2}


class ContractViolation(Exception):
    """An Allocator answered with something the contract forbids."""


class _Stop:
    def __init__(self, floor):
        self.floor = floor
        self.pick = []
        self.drop = []


class _Elevator:
    """One Elevator's physical state. Phases: idle, moving, opening, dwell, closing."""

    def __init__(self, spec, sim):
        self.id = spec["id"]
        self.spec = spec
        self.sim = sim
        self.serves = served_floors(spec["floors"])
        self.v = spec["max_speed_floors_per_s"]
        self.a = spec["acceleration_floors_per_s2"]
        self.floor = spec["initial_floor"]
        self.phase = "idle"
        self.next_t = None
        self.plan = []
        self.onboard = []
        self.move = None  # (from_floor, to_floor, t0)

    def boarding_time(self, pid):
        b = self.spec["boarding_time_s"]
        return max(b["min"], b["mean"] + b["std"] * self.sim.draws[pid])

    def state(self, t):
        return {"elevator_id": self.id, "time_s": t, "floor": self.floor_passed(t),
                "queue": [s.floor for s in self.plan], "persons": len(self.onboard)}

    def floor_passed(self, t):
        if self.phase != "moving":
            return self.floor
        f0, f1, t0 = self.move
        step = 1 if f1 > f0 else -1
        covered = distance_at(f1 - f0, self.v, self.a, t - t0)
        return f0 + step * int(math.floor(covered + 1e-9))

    def assign(self, pid, src, dst, t):
        pick, drop = _Stop(src), _Stop(dst)
        pick.pick.append(pid)
        drop.drop.append(pid)
        self.plan += [pick, drop]
        if self.phase == "idle":
            self.start_next(t)

    def start_next(self, t):
        if not self.plan:
            self.phase, self.next_t = "idle", None
        elif self.plan[0].floor == self.floor:
            self.phase, self.next_t = "opening", t + self.spec["door_open_s"]
        else:
            target = self.plan[0].floor
            self.move = (self.floor, target, t)
            self.phase = "moving"
            self.next_t = t + travel_time(target - self.floor, self.v, self.a)

    def advance_to(self, t):
        while self.next_t is not None and self.next_t <= t:
            self.end_phase(self.next_t)

    def end_phase(self, now):
        if self.phase == "moving":
            self.floor = self.move[1]
            self.phase, self.next_t = "opening", now + self.spec["door_open_s"]
        elif self.phase == "opening":
            stop = self.plan[0]
            dwell = 0.0
            for pid in stop.drop:
                if pid in self.onboard:
                    self.onboard.remove(pid)
                    self.sim.log(pid, now, self.id, "DROPOFF", self.floor)
                    dwell += self.boarding_time(pid)
            for pid in stop.pick:
                self.onboard.append(pid)
                self.sim.log(pid, now, self.id, "PICKUP", self.floor)
                dwell += self.boarding_time(pid)
            self.phase, self.next_t = "dwell", now + dwell
        elif self.phase == "dwell":
            self.phase, self.next_t = "closing", now + self.spec["door_close_s"]
        elif self.phase == "closing":
            self.plan.pop(0)
            self.start_next(now)


class _Simulation:
    def __init__(self, config, requests, allocator):
        self.config = config
        self.requests = requests
        self.allocator = allocator
        self.rows = []
        self.by_id = {r["request_id"]: r for r in requests}
        rng = random.Random(config["seed"])
        # ADR 0004: one standard-normal draw per Passenger, in first-Request order.
        self.draws = {r["request_id"]: rng.normalvariate(0.0, 1.0) for r in requests}
        self.elevators = [_Elevator(e, self) for e in config["building"]["elevators"]]
        self.index = {e.id: e for e in self.elevators}

    def log(self, rid, t, eid, event, floor):
        r = self.by_id[rid]
        self.rows.append({"request_id": rid, "time_s": t, "src": r["src"], "dst": r["dst"],
                          "elevator_id": eid, "event": event, "floor": floor})

    def advance_to(self, t):
        for e in self.elevators:
            e.advance_to(t)

    def run(self):
        self.allocator.configure(self.config)
        for r in self.requests:
            t = r["time_s"]
            self.advance_to(t)
            for e in self.elevators:
                self.allocator.on_state(e.state(t))
            response = self.allocator.allocate(dict(r))
            e = self.check(r, response)
            self.log(r["request_id"], t, e.id, "ASSIGN", r["src"])
            e.assign(r["request_id"], r["src"], r["dst"], t)
        self.advance_to(float("inf"))
        self.rows.sort(key=lambda row: (row["time_s"], EVENT_ORDER[row["event"]],
                                        row["request_id"]))
        return self.rows

    def check(self, request, response):
        e = self.index.get(response.get("elevator_id"))
        if response.get("request_id") != request["request_id"] or e is None:
            raise ContractViolation("bad response %r to %r" % (response, request["request_id"]))
        if request["src"] not in e.serves or request["dst"] not in e.serves:
            raise ContractViolation("%s does not serve both %d and %d"
                                    % (e.id, request["src"], request["dst"]))
        return e


def simulate(config, requests, allocator):
    """Run the requests through the building; return contract output.csv rows, sorted."""
    return _Simulation(config, requests, allocator).run()
