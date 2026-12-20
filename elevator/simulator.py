"""Event-driven building simulator.

The simulator owns the physics: where each car is, its doors, who is on board,
and the randomly drawn boarding times. For every request it reports each car's
``ElevatorState`` to the allocator and asks it for an elevator (contract
sections 8-10). It then plans the car's stops with the same rule the allocators
use (``core.route.insert``) and runs the car.

Any object with ``configure``, ``on_state`` and ``allocate`` can be plugged in,
so another team's contract-speaking allocator can be compared on identical input.
"""

import math
import random

from .core import kinematics, route
from .core.allocators import capacity_of, floors_of, timing_of

IDLE, MOVING, OPENING, DWELL, CLOSING = "idle", "moving", "opening", "dwell", "closing"
INF = float("inf")
EPS = 1e-9


class Passenger:
    def __init__(self, rid, t, src, dst, z, origin=None):
        self.id = rid
        self.t = t
        self.src = src
        self.dst = dst
        self.z = z                   # one standard-normal draw per person
        self.board_s = None          # set on assignment from that car's distribution;
                                     # the same time is used to enter and to leave (section 7)
        self.origin = origin or rid  # first request of this person (re-requests after a full car)
        self.car = None
        self.pick_t = None
        self.drop_t = None
        self.failed = False


class Car:
    def __init__(self, elevator):
        self.id = elevator["id"]
        self.serves = set(floors_of(elevator["floors"]))
        self.timing = timing_of(elevator)
        self.capacity = capacity_of(elevator)
        self.boarding = elevator["boarding_time_s"]
        self.floor = elevator["initial_floor"]   # last floor reached or passed
        self.phase = IDLE
        self.until = INF        # when the current phase ends
        self.leg = None         # (from_floor, departure_time, to_floor) while moving
        self.plan = []
        self.onboard = []
        self.opened_at = None   # doors of the active stop opened at
        self.done = 0           # transfers already scheduled at the active stop
        self.stop_log = None    # record of the active stop
        self.moves = []         # (t0, f0, t1, f1) for the GUI
        self.stops = []         # stop records, see Simulation.stops
        self.refused = []       # passengers left behind (car full) at the active stop

    # ------------------------------------------------------------ state
    def position(self, now):
        if self.phase != MOVING:
            return float(self.floor)
        f0, t0, f1 = self.leg
        t = self.timing
        d = kinematics.distance_at(f1 - f0, t.speed, t.accel, now - t0)
        return f0 + d if f1 >= f0 else f0 - d

    def last_floor(self, now):
        """Integer floor for ``ElevatorState.floor``: the last floor reached or passed."""
        if self.phase != MOVING:
            return self.floor
        pos = self.position(now)
        f0, _, f1 = self.leg
        if f1 >= f0:
            return int(math.floor(pos + EPS))
        return int(math.ceil(pos - EPS))

    def anchor(self, now):
        load = len(self.onboard)
        if self.phase == MOVING:
            f0, t0, f1 = self.leg
            d = 1 if f1 > f0 else -1
            tm = self.timing
            e = now - t0
            # Shortest trip whose braking has not started yet (kinematics.decel_start).
            dmin = tm.accel * e * e if e < tm.speed / tm.accel else tm.speed * e
            return route.Anchor(self.position(now), now, d, reach=f0 + d * dmin,
                                leg=(f0, t0), load=load)
        if self.phase in (OPENING, DWELL, CLOSING):
            opened = self.opened_at if self.opened_at is not None else self.until
            ready = self._ready(now)
            # Doors reopen for a new passenger even while closing, as real cars do.
            return route.Anchor(float(self.floor), ready, 0, active=True,
                                mergeable=True, open_time=opened,
                                done=self.done, load=load)
        return route.Anchor(float(self.floor), now, 0, load=load)

    def _ready(self, now):
        tm = self.timing
        if self.phase == OPENING:
            return self.until + self.done * tm.transfer + tm.door_close
        if self.phase == DWELL:
            return self.until + tm.door_close
        return self.until  # CLOSING

    def state(self, now):
        return {"elevator_id": self.id, "time_s": now, "floor": self.last_floor(now),
                "queue": [s.floor for s in self.plan], "persons": len(self.onboard)}


