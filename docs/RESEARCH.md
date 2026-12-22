# Ex3 research notes: smart elevator allocation

Research for the Intro2SE Ex3 brief ([ASSIGNMENT.md](ASSIGNMENT.md)). Last updated 2026-12-20.
Claims cite numbered references at the end. Items marked **(inference)** are our own
reasoning, not taken from a source.

**Guidance applied:**
1. Build on **one paper** rather than survey the literature.
2. Use the **class's shared JSON/CSV contract**, so every submission's algorithm can be swapped
   and compared.
3. Leave the **ESP32** until the board is available. Everything else in the brief comes first.

**Bottom line:**
- **Focus paper:** Smith & Peters, *ETD Algorithm with Destination Dispatch and Booster
  Options* (ELEVCON 2002) [1].
- **Allocation rule:** when a request arrives, assign it immediately and finally to the
  elevator that minimises *(the new passenger's estimated time to destination) + (the delay
  this causes everyone already assigned to that elevator)*.
- **Why it fits:** its objective is the brief's objective. Grouping passengers who share a
  destination emerges from the rule rather than needing separate code. Each request costs
  O(elevators × queued stops).
- **Formats:** inputs and outputs follow the class contract [2] unchanged.

---

## 1. Focus paper: Estimated Time to Destination (ETD) [1]

R. Smith (ThyssenKrupp Elevator) and R. Peters (Peters Research), ELEVCON Milan 2002. The full
text is free from Peters Research.

### 1.1 Why this paper
- **Same objective as the brief.** The brief asks to minimise the time "from calling the
  elevator until reaching the destination". ETD "aims to minimize total passenger journey time,
  which is the time passengers are waiting for and traveling in the elevators" [1].
- **Same input model.** It covers a *full destination* system, where "passengers register their
  destination floors at landings" [1]. That is the brief's `(time, src, target)` request and the
  contract's `Request` [2].
- **Same decision model.** A destination call is answered once, and "the system is committed to
  sending that car" [1]. The contract also says the allocation is final [2] §10.
- **Short and concrete.** It gives a closed-form cost function and a worked example that can
  become a unit test, and it compares against a simpler ETA dispatcher, which gives us a
  ready-made baseline.

### 1.2 The method
For a new passenger and each elevator `e` [1] §3.2:

- **`ETD_e`**: the new passenger's estimated time to destination if served by `e`. It is
  the estimated time of arrival of `e` at the passenger's floor, plus the onward trip to the
  destination, "taking into account all intermediate stops on the elevator's journey".
- **`SDF_e,k`** (system degradation factor): the extra delay the new passenger causes passenger
  `k`, who is already waiting for or travelling in `e`. Compute it by mapping `k`'s journey
  before and after inserting the new passenger.
- **Total cost**: `TC_e = ETD_e + Σ_k SDF_e,k`. Allocate to the elevator with the lowest `TC_e`.

**Worked example** [1] §3.3. This is a natural first unit test **(inference)**. Fred calls
from 7 to 2, and three cars are candidates:

| Car | Already serving | ETA-only choice | ETD total cost |
|---|---|---|---|
| 1 | Anna (dropping off at 8) | ETA 15 + 10 = 25 s | 0 delay to Anna + 25 s wait + 25 s ride = **50 s** |
| 2 | Simon (to 6) | 10 s | 10 s delay to Simon + 10 s wait + 25 s ride + 10 s for Simon's stop = **55 s** |
| 3 | group of 8 (to 1) | **5 s** ← ETA picks this | 8 × (10 + 10) s delay + 5 s wait + 25 s ride = **190 s** |

ETA picks car 3, the closest. ETD picks **car 1**, because ETA ignores the cost of delaying
the 8 people already in car 3.

### 1.3 Findings to carry into our design and report
- **Grouping is emergent.** "This grouping is inherent within the ETD algorithm; it is not
  programmed specifically, but is a product of the algorithm to minimize ETD + SDF" [1] §5.1.
  People bound for the same or nearby floors share a car because that adds the fewest stops.
