"""The benchmark entry point that regenerates the results tables."""
import os
import unittest

from elevator import benchmark

ROOT = os.path.join(os.path.dirname(__file__), "..")
OFFICE = os.path.join(ROOT, "scenarios", "office.config.json")


class BenchmarkTest(unittest.TestCase):
    def run_small(self):
        return benchmark.run([("Office", OFFICE, 12)], ["up_peak", "lunch"], seeds=[1, 2],
                             methods=["eta", "etd"], duration_s=300)

    def test_one_result_per_building_profile_and_method_over_all_seeds(self):
        results = self.run_small()
        self.assertEqual(sorted((r["building"], r["profile"], r["method"]) for r in results),
                         sorted((b, p, m) for b in ["Office"] for p in ["up_peak", "lunch"]
                                for m in ["eta", "etd"]))
        for r in results:
            self.assertEqual(len(r["runs"]), 2)  # one per seed
            self.assertGreater(r["journey_mean"][0], 0)

    def test_results_are_reproducible(self):
        self.assertEqual(self.run_small(), self.run_small())

    def test_markdown_table_has_a_row_per_profile_and_a_column_per_method(self):
        text = benchmark.markdown(self.run_small())
        self.assertIn("| Traffic | eta | etd |", text)
        self.assertEqual(sum(1 for l in text.splitlines() if l.startswith("| Up-peak ")), 2)


if __name__ == "__main__":
    unittest.main()
