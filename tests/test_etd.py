"""ETD (Smith & Peters 2002): the new Passenger's predicted Journey time plus the Delay to
others, through the contract interface. Elevators: v = 1, a = 1, doors 2 s each way, mean
boarding 1 s, floors 0-10."""
import unittest

from elevator.core.allocators import EtaAllocator, EtdAllocator
from elevator.simulator import simulate
from tests.helpers import config, elevator, events, request
from tests.test_allocators import ask, state


class FredTest(unittest.TestCase):
    """The paper's worked example (section 3.3), rebuilt in contract terms. Fred calls from
    7 to 2. Car 1 is at 8 with its doors open, letting Anna out. Car 2 has just passed 10
    going down with Simon, who rides to 6. Car 3 has just passed 9 going down with a group
    of 8 riding to 1. Car 3 is closest; picking Fred up delays all 8 by two extra Stops."""

    def setUp(self):
        self.cfg = config(elevator("C1", initial_floor=8), elevator("C2", initial_floor=10),
                          elevator("C3", initial_floor=9))
        self.states = [state("C1", 0.0, 8, [8], persons=1),
                       state("C2", 0.0, 10, [6], persons=1),
                       state("C3", 0.0, 9, [1], persons=8)]
        self.fred = request("Fred", 0.0, 7, 2)

    def test_eta_sends_the_closest_car(self):
        self.assertEqual(ask(EtaAllocator(), self.cfg, self.states, self.fred), "C3")

    def test_etd_sends_the_car_that_delays_nobody(self):
        self.assertEqual(ask(EtdAllocator(), self.cfg, self.states, self.fred), "C1")


class GroupingTest(unittest.TestCase):
    def test_passengers_for_the_same_floor_share_an_elevator(self):
        # Two idle Elevators at the lobby; calls alternate between floors 8 and 3. No grouping
        # code exists: a second destination on a car would delay its first Passenger.
        cfg = config(elevator("E1"), elevator("E2"))
        reqs = [request("R1", 0.0, 0, 8), request("R2", 0.5, 0, 3),
                request("R3", 1.0, 0, 8), request("R4", 1.5, 0, 3)]
        rows = simulate(cfg, reqs, EtdAllocator()).rows
        car = {r: events(rows, r)["ASSIGN"][2] for r in ("R1", "R2", "R3", "R4")}
        self.assertEqual(car["R1"], car["R3"])
        self.assertEqual(car["R2"], car["R4"])
        self.assertNotEqual(car["R1"], car["R2"])


class CapacityPenaltyTest(unittest.TestCase):
    def setUp(self):
        self.cfg = config(elevator("E1", initial_floor=2, max_persons=1),
                          elevator("E2", initial_floor=8, max_persons=1))
        self.req = request("R1", 0.0, 5, 9)

    def test_avoids_an_elevator_that_would_be_over_capacity(self):
        # E1 has just passed 2 going up to 9 and is full (Capacity 1). Without the penalty it
        # would cost 5 + 10 + 6 = 21. E2 has just passed 8 going up to 10 (empty): it must
        # turn at 10 first, costing 15 + 10 = 25.
        states = [state("E1", 0.0, 2, [9], persons=1), state("E2", 0.0, 8, [10], persons=0)]
        self.assertEqual(ask(EtdAllocator(), self.cfg, states, self.req), "E2")

    def test_still_answers_when_every_elevator_would_be_over_capacity(self):
        states = [state("E1", 0.0, 2, [9], persons=1), state("E2", 0.0, 8, [10], persons=1)]
        self.assertIn(ask(EtdAllocator(), self.cfg, states, self.req), ("E1", "E2"))


class WeightsTest(unittest.TestCase):
    """With α = 2 (the 'pain index'), waiting costs double, so a quick Pick-up followed by a
    slow ride can win over a slow Pick-up followed by a quick ride."""

    def setUp(self):
        # E1 has just passed 8 going down with a rider to 0: Pick-up at 5 by 5 s, ride 11 s,
        # and its rider is delayed 6 s. Cost 5α + 11 + 6.
        # E2 is idle at 10: Pick-up by 8 s, ride 11 s, nobody delayed. Cost 8α + 11.
        self.cfg = config(elevator("E1", initial_floor=8), elevator("E2", initial_floor=10))
        self.states = [state("E1", 0.0, 8, [0], persons=1), state("E2", 0.0, 10, [])]
        self.req = request("R1", 0.0, 5, 0)

    def test_default_weights_prefer_the_shorter_journey(self):
        self.assertEqual(ask(EtdAllocator(), self.cfg, self.states, self.req), "E2")

    def test_wait_weight_prefers_the_earlier_pickup(self):
        self.assertEqual(ask(EtdAllocator(wait_weight=3.0), self.cfg, self.states, self.req),
                         "E1")


if __name__ == "__main__":
    unittest.main()
