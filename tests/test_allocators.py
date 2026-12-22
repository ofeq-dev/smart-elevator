"""Allocators through the contract interface: configure, on_state, allocate."""
import json
import math
import random
import unittest

from elevator.core.allocators import EtaAllocator, NearestAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator, request


def state(eid, t, floor, queue, persons=None):
    s = {"elevator_id": eid, "time_s": t, "floor": floor, "queue": queue}
    if persons is not None:
        s["persons"] = persons
    return s


def ask(allocator, cfg, states, req):
    # Messages cross the boundary as JSON, as they would to another team's code or the ESP32.
    allocator.configure(json.loads(json.dumps(cfg)))
    for s in states:
        allocator.on_state(json.loads(json.dumps(s)))
    return allocator.allocate(json.loads(json.dumps(req)))["elevator_id"]


class EtaTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config(elevator("E1", initial_floor=5), elevator("E2", initial_floor=0))
        # E1 has just passed 5 on its way down to 0 with someone on board; E2 is idle at 0.
        self.states = [state("E1", 0.0, 5, [0], persons=1), state("E2", 0.0, 0, [])]
        self.req = request("R1", 0.0, 6, 9)

    def test_nearest_picks_the_closest_elevator_even_if_it_is_leaving(self):
        self.assertEqual(ask(NearestAllocator(), self.cfg, self.states, self.req), "E1")

    def test_eta_picks_the_earliest_predicted_pickup(self):
        # E1 must reach 0 and come back; E2 needs one 6-floor trip.
        self.assertEqual(ask(EtaAllocator(), self.cfg, self.states, self.req), "E2")

    def test_eta_ignores_elevators_that_cannot_serve_both_floors(self):
        cfg = config(elevator("E1", initial_floor=6, floors=[0, 1, 2, 3, 4, 5, 6]),
                     elevator("E2", initial_floor=0))
        states = [state("E1", 0.0, 6, []), state("E2", 0.0, 0, [])]
        self.assertEqual(ask(EtaAllocator(), cfg, states, self.req), "E2")

    def test_ties_go_to_config_order(self):
        cfg = config(elevator("E1", initial_floor=3), elevator("E2", initial_floor=3))
        states = [state("E1", 0.0, 3, []), state("E2", 0.0, 3, [])]
        self.assertEqual(ask(EtaAllocator(), cfg, states, request("R1", 0.0, 0, 5)), "E1")


class ElevatorModelTest(unittest.TestCase):
    """ADR 0005, observed through ETA's predictions. One Elevator: v = 1, a = 1, doors 2 s
    each way, mean boarding 1 s."""

    def setUp(self):
        self.eta = EtaAllocator()
        self.eta.record_predictions = True
        self.eta.configure(config(elevator("E1")))

    def send(self, *messages):
        for m in messages:
            if "queue" in m:
                self.eta.on_state(m)
            else:
                self.assertEqual(self.eta.allocate(m)["elevator_id"], "E1")
        return self.eta.predicted

    def ride_r1_then_call(self, persons):
        # R1 0 -> 5 boards at 0; R2 (8 -> 0) is assigned while the doors are open at 0.
        # At t = 10 the Elevator has passed 3 going up; its queue still contains 0 (for R2).
        return self.send(
            state("E1", 0.0, 0, []), request("R1", 0.0, 0, 5),
            state("E1", 0.5, 0, [0, 5]), request("R2", 0.5, 8, 0),
            state("E1", 10.0, 3, [5, 8, 0], persons=persons), request("R3", 10.0, 5, 9))

    def test_a_queue_that_is_a_suffix_of_the_plan_means_its_missing_stops_were_served(self):
        # R1 is on board although its source floor 0 is still in the queue. Cruising from 3.5:
        # open at 5 at 10 + 1.5 + 0.5 + 2 = 14; R1 alights and R3 boards (2 s) -> 16, close 18,
        # 4 floors 5 s -> 23, open -> R3's Drop-off at 25.
        self.assertEqual(self.ride_r1_then_call(persons=1)["R3"]["dropoff"], 25.0)

    def test_on_board_passengers_are_trimmed_to_the_reported_head_count(self):
        # Reported empty: nobody alights at 5, so the dwell there is 1 s shorter.
        self.assertEqual(self.ride_r1_then_call(persons=0)["R3"]["dropoff"], 24.0)

    def test_queue_floors_no_known_passenger_explains_are_still_served(self):
        # Someone the Allocator never assigned rides to 6. Cruising from 2.5: open at 6 at
        # 3.5 + 0.5 + 2 = 6; alight 1, close 2 -> 9; 2 floors 3 s -> 12; open -> Pick-up 14.
        predicted = self.send(state("E1", 0.0, 2, [6], persons=1), request("R1", 0.0, 8, 9))
        self.assertEqual(predicted["R1"]["pickup"], 14.0)


class PredictionLogTest(unittest.TestCase):
    def test_no_per_request_history_unless_asked(self):
        # The ESP32 has about 100 KB of heap; a log that grows with every Request runs it out.
        allocator = EtaAllocator()
        allocator.configure(config(elevator("E1")))
        for i in range(50):
            allocator.on_state(state("E1", float(i), 0, []))
            allocator.allocate(request("R%d" % i, float(i), 0, 5))
        self.assertEqual(allocator.predicted, {})


class PredictionAccuracyTest(unittest.TestCase):
    """ADR 0005: from contract reports alone, predicted Pick-ups track the simulator's."""

    def test_predicted_pickups_track_simulated_ones(self):
        roomy = dict(max_persons=40, max_weight_kg=3000, speed=2.0, accel=1.0,
                     door_open=2.0, door_close=2.5, boarding=(1.2, 0.3, 0.3))
        cfg = config(*[elevator("E%d" % i, floors={"min": 0, "max": 15},
                                initial_floor=5 * (i - 1), **roomy) for i in range(1, 5)],
                     floors={"min": 0, "max": 15}, seed=6)
        rng = random.Random(12)
        reqs, t = [], 0.0
        for i in range(400):
            t += rng.expovariate(1 / 4.0)
            if rng.random() < 0.6:
                src, dst = 0, rng.randint(1, 15)
            else:
                src, dst = rng.sample(range(16), 2)
            reqs.append(request("R%d" % (i + 1), round(t, 2), src, dst))
        allocator = EtaAllocator()
        allocator.record_predictions = True
        out = simulate(cfg, reqs, allocator)
        actual = {r["request_id"]: r["time_s"] for r in out.rows if r["event"] == "PICKUP"}
        errors = [actual[rid] - allocator.predicted[rid]["pickup"] for rid in actual]
        mean = sum(errors) / len(errors)
        sd = math.sqrt(sum((e - mean) ** 2 for e in errors) / len(errors))
        self.assertLess(abs(mean), 3.0, (mean, sd))
        self.assertLess(sd, 5.0, (mean, sd))


if __name__ == "__main__":
    unittest.main()
