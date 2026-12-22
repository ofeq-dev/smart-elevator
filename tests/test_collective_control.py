"""Collective control: many Elevators, shared Stops, mid-trip Stops and reopening doors.

Unless stated, Elevators have v = 1 floor/s and a = 1 floor/s^2, so a trip of d >= 1 floors
takes d + 1 s; doors open in 2 s and close in 2 s; each Passenger boards or alights in 1 s.
"""
import random
import time
import unittest

from elevator.core.allocators import NearestAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator, events, request


def one_car(*requests):
    return simulate(config(elevator()), list(requests), NearestAllocator())


class SharedStopsTest(unittest.TestCase):
    def test_passengers_sharing_floors_share_stops(self):
        # Both board at the same door opening and leave at the same door opening.
        # PICKUP 2; two boardings 2 s + close 2 -> depart 6; 5 floors 6 s -> 12; DROPOFF 14.
        rows = one_car(request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 5)).rows
        self.assertEqual(events(rows, "R1")["PICKUP"], events(rows, "R2")["PICKUP"])
        self.assertEqual(events(rows, "R1")["DROPOFF"][0], 14.0)
        self.assertEqual(events(rows, "R2")["DROPOFF"][0], 14.0)


class DirectionTest(unittest.TestCase):
    def test_same_direction_pickup_on_the_way_but_not_an_opposite_one(self):
        # R1 0 -> 10 departs at 5. At t = 6, R2 (6 -> 8, up) and R3 (4 -> 0, down) call.
        # The Elevator stops at 6 for R2 on the way up, skips 4, and collects R3 after turning.
        rows = one_car(request("R1", 0.0, 0, 10), request("R2", 6.0, 6, 8),
                       request("R3", 6.0, 4, 0)).rows
        r1, r2, r3 = events(rows, "R1"), events(rows, "R2"), events(rows, "R3")
        self.assertLess(r2["PICKUP"][0], r1["DROPOFF"][0])
        self.assertLess(r2["DROPOFF"][0], r1["DROPOFF"][0])
        self.assertGreater(r3["PICKUP"][0], r1["DROPOFF"][0])

    def test_never_reverses_while_stops_remain_ahead(self):
        rng = random.Random(5)
        reqs = []
        t = 0.0
        for i in range(60):
            t += rng.uniform(0.0, 4.0)
            src, dst = rng.sample(range(0, 11), 2)
            reqs.append(request("R%d" % (i + 1), round(t, 2), src, dst))
        big = elevator(max_persons=40, max_weight_kg=3000)  # Capacity is not under test here
        run = simulate(config(big), reqs, NearestAllocator())
        # Every on-board Passenger is carried towards their destination: between PICKUP and
        # DROPOFF the Elevator never visits a floor beyond dst or behind src.
        stops = run.trace["E1"]["stops"]
        for r in reqs:
            ev = events(run.rows, r["request_id"])
            between = [s["floor"] for s in stops if ev["PICKUP"][0] < s["open_s"] < ev["DROPOFF"][0]]
            lo, hi = min(r["src"], r["dst"]), max(r["src"], r["dst"])
            for f in between:
                self.assertTrue(lo <= f <= hi, (r, f))


class TurningTest(unittest.TestCase):
    def test_turning_elevator_collects_opposite_passenger_at_the_same_door_opening(self):
        # R1 0 -> 5 arrives at 11 and opens at 13; R2 waits at 5 to go down and boards then.
        rows = one_car(request("R1", 0.0, 0, 5), request("R2", 1.0, 5, 0)).rows
        self.assertEqual(events(rows, "R1")["DROPOFF"][0], 13.0)
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 13.0)

    def test_turns_at_the_farthest_call(self):
        # Idle at 0, two down-calls: from 5 and from 8. It rises to 8 first, then collects 5.
        rows = one_car(request("R1", 0.0, 5, 0), request("R2", 0.0, 8, 1)).rows
        self.assertLess(events(rows, "R2")["PICKUP"][0], events(rows, "R1")["PICKUP"][0])
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 11.0)  # 8 floors 9 s + open 2


class MidTripTest(unittest.TestCase):
    # R1 0 -> 10 departs at t = 5. A k-floor trip starts braking at k s (k >= 1), so floor k
    # can still be served while t <= 5 + k. At t = 8.2 the Elevator has covered 2.7 floors.

    def test_stops_mid_trip_when_it_can_still_brake(self):
        # Floor 4: braking would start at 9 >= 8.2, so it stops there: arrive 5 + 5 = 10, open 12.
        rows = one_car(request("R1", 0.0, 0, 10), request("R2", 8.2, 4, 9)).rows
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 12.0)
        self.assertLess(events(rows, "R2")["PICKUP"][0], events(rows, "R1")["DROPOFF"][0])

    def test_passes_a_floor_it_can_no_longer_brake_for(self):
        # Floor 3: braking would have had to start at 8 < 8.2, so R2 is collected after R1.
        rows = one_car(request("R1", 0.0, 0, 10), request("R2", 8.2, 3, 9)).rows
        self.assertGreater(events(rows, "R2")["PICKUP"][0], events(rows, "R1")["DROPOFF"][0])

    def test_extends_the_trip_before_braking_starts(self):
        # Idle at 0, R1 calls at 0 from 8 going down: the Elevator leaves at once to turn at 8
        # (9 s trip, braking from t = 8). At t = 3, R2 calls from 9 going up to 10: braking hasn't
        # started, so the trip extends exactly to 9: arrive travel(9) = 10, PICKUP 12.
        # Board 1 + close 2 -> 15, 1 floor 2 s -> 17, DROPOFF R2 19. Alight 1 + close 2 -> 22,
        # down 2 floors 3 s -> 25, PICKUP R1 at 27.
        rows = one_car(request("R1", 0.0, 8, 2), request("R2", 3.0, 9, 10)).rows
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 12.0)
        self.assertEqual(events(rows, "R2")["DROPOFF"][0], 19.0)
        self.assertEqual(events(rows, "R1")["PICKUP"][0], 27.0)


