import unittest

from elevator import generator, metrics
from elevator.core import allocators
from elevator.simulator import simulate
from tests.helpers import example_config, office_config, one_car, req, with_cars


def events(rows, rid):
    return {r["event"]: r for r in rows if r["request_id"] == rid}


class HandChecked(unittest.TestCase):
    def test_single_passenger_timing(self):
        # One idle car at 0; request at t=10 from 0 to 5.
        # Doors open 10+2=12 (PICKUP); board 1 s, close 3 s -> depart 16;
        # 5 floors at v=1, a=0.5 take 5/1 + 1/0.5 = 7 s -> arrive 23, doors open 25 (DROPOFF).
        sim = simulate(one_car(), [req("R1", 10.0, 0, 5)], allocators.make("etd"))
        ev = events(sim.rows, "R1")
        self.assertAlmostEqual(ev["ASSIGN"]["time_s"], 10.0)
        self.assertAlmostEqual(ev["PICKUP"]["time_s"], 12.0)
        self.assertAlmostEqual(ev["DROPOFF"]["time_s"], 25.0)
        self.assertEqual(ev["DROPOFF"]["floor"], 5)
        self.assertEqual(len(sim.stops), 2)

    def test_car_fetches_caller(self):
        # Car at 0, call from 4 to 0 at t=0: 4 floors take 4+2 = 6 s, doors open at 8.
        sim = simulate(one_car(), [req("R1", 0.0, 4, 0)], allocators.make("eta"))
        self.assertAlmostEqual(events(sim.rows, "R1")["PICKUP"]["time_s"], 8.0)

    def test_grouping_same_destination(self):
        # Three people to 7 a second apart: one car, one stop at 7.
        reqs = [req("R%d" % i, float(i), 0, 7) for i in range(1, 4)]
        sim = simulate(with_cars(one_car(), 2), reqs, allocators.make("etd"))
        cars = {r["elevator_id"] for r in sim.rows if r["event"] == "ASSIGN"}
        self.assertEqual(len(cars), 1)
        self.assertEqual(sum(1 for s in sim.stops if s["floor"] == 7), 1)

    def test_doors_reopen_for_late_arrival(self):
        # R2 calls while the doors are closing at floor 0: they reopen, no extra trip.
        reqs = [req("R1", 0.0, 0, 5), req("R2", 4.0, 0, 5)]
        sim = simulate(one_car(), reqs, allocators.make("etd"))
        self.assertEqual(sum(1 for s in sim.stops if s["floor"] == 0), 1)
        self.assertLess(events(sim.rows, "R2")["DROPOFF"]["time_s"], 40)


class Invariants(unittest.TestCase):
    """Properties every run must have, checked on generated traffic for every method."""

    @classmethod
    def setUpClass(cls):
        cls.runs = []
        for cfg in (office_config(), example_config()):
            for mix in ("up_peak", "lunch", "down_peak", "interfloor"):
                t = {"duration_s": 900, "segments": [{"from_s": 0, "to_s": 900, "rate_pct_pop_per_5min": 12, "mix": mix}]}
                reqs = generator.generate(cfg, t)
                for m in allocators.METHODS:
                    cls.runs.append((cfg, mix, m, reqs, simulate(cfg, reqs, allocators.make(m))))

    def test_every_request_served_once(self):
        for cfg, mix, m, reqs, sim in self.runs:
            with self.subTest(mix=mix, method=m, building=cfg["building"]["name"]):
                s = metrics.summarize(sim.rows)
                people = {p.origin for p in sim.passengers.values() if p.drop_t is not None}
                self.assertEqual(len(people), len(reqs))
                self.assertEqual(s["served"], len(reqs))

    def test_event_rows_consistent(self):
        for cfg, mix, m, reqs, sim in self.runs:
            with self.subTest(mix=mix, method=m):
                by = {}
                for r in sim.rows:
                    by.setdefault(r["request_id"], {})[r["event"]] = r
                for rid, ev in by.items():
                    if "PICKUP" not in ev:  # left behind by a full car, called again
                        self.assertIn("~", rid + "".join(k for k in by if k.startswith(rid + "~")))
                        continue
                    a, p, d = ev["ASSIGN"], ev["PICKUP"], ev["DROPOFF"]
                    self.assertTrue(a["time_s"] <= p["time_s"] < d["time_s"])
                    self.assertEqual((a["floor"], p["floor"], d["floor"]), (a["src"], a["src"], a["dst"]))
                    self.assertEqual(len({a["elevator_id"], p["elevator_id"], d["elevator_id"]}), 1)

    def test_assigned_car_serves_both_floors(self):
        for cfg, mix, m, reqs, sim in self.runs:
            serves = {e["id"]: set(allocators.floors_of(e["floors"])) for e in cfg["building"]["elevators"]}
            for r in sim.rows:
                if r["event"] == "ASSIGN":
                    self.assertIn(r["src"], serves[r["elevator_id"]])
                    self.assertIn(r["dst"], serves[r["elevator_id"]])

    def test_capacity_never_exceeded(self):
        for cfg, mix, m, reqs, sim in self.runs:
            cap = {c.id: c.capacity for c in sim.cars}
            for s in sim.stops:
                self.assertLessEqual(s["load"], cap[s["elevator_id"]])

    def test_cars_stop_only_on_their_floors_and_never_overlap(self):
        for cfg, mix, m, reqs, sim in self.runs:
            for c in sim.cars:
                mine = [s for s in sim.stops if s["elevator_id"] == c.id]
                for s in mine:
                    self.assertIn(s["floor"], c.serves)
                for a, b in zip(mine, mine[1:]):
                    self.assertLessEqual(a["depart_s"], b["arrive_s"] + 1e-9)

    def test_deterministic(self):
        cfg, mix, m, reqs, sim = self.runs[0]
        again = simulate(cfg, reqs, allocators.make(m))
        self.assertEqual(sim.rows, again.rows)


if __name__ == "__main__":
    unittest.main()
