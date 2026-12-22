"""Event-driven building simulator. Talks to the Allocator only through contract messages."""
import heapq
import math
import random

from elevator.core.capacity import capacity
from elevator.core.floors import served_floors
from elevator.core.kinematics import decel_start, distance_at, travel_time
from elevator.core.route import plan_stops

EVENT_ORDER = {"ASSIGN": 0, "PICKUP": 1, "DROPOFF": 2}


class ContractViolation(Exception):
    """An Allocator answered with something the contract forbids."""


def _sign(x):
    return (x > 0) - (x < 0)


class _Elevator:
    """One Elevator's physical state. Phases: idle, moving, opening, dwell, closing."""

    def __init__(self, spec, sim):
        self.id = spec["id"]
        self.spec = spec
        self.sim = sim
        self.serves = served_floors(spec["floors"])
        self.v = spec["max_speed_floors_per_s"]
        self.a = spec["acceleration_floors_per_s2"]
        self.capacity = capacity(spec)
        self.floor = spec["initial_floor"]
        self.dir = 0
        self.phase = "idle"
        self.next_t = None
        self.move = None  # (from_floor, to_floor, t0)
        self.closing_from = None
        self.onboard = []  # pids
        self.waiting = []  # (pid, src, dst)
        self.plan = []
        self.stop_record = None
        self.trace = {"moves": [], "stops": []}

    # -- what the Allocator sees ------------------------------------------------------

    def state(self, t):
        queue = [s.floor for s in self.plan]
        if self.phase in ("opening", "dwell", "closing"):
            head = self.floor
        elif self.phase == "moving":
            head = self.move[1]
        else:
            head = None
        if head is not None and (not queue or queue[0] != head):
            queue.insert(0, head)
        return {"elevator_id": self.id, "time_s": t, "floor": self.floor_passed(t),
                "queue": queue, "persons": len(self.onboard)}

    def floor_passed(self, t):
        if self.phase != "moving":
            return self.floor
        f0, f1, t0 = self.move
        covered = distance_at(f1 - f0, self.v, self.a, t - t0)
        return f0 + _sign(f1 - f0) * int(math.floor(covered + 1e-9))

    # -- planning -------------------------------------------------------------------------

    def braking(self, t):
        f0, f1, t0 = self.move
        return t > t0 + decel_start(f1 - f0, self.v, self.a) + 1e-9

    def anchor(self, t):
        """The nearest floor the Elevator can still stop at, and its direction."""
        if self.phase != "moving":
            return self.floor, self.dir
        f0, f1, t0 = self.move
        d = _sign(f1 - f0)
        k = 1
        while k < abs(f1 - f0) and t > t0 + decel_start(k, self.v, self.a) + 1e-9:
            k += 1
        return f0 + d * k, d

    def replan(self, t):
        pos, d = self.anchor(t)
        onboard = [(pid, self.sim.dst(pid)) for pid in self.onboard]
        self.plan = plan_stops(pos, d, onboard, self.waiting)
        return self.plan

    # -- events ---------------------------------------------------------------------------

    def boarding_time(self, pid):
        b = self.spec["boarding_time_s"]
        return max(b["min"], b["mean"] + b["std"] * self.sim.draw(pid))

    def assign(self, pid, src, dst, t):
        self.waiting.append((pid, src, dst))
        if self.phase == "idle":
            self.depart_or_open(t)
        elif self.phase == "moving":
            self.retarget(t)
        elif self.phase in ("dwell", "closing") and src == self.floor:
            plan = self.replan(t)
            if plan and plan[0].floor == self.floor and pid in plan[0].pick:
                if len(self.onboard) >= self.capacity:
                    self.stop_record["left_behind"].append(pid)
                elif self.phase == "dwell":
                    self.board(pid, t)
                    self.next_t += self.boarding_time(pid)
                else:
                    elapsed = t - self.closing_from
                    share = elapsed / self.spec["door_close_s"] if self.spec["door_close_s"] else 0
                    self.phase = "opening"
                    self.next_t = t + self.spec["door_open_s"] * share
        else:
            self.replan(t)

    def retarget(self, t):
        plan = self.replan(t)
        f0, f1, t0 = self.move
        if not plan or plan[0].floor == f1 or self.braking(t):
            return
        f = plan[0].floor
        if (f - f0) * _sign(f1 - f0) <= 0:
            return
        self.move = (f0, f, t0)
        self.next_t = t0 + travel_time(f - f0, self.v, self.a)

    def depart_or_open(self, t):
        plan = self.replan(t)
        if not plan:
            self.phase, self.next_t, self.dir = "idle", None, 0
        elif plan[0].floor == self.floor:
            self.dir = plan[0].arrive_dir
            self.open(t)
        else:
            target = plan[0].floor
            self.dir = _sign(target - self.floor)
            self.move = (self.floor, target, t)
            self.phase = "moving"
            self.next_t = t + travel_time(target - self.floor, self.v, self.a)

    def open(self, t):
        self.phase, self.next_t = "opening", t + self.spec["door_open_s"]
        self.stop_record = {"floor": self.floor, "arrive_s": t, "open_s": None, "close_s": None,
                            "boarded": [], "alighted": [], "left_behind": []}

    def board(self, pid, t):
        for item in self.waiting:
            if item[0] == pid:
                self.waiting.remove(item)
                break
        self.onboard.append(pid)
        self.stop_record["boarded"].append(pid)
        self.sim.log(pid, t, self.id, "PICKUP", self.floor)

    def end_phase(self, now):
        if self.phase == "moving":
            f0, f1, t0 = self.move
            self.trace["moves"].append({"start_s": t0, "end_s": now, "from": f0, "to": f1})
            self.floor = f1
            self.phase = "stopped"
            plan = self.replan(now)
            if plan and plan[0].floor == self.floor:
                self.open(now)
            else:
                self.depart_or_open(now)
        elif self.phase == "opening":
            if self.stop_record["open_s"] is None:
                self.stop_record["open_s"] = now
            plan = self.replan(now)
            stop = plan[0] if plan and plan[0].floor == self.floor else None
            dwell = 0.0
            for pid in [p for p in self.onboard if self.sim.dst(p) == self.floor]:
                self.onboard.remove(pid)
                self.stop_record["alighted"].append(pid)
                self.sim.log(pid, now, self.id, "DROPOFF", self.floor)
                dwell += self.boarding_time(pid)
            if stop is not None:
                for pid in stop.pick:
                    if len(self.onboard) < self.capacity:
                        self.board(pid, now)
                        dwell += self.boarding_time(pid)
                    elif pid not in self.stop_record["left_behind"]:
                        self.stop_record["left_behind"].append(pid)
                self.dir = stop.leave_dir
            self.replan(now)
            self.phase, self.next_t = "dwell", now + dwell
        elif self.phase == "dwell":
            self.phase, self.next_t = "closing", now + self.spec["door_close_s"]
            self.closing_from = now
        elif self.phase == "closing":
            record = self.stop_record
            record["close_s"] = now
            self.trace["stops"].append(record)
            self.stop_record = None
            left = [w for w in self.waiting if w[0] in record["left_behind"]]
            for item in left:
                self.waiting.remove(item)
            self.depart_or_open(now)
            for pid, _, _ in left:
                self.sim.re_request(pid, now)


