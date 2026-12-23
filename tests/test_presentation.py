"""The presentation page: self-contained, and every number matches its source."""
import html.parser
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from elevator import contract_io, generator, metrics
from elevator.core.allocators import EtaAllocator, EtdAllocator, NearestAllocator
from elevator.simulator import simulate

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OFFICE = os.path.join(ROOT, "scenarios", "office.config.json")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def up_peak(duration):
    config = contract_io.load_config(OFFICE)
    return config, generator.generate(config, "up_peak", duration, rate_pct=12.0)


class Loads(html.parser.HTMLParser):
    """Collects everything a page would fetch. Plain links are not fetched."""

    def __init__(self):
        html.parser.HTMLParser.__init__(self)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("src", "srcset", "poster", "data") or (name == "href" and tag != "a"):
                self.urls.append(value)


class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        path = os.path.join(cls.dir.name, "site", "index.html")
        subprocess.run([sys.executable, "-m", "presentation.build", "--out", path],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        with open(path, encoding="utf-8") as f:
            cls.page = f.read()
        found = re.search(r'<script type="application/json" id="data">(.*?)</script>',
                          cls.page, re.S)
        cls.data = json.loads(found.group(1))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_the_page_loads_nothing_from_anywhere_else(self):
        loads = Loads()
        loads.feed(self.page)
        css_urls = re.findall(r"url\(([^)]*)\)", self.page)
        self.assertGreaterEqual(len(css_urls), 2)  # the two fonts
        for url in loads.urls + css_urls:
            self.assertTrue(url.strip("'\"").startswith("data:"), url[:80])
        for word in ("@import", "fetch(", "XMLHttpRequest", "import(", "WebSocket"):
            self.assertNotIn(word, self.page)

    def test_no_placeholder_is_left_in_the_page(self):
        self.assertEqual(re.findall(r"__[A-Z]+__", self.page), [])

    def test_the_font_licence_is_in_the_repo(self):
        self.assertIn("SIL Open Font License", read("presentation", "fonts", "OFL.txt"))

    def test_each_method_picks_a_different_elevator_for_the_example_call(self):
        # Worked out by hand from the building's state at 14:45: E2 is closest (floor 4), E1 is
        # first to reach the lobby, and E4 already stops at floor 2.
        self.assertEqual(self.data["picks"], {"nearest": "E2", "eta": "E1", "etd": "E4"})
        self.assertEqual((self.data["call"]["src"], self.data["call"]["dst"]), (0, 2))

    def test_the_example_calls_etd_pick_is_what_the_real_run_did(self):
        config, requests = up_peak(1200)
        rows = simulate(config, requests, EtdAllocator()).rows
        real = [r["elevator_id"] for r in rows
                if r["event"] == "ASSIGN" and r["request_id"] == self.data["call"]["request_id"]]
        self.assertEqual(real, [self.data["picks"]["etd"]])

    def test_each_cost_is_wait_plus_ride_plus_delay_to_others(self):
        for e in self.data["elevators"]:
            self.assertAlmostEqual(e["wait"] + e["ride"] + e["delay"], e["cost"], delta=0.02)
        cheapest = min(self.data["elevators"], key=lambda e: e["cost"])
        self.assertEqual(cheapest["id"], self.data["picks"]["etd"])

    def test_the_rush_hour_means_match_the_simulator(self):
        config, requests = up_peak(1200)
        self.assertEqual(self.data["rush"]["calls"], len(requests))
        for name, allocator in (("nearest", NearestAllocator()), ("eta", EtaAllocator()),
                                ("etd", EtdAllocator())):
            mean = metrics.score(simulate(config, requests, allocator).rows)["journey_mean"]
            self.assertAlmostEqual(self.data["rush"]["means"][name], mean, delta=0.01)

    def test_the_traffic_chart_matches_the_readme_table(self):
        rows = re.findall(r"^\| ([\w-]+) \| ([\d.]+) \| ([\d.]+) \| \*\*([\d.]+)\*\* \|$",
                          read("README.md"), re.M)
        self.assertEqual(len(rows), 5)
        self.assertEqual([[r[0]] + [float(x) for x in r[1:]] for r in rows],
                         self.data["traffic"])

    def test_the_gain_claim_matches_the_readme(self):
        gain = self.data["gain"]
        self.assertEqual(gain, {"low": 11, "high": 18, "cases": 9, "of": 10})
        self.assertIn("by 11–18% in nine of the ten", read("README.md"))

    def test_the_board_slide_is_the_recorded_run(self):
        recorded = json.loads(read("presentation", "data", "board-run.json"))["calls"]
        shown = self.data["board"]["calls"]
        self.assertEqual(len(shown), 60)
        for a, b in zip(recorded, shown):
            self.assertEqual([a["request"]["src"], a["request"]["dst"], a["elevator_id"],
                              a["latency_ms"], a["sent_s"]],
                             [b["src"], b["dst"], b["elevator_id"], b["latency_ms"], b["sent_s"]])

    def test_the_boards_choices_equal_local_etds(self):
        recorded = json.loads(read("presentation", "data", "board-run.json"))["calls"]
        config, requests = up_peak(180)
        rows = simulate(config, requests, EtdAllocator()).rows
        local = {r["request_id"]: r["elevator_id"] for r in rows if r["event"] == "ASSIGN"}
        self.assertEqual({c["request"]["request_id"]: c["elevator_id"] for c in recorded}, local)

    def test_a_photo_is_embedded_when_there_is_one(self):
        from presentation import build
        self.assertNotIn("<img", self.page)
        path = os.path.join(self.dir.name, "board.png")
        with open(path, "wb") as f:
            f.write(b"not really a png")
        self.assertIn('<img src="data:image/png;base64,', build.media_tag(self.dir.name))


if __name__ == "__main__":
    unittest.main()
