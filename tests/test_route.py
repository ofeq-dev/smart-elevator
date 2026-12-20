import unittest

from elevator.core import route
from elevator.core.route import Anchor, Stop


def floors(plan):
    return [s.floor for s in plan]


def rides_away(plan, trips, start):
    """True if some passenger is carried away from their destination."""
    pos = {}
    for i, s in enumerate(plan):
        for p in s.pick:
            pos[p] = i
    seq = [start] + floors(plan)
    for p, i in pos.items():
        src, dst = trips[p]
        u = 1 if dst > src else -1
        j = next(k for k in range(i, len(plan)) if p in plan[k].drop)
        path = seq[i + 1:j + 2]
        if any((b - a) * u < 0 for a, b in zip(path, path[1:])):
            return True
    return False


class Insert(unittest.TestCase):
    def test_idle_car(self):
        trips = {"R1": (3, 7)}
        plan = route.insert([], Anchor(0, 0.0), "R1", 3, 7, trips)
        self.assertEqual(floors(plan), [3, 7])
        self.assertEqual(plan[0].pick, ["R1"])
        self.assertEqual(plan[1].drop, ["R1"])

    def test_idle_at_caller_floor(self):
        plan = route.insert([], Anchor(4, 0.0), "R1", 4, 1, {"R1": (4, 1)})
        self.assertEqual(floors(plan), [4, 1])

    def test_on_the_way_merges_and_inserts(self):
        trips = {"A": (0, 8), "B": (2, 5)}
        plan = [Stop(0, ["A"]), Stop(8, [], ["A"])]
        plan = route.insert(plan, Anchor(0, 0.0, active=True, mergeable=True), "B", 2, 5, trips)
        self.assertEqual(floors(plan), [0, 2, 5, 8])

    def test_same_destination_shares_stop(self):
        trips = {"A": (0, 8), "B": (0, 8)}
        plan = [Stop(0, ["A"]), Stop(8, [], ["A"])]
        plan = route.insert(plan, Anchor(0, 0.0, active=True, mergeable=True), "B", 0, 8, trips)
        self.assertEqual(floors(plan), [0, 8])
        self.assertEqual(plan[0].pick, ["A", "B"])
        self.assertEqual(plan[1].drop, ["A", "B"])

    def test_opposite_direction_goes_to_next_sweep(self):
        trips = {"A": (0, 8), "B": (5, 1)}
        plan = [Stop(0, ["A"]), Stop(8, [], ["A"])]
        plan = route.insert(plan, Anchor(0, 0.0, active=True, mergeable=True), "B", 5, 1, trips)
        self.assertEqual(floors(plan), [0, 8, 5, 1])

    def test_extended_sweep_does_not_carry_opposite_boarders(self):
        # The car turns at 6 where C boards going down; B wants 3 -> 9.
        trips = {"A": (0, 6), "C": (6, 1), "B": (3, 9)}
        plan = [Stop(0, ["A"]), Stop(6, ["C"], ["A"]), Stop(1, [], ["C"])]
        plan = route.insert(plan, Anchor(0, 0.0, active=True, mergeable=True), "B", 3, 9, trips)
        self.assertEqual(floors(plan), [0, 3, 6, 9, 6, 1])
        self.assertFalse(rides_away(plan, trips, 0))

    def test_moving_car_respects_reach(self):
        trips = {"A": (0, 9), "B": (3, 9)}
        plan = [Stop(9, [], ["A"])]
        # Moving up, can only stop at 4 or above: floor 3 waits for the next pass.
        anchor = Anchor(2.5, 0.0, 1, reach=4.0)
        out = route.insert(plan, anchor, "B", 3, 9, trips)
        self.assertEqual(floors(out), [9, 3, 9])
        anchor = Anchor(2.5, 0.0, 1, reach=3.0)
        out = route.insert(plan, anchor, "B", 3, 9, trips)
        self.assertEqual(floors(out), [3, 9])

    def test_input_not_modified(self):
        plan = [Stop(5, [], ["A"])]
        route.insert(plan, Anchor(0, 0.0, 1), "B", 2, 4, {"A": (0, 5), "B": (2, 4)})
        self.assertEqual(floors(plan), [5])
        self.assertEqual(plan[0].pick, [])


class Predict(unittest.TestCase):
    def setUp(self):
        self.tm = route.Timing(speed=1.0, accel=0.5, door_open=2.0, door_close=3.0,
                               transfer=1.0, capacity=10)

    def test_single_trip_by_hand(self):
        plan = [Stop(0, ["A"]), Stop(5, [], ["A"])]
        pr = route.predict(plan, Anchor(0, 10.0), self.tm)
        # floor 0: doors open at 10+2; depart 12+1+3 = 16; 5 floors take 7 s; open at 16+7+2
        self.assertAlmostEqual(pr.pick["A"], 12.0)
        self.assertAlmostEqual(pr.drop["A"], 25.0)
        self.assertEqual(pr.max_load, 1)


if __name__ == "__main__":
    unittest.main()
