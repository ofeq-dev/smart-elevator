# Design (brief items 3–6 and 10)

This document covers the high-level design, the low-level design, the allocation method, the
simulation parameters and the output. Terms in bold are defined in the
[glossary](../GLOSSARY.md). The problem itself is defined in [PROBLEM.md](PROBLEM.md), and the
decisions behind the design are recorded in the [ADRs](adr/).

## High-level design (item 3)

```mermaid
flowchart LR
  subgraph PC
    C[(config.json<br/>class contract)] --> G[Request generator]
    G -->|requests.csv| S[Simulator]
    C --> S
    S -->|config, Elevator State, Request| A[Allocator]
    A -->|Response| S
    S -->|output.csv| M[Scorer]
    S -->|Run trace| V[GUI: HTML replay]
    S -.->|same messages as JSON lines over TCP| R[RemoteAllocator]
  end
  subgraph ESP32 [ESP32, MicroPython]
    SV[AllocatorService] --> A2[Allocator: the same core code]
  end
  R -.->|Wi-Fi| SV
```

| Component | Responsibility | Module |
|---|---|---|
| Contract I/O | Reads, validates and writes `config.json`, `requests.csv` and `output.csv` exactly as the class contract defines them. Every problem is reported at once. | `elevator/contract_io.py` |
| Request generator | Builds a time-sorted `requests.csv` from the contract config and a **Traffic profile**, seeded from `config.seed`. | `elevator/generator.py` |
| Simulator | Event-driven building physics: motion, doors, **Stops**, **Capacity** and **Re-requests**. It talks to the **Allocator** only through contract messages. | `elevator/simulator.py` |
| Allocation core | Kinematics, **Collective control**, the **Allocator**'s **Plan** of each **Elevator**, and the **Allocation methods**. MicroPython-compatible, so the same files run on the ESP32. | `elevator/core/` |
| Remote allocation | `RemoteAllocator` on the PC, and `AllocatorService` on the ESP32 or on a loopback server. | `elevator/remote.py`, `elevator/core/service.py` |
| Scorer | Scores any `output.csv`, ours or another team's, per **Journey**. | `elevator/metrics.py` |
| GUI | One self-contained HTML page that races several **Allocation methods** on the same **Requests** ([ADR 0001](adr/0001-gui-is-an-html-replay.md)). | `elevator/viewer.py` |
| CLI | `validate`, `generate`, `simulate`, `compare`, `benchmark`, `serve` and `deploy`. | `elevator/__main__.py`, `elevator/methods.py` |
| Benchmark | Every building × **Traffic profile** × seed × method, tabulated for [RESULTS.md](RESULTS.md). | `elevator/benchmark.py` |

**Interchangeability.** Every boundary uses a class-contract format ([ADR 0002](adr/0002-class-contract-formats-only.md)):
- Any team's config or request list runs here, and any team's `output.csv` can be scored.
- Any object with `configure`, `on_state` and `allocate` can serve as the **Allocator**. That
  includes another team's **Allocator** and the ESP32.

### ESP32 design (item 11)
- **Server:** the board runs MicroPython, joins Wi-Fi with modem sleep off, and serves
  `AllocatorService` over TCP. Messages are newline-delimited JSON (below), and the board uses
  `elevator/core/` unchanged.
- **Client:** on the PC, `simulate --remote host:port` uses `RemoteAllocator`. It has the same
  three methods as a local **Allocator**.
- **Timing:** the simulator is event-driven, so its clock does not move while it waits for a
  reply. Link latency cannot change the results. Latency is measured and printed separately.
- **Firmware** ([`firmware/`](../firmware/README.md)):
  - `main.py` is the boot script. It joins Wi-Fi as a station, sets `pm=PM_NONE` (modem sleep
    off), and prints the IP address.
  - It then hands over to `server.py`, the TCP loop. Each connection gets a fresh
    `EtdAllocator`.
  - Credentials live in a git-ignored `wifi_secrets.py`. It is not named `secrets.py`, which
    would shadow Python's own `secrets` module on the PC.
