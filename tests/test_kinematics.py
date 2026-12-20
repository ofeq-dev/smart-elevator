import unittest

from elevator.core import kinematics as k


class TravelTime(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(k.travel_time(0, 1.0, 0.5), 0.0)

    def test_reaches_top_speed(self):
        # v^2/a = 2 floors, so 5 floors is a trapezoid: d/v + v/a
        self.assertAlmostEqual(k.travel_time(5, 1.0, 0.5), 5 + 2)

    def test_triangle(self):
        # 1 floor < 2: 2*sqrt(d/a)
        self.assertAlmostEqual(k.travel_time(1, 1.0, 0.5), 2 * (2 ** 0.5))

    def test_continuous_at_boundary(self):
        v, a = 1.2, 0.4
        b = v * v / a
        self.assertAlmostEqual(k.travel_time(b - 1e-9, v, a), k.travel_time(b + 1e-9, v, a), places=6)

    def test_symmetric_in_direction(self):
        self.assertEqual(k.travel_time(-4, 1.0, 0.5), k.travel_time(4, 1.0, 0.5))


class Distance(unittest.TestCase):
    def test_endpoints_and_monotone(self):
        for d in (0.5, 1, 3, 12):
            T = k.travel_time(d, 0.8, 0.3)
            self.assertEqual(k.distance_at(d, 0.8, 0.3, 0), 0.0)
            self.assertAlmostEqual(k.distance_at(d, 0.8, 0.3, T), d)
            xs = [k.distance_at(d, 0.8, 0.3, T * i / 50) for i in range(51)]
            self.assertEqual(xs, sorted(xs))

    def test_decel_start_matches_shared_profile(self):
        # Before the shorter trip brakes, both trips have covered the same distance.
        v, a = 1.0, 0.5
        for short, long_ in ((1, 6), (3, 9), (0.5, 2)):
            tb = k.decel_start(short, v, a)
            self.assertAlmostEqual(k.distance_at(short, v, a, tb), k.distance_at(long_, v, a, tb))


if __name__ == "__main__":
    unittest.main()
