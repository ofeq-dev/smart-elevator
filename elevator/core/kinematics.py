"""Car motion under the class contract's model (contract section 7).

Constant acceleration ``a`` up to the top speed ``v``, cruise, then a constant
deceleration equal to ``a``. Units are floors, floors/s and floors/s^2.

MicroPython-compatible: only ``math`` is imported.
"""

import math


def travel_time(d, v, a):
    """Seconds to travel ``d`` floors from rest to rest."""
    d = abs(d)
    if d == 0:
        return 0.0
    if d >= v * v / a:  # reaches top speed: trapezoid profile
        return d / v + v / a
    return 2.0 * math.sqrt(d / a)  # triangle profile


def decel_start(d, v, a):
    """Seconds after departure at which a trip of ``d`` floors starts braking.

    Two trips that leave the same floor at the same moment follow the same
    profile until the shorter one starts braking, so a moving car can still stop
    at floor ``f`` exactly when ``now <= t0 + decel_start(|f - f0|)``.
    """
    d = abs(d)
    if d == 0:
        return 0.0
    if d >= v * v / a:
        return d / v
    return math.sqrt(d / a)


def distance_at(d, v, a, tau):
    """Floors covered ``tau`` seconds into a rest-to-rest trip of ``d`` floors."""
    d = abs(d)
    total = travel_time(d, v, a)
    if tau <= 0:
        return 0.0
    if tau >= total:
        return d
    if d >= v * v / a:
        ta = v / a
        if tau < ta:
            return 0.5 * a * tau * tau
        if tau < total - ta:
            return 0.5 * v * ta + v * (tau - ta)
    else:
        if tau < total / 2.0:
            return 0.5 * a * tau * tau
    rest = total - tau
    return d - 0.5 * a * rest * rest