- **Deploy:** `python -m elevator deploy --port /dev/ttyUSB0` copies `elevator/__init__.py`,
  `elevator/core/*.py`, `server.py`, `wifi_secrets.py` and `main.py` to the flash root, with
  `mpremote`. `--dry-run` prints the commands.
- **Testing without the board:**
  - `python -m elevator serve` and `firmware/server.py` run the same service on the PC. A
    loopback test shows the remote run's output is identical to the local run, under
    CPython and under the MicroPython Unix port.
  - `main.py` is tested against a fake `network` module, and the deploy list and commands
    are tested without `mpremote`.
- **Floats:** generic ESP32 MicroPython builds use single-precision floats, and the PC
  uses double precision, so a near-tie could pick a different **Elevator**.
  - The test: a single-precision MicroPython Unix build served all five **Traffic profiles**
    on the office building, 521–1,068 **Requests** each.
  - The result: its `output.csv` was byte-identical to the PC's every time.
- **Memory:** an ESP32 without PSRAM has about 100 KB of heap. The core therefore keeps no
  per-**Request** history: the prediction log is opt-in (`record_predictions`).
  - Before the fix, the live heap grew by about 270 bytes per **Request**, so an ESP32 would
    have run out after a few hundred.
  - Now it stays flat at about 35 KB over an hour of workday traffic, and a test runs a
    long stream in a 96 KB MicroPython heap.
- **Sockets:** on MicroPython, `server.py` reads lines straight from the socket. MicroPython's
  `makefile()` wraps the same file descriptor in a second object, and when the garbage
  collector finalises that object it closes the connection mid-run.

| Line from the PC | Reply from the board |
|---|---|
| `{"config": SimulationConfig}`, once | none |
| `{"state": ElevatorState}`, one per **Elevator** before each **Request** | none |
| `{"request": Request}` | the contract `Response`, e.g. `{"request_id": "R1", "elevator_id": "E2"}` |
| anything else | `{"error": "…"}` |

## Low-level design (item 4)

```mermaid
classDiagram
  class Allocator {
    +configure(config)
    +on_state(state)
    +allocate(request) Response
    +candidates(request) list
    #cost(...) float
  }
  class ModelAllocator {
    +models: ElevatorModel per id
    +predicted: request id to pickup, dropoff
  }
  Allocator <|-- NearestAllocator
  Allocator <|-- ModelAllocator
  ModelAllocator <|-- EtaAllocator
  ModelAllocator <|-- EtdAllocator
  Allocator <|.. RemoteAllocator
  ModelAllocator o-- ElevatorModel
  class EtdAllocator {
    +wait_weight
    +ride_weight
    +OVER_CAPACITY_PENALTY
  }
  class ElevatorModel {
    +update(state)
    +anchor() dict
    +with_request(request) Plan, Prediction
    +commit(request, plan)
  }
  ElevatorModel ..> Stop : plan_stops()
  ElevatorModel ..> Prediction : predict()
  class Stop {
    +floor
    +pick
    +drop
    +arrive_dir
    +leave_dir
  }
  class Prediction {
    +open_at
    +pickup
    +dropoff
    +peak_load
  }
  class AllocatorService {
    +handle(line) reply
  }
  AllocatorService o-- Allocator
  class Run {
    +rows
    +trace
  }
  simulate ..> Run
  simulate ..> Allocator : contract messages
```

### `elevator/core/`: MicroPython-compatible

