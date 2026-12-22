"""Collective control: the order in which an Elevator serves its Passengers.

Shared by the simulator and the Allocators, so both predict the same Plan (ADR 0005).
"""


class Stop:
    """One planned Stop: who boards and who leaves at a floor, and the direction of travel
    on arrival and on departure (+1 up, -1 down)."""

    def __init__(self, floor, arrive_dir):
        self.floor = floor
        self.pick = []
        self.drop = []
        self.arrive_dir = arrive_dir
        self.leave_dir = arrive_dir

    def __repr__(self):
        return "Stop(%d, pick=%r, drop=%r)" % (self.floor, self.pick, self.drop)


def _sign(x):
    return (x > 0) - (x < 0)


def plan_stops(pos, direction, onboard, waiting):
    """The ordered Stops that serve everyone, by Collective control.

    pos: the nearest floor the Elevator can still stop at; direction: +1, -1 or 0 (free).
    onboard: list of (pid, dst). waiting: list of (pid, src, dst), in assignment order.
    The Elevator serves the nearest Stop ahead (a drop-off, or a pick-up going its way),
    keeps its direction while anything remains ahead, and turns at the farthest point,
    collecting opposite-direction Passengers there.
    """
    riding = [(pid, dst) for pid, dst in onboard]
    queue = [(pid, src, dst) for pid, src, dst in waiting]
    stops = []
    d = direction
    for _ in range(4 * (len(riding) + len(queue)) + 4):
        if not riding and not queue:
            break
        if d == 0:
            d = _free_direction(pos, riding, queue)

        def ahead(f):
            return (f - pos) * d >= 0

        cands = [dst for _, dst in riding if ahead(dst)]
        cands += [src for _, src, dst in queue if ahead(src) and _sign(dst - src) == d]
        if cands:
            f = min(cands, key=lambda x: abs(x - pos))
            stop = _stop_at(stops, f, d)
            for item in [x for x in riding if x[1] == f]:
                riding.remove(item)
                stop.drop.append(item[0])
            for item in [x for x in queue if x[1] == f and _sign(x[2] - x[1]) == d]:
                queue.remove(item)
                stop.pick.append(item[0])
                riding.append((item[0], item[2]))
            pos = f
            continue
        turns = [src for _, src, _ in queue if ahead(src)]
        if turns:
            f = max(turns, key=lambda x: abs(x - pos))
            stop = _stop_at(stops, f, d)
            _turn(stop, f, d, queue, riding)
            d = -d
            pos = f
            continue
        d = -d
    if riding or queue:
        raise RuntimeError("collective control failed to plan %r %r" % (riding, queue))
    return stops


def _free_direction(pos, riding, queue):
    floors = [dst for _, dst in riding] + [src for _, src, _ in queue]
    f = min(floors, key=lambda x: (abs(x - pos), x < pos))
    if f != pos:
        return _sign(f - pos)
    for _, src, dst in queue:
        if src == pos:
            return _sign(dst - src)
    return 1


def _stop_at(stops, f, d):
    # A turn at the floor just served is the same door opening.
    if stops and stops[-1].floor == f:
        return stops[-1]
    stop = Stop(f, d)
    stops.append(stop)
    return stop


def _turn(stop, f, d, queue, riding):
    """Turn at f: Passengers waiting there to go the other way board now."""
    for item in [x for x in queue if x[1] == f and _sign(x[2] - x[1]) == -d]:
        queue.remove(item)
        stop.pick.append(item[0])
        riding.append((item[0], item[2]))
    stop.leave_dir = -d
