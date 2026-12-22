"""The GUI: a self-contained HTML replay (ADR 0001)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from elevator import viewer
from elevator.core.allocators import EtaAllocator, EtdAllocator, NearestAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator, request

ROOT = os.path.join(os.path.dirname(__file__), "..")


def payload(html):
    m = re.search(r'<script type="application/json" id="replay-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1).replace("<\\/", "</"))


class ReplayPageTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config(elevator("E1", max_persons=1), elevator("E2", initial_floor=10))
        self.reqs = [request("R1", 0.0, 0, 5), request("R2", 0.0, 0, 7),
                     request("R3", 3.0, 9, 1)]
        self.runs = [(name, simulate(self.cfg, self.reqs, a))
                     for name, a in (("Nearest", NearestAllocator()), ("ETA", EtaAllocator()),
                                     ("ETD", EtdAllocator()))]

    def render(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "race.html")
            viewer.write_html(path, self.cfg, self.runs)
            with open(path, encoding="utf-8") as f:
                return f.read()

    def test_page_is_self_contained(self):
        html = self.render()
        self.assertNotRegex(html, r'(src|href)\s*=\s*["\']?(https?:)?//')
        self.assertNotIn("@import", html)
        self.assertNotIn("fetch(", html)

    def test_page_embeds_every_method_in_order(self):
        data = payload(self.render())
        self.assertEqual([r["name"] for r in data["runs"]], ["Nearest", "ETA", "ETD"])

    def test_each_passenger_journey_is_embedded_from_first_request_to_final_dropoff(self):
        data = payload(self.render())
        for run in data["runs"]:
            journeys = {p["id"]: p for p in run["passengers"]}
            self.assertEqual(sorted(journeys), ["R1", "R2", "R3"])
            self.assertEqual(journeys["R3"]["src"], 9)
            self.assertEqual(journeys["R3"]["t0"], 3.0)
            self.assertGreater(journeys["R3"]["drop"], journeys["R3"]["pick"])
        # In the Nearest run, E1 (Capacity 1) leaves R2 behind: R2's Journey still starts at 0
        # and ends with the Re-request's Drop-off.
        nearest = {p["id"]: p for p in data["runs"][0]["passengers"]}
        self.assertEqual(nearest["R2"]["t0"], 0.0)
        self.assertEqual(nearest["R2"]["requests"], 2)

    def test_every_stop_is_embedded_with_who_was_left_behind(self):
        data = payload(self.render())
        stops = data["runs"][0]["elevators"]["E1"]["stops"]
        self.assertTrue(all({"floor", "arrive", "open", "close", "boarded", "alighted", "left"}
                            <= set(s) for s in stops))
        self.assertIn(["R2"], [s["left"] for s in stops])

    def test_cli_simulate_writes_the_replay(self):
        with tempfile.TemporaryDirectory() as d:
            req = os.path.join(d, "requests.csv")
            with open(req, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,12,0\n")
            html = os.path.join(d, "run.html")
            result = subprocess.run(
                [sys.executable, "-m", "elevator", "simulate", "--config",
                 os.path.join(ROOT, "contract", "example.config.json"), "--requests", req,
                 "--method", "etd", "--out", os.path.join(d, "out.csv"), "--html", html],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(html, encoding="utf-8") as f:
                self.assertEqual([r["name"] for r in payload(f.read())["runs"]], ["etd"])


if __name__ == "__main__":
    unittest.main()