class DoorsTest(unittest.TestCase):
    # R1 0 -> 5 at t = 0: doors open at 2 (PICKUP), dwell to 3, close from 3 to 5.

    def test_joins_while_doors_are_open(self):
        # R2 at 2.5 boards at once; dwell ends 3 + 1 = 4, close to 6, 6 s trip -> 12, open 14.
        rows = one_car(request("R1", 0.0, 0, 5), request("R2", 2.5, 0, 5)).rows
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 2.5)
        self.assertEqual(events(rows, "R2")["DROPOFF"][0], 14.0)

    def test_doors_reopen_while_closing(self):
        # R2 at 4.0, half-way through closing: reopening takes half of door_open_s = 1 s,
        # so PICKUP at 5. Dwell to 6, close to 8, 5 floors 6 s -> 14, DROPOFF R1 at 16;
        # R1 alights 1 s, close -> 19, 2 floors 3 s -> 22, DROPOFF R2 at 24.
        rows = one_car(request("R1", 0.0, 0, 5), request("R2", 4.0, 0, 7)).rows
        self.assertEqual(events(rows, "R2")["PICKUP"][0], 5.0)
        self.assertEqual(events(rows, "R1")["DROPOFF"][0], 16.0)
        self.assertEqual(events(rows, "R2")["DROPOFF"][0], 24.0)

    def test_no_reopening_once_moving(self):
        rows = one_car(request("R1", 0.0, 0, 5), request("R2", 5.5, 0, 5)).rows
        self.assertGreater(events(rows, "R2")["PICKUP"][0], events(rows, "R1")["DROPOFF"][0])


def busy_requests(n, floors, seed, gap=3.0):
    rng = random.Random(seed)
    reqs, t = [], 0.0
    for i in range(n):
        t += rng.expovariate(1.0 / gap)
        src, dst = rng.sample(floors, 2)
        reqs.append(request("R%d" % (i + 1), round(t, 2), src, dst))
    return reqs


class ManyElevatorsTest(unittest.TestCase):
    def test_every_passenger_is_dropped_off_including_with_an_express_elevator(self):
        roomy = {"max_persons": 40, "max_weight_kg": 3000}  # Capacity is not under test here
        cfg = config(elevator("E1", floors={"min": -2, "max": 20}, boarding=(1.2, 0.3, 0.3),
                              **roomy),
                     elevator("E2", floors=[0] + list(range(10, 21)), initial_floor=10, **roomy),
                     floors={"min": -2, "max": 20}, seed=9)
        floors = list(range(-2, 21))
        reqs = []
        for r in busy_requests(300, floors, seed=2, gap=6.0):
            reqs.append(r)
        run = simulate(cfg, reqs, NearestAllocator())
        for r in reqs:
            ev = events(run.rows, r["request_id"])
            self.assertEqual(sorted(ev), ["ASSIGN", "DROPOFF", "PICKUP"], r)
            self.assertEqual(ev["DROPOFF"][1], r["dst"])

    def test_500_requests_on_4_elevators_is_fast(self):
        cfg = config(*[elevator("E%d" % i, floors={"min": 0, "max": 12}, initial_floor=0,
                                speed=2.5, accel=1.0, boarding=(1.2, 0.3, 0.3))
                       for i in range(1, 5)], floors={"min": 0, "max": 12})
        reqs = busy_requests(500, list(range(13)), seed=4, gap=1.5)
        start = time.perf_counter()
        run = simulate(cfg, reqs, NearestAllocator())
        self.assertLess(time.perf_counter() - start, 2.0)
        self.assertEqual(sum(1 for r in run.rows if r["event"] == "DROPOFF"), 500)


class TraceTest(unittest.TestCase):
    def test_trace_records_moves_and_stops(self):
        run = one_car(request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 5))
        trace = run.trace["E1"]
        self.assertEqual(trace["moves"], [{"start_s": 6.0, "end_s": 12.0, "from": 0, "to": 5}])
        self.assertEqual(trace["stops"], [
            {"floor": 0, "arrive_s": 0.0, "open_s": 2.0, "close_s": 6.0,
             "boarded": ["R1", "R2"], "alighted": [], "left_behind": []},
            {"floor": 5, "arrive_s": 12.0, "open_s": 14.0, "close_s": 18.0,
             "boarded": [], "alighted": ["R1", "R2"], "left_behind": []},
        ])


if __name__ == "__main__":
    unittest.main()
