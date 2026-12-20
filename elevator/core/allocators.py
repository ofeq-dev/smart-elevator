"""Allocation methods behind the class contract's interface.

Every allocator has the same three calls (contract sections 4, 8-10):

    configure(config)    the SimulationConfig dict, once, before any request
    on_state(state)      an ElevatorState dict: elevator_id, time_s, floor, queue[, persons]
    allocate(request)    a Request dict -> a Response dict {request_id, elevator_id}

An allocator keeps its own model of every car, a ``CarModel``. On each report it
rebuilds the car's stop plan from the reported ``queue``. It adds new passengers
with the same rule as the simulator (``route.insert``).

Methods:
    nearest -- smallest distance from the car to the caller's floor
    eta     -- earliest predicted pickup (estimated time of arrival)
    etd     -- Smith & Peters' estimated time to destination: the new passenger's
               wait + ride, plus the delay added to everyone already assigned to
               that car. With wait_weight/ride_weight != 1 it is the
               weighted ("pain index") variant.

MicroPython-compatible: no imports beyond this package and ``math``.
"""

from . import route

CAPACITY_PENALTY = 1.0e6
PERSON_KG = 75.0  # assumed passenger mass for max_weight_kg (the contract gives none)


def floors_of(spec):
    """Expand a contract ``Floors`` value ({min, max} or a list) into a sorted list."""
    if isinstance(spec, dict):
        return list(range(spec["min"], spec["max"] + 1))
    return sorted(spec)


