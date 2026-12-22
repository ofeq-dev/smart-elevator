"""Behaviour of simulate(config, requests, allocator), checked against hand-computed times."""
import random
import unittest

from elevator.core.allocators import Allocator, NearestAllocator
from elevator.simulator import ContractViolation, simulate
from tests.helpers import config, elevator, events, request


class SinglePassengerTest(unittest.TestCase):
    def test_elevator_already_at_source(self):
        # Doors open (2 s) -> PICKUP at 2. Board 1 s, close 2 s -> depart at 5.
        # 5 floors at v=1, a=1: d >= v^2/a, so t = d/v + v/a = 6 -> arrive 11; open 2 -> DROPOFF 13.
        rows = simulate(config(elevator()), [request("R1", 0.0, 0, 5)], NearestAllocator()).rows
        self.assertEqual(events(rows, "R1"), {
            "ASSIGN": (0.0, 0, "E1"),
            "PICKUP": (2.0, 0, "E1"),
            "DROPOFF": (13.0, 5, "E1"),
        })

    def test_elevator_travels_to_source_first(self):
        # Called at t=1 from floor 3: travel 3 floors = 3/1 + 1/1 = 4 s -> arrive 5, open -> PICKUP 7.
        # Board 1, close 2 -> depart 10; 3 floors down = 4 s -> arrive 14; open -> DROPOFF 16.
        rows = simulate(config(elevator()), [request("R1", 1.0, 3, 0)], NearestAllocator()).rows
        self.assertEqual(events(rows, "R1"), {
            "ASSIGN": (1.0, 3, "E1"),
            "PICKUP": (7.0, 3, "E1"),
            "DROPOFF": (16.0, 0, "E1"),
        })

    def test_short_trip_never_reaches_top_speed(self):
        # v=2, a=1: top speed needs d >= v^2/a = 4 floors. One floor takes 2*sqrt(1/1) = 2 s.
        # PICKUP 2; board 1 + close 2 -> depart 5; arrive 7; open 2 -> DROPOFF 9.
        rows = simulate(config(elevator(speed=2.0)), [request("R1", 0.0, 0, 1)],
                        NearestAllocator()).rows
        self.assertEqual(events(rows, "R1")["DROPOFF"], (9.0, 1, "E1"))


class BoardingTimeTest(unittest.TestCase):
    """ADR 0004: one standard-normal draw per Passenger, in first-Request order, from
    Random(seed); time = max(min, mean + std*z); the same time is used to alight."""

    def test_boarding_and_alighting_use_the_passengers_draw(self):
        rng = random.Random(7)
        z1, z2 = rng.normalvariate(0.0, 1.0), rng.normalvariate(0.0, 1.0)
        b1, b2 = max(0.1, 1.0 + 0.5 * z1), max(0.1, 1.0 + 0.5 * z2)
        cfg = config(elevator(boarding=(1.0, 0.5, 0.1)), seed=7)
        # R2 calls from floor 5 long after R1 has finished, so each Stop's dwell is one draw.
        rows = simulate(cfg, [request("R1", 0.0, 0, 5), request("R2", 100.0, 5, 0)],
                        NearestAllocator()).rows
        r1, r2 = events(rows, "R1"), events(rows, "R2")
        # R1: PICKUP 2, depart 2 + b1 + 2, travel 6, open 2.
        self.assertAlmostEqual(r1["DROPOFF"][0], 2 + b1 + 2 + 6 + 2, places=6)
        # R2: the Elevator is idle at 5 with doors closed: PICKUP 102, depart 102 + b2 + 2.
        self.assertAlmostEqual(r2["DROPOFF"][0], 102 + b2 + 2 + 6 + 2, places=6)

    def test_draw_is_clamped_at_the_minimum(self):
        cfg = config(elevator(boarding=(1.0, 100.0, 0.25)), seed=3)
        z = random.Random(3).normalvariate(0.0, 1.0)
        rows = simulate(cfg, [request("R1", 0.0, 0, 5)], NearestAllocator()).rows
        board = max(0.25, 1.0 + 100.0 * z)
        self.assertAlmostEqual(events(rows, "R1")["DROPOFF"][0], 2 + board + 2 + 6 + 2, places=6)


