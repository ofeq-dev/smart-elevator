import copy
import os
import tempfile
import unittest

from elevator import contract_io as io
from tests.helpers import example_config, office_config, one_car


class Config(unittest.TestCase):
    def test_class_example_is_valid(self):
        io.validate_config(example_config())
        io.validate_config(office_config())

    def problems(self, cfg):
        with self.assertRaises(io.ContractError) as cm:
            io.validate_config(cfg)
        return " | ".join(cm.exception.problems)

    def test_extra_key_rejected(self):
        c = example_config()
        c["building"]["elevators"][0]["colour"] = "red"
        self.assertIn("unknown key 'colour'", self.problems(c))

    def test_missing_key_rejected(self):
        c = example_config()
        del c["building"]["elevators"][0]["door_open_s"]
        self.assertIn("missing required key 'door_open_s'", self.problems(c))

    def test_section_13_rules(self):
        c = example_config()
        c["building"]["elevators"][1]["id"] = "E1"
        self.assertIn("duplicate elevator id", self.problems(c))
        c = example_config()
        c["building"]["elevators"][0]["floors"] = {"min": -5, "max": 3}
        self.assertIn("not a subset", self.problems(c))
        c = example_config()
        c["building"]["elevators"][1]["initial_floor"] = 5  # E2 skips 1..9
        self.assertIn("initial_floor", self.problems(c))
        c = example_config()
        c["building"]["floors"] = {"min": 5, "max": 1}
        self.assertIn("max must be >= min", self.problems(c))
        c = example_config()
        c["building"]["elevators"][0]["boarding_time_s"]["min"] = 9
        self.assertIn("min must be <= mean", self.problems(c))
        c = example_config()
        c["building"]["metadata"]["lobby_floor"] = 99
        self.assertIn("lobby_floor", self.problems(c))

    def test_bool_is_not_a_number(self):
        c = one_car(max_persons=True)
        self.assertIn("max_persons", self.problems(c))


class Csv(unittest.TestCase):
    def test_requests_roundtrip_and_rules(self):
        reqs = [{"request_id": "R1", "time_s": 1.5, "src": 0, "dst": 7},
                {"request_id": "R2", "time_s": 2.0, "src": 12, "dst": 0}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "requests.csv")
            io.write_requests(path, reqs)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.readline().strip(), "request_id,time_s,src,dst")
            self.assertEqual(io.read_requests(path, example_config()), reqs)

    def test_request_rules(self):
        cfg = example_config()
        with self.assertRaises(io.ContractError):
            io.validate_requests([{"request_id": "R1", "time_s": 0, "src": 3, "dst": 3}])
        with self.assertRaises(io.ContractError):  # unsorted
            io.validate_requests([{"request_id": "R2", "time_s": 5, "src": 0, "dst": 3},
                                  {"request_id": "R1", "time_s": 1, "src": 0, "dst": 3}])
        with self.assertRaises(io.ContractError):  # no elevator stops at floor 21
            io.validate_requests([{"request_id": "R1", "time_s": 0, "src": 0, "dst": 21}], cfg)

    def test_bad_header(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "requests.csv")
            with open(path, "w", encoding="utf-8") as f:
                f.write("id,time,src,dst\nR1,0,0,1\n")
            with self.assertRaises(io.ContractError):
                io.read_requests(path)

    def test_output_roundtrip(self):
        rows = [{"request_id": "R1", "time_s": 3.1, "src": 0, "dst": 7, "elevator_id": "E1",
                 "event": "ASSIGN", "floor": 0}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "output.csv")
            io.write_output(path, rows)
            self.assertEqual(io.read_output(path), rows)



class ContractFilesUnchanged(unittest.TestCase):
    def test_hashes(self):
        import hashlib
        from tests.helpers import ROOT
        expected = {
            "CONTRACT.md": "a192df9dd574933c2a4f8d391a2a308b2bf651c3b3c6c068a1adcb9fa049b032",
            "elevator-contract.schema.json": "dcfcb966a7784300711834fbc1f7e0325eb0684807afea148a925087cea6710e",
            "example.config.json": "8ced70378c1b84b0aa1554b5a36b7f3674540346c6fd451bef360bd4ca404a8a",
        }
        for name, h in expected.items():
            with open(os.path.join(ROOT, "contract", name), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), h, name)


if __name__ == "__main__":
    unittest.main()
