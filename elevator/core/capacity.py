"""Elevator Capacity: the contract limits persons and weight, but gives Passengers no mass."""

PASSENGER_MASS_KG = 75  # EN 81-20 design mass per person


def capacity(spec):
    """Most Passengers an Elevator carries: min(max_persons, max_weight_kg / 75), at least 1."""
    by_weight = int(spec["max_weight_kg"] // PASSENGER_MASS_KG)
    return max(1, min(spec["max_persons"], by_weight))
