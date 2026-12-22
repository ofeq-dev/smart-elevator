"""Allocators: the contract interface (configure, on_state, allocate) and the allocation methods."""
from elevator.core.floors import served_floors
from elevator.core.model import ElevatorModel


class Allocator:
    """Answers each Request with an Assigned Elevator, seeing the building only through
    contract messages: the config once, Elevator State reports, then Requests."""

    def configure(self, config):
        self.elevators = []
        self.serves = {}
        self.states = {}
        for e in config["building"]["elevators"]:
            self.elevators.append(e["id"])
            self.serves[e["id"]] = served_floors(e["floors"])
            self.states[e["id"]] = {"elevator_id": e["id"], "time_s": 0.0,
                                    "floor": e["initial_floor"], "queue": []}

    def on_state(self, state):
        self.states[state["elevator_id"]] = state

    def candidates(self, request):
        """Elevators that stop at both src and dst, in config order."""
        return [e for e in self.elevators
                if request["src"] in self.serves[e] and request["dst"] in self.serves[e]]

    def allocate(self, request):
        best = None
        best_cost = None
        for e in self.candidates(request):
            c = self.cost(e, request)
            if best_cost is None or c < best_cost:
                best, best_cost = e, c
        return {"request_id": request["request_id"], "elevator_id": best}

    def cost(self, elevator_id, request):
        raise NotImplementedError


class ModelAllocator(Allocator):
    """An Allocator that keeps its own model of every Elevator (ADR 0005) and costs each
    candidate by predicting its Plan with the new Request added.

    Set record_predictions = True to keep each Request's predicted Pick-up and Drop-off in
    self.predicted (a diagnostic). It is off by default: the log grows with every Request,
    and the ESP32 has about 100 KB of heap."""

    record_predictions = False

    def configure(self, config):
        Allocator.configure(self, config)
        self.models = {e["id"]: ElevatorModel(e) for e in config["building"]["elevators"]}
        self.predicted = {}  # request id -> {"elevator_id", "pickup", "dropoff"}

    def on_state(self, state):
        Allocator.on_state(self, state)
        self.models[state["elevator_id"]].update(state)

    def allocate(self, request):
        rid = request["request_id"]
        best = None
        for e in self.candidates(request):
            plan, prediction = self.models[e].with_request(request)
            c = self.cost(e, request, plan, prediction)
            if best is None or c < best[0]:
                best = (c, e, plan, prediction)
        _, e, plan, prediction = best
        self.models[e].commit(request, plan)
        if self.record_predictions:
            self.predicted[rid] = {"elevator_id": e, "pickup": prediction.pickup[rid],
                                   "dropoff": prediction.dropoff[rid]}
        return {"request_id": rid, "elevator_id": e}


class EtaAllocator(ModelAllocator):
    """ETA: the earliest predicted Pick-up, ignoring the Delay to others."""

    def cost(self, elevator_id, request, plan, prediction):
        return prediction.pickup[request["request_id"]]


class EtdAllocator(ModelAllocator):
    """ETD (Smith & Peters 2002): minimise the new Passenger's predicted Journey time plus the
    Delay to others. With wait_weight > ride_weight it is the paper's 'pain index' variant.

    cost = α·wait + β·transit + Σ_k (drop'_k − drop_k) + PENALTY·[peak load > Capacity]
    """

    OVER_CAPACITY_PENALTY = 10000.0

    def __init__(self, wait_weight=1.0, ride_weight=1.0):
        self.wait_weight = wait_weight
        self.ride_weight = ride_weight

    def cost(self, elevator_id, request, plan, prediction):
        model = self.models[elevator_id]
        rid = request["request_id"]
        before = model.predict(model.plan).dropoff
        delay = 0.0
        for pid, t in before.items():
            delay += prediction.dropoff[pid] - t
        wait = prediction.pickup[rid] - request["time_s"]
        ride = prediction.dropoff[rid] - prediction.pickup[rid]
        c = self.wait_weight * wait + self.ride_weight * ride + delay
        if prediction.peak_load > model.capacity:
            c += self.OVER_CAPACITY_PENALTY
        return c


class NearestAllocator(Allocator):
    """Nearest: the Elevator whose reported floor is closest to src."""

    def cost(self, elevator_id, request):
        return abs(self.states[elevator_id]["floor"] - request["src"])
