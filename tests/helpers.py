"""Small contract configs and requests for tests."""


def elevator(eid="E1", floors=None, initial_floor=0, speed=1.0, accel=1.0,
             door_open=2.0, door_close=2.0, boarding=(1.0, 0.0, 0.5),
             max_persons=10, max_weight_kg=1000):
    mean, std, low = boarding
    return {
        "id": eid,
        "floors": floors if floors is not None else {"min": 0, "max": 10},
        "initial_floor": initial_floor,
        "max_weight_kg": max_weight_kg,
        "max_persons": max_persons,
        "door_open_s": door_open,
        "door_close_s": door_close,
        "max_speed_floors_per_s": speed,
        "acceleration_floors_per_s2": accel,
        "boarding_time_s": {"mean": mean, "std": std, "min": low},
    }


def config(*elevators, seed=1, floors=None):
    return {
        "seed": seed,
        "building": {
            "name": "Test",
            "floors": floors if floors is not None else {"min": 0, "max": 10},
            "elevators": list(elevators) or [elevator()],
        },
    }


def request(rid, time_s, src, dst):
    return {"request_id": rid, "time_s": time_s, "src": src, "dst": dst}


def events(rows, rid):
    """{event: (time_s, floor, elevator_id)} for one request."""
    return {r["event"]: (round(r["time_s"], 6), r["floor"], r["elevator_id"])
            for r in rows if r["request_id"] == rid}
