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


class GenerateCommandTest(unittest.TestCase):
    def test_generate_writes_a_valid_request_list(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "requests.csv")
            result = run_cli("generate", "--config", EXAMPLE_CONFIG, "--profile", "up_peak",
                             "--duration", "600", "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            check = run_cli("validate", "--config", EXAMPLE_CONFIG, "--requests", out)
            self.assertEqual(check.returncode, 0, check.stderr)

    def test_missing_occupants_needs_per_minute(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "c.json")
            import json
            with open(EXAMPLE_CONFIG) as f:
                data = json.load(f)
            del data["building"]["metadata"]["occupants"]
            with open(cfg, "w") as f:
                json.dump(data, f)
            out = os.path.join(d, "r.csv")
            result = run_cli("generate", "--config", cfg, "--out", out)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--per-minute", result.stderr)
            self.assertEqual(run_cli("generate", "--config", cfg, "--per-minute", "5",
                                     "--out", out).returncode, 0)


class CompareCommandTest(unittest.TestCase):
    def test_compare_prints_one_row_per_method_and_writes_the_race(self):
        with tempfile.TemporaryDirectory() as d:
            requests = os.path.join(d, "requests.csv")
            with open(requests, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\n" + "".join(
                    "R%d,%d.00,0,%d\n" % (i, i, 5 + i % 10) for i in range(1, 30)))
            html = os.path.join(d, "race.html")
            result = run_cli("compare", "--config", EXAMPLE_CONFIG, "--requests", requests,
                             "--methods", "nearest,eta,etd,etd:2", "--html", html)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            for name in ("nearest", "eta", "etd", "etd α=2"):
                self.assertTrue(any(l.startswith(name + " ") for l in lines), (name, lines))
            self.assertIn("journey", result.stdout)
            with open(html, encoding="utf-8") as f:
                page = f.read()
            for name in ("nearest", "eta", "etd α=2"):
                self.assertIn('"name":"%s"' % name, page)


if __name__ == "__main__":
    unittest.main()