def capacity_of(elevator):
    by_weight = int(elevator["max_weight_kg"] // PERSON_KG)
    cap = elevator["max_persons"]
    if 0 < by_weight < cap:
        cap = by_weight
    return cap


def timing_of(elevator):
    return route.Timing(
        speed=float(elevator["max_speed_floors_per_s"]),
        accel=float(elevator["acceleration_floors_per_s2"]),
        door_open=float(elevator["door_open_s"]),
        door_close=float(elevator["door_close_s"]),
        transfer=float(elevator["boarding_time_s"]["mean"]),
        capacity=capacity_of(elevator),
    )


class CarModel:
    """The allocator's picture of one car, built from its own decisions and state reports."""

    def __init__(self, elevator):
        self.id = elevator["id"]
        self.serves = set(floors_of(elevator["floors"]))
        self.timing = timing_of(elevator)
        self.floor = elevator["initial_floor"]
        self.time = 0.0
        self.plan = []
        self.waiting = set()   # assigned, not yet picked up
        self.onboard = []      # on board, in boarding order
        self.persons = None    # last reported head count, if any

    def anchor(self, now):
        """Best guess of where the car is (reports carry only floor and queue)."""
        plan = self.plan
        load = self.persons if self.persons is not None else len(self.onboard)
        if plan and plan[0].floor == self.floor:
            # Stopped at its next stop: assume the doors are open.
            done = len(plan[0].pick) + len(plan[0].drop)
            return route.Anchor(self.floor, now + self.timing.door_close, 0,
                                active=True, mergeable=True, open_time=now,
                                done=done, load=load)
        if plan:
            # Moving: ``floor`` is the last floor passed. Assume the car is
            # cruising, so it can only stop beyond one more floor plus its
            # braking distance.
            d = 1 if plan[0].floor > self.floor else -1
            tm = self.timing
            brake = tm.speed * tm.speed / (2.0 * tm.accel)
            return route.Anchor(self.floor, now, d, reach=self.floor + d * (1.0 + brake),
                                load=load, cruising=True)
        return route.Anchor(self.floor, now, 0, load=load)


class Allocator:
    name = "base"

    def __init__(self, wait_weight=1.0, ride_weight=1.0):
        self.wait_weight = wait_weight
        self.ride_weight = ride_weight
        self.cars = []
        self.by_id = {}
        self.trips = {}    # request_id -> (src, dst)
        self.t_req = {}    # request_id -> request time

    # contract interface ------------------------------------------------
    def configure(self, config):
        self.cars = [CarModel(e) for e in config["building"]["elevators"]]
        self.by_id = {}
        for c in self.cars:
            self.by_id[c.id] = c
        self.trips = {}
        self.t_req = {}

    def on_state(self, state):
        car = self.by_id[state["elevator_id"]]
        car.time = state["time_s"]
        car.floor = state["floor"]
        car.persons = state.get("persons")
        self._reconcile(car, list(state["queue"]))

    def allocate(self, request):
        rid = request["request_id"]
        src = request["src"]
        dst = request["dst"]
        now = request["time_s"]
        self.trips[rid] = (src, dst)
        self.t_req[rid] = now
        best = None
        best_cost = None
        best_plan = None
        for car in self.cars:
            if src not in car.serves or dst not in car.serves:
                continue
            anchor = car.anchor(now)
            plan = route.insert(car.plan, anchor, rid, src, dst, self.trips)
            cost = self.cost(car, anchor, plan, rid, now)
            if best_cost is None or cost < best_cost:
                best, best_cost, best_plan = car, cost, plan
        if best is None:
            raise ValueError("no elevator serves both %r and %r" % (src, dst))
        best.plan = best_plan
        best.waiting.add(rid)
        return {"request_id": rid, "elevator_id": best.id}

    # method-specific part ----------------------------------------------
    def cost(self, car, anchor, plan, rid, now):
        raise NotImplementedError

    # helpers -----------------------------------------------------------
    def _reconcile(self, car, queue):
        """Bring ``car.plan`` and passenger statuses in line with the report.

        Usually the reported queue is our plan minus the stops served since
        the last report. Those stops' boarders are on board and their alighters
        are done: exact.

        If the simulator routed differently, rebuild the plan from the
        reported floors. Each waiting passenger boards at the first queued
        stop on their floor heading their way; if that floor is gone they are
        on board. On-board passengers alight at their next queued destination;
        if it is gone they are done. The on-board list is then trimmed, oldest
        first, to the reported head count.
        """
        floors = [s.floor for s in car.plan]
        for k in range(len(floors) + 1):
            if floors[k:] == queue:
                for stop in car.plan[:k]:
                    for p in stop.drop:
                        _remove(car.onboard, p)
                    for p in stop.pick:
                        car.waiting.discard(p)
                        car.onboard.append(p)
                car.plan = car.plan[k:]
                self._trim(car)
                return
        plan = [route.Stop(f) for f in queue]
        for p in list(car.waiting):
            src, dst = self.trips[p]
            u = 1 if dst > src else -1
            i = _pickup_index(plan, src, u)
            j = _index(plan, dst, i + 1) if i >= 0 else -1
            if i >= 0 and j >= 0:
                plan[i].pick.append(p)
                plan[j].drop.append(p)
            else:
                car.waiting.discard(p)
                car.onboard.append(p)
        self._trim(car)
        for p in list(car.onboard):
            j = _index(plan, self.trips[p][1], 0)
            if j >= 0:
                plan[j].drop.append(p)
            else:
                _remove(car.onboard, p)
        car.plan = plan

    def _trim(self, car):
        if car.persons is None:
            return
        extra = len(car.onboard) - car.persons
        if extra <= 0:
            return
        for p in car.onboard[:extra]:
            for stop in car.plan:
                if p in stop.drop:
                    stop.drop.remove(p)
        car.onboard = car.onboard[extra:]


def _remove(items, x):
    if x in items:
        items.remove(x)


def _pickup_index(plan, src, u):
    n = len(plan)
    for i in range(n):
        if plan[i].floor == src:
            if i + 1 >= n or (plan[i + 1].floor - src) * u > 0:
                return i
    return -1


def _index(plan, floor, start):
    for i in range(start, len(plan)):
        if plan[i].floor == floor:
            return i
    return -1


class NearestAllocator(Allocator):
    """Smallest distance from the car's floor to the caller's floor."""

    name = "nearest"

    def cost(self, car, anchor, plan, rid, now):
        return abs(anchor.floor - self.trips[rid][0])


class EtaAllocator(Allocator):
    """Earliest predicted pickup; ignores what the stop costs others (paper section 3.3)."""

    name = "eta"

    def cost(self, car, anchor, plan, rid, now):
        pred = route.predict(plan, anchor, car.timing)
        cost = pred.pick[rid] - now
        if pred.max_load > car.timing.capacity:
            cost += CAPACITY_PENALTY
        return cost


class EtdAllocator(Allocator):
    """Smith & Peters' ETD: TC_e = ETD_e + sum_k SDF_e,k (paper section 3.2)."""

    name = "etd"

    def cost(self, car, anchor, plan, rid, now):
        before = route.predict(car.plan, anchor, car.timing)
        after = route.predict(plan, anchor, car.timing)
        pick = after.pick[rid]
        if pick < now:
            pick = now
        drop = after.drop[rid]
        cost = self.wait_weight * (pick - now) + self.ride_weight * (drop - pick)
        for p in before.drop:  # system degradation: extra time for everyone else
            cost += after.drop[p] - before.drop[p]
        if after.max_load > car.timing.capacity:
            cost += CAPACITY_PENALTY
        return cost


METHODS = {
    "nearest": NearestAllocator,
    "eta": EtaAllocator,
    "etd": EtdAllocator,
}


def make(name, **kw):
    return METHODS[name](**kw)
