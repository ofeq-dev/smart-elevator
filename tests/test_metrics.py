import unittest

from elevator import metrics


def row(rid, t, ev):
    return {"request_id": rid, "time_s": t, "src": 0, "dst": 5, "elevator_id": "E1", "event": ev, "floor": 0}


class Metrics(unittest.TestCase):
    def test_contract_definitions(self):
        rows = [row("R1", 0, "ASSIGN"), row("R1", 4, "PICKUP"), row("R1", 10, "DROPOFF"),
                row("R2", 2, "ASSIGN"), row("R2", 3, "PICKUP"), row("R2", 23, "DROPOFF"),
                row("R3", 5, "ASSIGN")]  # never picked up
        per = metrics.per_request(rows)
        self.assertEqual(per["R1"], {"wait": 4, "ride": 6, "total": 10})
        s = metrics.summarize(rows)
        self.assertEqual((s["requests"], s["served"]), (3, 2))
        self.assertEqual(s["mean_total"], 15.5)
        self.assertEqual(s["max_total"], 21)
        self.assertEqual(s["sum_total"], 31)


if __name__ == "__main__":
    unittest.main()
