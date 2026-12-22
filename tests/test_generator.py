"""Tests for elevator/generator."""

import unittest

from tests.helpers import config, elevator
from elevator.generator import generate


class TestGenerator(unittest.TestCase):

    def setUp(self):
        self.cfg = config(
            elevator("E1", floors=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]),
            seed=42,
        )
        self.cfg["building"]["metadata"] = {"lobby_floor": 0, "occupants": 600}

    def test_same_seed_same_output(self):
        cfg = self.cfg.copy()
        out1 = generate(cfg, "up_peak", 3600, rate_pct=12)
        out2 = generate(cfg, "up_peak", 3600, rate_pct=12)
        self.assertEqual(out1, out2)

        cfg["seed"] = 43
        out3 = generate(cfg, "up_peak", 3600, rate_pct=12)
        self.assertNotEqual(out1, out3)

    def test_sorted_and_valid(self):
        requests = generate(self.cfg, "up_peak", 3600, rate_pct=12)
        times = [r["time_s"] for r in requests]
        ids = [r["request_id"] for r in requests]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(ids), len(set(ids)))
        for r in requests:
            self.assertNotEqual(r["src"], r["dst"])
            self.assertGreaterEqual(r["time_s"], 0)
            self.assertLess(r["time_s"], 3600)

    def test_count_up_peak(self):
        requests = generate(self.cfg, "up_peak", 3600, rate_pct=12)
        # λ = 12/100 * 600/300 = 0.24/s, so ~864 expected in 3600s
        self.assertGreaterEqual(len(requests), 800)
        self.assertLessEqual(len(requests), 950)

    def test_count_per_minute(self):
        requests = generate(self.cfg, "up_peak", 3600, per_minute=60)
        self.assertGreaterEqual(len(requests), 3300)
        self.assertLessEqual(len(requests), 3900)

    def test_mix_up_peak_lobby_share(self):
        requests = generate(self.cfg, "up_peak", 3600, per_minute=60)
        lobby_starts = sum(1 for r in requests if r["src"] == 0)
        self.assertGreaterEqual(lobby_starts / len(requests), 0.80)
        self.assertLessEqual(lobby_starts / len(requests), 0.90)

    def test_down_peak(self):
        cfg = self.cfg.copy()
        del cfg["building"]["metadata"]["occupants"]
        requests = generate(cfg, "down_peak", 3600, per_minute=60)
        for r in requests:
            self.assertEqual(r["dst"], 0)

    def test_interfloor(self):
        cfg = self.cfg.copy()
        del cfg["building"]["metadata"]["occupants"]
        requests = generate(cfg, "interfloor", 3600, per_minute=60)
        for r in requests:
            self.assertNotEqual(r["src"], 0)
            self.assertNotEqual(r["dst"], 0)

    def test_workday(self):
        cfg = self.cfg.copy()
        del cfg["building"]["metadata"]["occupants"]
        requests = generate(cfg, "workday", 3600, per_minute=60)

        third = len(requests) // 3
        first_third = requests[:third]
        last_third = requests[-third:]

        first_lobby_starts = sum(1 for r in first_third if r["src"] == 0)
        self.assertGreater(first_lobby_starts, len(first_third) // 2)

        last_ends_at_lobby = sum(1 for r in last_third if r["dst"] == 0)
        self.assertGreaterEqual(last_ends_at_lobby, len(last_third) - 1)

    def test_servable_only(self):
        cfg = config(
            elevator("E1", floors=[0, 1, 2, 3]),
            elevator("E2", floors=[0, 7, 8, 9, 10]),
            seed=42,
        )
        cfg["building"]["floors"] = {"min": 0, "max": 10}
        cfg["building"]["metadata"] = {"lobby_floor": 0}
        requests = generate(cfg, "interfloor", 3600, per_minute=30)
        for r in requests:
            self.assertIn(r["src"], [0, 1, 2, 3, 7, 8, 9, 10])
            self.assertIn(r["dst"], [0, 1, 2, 3, 7, 8, 9, 10])

    def test_errors_rate_pct_without_occupants(self):
        cfg = config(elevator(), seed=42)
        with self.assertRaises(ValueError) as cm:
            generate(cfg, "up_peak", 3600, rate_pct=12)
        self.assertIn("occupants", str(cm.exception))

    def test_errors_unknown_profile(self):
        cfg = self.cfg.copy()
        with self.assertRaises(ValueError) as cm:
            generate(cfg, "unknown", 3600, per_minute=60)
        self.assertIn("unknown", str(cm.exception).lower())


class ContractOrderTest(unittest.TestCase):
    def test_busy_output_passes_the_contract_checks_even_with_tied_times(self):
        import os, tempfile
        from elevator import contract_io
        from elevator.generator import generate, write
        cfg = config(elevator())
        cfg["building"]["metadata"] = {"lobby_floor": 0, "occupants": 600}
        # About ten arrivals per 0.01 s: R9 and R10 share a time, and "R10" < "R9".
        reqs = generate(cfg, "lunch", 2, per_minute=60000)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "requests.csv")
            write(p, reqs)
            self.assertEqual(len(contract_io.read_requests(p, cfg)), len(reqs))


if __name__ == "__main__":
    unittest.main()
