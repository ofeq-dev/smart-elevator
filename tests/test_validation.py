"""Contract validation: every schema rule and every section 13 rule, all problems at once.

Each test starts from a valid config and breaks exactly one thing.
"""
import copy
import os
import subprocess
import sys
import tempfile
import unittest

from elevator import contract_io
from elevator.contract_io import ContractError, validate_config
from tests.helpers import config, elevator

ROOT = os.path.join(os.path.dirname(__file__), "..")
EXAMPLE = os.path.join(ROOT, "contract", "example.config.json")


def valid():
    cfg = config(elevator("E1"), elevator("E2", floors=[0, 5, 6, 7], initial_floor=5))
    cfg["building"]["metadata"] = {"building_type": "office", "lobby_floor": 0, "occupants": 300}
    return cfg


def problems(cfg):
    try:
        validate_config(cfg)
    except ContractError as e:
        return e.problems
    return []


class ConfigTest(unittest.TestCase):
    def assertProblem(self, cfg, path):
        found = problems(cfg)
        self.assertTrue(any(p.startswith(path) for p in found), (path, found))

    def test_the_contract_example_and_our_fixture_are_valid(self):
        self.assertEqual(problems(contract_io.load_config(EXAMPLE)), [])
        self.assertEqual(problems(valid()), [])

    def test_unknown_keys_are_rejected_at_every_level(self):
        for where in ([], ["building"], ["building", "metadata"], ["building", "floors"],
                      ["building", "elevators", 0], ["building", "elevators", 0,
                                                     "boarding_time_s"]):
            cfg = valid()
            node = cfg
            for k in where:
                node = node[k]
            node["colour"] = "red"
            path = ".".join(str(k) for k in where).replace(".0", "[0]")
            self.assertProblem(cfg, (path + "." if path else "") + "colour")

    def test_required_keys(self):
        for path, keys in (("", ["seed", "building"]),
                           ("building", ["name", "floors", "elevators"]),
                           ("building.elevators[0]", ["id", "floors", "initial_floor",
                                                      "max_weight_kg", "max_persons",
                                                      "door_open_s", "door_close_s",
                                                      "max_speed_floors_per_s",
                                                      "acceleration_floors_per_s2",
                                                      "boarding_time_s"]),
                           ("building.elevators[0].boarding_time_s", ["mean", "std", "min"])):
            for key in keys:
                cfg = valid()
                node = cfg
                for part in filter(None, path.replace("[0]", ".0").split(".")):
                    node = node[int(part) if part.isdigit() else part]
                del node[key]
                self.assertProblem(cfg, (path + "." if path else "") + key)

    def test_types_and_bounds(self):
        cases = [
            ("seed", "1"), ("seed", True),
            ("building.name", ""), ("building.address", 5),
            ("building.metadata.building_type", "castle"),
            ("building.metadata.lobby_floor", 0.5), ("building.metadata.occupants", -1),
            ("building.metadata.timezone", 3), ("building.metadata.notes", None),
            ("building.elevators", []),
            ("building.elevators[0].id", ""), ("building.elevators[0].initial_floor", "0"),
            ("building.elevators[0].max_weight_kg", 0), ("building.elevators[0].max_persons", 0),
            ("building.elevators[0].max_persons", 2.5), ("building.elevators[0].door_open_s", -1),
            ("building.elevators[0].door_close_s", -0.1),
            ("building.elevators[0].max_speed_floors_per_s", 0),
            ("building.elevators[0].acceleration_floors_per_s2", -1),
            ("building.elevators[0].boarding_time_s.mean", 0),
            ("building.elevators[0].boarding_time_s.std", -1),
            ("building.elevators[0].boarding_time_s.min", -1),
            ("building.elevators[0].max_weight_kg", False),
        ]
        for path, value in cases:
            cfg = valid()
            parts = path.replace("[0]", ".0").split(".")
            node = cfg
            for part in parts[:-1]:
                node = node[int(part) if part.isdigit() else part]
            node[parts[-1]] = value
            self.assertProblem(cfg, path)

    def test_floors_forms(self):
        for bad in ({"min": 0}, {"min": 0, "max": 10, "step": 1}, {"min": "0", "max": 10},
                    [], [1, 1], [0, "1"], "0-10"):
            cfg = valid()
            cfg["building"]["elevators"][1]["floors"] = bad
            self.assertProblem(cfg, "building.elevators[1].floors")

    def test_section_13_rules(self):
        cfg = valid()
        cfg["building"]["elevators"][1]["id"] = "E1"
        self.assertProblem(cfg, "building.elevators[1].id")  # 1. unique ids
        cfg = valid()
        cfg["building"]["elevators"][1]["floors"] = [0, 5, 11]
        self.assertProblem(cfg, "building.elevators[1].floors")  # 2. subset of the building
        cfg = valid()
        cfg["building"]["elevators"][1]["initial_floor"] = 3
        self.assertProblem(cfg, "building.elevators[1].initial_floor")  # 3. served
        cfg = valid()
        cfg["building"]["floors"] = {"min": 10, "max": 0}
        self.assertProblem(cfg, "building.floors")  # 4. max >= min
        cfg = valid()
        cfg["building"]["elevators"][0]["boarding_time_s"]["min"] = 2.0
        self.assertProblem(cfg, "building.elevators[0].boarding_time_s.min")  # 5. min <= mean
        cfg = valid()
        cfg["building"]["metadata"]["lobby_floor"] = 99
        self.assertProblem(cfg, "building.metadata.lobby_floor")  # 7. lobby is a floor

    def test_every_problem_is_reported_at_once(self):
        cfg = valid()
        del cfg["seed"]
        cfg["building"]["elevators"][0]["max_persons"] = 0
        cfg["building"]["elevators"][1]["initial_floor"] = 3
        self.assertEqual(len(problems(cfg)), 3, problems(cfg))

    def test_load_config_validates(self):
        cfg = valid()
        cfg["building"]["elevators"][0]["max_persons"] = 0
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as f:
                f.write(__import__("json").dumps(cfg))
            with self.assertRaises(ContractError):
                contract_io.load_config(p)


