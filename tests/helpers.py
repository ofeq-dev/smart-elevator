import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def example_config():
    with open(os.path.join(ROOT, "contract", "example.config.json"), encoding="utf-8") as f:
        return json.load(f)


def office_config():
    with open(os.path.join(ROOT, "scenarios", "office.config.json"), encoding="utf-8") as f:
        return json.load(f)


def one_car(**over):
    """A small building with one car whose numbers are easy to check by hand."""
    car = {"id": "A", "floors": {"min": 0, "max": 9}, "initial_floor": 0,
           "max_weight_kg": 1000, "max_persons": 10, "door_open_s": 2.0, "door_close_s": 3.0,
           "max_speed_floors_per_s": 1.0, "acceleration_floors_per_s2": 0.5,
           "boarding_time_s": {"mean": 1.0, "std": 0.0, "min": 1.0}}
    car.update(over)
    return {"seed": 1, "building": {"name": "Test", "floors": {"min": 0, "max": 9},
                                    "metadata": {"lobby_floor": 0, "occupants": 90},
                                    "elevators": [car]}}


def with_cars(config, n):
    c = copy.deepcopy(config)
    base = c["building"]["elevators"][0]
    c["building"]["elevators"] = []
    for i in range(n):
        e = copy.deepcopy(base)
        e["id"] = "E%d" % (i + 1)
        c["building"]["elevators"].append(e)
    return c


def req(rid, t, src, dst):
    return {"request_id": rid, "time_s": t, "src": src, "dst": dst}