- **Benefit depends on traffic.**
  - Grouping gains are "dramatic" in morning up-peak, when many people board at the lobby.
  - Gains are smaller at lunchtime.
  - Where grouping is minimal, destination input "offers no meaningful improvements over
    conventional systems", because DD cannot reallocate [1] §5.1–5.2.
  - So we must test several traffic profiles, not only up-peak **(inference)**.
- **Hall calls**: for calls without a known destination, ETD assumes an inferred car call [1]
  §3.4. That's not needed here, because every contract `Request` has a `dst`.
- **Metric definitions** [1] §4. They match the contract's events (§4 below):
  - **Waiting time**: from registering the call until the responding car's doors *begin to
    open*. It is 0 if the doors are already open.
  - **Transit time**: from those doors opening until the doors begin to open at the
    destination.
- **Test traffic mixes** [1] §4:
  - up-peak: 100% up from the main floor
  - lunch: 40% up / 40% down / 20% inter-floor
  - down-peak: 100% down to the main floor
  - each tested at intensities of 7–15% of the building population per 5 minutes
- **Results**: ETD beats ETA in every scenario shown. The largest gains are with full
  destination input in up-peak. The paper presents results as bar charts, so we can't extract
  exact numbers from the text.
- **Possible extension** from the same authors [3]: weight waiting time more heavily than
  transit time (a "pain index"), e.g. `cost = α·wait + β·transit` with α > β. They show it
  trades a little average time for fairness, avoiding a system that "is always chasing the
  oldest call". It costs one parameter, so we could expose it **(inference)**.

---

## 2. Problem formulation, in contract terms

| Element | Definition |
|---|---|
| **Static data** | `SimulationConfig`: building floors, lobby, and per-elevator served floors, capacity (`max_persons`, `max_weight_kg`), door times, speed, acceleration, boarding time [2] §4–7. |
| **State** | Per elevator: current floor, direction, door phase, ordered stop queue, passengers on board, and passengers assigned but waiting. The contract's `ElevatorState` reports `floor`, `queue` and optionally `persons`/`load_kg` [2] §8. The allocator keeps its own model and corrects it from these reports [2] §8. |
| **Event** | `Request {request_id, time_s, src, dst}`: one passenger [2] §9. It arrives online; future requests are unknown. |
| **Decision** | `Response {request_id, elevator_id}` [2] §10. It is final: no reallocation [1][2]. |
| **Objective** | Minimise Σ over requests of `DROPOFF − ASSIGN` (wait + transit). This is "the metric the algorithm should minimise" [2] §12, and ETD's objective [1]. |
| **Constraints** | The chosen elevator must stop at both `src` and `dst` (elevators may skip floors, e.g. express cars) [2] §10, §13. Respect `max_persons` / `max_weight_kg`. If the assigned car arrives full, the passenger issues a *new* request with a new `request_id` [2] §9. `src ≠ dst` [2] §13. A car does not reverse while it has stops ahead in its current direction (collective / LOOK movement) **(inference, standard practice)**. |

Contract units: time is seconds from t = 0. Floors are integers (negative = basement, 0 =
ground). Speed is **floors/s** and acceleration is **floors/s²**, so there is no floor height
[2] §2.

**Travel time between floors.** The contract's motion model is constant acceleration to top
speed, cruise, then deceleration equal to the acceleration [2] §7. For a trip of `d` floors
with speed `v` and acceleration `a` **(inference: standard kinematics for that model)**:
- `t(d) = d/v + v/a` if `d ≥ v²/a` (the car reaches top speed)
- `t(d) = 2·√(d/a)` otherwise

**Stop time** = `door_open_s` + boarding/alighting time per passenger + `door_close_s`. Each
passenger's boarding time is drawn from a normal distribution `(mean, std)` clamped below at
`min`, and the same draw is used for exit [2] §7. For *prediction* inside the allocator, use
the `mean` **(inference)**.

