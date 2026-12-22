"""The command line, end to end."""
import csv
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
EXAMPLE_CONFIG = os.path.join(ROOT, "contract", "example.config.json")


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "elevator"] + list(args), cwd=ROOT,
                          capture_output=True, text=True)


class SimulateCommandTest(unittest.TestCase):
    def test_simulate_writes_a_contract_output_file(self):
        with tempfile.TemporaryDirectory() as d:
            requests = os.path.join(d, "requests.csv")
            out = os.path.join(d, "output.csv")
            with open(requests, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,12,0\nR3,15.00,-2,3\n")
            result = run_cli("simulate", "--config", EXAMPLE_CONFIG, "--requests", requests,
                             "--method", "nearest", "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(out, newline="") as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, ["request_id", "time_s", "src", "dst",
                                                     "elevator_id", "event", "floor"])
                rows = list(reader)
            self.assertEqual(len(rows), 9)
            for rid in ("R1", "R2", "R3"):
                self.assertEqual(sorted(r["event"] for r in rows if r["request_id"] == rid),
                                 ["ASSIGN", "DROPOFF", "PICKUP"])

    def test_etd_with_weights(self):
        with tempfile.TemporaryDirectory() as d:
            requests = os.path.join(d, "requests.csv")
            out = os.path.join(d, "output.csv")
            with open(requests, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,12,0\n")
            result = run_cli("simulate", "--config", EXAMPLE_CONFIG, "--requests", requests,
                             "--method", "etd", "--wait-weight", "2", "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(out) as f:
                self.assertEqual(len(f.read().splitlines()), 7)

    def test_unknown_method_fails_with_a_message(self):
        result = run_cli("simulate", "--config", EXAMPLE_CONFIG, "--requests", "x.csv",
                         "--method", "psychic", "--out", "y.csv")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("psychic", result.stderr)


if __name__ == "__main__":
    unittest.main()
