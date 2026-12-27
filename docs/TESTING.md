# Testing strategy (brief item 9)

## How to run
Python 3.8 or newer is enough. The project uses only the standard library and `unittest`.

```bash
python3 -m unittest discover -s tests -t .
```

The whole suite runs in under ten seconds.

GitHub runs it on every pull request and every push to `main`, on Python 3.8 and 3.14, plus
once with MicroPython installed ([tests.yml](../.github/workflows/tests.yml)).

**MicroPython:** if `micropython` is on the `PATH`, the MicroPython tests also run;
otherwise they are skipped. To build the Unix port without sudo (GCC 15 needs the
`-Wno-error`):
```bash
git clone --depth 1 --branch v1.24.1 https://github.com/micropython/micropython ~/src/micropython
cd ~/src/micropython/ports/unix && make submodules
make -C ../../mpy-cross CFLAGS_EXTRA=-Wno-error
make CFLAGS_EXTRA=-Wno-error MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_PY_SSL=0 \
    MICROPY_USE_READLINE=0
cp build-standard/micropython ~/.local/bin/
```
For an ESP32-like single-precision build, add `BUILD=build-float32` and
`-DMICROPY_FLOAT_IMPL=MICROPY_FLOAT_IMPL_FLOAT` to `CFLAGS_EXTRA`.

## Principles
- **Behaviour through public seams.** Tests drive the system through the interfaces another
  team, or the ESP32, would use. They never inspect private state, so the internals can change
  without breaking a test.
- **Expected values come from outside the code.** Every expected value is either worked out by
  hand from the contract's formulas (each test states its arithmetic in a comment) or taken from
  the focus paper's worked example. Nothing is computed the way the code computes it.
- **One behaviour per test, named as a sentence.** For example,
  `test_full_elevator_still_stops_and_opens_at_an_assigned_pickup`.
- **Test-first.** Each behaviour was written as a failing test before its code. Where a test
  passed straight away, we broke the code on purpose (mutation testing) to make sure the test
  can fail. Each mutation was a deliberate break, such as dropping the braking check or counting
  Stops by floor only, and each must make a test fail. This found tests that couldn't fail, and
  five modelling bugs, all now fixed.
- **Determinism.** The same config seed and inputs give byte-identical output. A test checks
  this, and it is what makes comparisons between **Allocation methods**, and between teams, fair.

## The seams
These are the four seams we agreed on. Nothing below them is tested on its own: kinematics
and **Collective control**, for example, are tested through seams 1 and 2.

| Seam | What it catches | What it misses |
|---|---|---|
| 1. The **Allocator** interface: `configure`, `on_state`, `allocate`, fed with contract messages passed through JSON | Wrong allocation decisions, a wrong model of an **Elevator**, inaccurate predictions | Physics: the simulator is the judge there |
| 2. `simulate(config, requests, allocator)` → `Run` | Motion and door timing, **Stops**, **Capacity**, **Re-requests**, message order, output format | Whether a method's choices are good: that's the benchmark's job |
| 3. The two ends of the pipeline: contract I/O and validation, the generator, the scorer | Every contract rule, traffic statistics, metric arithmetic | How the pieces interact |
| 4. The CLI, run as a subprocess | Wiring, exit codes, files written | Fine detail, which is covered above |

## The tests, by seam

### 1. Allocator interface
| Test | Expectation |
|---|---|
| `test_etd.FredTest` | The paper's worked example (§3.3) in contract terms. ETA sends the closest car (C3). ETD sends the car that delays nobody (C1). |
| `test_etd.GroupingTest` | Calls from the lobby to floors 8 and 3, alternating, are split by destination across two **Elevators**, with no grouping code. |
| `test_etd.CapacityPenaltyTest` | A full **Elevator** loses to a slower one because of the penalty, and a **Request** still gets an answer when every **Elevator** is full. |
| `test_etd.WeightsTest` | α = 3 (the pain index) changes the decision to the earlier pick-up. Costs are worked out by hand: 5α + 17 against 8α + 11. |
| `test_allocators.EtaTest` | ETA beats Nearest when the nearest **Elevator** is moving away. Only **Elevators** serving both floors are candidates. Ties go to config order. |
| `test_allocators.ElevatorModelTest` | The rules of ADR 0005, each against a hand-computed prediction: **Stops** served when the queue is a suffix, trimming to the head count, anonymous riders. |
| `test_allocators.PredictionAccuracyTest` | Over a busy 400-**Request** run, predicted pick-ups match the simulator's within a mean error under 3 s and a standard deviation under 5 s. |
| `test_remote.ServiceTest` | The ESP32 protocol answers a **Request** with exactly a contract `Response`, and malformed lines get an error reply. |

