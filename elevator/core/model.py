"""An Allocator's own model of one Elevator, kept up to date from contract reports (ADR 0005).

The contract's Elevator State gives only the last floor passed, the Stop queue and, optionally,
a head count. The model remembers which Passengers it assigned, rebuilds the Plan from every
report, and infers what it cannot see.
"""
import math

from elevator.core.capacity import capacity
from elevator.core.floors import served_floors
from elevator.core.route import plan_stops, predict


def _sign(x):
    return (x > 0) - (x < 0)


class ElevatorModel:
    def __init__(self, spec):
        self.id = spec["id"]
        self.serves = served_floors(spec["floors"])
        self.capacity = capacity(spec)
        self.timing = {
            "v": spec["max_speed_floors_per_s"],
            "a": spec["acceleration_floors_per_s2"],
            "door_open": spec["door_open_s"],
            "door_close": spec["door_close_s"],
            "board": spec["boarding_time_s"]["mean"],
        }
        self.state = {"elevator_id": self.id, "time_s": 0.0,
                      "floor": spec["initial_floor"], "queue": []}
        self.waiting = []  # (pid, src, dst) assigned, not yet boarded
        self.onboard = []  # (pid, dst)
        self.plan = []
        self.anonymous = 0

    # -- reports -------------------------------------------------------------------------

    def update(self, state):
        queue = list(state["queue"])
        floors = [s.floor for s in self.plan]
        cut = len(floors) - len(queue)
        if self.plan and cut >= 0 and floors[cut:] == queue:
            for stop in self.plan[:cut]:
                self._serve(stop)
        else:
            self._rederive(queue, state)
        persons = state.get("persons")
        known = [x for x in self.onboard if not x[0].startswith("?")]
        if persons is not None and len(known) > persons:
            # More known riders than reported: forget the earliest boarders. Anonymous
            # riders stand for queue floors, so they stay.
            drop = set(x[0] for x in known[:len(known) - persons])
            self.onboard = [x for x in self.onboard if x[0] not in drop]
        self.state = state
        self.plan = self.replan(self.waiting)

    def _serve(self, stop):
        self.onboard = [x for x in self.onboard if x[0] not in stop.drop]
        for item in [w for w in self.waiting if w[0] in stop.pick]:
            self.waiting.remove(item)
            self.onboard.append((item[0], item[2]))

    def _rederive(self, queue, state):
        ahead = set(queue)
        self.onboard = [x for x in self.onboard if x[1] in ahead]
        still = []
        for pid, src, dst in self.waiting:
            if src in ahead:
                still.append((pid, src, dst))
            elif dst in ahead:
                self.onboard.append((pid, dst))
        self.waiting = still
        explained = set(dst for _, dst in self.onboard)
        explained |= set(src for _, src, _ in self.waiting)
        explained |= set(dst for _, _, dst in self.waiting)
        doors_floor = state["floor"] if queue and queue[0] == state["floor"] else None
        unexplained = []
        for f in queue:
            if f not in explained and f != doors_floor and f not in unexplained:
                unexplained.append(f)
        # Riders the Allocator never assigned: spread the unknown head count over the floors
        # nobody known explains, at least one per floor.
        persons = state.get("persons")
        unknown = len(unexplained)
        if persons is not None:
            unknown = max(unknown, persons - len(self.onboard))
        for i in range(unknown if unexplained else 0):
            self.anonymous += 1
            f = unexplained[i % len(unexplained)]
            self.onboard.append(("?%s%d" % (self.id, self.anonymous), f))

    # -- planning ------------------------------------------------------------------------

    def anchor(self):
        s = self.state
        queue, floor = s["queue"], s["floor"]
        v, a = self.timing["v"], self.timing["a"]
        anchor = {"floor": floor, "time_s": s["time_s"], "ready_s": s["time_s"],
                  "doors_open": False, "cruising_from": None,
                  "load": len(self.onboard), "dir": 0, "pos": floor}
        if queue and queue[0] == floor:
            anchor["doors_open"] = True
            # Leaving for another floor means closing the doors first.
            anchor["ready_s"] = s["time_s"] + self.timing["door_close"]
            later = [f for f in queue if f != floor]
            anchor["dir"] = _sign(later[0] - floor) if later else 0
        elif queue:
            d = _sign(queue[0] - floor)
            # Cruising: somewhere past `floor`; it can stop no sooner than one more floor
            # plus its braking distance, and never beyond its committed next Stop.
            reach = floor + d * int(math.ceil(1 + v * v / (2.0 * a) - 1e-9))
            if (reach - queue[0]) * d > 0:
                reach = queue[0]
            anchor.update({"dir": d, "pos": reach, "reach": reach,
                           "cruising_from": floor + 0.5 * d})
        return anchor

    def replan(self, waiting):
        anchor = self.anchor()
        return plan_stops(anchor["pos"], anchor["dir"], self.onboard, waiting)

    def predict(self, plan):
        return predict(plan, self.anchor(), self.timing)

    def with_request(self, request):
        """The Plan and Prediction if this Elevator also served the request."""
        waiting = self.waiting + [(request["request_id"], request["src"], request["dst"])]
        plan = self.replan(waiting)
        return plan, self.predict(plan)

    def commit(self, request, plan):
        self.waiting.append((request["request_id"], request["src"], request["dst"]))
        self.plan = plan