class _Simulation:
    def __init__(self, config, requests, allocator):
        self.config = config
        self.allocator = allocator
        self.rows = []
        self.by_id = {}
        self.passenger = {}  # request id -> the Passenger's first request id
        self.count = {}  # Passenger -> number of Requests so far
        self.pending = []  # heap of (time_s, seq, request)
        self.seq = 0
        rng = random.Random(config["seed"])
        # ADR 0004: one standard-normal draw per Passenger, in first-Request order.
        self.draws = {}
        for r in requests:
            self.draws[r["request_id"]] = rng.normalvariate(0.0, 1.0)
            self.passenger[r["request_id"]] = r["request_id"]
            self.count[r["request_id"]] = 1
            self.push(r)
        self.elevators = [_Elevator(e, self) for e in config["building"]["elevators"]]
        self.index = {e.id: e for e in self.elevators}

    def push(self, r):
        self.by_id[r["request_id"]] = r
        heapq.heappush(self.pending, (r["time_s"], self.seq, r))
        self.seq += 1

    def re_request(self, rid, t):
        """ADR 0003: a Passenger left behind calls again with id <first>.<k>."""
        first = self.passenger[rid]
        self.count[first] += 1
        new_id = "%s.%d" % (first, self.count[first])
        self.passenger[new_id] = first
        old = self.by_id[rid]
        self.push({"request_id": new_id, "time_s": t, "src": old["src"], "dst": old["dst"]})

    def dst(self, rid):
        return self.by_id[rid]["dst"]

    def draw(self, rid):
        return self.draws[self.passenger[rid]]

    def log(self, rid, t, eid, event, floor):
        r = self.by_id[rid]
        self.rows.append({"request_id": rid, "time_s": t, "src": r["src"], "dst": r["dst"],
                          "elevator_id": eid, "event": event, "floor": floor})

    def run(self):
        self.allocator.configure(self.config)
        while True:
            busy = [e for e in self.elevators if e.next_t is not None]
            nxt = min(busy, key=lambda e: e.next_t) if busy else None
            if self.pending and (nxt is None or self.pending[0][0] < nxt.next_t):
                self.handle(heapq.heappop(self.pending)[2])
            elif nxt is not None:
                nxt.end_phase(nxt.next_t)
            else:
                break
        self.rows.sort(key=lambda row: (row["time_s"], EVENT_ORDER[row["event"]],
                                        row["request_id"]))
        return Run(self.rows, {e.id: e.trace for e in self.elevators})

    def handle(self, r):
        t = r["time_s"]
        for e in self.elevators:
            self.allocator.on_state(e.state(t))
        response = self.allocator.allocate(dict(r))
        e = self.check(r, response)
        self.log(r["request_id"], t, e.id, "ASSIGN", r["src"])
        e.assign(r["request_id"], r["src"], r["dst"], t)

    def check(self, request, response):
        e = self.index.get(response.get("elevator_id"))
        if response.get("request_id") != request["request_id"] or e is None:
            raise ContractViolation("bad response %r to %r" % (response, request["request_id"]))
        if request["src"] not in e.serves or request["dst"] not in e.serves:
            raise ContractViolation("%s does not serve both %d and %d"
                                    % (e.id, request["src"], request["dst"]))
        return e


class Run:
    """A finished simulation: contract output rows (sorted) and a trace of every Elevator's
    moves and Stops, for the GUI."""

    def __init__(self, rows, trace):
        self.rows = rows
        self.trace = trace


def simulate(config, requests, allocator):
    """Run the requests through the building and return a Run."""
    return _Simulation(config, requests, allocator).run()
