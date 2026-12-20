# Design (brief items 3–6, 10)

## High-level design (item 3)

```mermaid
flowchart LR
  subgraph PC
    G[Request generator] -->|requests.csv| S[Simulator]
    C[(config.json)] --> G
    C --> S
    T[(traffic.json)] --> G
    S -->|ElevatorState, Request| A[Allocator]
    A -->|Response| S
    S -->|output.csv, stops.csv| M[Metrics]
    S -->|run data| V[GUI: HTML replay]
  end
  subgraph ESP32 [ESP32 · MicroPython]
    A2[Allocator: same core code]
  end
  S -. "RemoteAllocator over Wi-Fi (planned)" .-> A2
```

| Component | Role | Code |
|---|---|---|
| **Contract I/O** | Reads, writes and validates `config.json`, `requests.csv` and `output.csv` exactly as the class contract defines them. | `elevator/contract_io.py` |
| **Request generator** | Turns the config plus a traffic profile into a time-sorted `requests.csv`, seeded from `config.seed`. | `elevator/generator.py` |
| **Simulator** | Event-driven physics: car motion, doors, boarding, capacity. Asks the allocator for each request through contract messages only. | `elevator/simulator.py` |
| **Allocator core** | Kinematics, stop planning and the allocation methods. MicroPython-compatible, so the same files run on the ESP32. | `elevator/core/` |
| **Metrics** | Scores any `output.csv`, ours or another team's. | `elevator/metrics.py` |
| **GUI** | Self-contained HTML replay that runs several methods side by side. | `elevator/viewer.py` |
| **CLI** | `python -m elevator validate / generate / simulate / compare` | `elevator/__main__.py` |

**Interchangeability.**
- The simulator talks to the allocator only through the contract:
  - `configure(SimulationConfig)`, once
  - `on_state(ElevatorState)`, for every car before each request
  - `allocate(Request) → Response`
- Any object with those three methods can be plugged in. That includes another team's
  allocator, or a proxy that forwards the same messages to the ESP32.
- The allocator never sees the simulator's internals. It rebuilds its picture of each car from
  the reported `floor`, `queue` and `persons`.

**ESP32 (planned, item 11).**
- A MicroPython `main.py` joins Wi-Fi with power saving off, so each message isn't delayed by
  a sleep interval.
- It serves newline-delimited JSON over TCP: `config`, then `state` and `request` messages,
  answering each request with a `Response`. It uses `elevator/core/` unchanged.
- On the PC, a `RemoteAllocator` with the same three methods replaces the local one.
- The simulation clock is paused while waiting for the board, so link latency cannot change
  the results. Latency is logged separately.

## Low-level design (item 4)

```mermaid
classDiagram
  class Allocator {
    +configure(config)
    +on_state(state)
    +allocate(request) Response
    #cost(car, anchor, plan, rid, now) float
  }
  Allocator <|-- NearestAllocator
  Allocator <|-- EtaAllocator
  Allocator <|-- EtdAllocator
  Allocator o-- CarModel
  class CarModel { +id +serves +timing +floor +plan +waiting +onboard +persons +anchor(now) Anchor }
  class Stop { +floor +pick[] +drop[] }
  class Anchor { +floor +ready +direction +reach +leg +active +load }
  class Timing { +speed +accel +door_open +door_close +transfer +capacity +travel(d) }
  class Simulation { +rows +stops +passengers +retries +run() Simulation }
  Simulation o-- Car
  Simulation o-- Passenger
  Simulation ..> Allocator : contract messages
  class Car { +id +phase +plan +onboard +moves +position(t) +state(t) ElevatorState +anchor(t) Anchor }
  class Passenger { +id +t +src +dst +car +pick_t +drop_t +origin }
```

### `elevator/core/` (MicroPython-compatible)

| Function or class | Parameters → result | Purpose |
|---|---|---|
| `kinematics.travel_time(d, v, a)` | floors, floors/s, floors/s² → s | Rest-to-rest trip time. |
| `kinematics.decel_start(d, v, a)` | → s | When a `d`-floor trip starts braking. Decides whether a moving car can still stop at a floor. |
| `kinematics.distance_at(d, v, a, tau)` | → floors | Position during a trip (used by the GUI). |
| `route.Stop(floor, pick, drop)` | | One planned stop. |
| `route.Anchor(...)` | | Where a car is now: position, ready time, direction, how far it must go before it can stop, active stop, load. |
| `route.insert(plan, anchor, pid, src, dst, trips)` | → new plan | Adds a passenger by the collective-control rule. Merges with existing stops, extends a sweep, and splits a turning stop so opposite-direction boarders wait. |
| `route.predict(plan, anchor, timing)` | → `Prediction` | Door-open time of every stop, each passenger's pickup and drop-off times, peak load. |
| `allocators.Allocator` | `configure`, `on_state`, `allocate` | The contract interface. `on_state` rebuilds `CarModel.plan` from the reported queue. |
| `allocators.make(name, wait_weight=1, ride_weight=1)` | → `Allocator` | `nearest`, `eta` or `etd`. |

### `elevator/` (PC only)

