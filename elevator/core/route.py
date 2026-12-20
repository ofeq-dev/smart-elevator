"""Stop plans: where a car will stop, who boards and alights, and when.

The simulator (which moves the cars) and the allocators (which predict them)
share this module, so both build a car's stop order with the same rule.

The rule is collective control (LOOK). A car keeps its direction while it has
stops ahead, a passenger boards on a pass in their own direction, and a
passenger never rides away from their destination.

MicroPython-compatible: only ``kinematics`` (and through it ``math``) is used.
"""

from . import kinematics

INF = float("inf")


class Stop:
    """One planned stop: the floor, who boards (``pick``), who alights (``drop``)."""

    def __init__(self, floor, pick=None, drop=None):
        self.floor = floor
        self.pick = pick if pick is not None else []
        self.drop = drop if drop is not None else []

    def copy(self):
        return Stop(self.floor, list(self.pick), list(self.drop))

    def __repr__(self):
        return "Stop(%r, pick=%r, drop=%r)" % (self.floor, self.pick, self.drop)


class Anchor:
    """Where a car is now, as far as planning is concerned.

    floor     -- current position in floors (a float while moving)
    ready     -- when the car can next depart (now, or when its doors finish closing)
    direction -- +1, -1 or 0 (idle)
    reach     -- while moving: the first floor (in ``direction``) where it can still stop
    leg       -- while moving: (from_floor, departure_time) of the current trip; None
                 when unknown (an allocator then assumes the car starts from ``floor``)
    active    -- the car is at ``plan[0]`` serving it (doors opening, open or closing)
    mergeable -- passengers may still join the active stop (doors not closing)
    open_time -- when the active stop's doors opened (or will open)
    done      -- transfers already counted in ``ready`` for the active stop
    load      -- passengers on board now
    cruising  -- moving, but ``leg`` unknown: assume top speed at ``floor``
    """

    def __init__(self, floor, ready, direction=0, reach=None, leg=None,
                 active=False, mergeable=False, open_time=None, done=0, load=0,
                 cruising=False):
        self.floor = floor
        self.ready = ready
        self.direction = direction
        self.reach = reach
        self.leg = leg
        self.active = active
        self.mergeable = mergeable
        self.open_time = open_time
        self.done = done
        self.load = load
        self.cruising = cruising


class Timing:
    """Per-car constants used for prediction (the contract's Elevator fields)."""

    def __init__(self, speed, accel, door_open, door_close, transfer, capacity):
        self.speed = speed
        self.accel = accel
        self.door_open = door_open
        self.door_close = door_close
        self.transfer = transfer  # seconds per passenger entering or leaving
        self.capacity = capacity

    def travel(self, d):
        return kinematics.travel_time(d, self.speed, self.accel)


def copy_plan(plan):
    return [s.copy() for s in plan]


def _sign(x):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0


def _reachable(anchor, floor):
    if anchor.reach is None:
        return True
    return (floor - anchor.reach) * anchor.direction >= 0


def insert(plan, anchor, pid, src, dst, trips):
    """Return a new plan with passenger ``pid`` (``src`` -> ``dst``) added.

    ``trips`` maps every passenger id in ``plan`` to its ``(src, dst)``; it is
    needed to keep opposite-direction boarders off an extended sweep.
    ``plan`` itself is not modified.
    """
    plan = copy_plan(plan)
    u = 1 if dst > src else -1
    pi = _place_pickup(plan, anchor, pid, src, u)
    _place_dropoff(plan, pi, pid, dst, u, trips)
    return plan


def _place_pickup(plan, anchor, pid, src, u):
    n = len(plan)
    prev = anchor.floor
    for i in range(n):
        stop = plan[i]
        locked = i == 0 and anchor.active and not anchor.mergeable
        if stop.floor == src and not locked:
            nxt = plan[i + 1].floor if i + 1 < n else None
            if nxt is None or (nxt - src) * u > 0:
                stop.pick.append(pid)
                return i
        if ((stop.floor - prev) * u > 0 and (src - prev) * u > 0
                and (stop.floor - src) * u > 0):
            if i > 0 or _reachable(anchor, src):
                plan.insert(i, Stop(src, [pid], []))
                return i
        prev = stop.floor
    plan.append(Stop(src, [pid], []))
    return n


def _place_dropoff(plan, j, pid, dst, u, trips):
    while True:
        cur = plan[j].floor
        if j + 1 >= len(plan):
            plan.append(Stop(dst, [], [pid]))
            return
        nxt = plan[j + 1]
        if (nxt.floor - cur) * u > 0:  # still sweeping in our direction
            if nxt.floor == dst:
                nxt.drop.append(pid)
                return
            if (dst - cur) * u > 0 and (nxt.floor - dst) * u > 0:
                plan.insert(j + 1, Stop(dst, [], [pid]))
                return
            j += 1
            continue
        # The sweep turns at stop j: extend it to dst. Anyone boarding at j in
        # the other direction waits for the car to come back (a new stop at the
        # same floor right after dst).
        stop = plan[j]
        stay = []
        later = []
        for p in stop.pick:
            if p == pid:
                stay.append(p)
                continue
            s, d = trips[p]
            if (d - s) * u > 0:
                stay.append(p)
            else:
                later.append(p)
        stop.pick = stay
        if later:
            plan.insert(j + 1, Stop(cur, later, []))
        plan.insert(j + 1, Stop(dst, [], [pid]))
        return


class Prediction:
    """Predicted times for a plan. Times are door-opening moments (contract section 12)."""

    def __init__(self):
        self.pick = {}       # pid -> doors open at src
        self.drop = {}       # pid -> doors open at dst
        self.opens = []      # door-open time of each stop, in plan order
        self.max_load = 0    # largest number on board between stops


def predict(plan, anchor, timing):
    """Walk ``plan`` from ``anchor`` and predict every stop's door-opening time."""
    out = Prediction()
    t = anchor.ready
    pos = anchor.floor
    load = anchor.load
    out.max_load = load
    for i in range(len(plan)):
        stop = plan[i]
        moves = len(stop.pick) + len(stop.drop)
        if i == 0 and anchor.active:
            opened = anchor.open_time if anchor.open_time is not None else t
            depart = t + timing.transfer * max(0, moves - anchor.done)
        else:
            if i == 0 and anchor.leg is not None:
                f0, t0 = anchor.leg
                arrive = t0 + timing.travel(stop.floor - f0)
            elif i == 0 and anchor.cruising:
                arrive = t + abs(stop.floor - pos) / timing.speed + timing.speed / (2.0 * timing.accel)
            else:
                arrive = t + timing.travel(stop.floor - pos)
            opened = arrive + timing.door_open
            depart = opened + timing.transfer * moves + timing.door_close
        out.opens.append(opened)
        for p in stop.drop:
            out.drop[p] = opened
        for p in stop.pick:
            out.pick[p] = opened
        load = load - len(stop.drop) + len(stop.pick)
        if load > out.max_load:
            out.max_load = load
        t = depart
        pos = stop.floor
    return out


def direction_of(plan, anchor):
    """Direction the car is heading in (for state reports and planning)."""
    if anchor.direction:
        return anchor.direction
    for s in plan:
        d = _sign(s.floor - anchor.floor)
        if d:
            return d
    return 0
