"""The contract's Floors value: a {min, max} range or an explicit list."""


def served_floors(floors):
    """The set of floors a contract Floors value names."""
    if isinstance(floors, dict):
        return set(range(floors["min"], floors["max"] + 1))
    return set(floors)