| Function or class | Parameters → result |
|---|---|
| `contract_io.load_config(path)` / `validate_config(cfg)` | Raises `ContractError(problems)` listing every schema and section 13 violation. |
| `contract_io.read_requests(path, config=None)` / `write_requests(path, rows)` | `requests.csv` with header, sort order and servability checks. |
| `contract_io.write_output(path, rows)` / `read_output(path)` | `output.csv`. |
| `generator.generate(config, traffic)` | → sorted request dicts. |
| `simulator.Simulation(config, requests, allocator, horizon=None).run()` | → `.rows` (contract output), `.stops`, `.passengers`, `.retries`. |
| `metrics.summarize(rows, stops=None)` | → served count, mean/p90/max of wait, ride and total, number of stops. |
| `viewer.write_html(path, config, {name: Simulation})` | Writes the replay page. |

### Simulator events
Each car cycles through `idle → moving → opening → dwell → closing`:

| Event | What happens |
|---|---|
| **opening ends** | Doors open. Log `DROPOFF` for alighting passengers, then board up to capacity and log `PICKUP`. Anyone left behind calls again when the car leaves. |
| **dwell** | Lasts the sum of each passenger's drawn boarding/alighting time. |
| **closing ends** | Pop the stop and go to the next one. |

Further rules:
- **New requests mid-cycle**: a request arriving while a car is moving can shorten its current
  trip if braking hasn't started. While the doors are open it joins immediately; while they're
  closing it reopens them.
- **Same random draws for every method**: each person gets one random draw, in request order,
  so every method sees identical boarding times.

## Allocation method (item 5)

**ETD** (Smith & Peters 2002). For request `r` and each car `e` that stops at both `s_r` and
`d_r`:
1. `plan' = route.insert(plan_e, anchor_e, r)` using the same rule the simulator uses.
2. Predict both plans: `P = predict(plan_e)` and `P' = predict(plan')`.
3. Compute the cost:

   `cost_e = α·wait_r + β·ride_r + Σ_k (P'.drop_k − P.drop_k) + penalty·[P'.max_load > C_e]`

   - `wait_r = P'.pick_r − t_r` and `ride_r = P'.drop_r − P'.pick_r`
   - with α = β = 1, this is exactly `TC_e = ETD_e + Σ SDF_e,k` from the paper. Setting α > β
     weights waiting more, the paper's "pain index" variant.
4. Answer with the cheapest car. Ties go to configuration order.

- **Complexity**: O(E · S²) per request, where E is the number of cars and S the number of
  stops on a car. A 4-car, 455-request run takes about 0.1 s on a PC.
- **Grouping**: not coded separately. It emerges because sharing a stop adds no delay for the
  others.

**Baselines.**
- `nearest`: smallest distance to the caller.
- `eta`: earliest predicted pickup. This is the paper's comparison: it ignores the delay to
  others.

**What the allocator knows.** `ElevatorState` gives only the last floor passed, the queue and
the head count, so the allocator infers:
- **Doors**: a car whose next stop is its current floor has its doors open.
- **Movement**: a moving car is cruising, so it can stop only beyond one more floor plus its
  braking distance.

With these rules, predicted pickup times are within about 2–5 s of the simulator (standard
deviation), which `tests/test_allocators.py` checks.

## Simulation parameters (item 6)
- **Building and elevators**: the contract's `SimulationConfig`
  ([`contract/example.config.json`](../contract/example.config.json),
  [`scenarios/office.config.json`](../scenarios/office.config.json)). Validate with
  `python -m elevator validate --config …`.
- **Traffic**: kept in a separate `traffic.json`, because the contract's config is closed:

```json
{ "duration_s": 3600,
  "segments": [ { "from_s": 0, "to_s": 1200, "rate_pct_pop_per_5min": 12, "mix": "up_peak" } ],
  "population": { "1": 60, "2": 60 } }
```

- `mix` is a preset or a set of weights over `up_from_lobby`, `down_to_lobby` and
  `interfloor`. The presets:

  | Preset | up_from_lobby | down_to_lobby | interfloor |
  |---|---|---|---|
  | `up_peak` | 0.85 | 0.10 | 0.05 |
  | `lunch` | 0.40 | 0.40 | 0.20 |
  | `down_peak` | 0 | 1 | 0 |
  | `interfloor` | 0 | 0 | 1 |

- `population` is optional. By default `metadata.occupants` is spread over the non-lobby
  floors.
- **Arrivals**: a Poisson process whose rate changes with time, simulated by thinning.
- **Rate**: `λ = pct/100 · occupants / 300` per second.

## Output (item 10)
- **`output.csv`** is the contract file. It has the request columns plus `elevator_id`,
  `event` (`ASSIGN`, `PICKUP` or `DROPOFF`) and `floor`. Rows sharing
  `(elevator_id, floor, time_s)` make up one stop.
- **`stops.csv`** is optional and *not part of the contract*. It has one line per stop:
  `time_s,elevator_id,floor,arrive_s,depart_s,boarded,alighted,load`. It also covers stops
  where nobody boards or alights, which the contract cannot show.