| Function or class | Parameters → result | Purpose |
|---|---|---|
| `kinematics.travel_time(d, v, a)` | floors, floors/s, floors/s² → s | Time for a trip from rest to rest. |
| `kinematics.decel_start(d, v, a)` | → s | When that trip starts braking, which decides whether a moving **Elevator** can still take a **Stop**. |
| `kinematics.distance_at(d, v, a, tau)` | → floors | Position during a trip. |
| `floors.served_floors(floors)` | contract `Floors` → set | Both the range and the list form. |
| `capacity.capacity(spec)` | contract `Elevator` → int | min(`max_persons`, ⌊`max_weight_kg` / 75⌋). |
| `route.plan_stops(pos, direction, onboard, waiting)` | → list of `Stop` | **Collective control**: serve the nearest **Stop** ahead (a drop-off, or a pick-up going the same way), keep the direction, turn at the farthest call, and merge **Stops** on the same floor. |
| `route.predict(plan, anchor, timing)` | → `Prediction` | Door-open time of each **Stop**, each **Passenger**'s pick-up and drop-off, and the peak load, using mean boarding times. |
| `model.ElevatorModel(spec)` | | The **Allocator**'s **Plan** of one **Elevator**, corrected on every report ([ADR 0005](adr/0005-allocator-keeps-its-own-elevator-model.md)). |
| `allocators.NearestAllocator()` | | The **Elevator** whose reported floor is closest to `src`. |
| `allocators.EtaAllocator()` | | The earliest predicted pick-up. |
| `allocators.EtdAllocator(wait_weight=1, ride_weight=1)` | | **ETD** (below). |
| `service.AllocatorService(allocator).handle(line)` | JSON line → reply line or `None` | The remote protocol, with no transport. |

### `elevator/`: PC only

| Function or class | Parameters → result |
|---|---|
| `contract_io.load_config(path)` | Contract `SimulationConfig`, validated. Raises `ContractError(problems)` listing every schema and §13 violation. |
| `contract_io.validate_config(config)` | Raises `ContractError` if invalid. |
| `contract_io.read_requests(path, config=None)` | Request dicts, checked for header, order, unique ids, `src ≠ dst` and servability. |
| `contract_io.write_output(path, rows)` | Writes the contract `output.csv`. |
| `generator.generate(config, profile, duration_s, rate_pct=None, per_minute=None)` | Requests sorted as the contract requires. |
| `simulator.simulate(config, requests, allocator)` | `Run(rows, trace)`: the contract output rows plus every **Elevator**'s moves and **Stops**. Raises `ContractViolation` if a `Response` breaks the contract. |
| `metrics.score(rows)` / `metrics.score_file(path)` | Metrics per **Journey**: requested and served **Passengers**; mean, 90th-percentile and maximum **Journey time**; mean and maximum **Waiting time**; mean **Transit time**; **Re-requests**; **Stops** per **Elevator**. |
| `generator.write(path, requests)` | Writes `requests.csv`. |
| `benchmark.run(...)` / `benchmark.markdown(results)` | The benchmark and its tables. |
| `remote.RemoteAllocator(host, port, timeout_s=5)` | The **Allocator** interface over TCP. Records `latencies_s` and raises `RemoteError` when the link fails. |
| `remote.Server(make_allocator, host, port)` / `remote.start_server(...)` | The loopback server (the ESP32 stand-in). |
| `viewer.write_html(path, config, [(name, run), …])` | Writes the replay page. |

### One Request, step by step

```mermaid
sequenceDiagram
  participant S as Simulator
  participant A as Allocator
  participant E as Elevator (simulated)
  Note over S: next event is a Request at time t
  S->>E: advance every Elevator to t (moves, doors, Stops)
  loop every Elevator
    S->>A: on_state(Elevator State)
    A->>A: ElevatorModel.update: mark served Stops, rebuild the Plan
  end
  S->>A: allocate(Request)
  A->>A: for each candidate: plan_stops + predict, cost
  A-->>S: Response(request_id, elevator_id)
  S->>S: check the Response, log ASSIGN
  S->>E: assign: re-plan, and retarget if moving and braking hasn't started
  Note over E: later: doors open, log PICKUP / DROPOFF, and anyone who doesn't fit re-requests when the doors close
```

### Simulator rules
Each **Elevator** cycles through idle → moving → opening → dwell → closing:

| Event | Effect |
|---|---|
| Arrival | If the **Plan**'s next **Stop** is on this floor, the doors start opening; otherwise the **Elevator** carries on without opening. |
| Doors open | Log a `DROPOFF` for everyone leaving. Then board, up to **Capacity**, those this **Stop** picks up, logging a `PICKUP` for each. Anyone left over is left behind. |
| Dwell | Lasts the sum of each **Passenger**'s boarding or alighting time. A late caller at this floor joins straight away if there is room. |
| Closing | A late caller at this floor reopens the doors. Reopening takes the share of `door_open_s` that matches how far the doors have closed. |
| Doors closed | Each **Passenger** left behind makes a **Re-request** `<first id>.<k>` ([ADR 0003](adr/0003-journeys-scored-from-first-request.md)). Then the **Elevator** re-plans. |