---

## 3. Allocation method

### 3.1 Main method: ETD under the contract
For each new `Request`:

1. **Filter candidates**: elevators whose `floors` include both `src` and `dst`.
2. **Insert stops**: for each candidate, put the pickup at `src` and the drop-off at `dst`
   into its stop queue, using collective / LOOK ordering:
   - keep the current direction while stops remain ahead
   - `src` is served before `dst`
   - reuse an existing stop at the same floor
3. **Simulate forward** along the new queue, using the kinematics and stop times of §2:
   - `ETD_e` = the new passenger's `(dropoff − time_s)`
   - `SDF_e` = Σ of each already-assigned passenger's increase in predicted dropoff time
4. **Check capacity**: if predicted occupancy exceeds `max_persons` at any point along the
   route, either reject that candidate or add a large penalty **(inference)**.
5. **Choose**: the minimum `TC_e = ETD_e + SDF_e`, with ties broken by elevator id for
   determinism. Return the `Response`.

**Complexity**: O(E · (S + P)) per request, where E = elevators, S = queued stops and
P = assigned passengers. Memory is O(E · (S + P)). This is small enough for a
microcontroller later **(inference)**.

### 3.2 Baselines (same simulator, same requests)
- **Nearest elevator**: the smallest distance to `src` among elevators serving both floors.
  The simplest rule.
- **ETA**: the smallest predicted arrival time at `src`, ignoring the cost to others. This is
  the baseline the focus paper compares against [1] §3.3.
- Optional: **FCFS** and a **one-way sweep (SCAN)**, matching the course video
  (`assets/elevator-race.png`).

---

## 4. Files: the class contract

