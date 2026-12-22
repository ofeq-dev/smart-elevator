"""Allocation methods by name, for the CLI and the benchmark."""
from elevator.core.allocators import EtaAllocator, EtdAllocator, NearestAllocator

METHODS = {"nearest": NearestAllocator, "eta": EtaAllocator, "etd": EtdAllocator}


def make_allocator(name, wait_weight=1.0, ride_weight=1.0):
    if name not in METHODS:
        raise SystemExit("unknown method %r; choose from %s" % (name, ", ".join(METHODS)))
    if name == "etd":
        return EtdAllocator(wait_weight=wait_weight, ride_weight=ride_weight)
    return METHODS[name]()


def parse_method(spec):
    """'etd' or 'etd:2' (ETD with wait weight 2) -> (display name, allocator)."""
    name, _, alpha = spec.partition(":")
    if alpha:
        if name != "etd":
            raise SystemExit("only etd takes a wait weight: %r" % spec)
        return "etd α=%s" % alpha, make_allocator("etd", float(alpha))
    return name, make_allocator(name)