- **Retargeting:** a moving **Elevator** changes its target, to a nearer or a farther floor,
  only while it hasn't started braking for the new floor. The new arrival time is exact (see
  [PROBLEM.md](PROBLEM.md)).
- **Boarding time:** `max(min, mean + std·z)`, with one `z` per **Passenger** drawn from
  `Random(seed)` in first-**Request** order ([ADR 0004](adr/0004-boarding-time-draw-order.md)).
- **Global event loop:** **Re-requests** join the **Request** stream in time order.

## Allocation method (item 5): ETD
This is Smith & Peters' Estimated Time to Destination [1]. For **Request** r and each
**Elevator** e that stops at both `src` and `dst`:

1. **Plan:** `plan' = plan_stops(...)` with r added. This is the same **Collective control**
   rule the simulator uses.
2. **Predict:** run `predict` on the current **Plan** and on `plan'`.
3. **Cost:**

   cost_e = α·wait_r + β·transit_r + Σ_k (drop'_k − drop_k) + PENALTY·[peak load' > C_e]

   - `wait_r` and `transit_r` are r's predicted **Waiting time** and **Transit time**.
   - The sum is the **Delay to others**: how much r pushes back the predicted drop-off of each
     **Passenger** k already assigned to e, including riders the **Allocator** never assigned
     but can infer from the queue.
   - With α = β = 1 this is the paper's `TC = ETD + Σ SDF`.
   - With α > β waiting counts more, which is the paper's "pain index" [2]. Set it with
     `--wait-weight`.
   - PENALTY is 10,000 s. It steers **Requests** away from an **Elevator** that would exceed
     **Capacity**, but every **Request** still gets an answer.
4. **Answer:** the cheapest **Elevator**, with ties going to config order.

**Grouping** is never coded. It emerges because a **Passenger** whose destination is already a
**Stop** adds no **Delay to others**. The tests show this for calls at the lobby.

**Baselines:**
- **ETA**, the earliest predicted pick-up, is the paper's comparison.
- **Nearest** is the simplest rule.

FCFS and SCAN, from the course video, are rules for how a car moves, not for allocation.
Every method here moves by **Collective control**.

**Complexity:** a candidate costs one plan, O(P²) for P **Passengers** assigned to it, plus two
linear predictions. A **Request** costs O(E·P²). A 500-**Request**, 4-**Elevator** run takes
about 0.1–0.3 s on a PC.

**What the Allocator knows:** only the contract's **Elevator State** (last floor passed, queue,
optional head count). It infers the rest ([ADR 0005](adr/0005-allocator-keeps-its-own-elevator-model.md)):
- **Served Stops:** when the queue is a suffix of the previous **Plan**, the missing **Stops**
  were served.
- **Fallback:** otherwise each **Passenger**'s status is worked out again from the queue, and
  on-board **Passengers** are trimmed to the head count.
- **Unknown riders:** floors that no known **Passenger** explains get anonymous riders.
- **Doors:** a queue whose head is the current floor means the doors are open.
- **Movement:** a moving **Elevator** is assumed to be cruising.

On a busy 4-**Elevator** run, predicted pick-up times are within a few seconds of the
simulator's: a mean error of about +1 s and a standard deviation under 4 s.

## Simulation parameters (item 6)
**Building and Elevators:** the class contract's `SimulationConfig`, unchanged. See
[`contract/CONTRACT.md`](../contract/CONTRACT.md) and the
[example](../contract/example.config.json).

