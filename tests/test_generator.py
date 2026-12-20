import unittest

from elevator import contract_io, generator
from tests.helpers import example_config, office_config


def traffic(mix, rate=10, dur=1800):
    return {"duration_s": dur, "segments": [{"from_s": 0, "to_s": dur, "rate_pct_pop_per_5min": rate, "mix": mix}]}


class Generate(unittest.TestCase):
    def test_deterministic_from_seed(self):
        cfg = office_config()
        a = generator.generate(cfg, traffic("lunch"))
        b = generator.generate(cfg, traffic("lunch"))
        self.assertEqual(a, b)
        cfg["seed"] += 1
        self.assertNotEqual(a, generator.generate(cfg, traffic("lunch")))

    def test_output_meets_contract(self):
        cfg = example_config()  # E2 skips floors: every trip must still be servable
        reqs = generator.generate(cfg, traffic("interfloor"))
        self.assertGreater(len(reqs), 50)
        contract_io.validate_requests(reqs, cfg)

    def test_rate(self):
        cfg = office_config()  # 720 occupants, 10 % per 5 min = 72 per 300 s
        n = len(generator.generate(cfg, traffic("up_peak", rate=10, dur=3000)))
        self.assertAlmostEqual(n / 720.0, 0.10 * 10, delta=0.15)

    def test_mix_shapes(self):
        cfg = office_config()
        up = generator.generate(cfg, traffic({"up_from_lobby": 1}))
        self.assertTrue(all(r["src"] == 0 and r["dst"] > 0 for r in up))
        down = generator.generate(cfg, traffic("down_peak"))
        self.assertTrue(all(r["dst"] == 0 for r in down))
        inter = generator.generate(cfg, traffic("interfloor"))
        self.assertTrue(all(r["src"] != 0 and r["dst"] != 0 for r in inter))

    def test_segments_switch_demand(self):
        cfg = office_config()
        t = {"duration_s": 1200, "segments": [
            {"from_s": 0, "to_s": 600, "rate_pct_pop_per_5min": 10, "mix": "up_peak"},
            {"from_s": 600, "to_s": 1200, "rate_pct_pop_per_5min": 0, "mix": "up_peak"}]}
        reqs = generator.generate(cfg, t)
        self.assertTrue(reqs and all(r["time_s"] < 600 for r in reqs))

    def test_bad_traffic(self):
        with self.assertRaises(ValueError):
            generator.validate_traffic({"segments": [{"from_s": 5, "to_s": 1, "rate_pct_pop_per_5min": 1, "mix": "lunch"}]})
        with self.assertRaises(ValueError):
            generator.validate_traffic(traffic("rush"))


if __name__ == "__main__":
    unittest.main()
