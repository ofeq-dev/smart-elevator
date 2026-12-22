"""Elevator metrics scoring."""

import csv
import math
from typing import Any


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Score elevator output rows and return metrics."""
    if not rows:
        return {
            'requested': 0,
            'served': 0,
            'journey_mean': None,
            'journey_p90': None,
            'journey_max': None,
            'wait_mean': None,
            'wait_max': None,
            'transit_mean': None,
            're_requests': 0,
            'stops': {},
        }

    passengers: dict[str, dict] = {}
    all_elevators: set[str] = set()

    for row in rows:
        request_id = row['request_id']
        time_s = row['time_s']
        elevator_id = row['elevator_id']
        event = row['event']
        floor = row['floor']
        passenger_id = request_id.split('.', 1)[0]

        if passenger_id not in passengers:
            passengers[passenger_id] = {
                'earliest_assign': None,
                'pickup_time': None,
                'dropoff_time': None,
            }

        p = passengers[passenger_id]
        all_elevators.add(elevator_id)

        if event == 'ASSIGN':
            if p['earliest_assign'] is None or time_s < p['earliest_assign']:
                p['earliest_assign'] = time_s
        elif event == 'PICKUP':
            if p['pickup_time'] is None or time_s < p['pickup_time']:
                p['pickup_time'] = time_s
        elif event == 'DROPOFF':
            if p['dropoff_time'] is None or time_s < p['dropoff_time']:
                p['dropoff_time'] = time_s

    requested = len(passengers)
    served = sum(1 for p in passengers.values() if p['dropoff_time'] is not None)
    re_requests = sum(1 for row in rows if row['event'] == 'ASSIGN') - requested

    elevator_stops: dict[str, set[tuple]] = {eid: set() for eid in all_elevators}
    for row in rows:
        if row['event'] in ('PICKUP', 'DROPOFF'):
            elevator_stops[row['elevator_id']].add((row['elevator_id'], row['floor']))

    stops = {eid: len(stops_set) for eid, stops_set in elevator_stops.items()}

    journeys: list[float] = []
    waits: list[float] = []
    transits: list[float] = []

    for p in passengers.values():
        if p['dropoff_time'] is None:
            continue

        earliest_assign = p['earliest_assign']
        pickup_time = p['pickup_time']
        dropoff_time = p['dropoff_time']

        journey = dropoff_time - earliest_assign
        journeys.append(journey)

        if pickup_time is not None:
            wait = pickup_time - earliest_assign
            waits.append(wait)
            transit = dropoff_time - pickup_time
            transits.append(transit)

    if not journeys:
        return {
            'requested': requested,
            'served': served,
            'journey_mean': None,
            'journey_p90': None,
            'journey_max': None,
            'wait_mean': None,
            'wait_max': None,
            'transit_mean': None,
            're_requests': re_requests,
            'stops': stops,
        }

    journeys_sorted = sorted(journeys)
    n = len(journeys)
    p90_idx = math.ceil(0.9 * n) - 1

    if not waits:
        wait_mean = None
        wait_max = None
        transit_mean = None
    else:
        wait_mean = sum(waits) / len(waits)
        wait_max = max(waits)
        transit_mean = sum(transits) / len(transits)

    return {
        'requested': requested,
        'served': served,
        'journey_mean': sum(journeys) / n,
        'journey_p90': journeys_sorted[p90_idx],
        'journey_max': max(journeys),
        'wait_mean': wait_mean,
        'wait_max': wait_max,
        'transit_mean': transit_mean,
        're_requests': re_requests,
        'stops': stops,
    }


def score_file(path: str) -> dict[str, Any]:
    """Read a CSV file and return metrics."""
    rows = []
    with open(path, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append({
                'request_id': row['request_id'],
                'time_s': float(row['time_s']),
                'src': int(row['src']),
                'dst': int(row['dst']),
                'elevator_id': row['elevator_id'],
                'event': row['event'],
                'floor': int(row['floor']),
            })
    return score(rows)
