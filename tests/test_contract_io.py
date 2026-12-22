"""Reading and writing the class contract's files."""
import os
import tempfile
import unittest

from elevator import contract_io

HERE = os.path.dirname(__file__)
EXAMPLE_CONFIG = os.path.join(HERE, "..", "contract", "example.config.json")


class ContractIoTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def path(self, name, text=None):
        p = os.path.join(self.dir.name, name)
        if text is not None:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        return p

    def test_loads_the_contract_example_config(self):
        cfg = contract_io.load_config(EXAMPLE_CONFIG)
        self.assertEqual(cfg["seed"], 42)
        self.assertEqual([e["id"] for e in cfg["building"]["elevators"]], ["E1", "E2"])

    def test_reads_requests_with_typed_fields(self):
        p = self.path("requests.csv", "request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,0,12\n")
        self.assertEqual(contract_io.read_requests(p), [
            {"request_id": "R1", "time_s": 3.1, "src": 0, "dst": 7},
            {"request_id": "R2", "time_s": 9.85, "src": 0, "dst": 12},
        ])

    def test_rejects_a_requests_file_with_the_wrong_header(self):
        p = self.path("requests.csv", "id,time,src,dst\nR1,3.10,0,7\n")
        with self.assertRaises(contract_io.ContractError):
            contract_io.read_requests(p)

    def test_requests_round_trip(self):
        reqs = [{"request_id": "R1", "time_s": 3.1, "src": 0, "dst": 7},
                {"request_id": "R2", "time_s": 9.85, "src": 0, "dst": 12}]
        p = self.path("requests.csv")
        contract_io.write_requests(p, reqs)
        with open(p, "rb") as f:
            self.assertEqual(f.read(), b"request_id,time_s,src,dst\nR1,3.10,0,7\nR2,9.85,0,12\n")
        self.assertEqual(contract_io.read_requests(p), reqs)

    def test_output_is_written_exactly_in_contract_form(self):
        rows = [
            {"request_id": "R1", "time_s": 3.1, "src": 0, "dst": 7, "elevator_id": "E1",
             "event": "ASSIGN", "floor": 0},
            {"request_id": "R1", "time_s": 22.2249, "src": 0, "dst": 7, "elevator_id": "E1",
             "event": "DROPOFF", "floor": 7},
        ]
        p = self.path("output.csv")
        contract_io.write_output(p, rows)
        with open(p, "rb") as f:
            self.assertEqual(f.read(), b"request_id,time_s,src,dst,elevator_id,event,floor\n"
                                       b"R1,3.10,0,7,E1,ASSIGN,0\n"
                                       b"R1,22.22,0,7,E1,DROPOFF,7\n")


if __name__ == "__main__":
    unittest.main()
