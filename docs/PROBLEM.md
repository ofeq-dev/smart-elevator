# The allocation problem (brief item 2)

When a **Passenger** makes a destination-dispatch **Request**, the system must choose one
**Elevator** to serve it. It decides online, the moment the **Request** arrives, without
knowing future **Requests**. The choice is final. The goal is that **Passengers** reach their
destinations as soon as possible.

Terms in bold are defined in the [glossary](../GLOSSARY.md). Data formats are the class
contract's ([`contract/`](../contract/)). The method follows Smith & Peters' ETD [1].

## Static data
The contract's `SimulationConfig`, sent once before any **Request**:

| Symbol | Meaning | Contract field |
|---|---|---|
| F | Building floors (integers; negative floors are basements) | `building.floors` |
| L | Lobby floor (default 0) | `building.metadata.lobby_floor` |
| E | The **Elevators** | `building.elevators[]` |
| F_e ⊆ F | Floors that **Elevator** e stops at (a range, or a list for express **Elevators**) | `floors` |
| v_e, a_e | Top speed (floors/s) and acceleration, equal to braking (floors/s²) | `max_speed_floors_per_s`, `acceleration_floors_per_s2` |
| o_e, c_e | Door opening and closing times (s) | `door_open_s`, `door_close_s` |
| C_e | **Capacity**: min(`max_persons`, ⌊`max_weight_kg` / 75 kg⌋) | `max_persons`, `max_weight_kg` |
| b_e ~ N(μ, σ), ≥ min | Time for one **Passenger** to board, and again to leave (s) | `boarding_time_s` |

## Events
Each **Request** r = (id_r, t_r, s_r, d_r) asks to go from floor s_r to floor d_r at time t_r,
with s_r ≠ d_r. **Requests** arrive over time. A **Passenger** left behind by a full
**Elevator** makes a **Re-request**: a new **Request** with a new id, so one **Passenger**
may make several **Requests**.

## State
For each **Elevator** at time t:
- its position, direction and door phase
- its ordered **Stop** queue
- the **Passengers** on board
- the **Passengers** assigned to it but still waiting

The contract's **Elevator State** reports only part of this: the last floor passed, the queue
and, optionally, the head count and load. An **Allocator** keeps its own **Plan** for each
**Elevator** and corrects it from every report ([ADR 0005](adr/0005-allocator-keeps-its-own-elevator-model.md)).

## Decision
For each **Request** r, choose x_r ∈ E. This is the contract's `Response`. It is made at t_r
and never changed.

## Objective
Minimise the total **Journey time** over all **Passengers** P:

  minimise Σ_{p ∈ P} (DROPOFF_p − ASSIGN_p)

- DROPOFF_p is when the doors open at the **Passenger**'s destination.
- ASSIGN_p is the time of their *first* **Request**
  ([ADR 0003](adr/0003-journeys-scored-from-first-request.md)).

**Journey time** splits into **Waiting time** (until the doors open at the source floor) and
**Transit time** (from then until the doors open at the destination). This is the brief's
objective, "from calling the elevator until reaching the destination". It is also ETD's
objective [1].

## Constraints
1. **Service**: s_r ∈ F_{x_r} and d_r ∈ F_{x_r}. The assigned **Elevator** must stop at both
   floors.
2. **Capacity**: at most C_e **Passengers** ride at once. A **Passenger** who finds the
   **Elevator** full makes a **Re-request** when the doors finish closing.
3. **Precedence**: a **Passenger** boards at s_r before leaving at d_r, on the **Elevator**
   assigned to that **Request**.
4. **Finality**: no reallocation.
5. **Movement**: every **Elevator** follows **Collective control**. It keeps its direction while
   it has **Stops** ahead, reverses only when none remain, and picks up a **Passenger** only
   when it is travelling in that **Passenger**'s direction or turning at their floor.
6. **Physics**: the motion model and **Stop** times below.

## Motion and Stop times
The contract's motion model accelerates at a constant rate to top speed, cruises, then brakes
at the same rate. A trip of d floors from rest to rest takes:

  t(d) = d/v + v/a   if d ≥ v²/a  (top speed is reached)
  t(d) = 2·√(d/a)    otherwise

The same trip starts braking at d/v (or √(d/a) for a short trip). A moving **Elevator** can
still take a new **Stop** at floor f, nearer or farther than its current target, while it has
not started braking for f. Two trips from the same start share one motion profile until the
shorter one brakes, so the new arrival time is exactly t0 + t(|f − f0|).

A **Stop** takes o_e to open the doors, the boarding or alighting time of each **Passenger**
there, then c_e to close. Doors that are still closing reopen for a **Passenger** who calls at
that floor.

## Properties
- **Online**: future **Requests** are unknown, so no allocation can be shown optimal in
  advance. Methods are compared by simulation on identical **Requests** and seeds.
- **Interacting decisions**: adding a **Request** to an **Elevator** can delay everyone already
  assigned to it. ETD prices this as the **Delay to others**. ETA and **Nearest** ignore it.
- **Cost per Request**: evaluating one candidate means planning its **Plan** by **Collective
  control** and walking it to predict times. With P **Passengers** assigned to that **Elevator**,
  planning rescans them for each **Stop** it places, which is O(P²). A **Request** costs
  O(E · P²). P stays small in practice (at most a few dozen per **Elevator**), so a busy run
  of 500 **Requests** on 4 **Elevators** allocates in well under a second.

## References
1. R. Smith, R. Peters, "ETD Algorithm with Destination Dispatch and Booster Options,"
   ELEVCON 2002.
2. The class contract, [`contract/CONTRACT.md`](../contract/CONTRACT.md); source in
   [`contract/SOURCE.md`](../contract/SOURCE.md).
