"""Tests for elevator metrics."""

import csv
import math
import tempfile
from io import StringIO

import unittest

from elevator.metrics import score, score_file


def row(rid: str, t: float, src: int, dst: int, eid: str, event: str, floor: int) -> dict:
    """Build a row dict."""
    return {
        'request_id': rid,
        'time_s': t,
        'src': src,
        'dst': dst,
        'elevator_id': eid,
        'event': event,
        'floor': floor,
    }


class TestMetrics(unittest.TestCase):
    """Tests for score function."""

    def setUp(self) -> None:
        """Set up test data from the worked example."""
        self.rows = [
            row('R1', 0.0, 0, 5, 'E1', 'ASSIGN', 0),
            row('R1', 2.0, 0, 5, 'E1', 'PICKUP', 0),
            row('R1', 12.0, 0, 5, 'E1', 'DROPOFF', 5),
            row('R2', 1.0, 0, 5, 'E1', 'ASSIGN', 0),
            row('R2', 2.0, 0, 5, 'E1', 'PICKUP', 0),
            row('R2', 12.0, 0, 5, 'E1', 'DROPOFF', 5),
            row('R3', 0.0, 3, 9, 'E2', 'ASSIGN', 3),
            row('R3.2', 20.0, 3, 9, 'E2', 'ASSIGN', 3),
            row('R3.2', 25.0, 3, 9, 'E2', 'PICKUP', 3),
            row('R3.2', 40.0, 3, 9, 'E2', 'DROPOFF', 9),
        ]

    def test_worked_example(self) -> None:
        """Test with the worked example."""
        result = score(self.rows)
        self.assertEqual(result['requested'], 3)
        self.assertEqual(result['served'], 3)
        self.assertAlmostEqual(result['journey_mean'], 21.0)
        self.assertAlmostEqual(result['journey_p90'], 40.0)
        self.assertAlmostEqual(result['journey_max'], 40.0)
        self.assertAlmostEqual(result['wait_mean'], 28 / 3)
        self.assertAlmostEqual(result['wait_max'], 25.0)
        self.assertAlmostEqual(result['transit_mean'], 35 / 3)
        self.assertEqual(result['re_requests'], 1)
        self.assertEqual(result['stops'], {'E1': 2, 'E2': 2})

    def test_unserved_passenger(self) -> None:
        """A passenger with only an ASSIGN row counts as requested but not served."""
        rows = [row('R1', 0.0, 0, 5, 'E1', 'ASSIGN', 0)]
        result = score(rows)
        self.assertEqual(result['requested'], 1)
        self.assertEqual(result['served'], 0)
        self.assertIsNone(result['journey_mean'])
        self.assertIsNone(result['journey_p90'])
        self.assertIsNone(result['journey_max'])
        self.assertIsNone(result['wait_mean'])
        self.assertIsNone(result['wait_max'])
        self.assertIsNone(result['transit_mean'])

    def test_empty_rows(self) -> None:
        """Empty rows give requested = 0, served = 0, and None for time metrics."""
        result = score([])
        self.assertEqual(result['requested'], 0)
        self.assertEqual(result['served'], 0)
        self.assertIsNone(result['journey_mean'])
        self.assertIsNone(result['journey_p90'])
        self.assertIsNone(result['journey_max'])
        self.assertIsNone(result['wait_mean'])
        self.assertIsNone(result['wait_max'])
        self.assertIsNone(result['transit_mean'])

    def test_score_file(self) -> None:
        """score_file on a CSV written in a TemporaryDirectory gives the same result as score."""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = f'{tmpdir}/output.csv'
            with open(csv_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['request_id', 'time_s', 'src', 'dst', 'elevator_id', 'event', 'floor'])
                for row in self.rows:
                    writer.writerow([
                        row['request_id'],
                        row['time_s'],
                        row['src'],
                        row['dst'],
                        row['elevator_id'],
                        row['event'],
                        row['floor'],
                    ])

            result_file = score_file(csv_path)
            result_score = score(self.rows)
            self.assertEqual(result_file, result_score)

    def test_p90_with_10_journeys(self) -> None:
        """p90 with 10 journeys valued 1 through 10 is 9."""
        rows = []
        for i in range(1, 11):
            # Create a simple journey with earliest_assign=0 and dropoff at t=i
            rows.append(row(f'R{i}', 0.0, 0, 5, 'E1', 'ASSIGN', 0))
            rows.append(row(f'R{i}', i, 0, 5, 'E1', 'DROPOFF', 5))

        result = score(rows)
        self.assertEqual(result['journey_p90'], 9)


class StopCountTest(unittest.TestCase):
    def test_returning_to_a_floor_is_a_new_stop(self):
        from elevator.metrics import score
        def r(rid, t, src, dst, eid, event, floor):
            return {"request_id": rid, "time_s": t, "src": src, "dst": dst,
                    "elevator_id": eid, "event": event, "floor": floor}
        rows = [r("R1", 0.0, 0, 5, "E1", "ASSIGN", 0), r("R1", 2.0, 0, 5, "E1", "PICKUP", 0),
                r("R1", 10.0, 0, 5, "E1", "DROPOFF", 5),
                r("R2", 0.0, 0, 5, "E1", "ASSIGN", 0), r("R2", 30.0, 0, 5, "E1", "PICKUP", 0),
                r("R2", 40.0, 0, 5, "E1", "DROPOFF", 5)]
        self.assertEqual(score(rows)["stops"], {"E1": 4})


if __name__ == '__main__':
    unittest.main()