class Simulation:
    """Run one allocator over one request list.

    Results:
      rows      contract output rows (ASSIGN / PICKUP / DROPOFF)
      stops     one record per car stop: time_s (doors open), elevator_id, floor,
                arrive_s, depart_s, boarded, alighted, load
      passengers  every Passenger, including re-requests after a full car
    """

    def __init__(self, config, requests, allocator, horizon=None):
        self.config = config
        self.allocator = allocator
        self.cars = [Car(e) for e in config["building"]["elevators"]]
        self.rng = random.Random(config["seed"])
        self.passengers = {}
        self.trips = {}
        self.pending = []
        self.retry_queue = []
        for r in requests:  # one draw per person, in request order: identical for every method
            z = self.rng.gauss(0.0, 1.0)
            self.pending.append(Passenger(r["request_id"], r["time_s"], r["src"], r["dst"], z))
        self.pending.sort(key=lambda p: (p.t, p.id))
        self.rows = []
        self.stops = []
        self.now = 0.0
        self.horizon = horizon
        self.retries = 0

    def _boarding_time(self, car, p):
        bt = car.boarding
        return max(bt["min"], bt["mean"] + bt["std"] * p.z)

    # ------------------------------------------------------------- run
    def run(self):
        self.allocator.configure(self.config)
        i = 0
        while True:
            if self.retry_queue:
                self._request(self.retry_queue.pop(0))
                continue
            t_req = self.pending[i].t if i < len(self.pending) else INF
            car = min(self.cars, key=lambda c: (c.until, c.id))
            t_car = car.until
            if t_req == INF and t_car == INF:
                break
            if self.horizon is not None and min(t_req, t_car) > self.horizon:
                break
            if t_car <= t_req:
                self.now = t_car
                self._advance(car)
            else:
                self.now = t_req
                self._request(self.pending[i])
                i += 1
        self.rows.sort(key=lambda r: (r["time_s"], r["request_id"], ("ASSIGN", "PICKUP", "DROPOFF").index(r["event"])))
        self.stops.sort(key=lambda s: (s["time_s"], s["elevator_id"]))
        return self

    def _request(self, p):
        now = self.now
        self.passengers[p.id] = p
        for c in self.cars:
            self.allocator.on_state(c.state(now))
        resp = self.allocator.allocate({"request_id": p.id, "time_s": now, "src": p.src, "dst": p.dst})
        if resp.get("request_id") != p.id:
            raise RuntimeError("allocator answered %r for request %r" % (resp.get("request_id"), p.id))
        car = next((c for c in self.cars if c.id == resp["elevator_id"]), None)
        if car is None or p.src not in car.serves or p.dst not in car.serves:
            raise RuntimeError("allocator chose %r, which cannot serve %s" % (resp["elevator_id"], p.id))
        p.car = car.id
        p.board_s = self._boarding_time(car, p)
        self.rows.append(self._row(p, now, "ASSIGN", p.src))
        self.trips[p.id] = (p.src, p.dst)
        anchor = car.anchor(now)
        car.plan = route.insert(car.plan, anchor, p.id, p.src, p.dst, self.trips)
        self._after_insert(car, p)

    def _after_insert(self, car, p):
        now = self.now
        tm = car.timing
        if car.phase == IDLE:
            self._start_next(car)
        elif car.phase == MOVING:
            f0, t0, f1 = car.leg
            target = car.plan[0].floor
            if target != f1:  # intercepted on the way: same departure, shorter trip
                car.leg = (f0, t0, target)
                car.until = t0 + tm.travel(target - f0)
                car.moves[-1] = (t0, f0, car.until, target)
        elif car.phase == CLOSING and p.id in car.plan[0].pick:
            # Reverse the doors: reopening takes as long as they have been closing.
            spent = tm.door_close - (car.until - now)
            car.phase = OPENING
            car.until = now + spent * tm.door_open / tm.door_close if tm.door_close > 0 else now
        elif car.phase == DWELL and p.id in car.plan[0].pick:
            # Doors already open: board now if there is room.
            if len(car.onboard) < car.capacity:
                car.onboard.append(p.id)
                p.pick_t = now
                self.rows.append(self._row(p, now, "PICKUP", p.src))
                car.until += p.board_s
                car.done += 1
                car.stop_log["boarded"].append(p.id)
                car.stop_log["load"] = len(car.onboard)
            else:
                car.plan[0].pick.remove(p.id)
                self._drop_from_plan(car, p.id)
                car.refused.append(p)

    # ---------------------------------------------------------- phases
    def _advance(self, car):
        now = self.now
        tm = car.timing
        if car.phase == MOVING:
            car.floor = car.leg[2]
            car.leg = None
            car.phase = OPENING
            car.until = now + tm.door_open
            car.stop_log = {"elevator_id": car.id, "floor": car.floor, "arrive_s": now,
                            "time_s": now + tm.door_open, "boarded": [], "alighted": [],
                            "depart_s": None, "load": len(car.onboard)}
        elif car.phase == OPENING:
            self._doors_open(car)
        elif car.phase == DWELL:
            car.phase = CLOSING
            car.until = now + tm.door_close
        elif car.phase == CLOSING:
            car.plan.pop(0)
            car.stop_log["depart_s"] = now
            self.stops.append(car.stop_log)
            car.stop_log = None
            car.opened_at = None
            car.done = 0
            for p in car.refused:  # left behind: they call again as the car leaves
                self._retry(p)
            car.refused = []
            self._start_next(car)

    def _start_next(self, car):
        now = self.now
        tm = car.timing
        if not car.plan:
            car.phase = IDLE
            car.until = INF
            return
        nxt = car.plan[0].floor
        if nxt == car.floor:
            car.phase = OPENING
            car.until = now + tm.door_open
            car.stop_log = {"elevator_id": car.id, "floor": car.floor, "arrive_s": now,
                            "time_s": now + tm.door_open, "boarded": [], "alighted": [],
                            "depart_s": None, "load": len(car.onboard)}
            return
        car.phase = MOVING
        car.leg = (car.floor, now, nxt)
        car.until = now + tm.travel(nxt - car.floor)
        car.moves.append((now, car.floor, car.until, nxt))

    def _doors_open(self, car):
        now = self.now
        stop = car.plan[0]
        if car.opened_at is None:
            car.opened_at = now
            car.stop_log["time_s"] = now
        busy = 0.0
        for pid in stop.drop:
            if pid in car.onboard:
                p = self.passengers[pid]
                car.onboard.remove(pid)
                p.drop_t = now
                self.rows.append(self._row(p, now, "DROPOFF", p.dst))
                car.stop_log["alighted"].append(pid)
                busy += p.board_s
        for pid in list(stop.pick):
            p = self.passengers[pid]
            if pid in car.onboard:  # boarded before the doors reopened
                continue
            if len(car.onboard) < car.capacity:
                car.onboard.append(pid)
                p.pick_t = max(now, p.t)
                self.rows.append(self._row(p, p.pick_t, "PICKUP", p.src))
                car.stop_log["boarded"].append(pid)
                busy += p.board_s
            else:
                stop.pick.remove(pid)
                self._drop_from_plan(car, pid)
                car.refused.append(p)
        car.stop_log["load"] = len(car.onboard)
        car.done = len(stop.pick) + len(stop.drop)
        car.phase = DWELL
        car.until = now + busy

    def _drop_from_plan(self, car, pid):
        for i, s in enumerate(car.plan):
            if pid in s.drop:
                s.drop.remove(pid)
                if i > 0 and not s.pick and not s.drop:
                    car.plan.pop(i)
                return

    def _retry(self, p):
        """Full car: the passenger makes a new request (contract section 9)."""
        p.failed = True
        self.retries += 1
        n = 1
        while "%s~%d" % (p.origin, n) in self.passengers:
            n += 1
        q = Passenger("%s~%d" % (p.origin, n), self.now, p.src, p.dst, p.z, origin=p.origin)
        self.passengers[q.id] = q  # reserve the id
        self.retry_queue.append(q)  # handled once the current event is finished

    def _row(self, p, t, event, floor):
        return {"request_id": p.id, "time_s": t, "src": p.src, "dst": p.dst,
                "elevator_id": p.car, "event": event, "floor": floor}


def simulate(config, requests, allocator, horizon=None):
    return Simulation(config, requests, allocator, horizon).run()