| Field | Unit | Used for |
|---|---|---|
| `seed` | — | All randomness: request generation and boarding times |
| `building.floors` | floors | The building's floors |
| `building.metadata.lobby_floor` | floor | The lobby for the **Traffic profiles** (default 0) |
| `building.metadata.occupants` | people | The arrival rate when it's given as a percentage |
| `elevators[].floors` | floors | The floors each **Elevator** serves (a range, or a list for express **Elevators**) |
| `elevators[].initial_floor` | floor | Where each **Elevator** starts, idle with its doors closed |
| `elevators[].max_persons`, `max_weight_kg` | people, kg | **Capacity** (75 kg per **Passenger**) |
| `elevators[].door_open_s`, `door_close_s` | s | **Stop** time |
| `elevators[].max_speed_floors_per_s`, `acceleration_floors_per_s2` | floors/s, floors/s² | Motion |
| `elevators[].boarding_time_s` (`mean`, `std`, `min`) | s | Boarding and alighting time per **Passenger** |

The contract config is closed, so the generator's and the methods' settings are command-line
options rather than new file formats ([ADR 0002](adr/0002-class-contract-formats-only.md)):

| Option | Default | Meaning |
|---|---|---|
| `generate --profile` | `workday` | `up_peak`, `lunch`, `down_peak`, `interfloor` or `workday` |
| `generate --duration` | 3600 | Seconds of traffic |
| `generate --rate-pct` | 12 | Arrivals as a % of `occupants` per 5 minutes |
| `generate --per-minute` | — | An absolute rate, for configs without `occupants` |
| `simulate --method` | `nearest` | `nearest`, `eta` or `etd` |
| `simulate --wait-weight`, `--ride-weight` | 1, 1 | ETD's α and β |
| `simulate --remote`, `--timeout` | —, 5 | Use a remote **Allocator** |
| `simulate --html`, `compare --html` | — | Write the replay page |
| `compare --methods` | `nearest,eta,etd` | Methods to race; `etd:2` is ETD with α = 2 |

**Traffic profiles** (shares of up-from-lobby / down-to-lobby / inter-floor trips, from [1]
and [3]):

| Profile | Up from lobby | Down to lobby | Inter-floor |
|---|---|---|---|
| `up_peak` | 0.85 | 0.10 | 0.05 |
| `lunch` | 0.40 | 0.40 | 0.20 |
| `down_peak` | 0 | 1 | 0 |
| `interfloor` | 0 | 0 | 1 |
| `workday` | up_peak, then lunch, then down_peak, in equal thirds | | |

- **Arrivals** form a Poisson process: exponential gaps at a constant rate λ. For `workday`,
  the trip mix changes every third of the duration.
- **Rate:** λ = pct/100 × occupants / 300 per second.
- **Ids and order:** `R1`, `R2`, … in time order. Times are rounded to 0.01 s, and rows are
  sorted by time, then by id as text, as the contract requires.
- **Floors** are uniform over the non-lobby floors. A pair that no **Elevator** serves is drawn
  again.

## Output (item 10)
`output.csv` is the contract file: the request columns plus `elevator_id`, `event` and
`floor`.

```csv
request_id,time_s,src,dst,elevator_id,event,floor
R1,3.10,0,7,E1,ASSIGN,0
R1,5.10,0,7,E1,PICKUP,0
R1,22.29,0,7,E1,DROPOFF,7
```

- **The allocation** is the `elevator_id` of each `ASSIGN` row.
- **One line per stop** (brief item 10): the `PICKUP` and `DROPOFF` rows that share an
  `elevator_id`, `floor` and `time_s` make up one **Stop**. That is the contract's own rule.
  A **Stop** where nobody boards or leaves can't appear in `output.csv`. The GUI shows those
  from the run trace instead.
- **Row order:** `time_s`, then `ASSIGN` < `PICKUP` < `DROPOFF`, then `request_id`.
- **Left behind:** a **Request** whose **Passenger** was left behind has only its `ASSIGN`
  row. Its **Re-request** `<id>.<k>` has all three rows.
- **Times** are written with two decimals.

## References
1. R. Smith, R. Peters, "ETD Algorithm with Destination Dispatch and Booster Options,"
   ELEVCON 2002.
2. R. Smith, R. Peters, "Enhancements to the ETD Dispatcher Algorithm," ELEVCON 2004.
3. R. Peters, R. Smith, "Designing Elevator Installations Using Modern Estimates of Passenger
   Demand," ELEVCON 2010.
