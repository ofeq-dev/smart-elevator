"""Capacity and Re-requests (ADR 0003).

Elevators: v = 1, a = 1 (a d-floor trip takes d + 1 s), doors 2 s each way, boarding 1 s.
"""
import random
import unittest

from elevator.core.allocators import NearestAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator, events, request


def run(cfg, *requests):
    return simulate(cfg, list(requests), NearestAllocator())


def ids(rows):
    return sorted({r["request_id"] for r in rows})


class CapacityTest(unittest.TestCase):
    def test_weight_limit_at_75_kg_per_passenger(self):
        # 160 kg / 75 kg = 2.13 -> Capacity 2, although 10 persons are allowed.
        cfg = config(elevator(max_persons=10, max_weight_kg=160))
        out = run(cfg, request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 5),
                  request("R3", 0.0, 0, 5))
        self.assertEqual(events(out.rows, "R1")["PICKUP"][0], 2.0)
        self.assertEqual(events(out.rows, "R2")["PICKUP"][0], 2.0)
        self.assertEqual(list(events(out.rows, "R3")), ["ASSIGN"])

    def test_person_limit(self):
        cfg = config(elevator(max_persons=2, max_weight_kg=1000))
        out = run(cfg, request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 5),
                  request("R3", 0.0, 0, 5))
        self.assertEqual(list(events(out.rows, "R3")), ["ASSIGN"])


class ReRequestTest(unittest.TestCase):
    def test_left_behind_passenger_re_requests_when_the_doors_finish_closing(self):
        # Capacity 2. Doors open at 2, two boardings to 4, closed at 6: R3.2 is made at 6.
        cfg = config(elevator(max_persons=2))
        out = run(cfg, request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 5),
                  request("R3", 0.0, 0, 5))
        self.assertEqual(ids(out.rows), ["R1", "R2", "R3", "R3.2"])
        r = events(out.rows, "R3.2")
        self.assertEqual(r["ASSIGN"], (6.0, 0, "E1"))
        self.assertEqual(sorted(r), ["ASSIGN", "DROPOFF", "PICKUP"])
        self.assertEqual(r["DROPOFF"][1], 5)
        row = [x for x in out.rows if x["request_id"] == "R3.2"][0]
        self.assertEqual((row["src"], row["dst"]), (0, 5))

    def test_the_kth_request_of_a_passenger_is_numbered_k(self):
        # Capacity 1: R1 boards; R2 and R3 re-request; on the next visit R2.2 boards and R3.2
        # is left behind again, becoming R3.3.
        cfg = config(elevator(max_persons=1))
        out = run(cfg, request("R1", 0.0, 0, 3), request("R2", 0.0, 0, 3),
                  request("R3", 0.0, 0, 3))
        self.assertEqual(ids(out.rows), ["R1", "R2", "R2.2", "R3", "R3.2", "R3.3"])
        for rid in ("R2", "R3", "R3.2"):
            self.assertEqual(list(events(out.rows, rid)), ["ASSIGN"], rid)

    def test_full_elevator_turns_away_a_late_joiner(self):
        # Capacity 1. R1 boards at 2; doors open until 3, closed at 5. R2 calls at 2.5 at the
        # same floor but the Elevator is full: R2 re-requests as R2.2 when the doors close.
        cfg = config(elevator(max_persons=1))
        out = run(cfg, request("R1", 0.0, 0, 5), request("R2", 2.5, 0, 5))
        self.assertEqual(list(events(out.rows, "R2")), ["ASSIGN"])
        self.assertEqual(events(out.rows, "R2.2")["ASSIGN"][0], 5.0)

    def test_full_elevator_still_stops_and_opens_at_an_assigned_pickup(self):
        # Capacity 2, both riding 0 -> 9. R3 calls from 4 (going up) while they ride.
        cfg = config(elevator(max_persons=2))
        out = run(cfg, request("R1", 0.0, 0, 9), request("R2", 0.0, 0, 9),
                  request("R3", 6.0, 4, 8))
        stop = [s for s in out.trace["E1"]["stops"] if s["floor"] == 4][0]
        self.assertEqual(stop["boarded"], [])
        self.assertEqual(stop["alighted"], [])
        self.assertEqual(stop["left_behind"], ["R3"])
        self.assertEqual(events(out.rows, "R3.2")["ASSIGN"][0], stop["close_s"])
        # Arrive at 4 by extending nothing: 0 -> 4 departs at 6 (2 boardings), 5 s -> 11.
        self.assertEqual(stop["arrive_s"], 11.0)
        # Doors open (2 s) and close (2 s) with no dwell.
        self.assertEqual(stop["close_s"], 15.0)

    def test_re_request_reuses_the_passengers_boarding_draw(self):
        rng = random.Random(11)
        z1, z2 = rng.normalvariate(0.0, 1.0), rng.normalvariate(0.0, 1.0)
        b2 = max(0.1, 1.0 + 0.4 * z2)
        cfg = config(elevator(max_persons=1, boarding=(1.0, 0.4, 0.1)), seed=11)
        out = run(cfg, request("R1", 0.0, 0, 1), request("R2", 0.0, 0, 5))
        r = events(out.rows, "R2.2")
        # From PICKUP: board b2, close 2, 5 floors 6 s, open 2.
        self.assertAlmostEqual(r["DROPOFF"][0] - r["PICKUP"][0], b2 + 2 + 6 + 2, places=6)


class OverloadTest(unittest.TestCase):
    def test_overloaded_building_still_drops_everyone_off(self):
        cfg = config(elevator("E1", floors={"min": -2, "max": 20}, max_persons=8),
                     elevator("E2", floors=[0] + list(range(10, 21)), initial_floor=10,
                              max_persons=8),
                     floors={"min": -2, "max": 20}, seed=3)
        rng = random.Random(8)
        reqs, t = [], 0.0
        for i in range(250):
            t += rng.expovariate(1.0)  # one call per second from the lobby: far too many
            reqs.append(request("R%d" % (i + 1), round(t, 2), 0, rng.choice([5, 12, 15, 20])))
        out = run(cfg, *reqs)
        dropped = {r["request_id"].split(".")[0] for r in out.rows if r["event"] == "DROPOFF"}
        self.assertEqual(dropped, {r["request_id"] for r in reqs})
        self.assertGreater(len(ids(out.rows)), len(reqs))  # there were Re-requests


if __name__ == "__main__":
    unittest.main()
