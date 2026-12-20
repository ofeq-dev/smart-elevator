# The optimization problem (brief item 2)

Online allocation of destination calls to elevators in one building. Data formats follow the
class contract ([`contract/CONTRACT.md`](../contract/CONTRACT.md)). The method follows Smith &
Peters' ETD (see [RESEARCH.md](RESEARCH.md)).

## Given (static)
A `SimulationConfig` (contract sections 4–7):
- the building's floors and lobby
- for each elevator `e`:
  - the floors it serves `F_e`
  - its initial floor
  - capacity `C_e` = min(`max_persons`, ⌊`max_weight_kg` / 75 kg⌋). The contract gives no
    passenger mass, so we assume 75 kg.
  - door opening time `o_e` and closing time `c_e`
  - top speed `v_e` and acceleration `a_e`, in floors/s and floors/s²
  - boarding time `b ~ max(min, N(mean, std))` per passenger, used for both entering and
    leaving

## Input (online)
Requests `r = (id_r, t_r, s_r, d_r)` arrive one at a time, in time order (contract section 9):
- each is one person at floor `s_r` who wants floor `d_r`
- future requests are unknown

## Decision
When `r` arrives, choose an elevator `x_r` with `s_r, d_r ∈ F_{x_r}` (contract section 10).
- The choice is **final**: destination dispatch never reallocates.
- The order of each car's stops is not a free decision. It follows collective control:
  1. A car keeps its direction while it has stops ahead.
  2. A passenger boards on a pass in their own direction.
  3. A passenger is never carried away from their destination.

## Objective
Minimise the total time over all requests:

  **min Σ_r (DROPOFF_r − ASSIGN_r) = Σ_r (wait_r + ride_r)**

- `ASSIGN_r = t_r`
- `PICKUP_r` = when the doors open at `s_r` on the car that takes `r` aboard
- `DROPOFF_r` = when the doors open at `d_r` (contract section 12)
- wait = `PICKUP − ASSIGN`; ride = `DROPOFF − PICKUP`

## Constraints
- **Reachability**: `s_r, d_r ∈ F_{x_r}` (contract section 13).
- **Capacity**: on-board count ≤ `C_e` at all times. If the assigned car arrives full, the
  passenger is left behind and calls again with a new id as the car leaves (contract
  section 9).
- **Motion**: constant acceleration `a` to top speed `v`, then deceleration `a`
  (contract section 7). A trip of `d` floors takes:
  - `t(d) = d/v + v/a` if `d ≥ v²/a`
  - `t(d) = 2√(d/a)` otherwise
- **Stopping**: a moving car can stop at floor `f` only if it has not yet passed the point
  where it would start braking for `f`.
- **Stop time**: open `o_e` + Σ boarding/alighting times + close `c_e`. Doors reopen for a
  passenger who arrives while they are closing.

## Why this is hard
- **Exact solution is infeasible.** Each assignment changes the future routes of every
  passenger on that car. The offline problem with all requests known is NP-hard (Koehler &
  Ottiger 2002), and online we don't know the future.
- **We use the ETD greedy rule** (Smith & Peters 2002). For each new request, pick the car
  that minimises:
  - the new passenger's own predicted total time, plus
  - the extra time that assignment adds for everyone already assigned to that car.

  This is the exact marginal increase of the objective, given what is known at that moment.
  [DESIGN.md](DESIGN.md#allocation-method-item-5) has the details.