### 2. Simulator
| Test | Expectation |
|---|---|
| `test_simulator.SinglePassengerTest` | Pick-up and drop-off times worked out by hand for three cases: an **Elevator** already at `src`, one that travels there first, and a short trip that never reaches top speed. |
| `test_simulator.BoardingTimeTest` | ADR 0004: each **Passenger**'s draw is used both to board and to alight, and is clamped at `min`. |
| `test_simulator.AllocatorMessagesTest` | The config is sent once, then every **Elevator State** before each **Request**. The last floor passed is reported correctly mid-trip. A `Response` that breaks the contract is rejected. |
| `test_simulator.RunTest` | Three rows per **Request** in the right order, rows sorted as the contract requires, identical output for identical inputs. |
| `test_collective_control.*` | Shared **Stops**. Same-direction pick-ups made on the way, opposite-direction ones made after the turn. Turning at the farthest call. Never reversing while **Stops** remain ahead. Mid-trip **Stops** only while braking is still possible, and extending a trip exactly. Joining while the doors are open, reopening while they close, no reopening once moving. Express **Elevators**. 500 **Requests** in under 2 s. |
| `test_capacity.*` | The 75 kg weight limit and the person limit. **Re-requests** at the moment the doors finish closing, numbered `R3.2`, `R3.3`. Only `ASSIGN` for a left-behind **Request**. A full **Elevator** still stops and opens. A late joiner is turned away. The boarding draw is reused. An overloaded building still drops everyone off. |
| `test_remote.LoopbackTest` | Running through the TCP loopback **Allocator** gives output identical to running locally. |

### 3. Pipeline ends
| Test | Expectation |
|---|---|
| `test_contract_files` | The vendored contract files match their recorded SHA-256 checksums. |
| `test_contract_io` | Requests are read with typed fields, a wrong header is rejected, and output and request files are written byte for byte in contract form. |
| `test_validation.ConfigTest` | Starting from a valid config and breaking one thing at a time: unknown keys at every level, every required key, types (a boolean is not a number) and bounds, both forms of `Floors`, and every §13 rule. All problems are reported at once. |
| `test_validation.RequestsTest` | Order, unique ids, time ≥ 0, `src ≠ dst` and servability, each problem naming its CSV line. |
| `test_generator` | Same seed, same list. Sorted and valid. Rates and profile mixes within statistical bounds. Profiles behave as defined (down-peak, inter-floor, workday thirds). Only servable pairs. Clear errors. |
| `test_metrics` | A hand-built worked example, including a **Re-request** chain: **Journey**, waiting and transit times, the 90th percentile, **Re-request** and **Stop** counts. Revisiting a floor counts as a new **Stop**. |
| `test_viewer` | The page is self-contained and embeds every method's trace and each **Passenger**'s **Journey**, including who was left behind. |
| `test_presentation` | The presentation page loads nothing from the network. Its numbers match the simulator, [RESULTS.md](RESULTS.md) and the README. The recorded ESP32 choices equal local **ETD**'s. |

### 4. CLI
`test_cli`, `test_validation.ValidateCommandTest`, `test_remote.test_cli_simulate_remote` and
`test_viewer.test_cli_simulate_writes_the_replay` run `validate`, `simulate` (local, ETD
with weights, remote, `--html`) and `compare` as subprocesses, and check exit codes and the
files they write.

### 5. Firmware (no board needed)
| Test | Expectation |
|---|---|
| `test_firmware` | `firmware/server.py` uses only what MicroPython has. Under CPython and the MicroPython Unix port, a simulation through it is identical to the local run. Each connection gets a fresh **Allocator**. A MicroPython-style socket (with `readline`) is read directly, never through `makefile()`. |
| `test_micropython.MemoryTest` | An 800-**Request** stream replays in a 96 KB MicroPython heap, and the live heap does not climb with the number of **Requests**. |
| `test_allocators.PredictionLogTest` | The prediction log is empty unless `record_predictions` is set. |
| `test_firmware_main` | Against a fake `network` module, the boot script activates the station interface, turns modem sleep off *before* connecting, and skips `connect` if already joined. It polls every 0.25 s and gives up after 20 s, naming the network. It prints `<ip>:3333` but never the password, and serves only once Wi-Fi is up. The real `wifi_secrets.py` is git-ignored. |
| `test_deploy` | The board gets exactly `elevator/__init__.py`, every `elevator/core/*.py`, `server.py`, `wifi_secrets.py` and `main.py`, with `main.py` last. The `mpremote` commands are exact. A failed `mkdir` is tolerated and a failed copy is not. `deploy --dry-run` prints them. |

## Beyond unit tests
- **Benchmark** ([RESULTS.md](RESULTS.md)): 2 buildings × 5 **Traffic profiles** × 5 seeds
  × 4 methods, scored from `output.csv`. This answers whether ETD is actually better.
- **Interchangeability:** every file is a contract file and every boundary a contract
  message. Another team's config, requests, output or **Allocator** can be dropped in, and the
  same tests apply.
- **ESP32:** the hardware-in-the-loop run must give the same
  `output.csv` as the PC run ([firmware/README.md § 5](../firmware/README.md#5-check-the-board-matches-the-pc)).
  It did on all five **Traffic profiles**
  ([RESULTS.md](RESULTS.md#esp32-hardware-in-the-loop)).