**Source**: [`razmaliah/EX3`](https://github.com/razmaliah/EX3).
- Files: `CONTRACT.md`, `config/elevator-contract.schema.json` (JSON Schema draft 2020-12) and
  `config/example.config.json`.
- Last changed 2026-11-30 (commit `1fdbd4cb`). Their repo says the lecturer approved it.
- File checksums are in §4.5.

**Rule**: every object is closed (`additionalProperties: false`). An undefined key makes the
file invalid [2] §2.

### 4.1 `config.json` = `SimulationConfig` [2] §4–7
```json
{
  "seed": 42,
  "building": {
    "name": "Ariel Tower",
    "floors": { "min": -2, "max": 20 },
    "metadata": { "building_type": "office", "lobby_floor": 0, "occupants": 900 },
    "elevators": [
      {
        "id": "E1",
        "floors": { "min": -2, "max": 20 },
        "initial_floor": 0,
        "max_weight_kg": 1000,
        "max_persons": 13,
        "door_open_s": 2.0,
        "door_close_s": 2.5,
        "max_speed_floors_per_s": 0.8,
        "acceleration_floors_per_s2": 0.3,
        "boarding_time_s": { "mean": 1.2, "std": 0.3, "min": 0.3 }
      }
    ]
  }
}
```
- `floors` is either a range `{min, max}` or an explicit list such as `[0, 10, 11, …]` for an
  express car.
- Optional fields: `address`, and `metadata.{building_type, lobby_floor, occupants, timezone,
  notes}`.
- The same `seed` must give the same run in any simulator [2] §4.

### 4.2 `requests.csv` = `Request` rows [2] §11
```csv
request_id,time_s,src,dst
R1,3.10,0,7
R2,9.85,0,12
```
- UTF-8, `,` separator, `.` as the decimal point.
- The header must be exactly as shown.
- Rows are sorted by `time_s`, then `request_id`.

### 4.3 `output.csv` [2] §12
```csv
request_id,time_s,src,dst,elevator_id,event,floor
R1,3.10,0,7,E1,ASSIGN,0
R1,5.10,0,7,E1,PICKUP,0
R1,22.22,0,7,E1,DROPOFF,7
```
- The output is the request columns plus `elevator_id`, `event` and `floor`, which meets the
  brief's "request format plus the allocation".
- Every request has three rows:
  - `ASSIGN`: at request time
  - `PICKUP`: when the doors open at `src`
  - `DROPOFF`: when the doors open at `dst`
- Metrics:
  - wait = `PICKUP − ASSIGN`
  - transit = `DROPOFF − PICKUP`
  - **total = `DROPOFF − ASSIGN`**
- **"One line per stop with the elevator ID"** (brief item 10): the contract covers this
  implicitly. All `PICKUP`/`DROPOFF` rows with the same `(elevator_id, floor, time_s)` form
  one stop [2] §12.
- **Gap (inference)**: the contract cannot show a stop where nobody boards or leaves, such as a
  full car that fails a pickup. If the GUI needs it, write a *separate, clearly non-contract*
  `stops.csv` (`time_s,elevator_id,floor,boarded,alighted,load`) and leave `output.csv`
  untouched. Raise this with the class rather than change the contract.

### 4.4 Allocator messages [2] §8–10
- `Request` and `Response` as above.
- `ElevatorState {elevator_id, time_s, floor, queue[, persons, load_kg]}`.
- The config is sent once, before any requests.
- This is the interface for swapping in other submissions' allocators, and later the ESP32.

### 4.5 Checksums (2026-12-20)
| File | SHA-256 |
|---|---|
| `CONTRACT.md` | `a192df9dd574933c2a4f8d391a2a308b2bf651c3b3c6c068a1adcb9fa049b032` |
| `config/elevator-contract.schema.json` | `dcfcb966a7784300711834fbc1f7e0325eb0684807afea148a925087cea6710e` |
| `config/example.config.json` | `8ced70378c1b84b0aa1554b5a36b7f3674540346c6fd451bef360bd4ca404a8a` |

Re-check the source before each milestone, in case the class revises it.

---

## 5. Request generator

The contract fixes the config and `requests.csv` but **has no traffic fields**, and its config
is closed. So the generator's own settings go in a **separate file** that also points at the
contract config **(inference)**. Proposed `traffic.json`:

```jsonc
{
  "config": "config.json",          // contract SimulationConfig; its seed drives the RNG
  "duration_s": 3600,
  "population_per_floor": "uniform", // or an explicit {floor: people} map
  "segments": [                      // piecewise-constant demand
    { "from_s": 0,    "to_s": 1200, "rate_pct_pop_per_5min": 12, "mix": { "up_from_lobby": 0.85, "down_to_lobby": 0.10, "interfloor": 0.05 } },
    { "from_s": 1200, "to_s": 2400, "rate_pct_pop_per_5min": 12, "mix": { "up_from_lobby": 0.40, "down_to_lobby": 0.40, "interfloor": 0.20 } },
    { "from_s": 2400, "to_s": 3600, "rate_pct_pop_per_5min": 10, "mix": { "up_from_lobby": 0.00, "down_to_lobby": 1.00, "interfloor": 0.00 } }
  ]
}
```

**Method:**
1. **Population**: total = `metadata.occupants`. The lobby = `metadata.lobby_floor`, or else
   floor 0.
2. **Rate**: `λ = pct/100 × occupants / 300` passengers per second, per segment.
3. **Arrival times**: draw them as a Poisson process with a time-varying rate, using thinning
   (Lewis & Shedler) [4]:
   - generate candidate arrivals at the maximum rate
   - keep each with probability `λ(t)/λ_max`
4. **Type**: draw from `mix`, then pick floors:
   - `up_from_lobby`: `src` = lobby, `dst` ∝ population
   - `down_to_lobby`: the reverse
   - `interfloor`: two different floors ∝ population
5. **Validity**: redraw if no elevator serves both floors [2] §13.
6. **Output**: write `requests.csv` sorted as the contract requires. Seed everything from
   `config.seed`, so all algorithms see identical requests.

The default mixes come from the focus paper [1] §4. Its up-peak is 100% up; the 85/10/5 split
shown above is a common survey-based refinement [5].

---

## 6. Evaluation

Compute every metric from `output.csv`, so any submission's output can be scored the same way
**(inference)**:
- mean, max and 90th-percentile **total time** (the objective)
- mean and max **wait**, and mean **transit** [1]
- **passengers served** vs requested
- **number of stops** per elevator (an energy proxy), derived by grouping the rows

Run each algorithm on the **same seeds** and on each traffic profile: up-peak, lunch,
down-peak and inter-floor.

**Public benchmark**: none exists. The class's comparable inputs are the contract config plus
`requests.csv`, and those are what we should share.

**Class algorithm repo**
[`aviya1221/ASG_3OOP_Algortihms`](https://github.com/aviya1221/ASG_3OOP_Algortihms)
(checked 2026-12-20):
- It still contains only its README.
- Each team adds `FirstName_LastName/` with code, a README giving the idea and complexity,
  and logs.

---

## 7. ESP32: deferred

Not needed until the board is available. Notes to pick up then:
- **Interface**: the contract's `Request` → `Response` messages (plus `ElevatorState`),
  sent as one JSON object per line [2].
- **Transport**:
  - Wi-Fi with TCP is simpler than BLE. BLE's default ATT payload is 23 bytes [6].
  - If Wi-Fi is used, disable modem sleep (`WIFI_PS_NONE`). Otherwise receive latency can be
    a whole beacon (DTIM) period [7].
- **Simulation clock**: pause it while waiting for the board, so link latency doesn't change
  the results **(inference)**.

---

## References

1. R. Smith, R. Peters, "ETD Algorithm with Destination Dispatch and Booster Options," ELEVCON Milan 2002 (Elevator Technology 12, IAEE). **Focus paper.** https://download.peters-research.com/library/ETD_Algorithm_with_Destination_Dispatch_and_Booster_Options.pdf
2. R. Maliah, Shirel, "Shared JSON contract – smart elevator allocation (Ex3)," `CONTRACT.md` + `config/elevator-contract.schema.json`, commit `1fdbd4cb`, 2026-11-30. **Class format.** https://github.com/razmaliah/EX3
3. R. Smith, R. Peters, "Enhancements to the ETD Dispatcher Algorithm," ELEVCON Istanbul 2004. https://download.peters-research.com/library/Enhancements_to_the_ETD_Dispatcher_Algorithm.pdf
4. P. A. W. Lewis, G. S. Shedler, "Simulation of nonhomogeneous Poisson processes by thinning," Naval Research Logistics Quarterly 26(3):403–413, 1979. https://doi.org/10.1002/nav.3800260304
5. R. Peters, R. Smith, "Designing Elevator Installations Using Modern Estimates of Passenger Demand," ELEVCON Luzerne 2010. https://download.peters-research.com/library/Designing_Elevator_Installations_Using_Modern_Estimates_of_Passenger_Demand.pdf
6. Espressif, ESP-IDF "BLE Connection" guide. https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/ble/get-started/ble-connection.html
7. Espressif, ESP-IDF "Wi-Fi Performance and Power Save." https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/wifi-driver/wifi-performance-and-power-save.html

### The brief's reading list, for context only
The focus paper was chosen because it states the brief's objective directly. The papers the
brief links, for reference:
- **ESRA 2.0** (ACM 2025): a MATLAB simulator for comparing metaheuristics.
- **Tsai et al.** (MDPI 2025): parking idle cars proactively on top of closest-car dispatch.
  About 23–25% lower average wait, at higher energy use.
- **Cao et al.** (arXiv 2022): a single-car Deep Q-Network that did not beat a naive
  controller.
- **Raj & Pandian** (IEEE 2026): a QR-DQN for a single car.
- **Wang et al.** (AEI 2021): A\* dispatching using camera-based occupancy.

If the course notes require the focus paper to come from this list, Tsai et al. is the
strongest candidate: it is open access, multi-car and fully parameterised. Its idle-car
parking can sit on top of ETD.