class RequestsTest(unittest.TestCase):
    def read(self, body, cfg=None):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "requests.csv")
            with open(p, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\n" + body)
            return contract_io.read_requests(p, cfg)

    def problems(self, body, cfg=None):
        try:
            self.read(body, cfg)
        except ContractError as e:
            return e.problems
        return []

    def test_valid_list(self):
        self.assertEqual(len(self.read("R1,1.0,0,5\nR2,1.0,5,0\nR3,2.5,6,7\n", valid())), 3)

    def test_each_rule_names_its_line(self):
        cases = [("R2,2.0,0,5\nR1,1.0,0,5\n", "line 3"),       # sorted by time
                 ("R2,1.0,0,5\nR1,1.0,0,5\n", "line 3"),       # then by id
                 ("R1,1.0,0,5\nR1,2.0,0,5\n", "line 3"),       # unique ids
                 ("R1,-1.0,0,5\n", "line 2"),                  # time >= 0
                 ("R1,1.0,4,4\n", "line 2")]                   # src != dst
        for body, line in cases:
            found = self.problems(body)
            self.assertTrue(any(line in p for p in found), (body, found))

    def test_servability_needs_the_config(self):
        body = "R1,1.0,5,9\n"  # E2 serves 0,5,6,7; E1 serves 0-10: fine
        self.assertEqual(self.problems(body, valid()), [])
        cfg = valid()
        cfg["building"]["elevators"][0]["floors"] = [0, 1, 2]
        found = self.problems(body, cfg)
        self.assertTrue(any("line 2" in p for p in found), found)

    def test_all_problems_at_once(self):
        self.assertEqual(len(self.problems("R1,1.0,4,4\nR1,0.5,0,5\n")), 3)


class ValidateCommandTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "elevator", "validate"] + list(args),
                              cwd=ROOT, capture_output=True, text=True)

    def test_valid_files(self):
        with tempfile.TemporaryDirectory() as d:
            req = os.path.join(d, "r.csv")
            with open(req, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,1.0,0,7\n")
            result = self.run_cli("--config", EXAMPLE, "--requests", req)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("valid", result.stdout)

    def test_invalid_files_list_every_problem(self):
        with tempfile.TemporaryDirectory() as d:
            req = os.path.join(d, "r.csv")
            with open(req, "w", newline="") as f:
                f.write("request_id,time_s,src,dst\nR1,1.0,4,4\nR2,0.5,0,99\n")
            result = self.run_cli("--config", EXAMPLE, "--requests", req)
        self.assertEqual(result.returncode, 1)
        self.assertGreaterEqual(len([l for l in result.stderr.splitlines() if "line" in l]), 3)


if __name__ == "__main__":
    unittest.main()
