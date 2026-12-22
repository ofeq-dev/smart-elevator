"""The contract's motion model: constant acceleration to top speed, cruise, then equal braking.

Units are floors, floors/s and floors/s^2.
"""
import math


def travel_time(d, v, a):
    """Rest-to-rest time for a trip of d floors."""
    d = abs(d)
    if d == 0:
        return 0.0
    if d >= v * v / a:
        return d / v + v / a
    return 2.0 * math.sqrt(d / a)


def distance_at(d, v, a, tau):
    """Floors covered tau seconds into a rest-to-rest trip of d floors."""
    d = abs(d)
    total = travel_time(d, v, a)
    if tau <= 0:
        return 0.0
    if tau >= total:
        return float(d)
    if d >= v * v / a:
        ramp = v / a
        if tau < ramp:
            return 0.5 * a * tau * tau
        if tau <= total - ramp:
            return v * tau - v * v / (2.0 * a)
    elif tau < total / 2.0:
        return 0.5 * a * tau * tau
    left = total - tau
    return d - 0.5 * a * left * left


def decel_start(d, v, a):
    """When a rest-to-rest trip of d floors starts braking (seconds after it starts)."""
    d = abs(d)
    if d == 0:
        return 0.0
    if d >= v * v / a:
        return d / v
    return math.sqrt(d / a)