class SpyAllocator(NearestAllocator):
    def __init__(self):
        self.log = []

    def configure(self, config):
        self.log.append(("configure", config["seed"]))
        NearestAllocator.configure(self, config)

    def on_state(self, state):
        self.log.append(("state", state["elevator_id"], state["time_s"]))
        NearestAllocator.on_state(self, state)

    def allocate(self, request):
        self.log.append(("request", request["request_id"]))
        return NearestAllocator.allocate(self, request)


class AllocatorMessagesTest(unittest.TestCase):
    def test_config_once_then_every_state_before_each_request(self):
        spy = SpyAllocator()
        cfg = config(elevator("E1"), elevator("E2", initial_floor=10))
        simulate(cfg, [request("R1", 0.0, 0, 5), request("R2", 3.0, 9, 1)], spy)
        self.assertEqual(spy.log, [
            ("configure", 1),
            ("state", "E1", 0.0), ("state", "E2", 0.0), ("request", "R1"),
            ("state", "E1", 3.0), ("state", "E2", 3.0), ("request", "R2"),
        ])

    def test_states_report_last_floor_passed_and_queue(self):
        states = []

        class Recorder(NearestAllocator):
            def on_state(self, state):
                states.append(state)
                NearestAllocator.on_state(self, state)

        # R1 0 -> 10 departs at 5. Cruise starts 1 s in (0.5 floor), so at t = 8.3 the
        # Elevator is 3.3 s in and has covered 0.5 + 1.0*2.3 = 2.8 floors: last floor passed is 2.
        simulate(config(elevator()), [request("R1", 0.0, 0, 10), request("R2", 8.3, 0, 1)],
                 Recorder())
        self.assertEqual(states[-1]["floor"], 2)
        self.assertEqual(states[-1]["queue"], [10])
        self.assertEqual(states[-1]["persons"], 1)

    def test_response_naming_an_elevator_that_cannot_serve_the_request_is_rejected(self):
        class Wrong(Allocator):
            def cost(self, elevator_id, request):
                return 0

            def allocate(self, request):
                return {"request_id": request["request_id"], "elevator_id": "E2"}

        cfg = config(elevator("E1"), elevator("E2", floors=[0, 1, 2]))
        with self.assertRaises(ContractViolation):
            simulate(cfg, [request("R1", 0.0, 0, 5)], Wrong())
        with self.assertRaises(ContractViolation):
            simulate(config(elevator("E1")), [request("R1", 0.0, 0, 5)], Wrong())


class RunTest(unittest.TestCase):
    REQUESTS = [request("R1", 0.0, 0, 5), request("R2", 0.5, 3, 8), request("R3", 0.5, 7, 0),
                request("R4", 20.0, 2, 9), request("R5", 21.0, 9, 2)]

    def run_office(self):
        cfg = config(elevator("E1", boarding=(1.2, 0.3, 0.3)),
                     elevator("E2", initial_floor=10, boarding=(1.2, 0.3, 0.3)), seed=42)
        return simulate(cfg, self.REQUESTS, NearestAllocator()).rows

    def test_every_request_gets_assign_pickup_dropoff_in_that_order(self):
        rows = self.run_office()
        for r in self.REQUESTS:
            ev = events(rows, r["request_id"])
            self.assertEqual(sorted(ev), ["ASSIGN", "DROPOFF", "PICKUP"])
            self.assertLessEqual(ev["ASSIGN"][0], ev["PICKUP"][0])
            self.assertLess(ev["PICKUP"][0], ev["DROPOFF"][0])
            self.assertEqual(ev["PICKUP"][1], r["src"])
            self.assertEqual(ev["DROPOFF"][1], r["dst"])

    def test_rows_sorted_by_time_then_event_then_request_id(self):
        rows = self.run_office()
        order = {"ASSIGN": 0, "PICKUP": 1, "DROPOFF": 2}
        keys = [(r["time_s"], order[r["event"]], r["request_id"]) for r in rows]
        self.assertEqual(keys, sorted(keys))

    def test_same_inputs_give_identical_output(self):
        self.assertEqual(self.run_office(), self.run_office())


if __name__ == "__main__":
    unittest.main()
