# Smart Elevator

[![tests](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml)

**You're in the lobby and want floor 2. Four elevators could come. Which one should?**

This system decides the moment you call, and it can't change its mind. It counts your journey
*and* the delay you cause everyone else. It runs in a simulator on a PC, and the same code runs
on a real ESP32 over Wi-Fi.

[![One real call, answered by three methods: Nearest, ETA and ETD](docs/assets/three-methods.gif)](https://ofeq-dev.github.io/smart-elevator/)

*The same call, answered three ways. ETA gets you there sooner, but costs the others 38 seconds
between them. ETD costs them 8, and over a full hour of calls the average journey is shorter.*

### [▶ See how it decides](https://ofeq-dev.github.io/smart-elevator/) &nbsp;·&nbsp; [▶ Try the simulator in your browser](https://ofeq-dev.github.io/smart-elevator/race.html)

**Contents:** [Results](#results) · [Run it](#run-it) · [How it works](#how-it-works) ·
[Requirements](#requirements) · [ESP32](#on-the-esp32) ·
[Use your own algorithm](#use-your-own-algorithm) · [Documents](#documents)

## Results
![Mean journey time by kind of traffic: ETD is lower than ETA in all five](docs/assets/results.png)

*Mean seconds from call to arrival in a 13-floor office with four elevators: an hour of
traffic, averaged over five seeds. Lower is better.*

- **Faster:** ETD beats ETA by 11–18% in nine of the ten building and traffic cases we tested.
  In the tenth it gains 3%.
- **Fairer:** its 90th percentile is lower than ETA's in every case, so the slowest journeys
  improve too.
- **Same on hardware:** the ESP32's output was byte-identical to the PC's on all five kinds of
  traffic.

<details>
<summary><b>The numbers</b></summary>

| Traffic | Nearest | ETA | **ETD** |
|---|---:|---:|---:|
| Up-peak | 149.9 | 55.1 | **48.1** |
| Lunch | 84.3 | 55.0 | **48.9** |
| Down-peak | 558.9 | 53.3 | **46.5** |
| Inter-floor | 96.7 | 65.0 | **55.2** |
| Workday | 128.0 | 55.5 | **47.9** |

</details>

The second building, the spread between seeds and the conclusion are in
[RESULTS.md](docs/RESULTS.md).

## Run it
You need **Python 3.8 or newer**. There is nothing to install.

```bash
git clone https://github.com/ofeq-dev/smart-elevator
cd smart-elevator
mkdir -p out

# 1. Generate an hour of office traffic
python3 -m elevator generate --config scenarios/office.config.json --profile workday --out out/requests.csv

# 2. Race the three methods on the same calls
python3 -m elevator compare --config scenarios/office.config.json --requests out/requests.csv --html out/race.html
```

Then open `out/race.html` in any browser:

[![The GUI: three methods serving the same calls side by side](docs/assets/gui-race.png)](https://ofeq-dev.github.io/smart-elevator/race.html)

| To… | Run `python3 -m elevator …` |
|---|---|
| Check files against the class contract | `validate --config scenarios/office.config.json --requests out/requests.csv` |
| Run one method and write `output.csv` | `simulate --config scenarios/office.config.json --requests out/requests.csv --method etd --out out/output.csv` |
| Reproduce every result (about 30 s) | `benchmark --out out/tables.md` |
| See every option | `--help`, or `simulate --help` |

**Run the tests** (a few seconds): `python3 -m unittest discover -s tests -t .`

## How it works
```mermaid
flowchart LR
  C[config.json] --> G[Generator] -->|requests.csv| S[Simulator]
  C --> S
  S <-->|"which elevator?"| A["Allocator<br/>(PC or ESP32)"]
  S -->|output.csv| M[Scorer]
  S --> V[GUI]
```

For each call, every elevator that serves both floors gets a cost, and the lowest wins:

> **cost = your wait + your ride + the delay you cause everyone already assigned to it**

| Method | Sends | Weakness |
|---|---|---|
| Nearest | The closest elevator | It may be going the other way |
| ETA | The first to reach you | Ignores the people you slow down |
| **ETD** | The lowest total cost | Someone may wait a little longer so that others arrive sooner |

ETD (*Estimated Time to Destination*) is from Smith and Peters, 2002. People going to the same
floor end up sharing an elevator, though no code tells them to: a stop that is already planned
costs the others little.

## Requirements
The [software requirements specification](docs/SRS.md) lists 17 functional and 7 non-functional
requirements, and links each one to the test or measurement that checks it. The main ones:

| The system must… | Status |
|---|---|
| Answer each call at once, with one final elevator | Tested |
| Follow the class's JSON/CSV contract, unchanged | Tested, with checksums |
| Respect capacity, doors, acceleration and boarding times | Tested against hand-worked times |
| Reproduce the ETD paper's worked example | Tested |
| Give the same output on the ESP32 as on the PC | Measured on an ESP32-S3 |
| Fit in 96 KB of memory | Tested on MicroPython |

There are 155 tests. GitHub runs them on every change, on Python 3.8, Python 3.14 and MicroPython.

## On the ESP32
The PC simulates the building and sends each call to the board over Wi-Fi. The board answers
with an elevator, in about 0.3 seconds on average.

```bash
python3 -m elevator deploy --port /dev/ttyUSB0
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv --remote <board-ip>:3333 --out out/board.csv
```

Flashing and Wi-Fi setup are in [firmware/README.md](firmware/README.md).

**No board?** Run the same service on your PC with `python3 -m elevator serve --method etd`, and
use `--remote 127.0.0.1:3333` from a second terminal.

## Use your own algorithm
Every file and message follows the [class contract](contract/), so another team's config,
request list or output works here as it is. To try your own method, write one function:

```python
from elevator import contract_io, metrics
from elevator.core.allocators import Allocator
from elevator.simulator import simulate

class ShortestQueue(Allocator):
    def cost(self, elevator_id, request):
        return len(self.states[elevator_id]["queue"])   # the lowest cost wins

config = contract_io.load_config("scenarios/office.config.json")
requests = contract_io.read_requests("out/requests.csv", config)
run = simulate(config, requests, ShortestQueue())
print(metrics.score(run.rows)["journey_mean"])
```

Not in Python? Any program that speaks the [TCP protocol](docs/DESIGN.md#esp32-design-item-11)
can answer through `--remote`.

## Documents
| Document | Brief items |
|---|---|
| [Requirements (SRS)](docs/SRS.md) | All, traced to tests |
| [Problem definition](docs/PROBLEM.md) | 2 |
| [Design](docs/DESIGN.md): components, classes, method, parameters, output, ESP32 | 3–6, 10, 11 |
| [Testing strategy](docs/TESTING.md) | 9 |
| [Results and conclusion](docs/RESULTS.md) | 12 |
| [ESP32 firmware](firmware/README.md) | 11 |
| [Glossary](GLOSSARY.md), [design decisions](docs/adr/), [research](docs/RESEARCH.md), [the brief](docs/ASSIGNMENT.md) | Background |

Items 7 and 8, the request generator and the simulation with its GUI, are in [Run it](#run-it).

<details>
<summary><b>Where the code is</b></summary>

| Path | What |
|---|---|
| `elevator/core/` | The allocation methods and elevator model. Runs on the PC and the ESP32. |
| `elevator/simulator.py` | The building simulator |
| `elevator/generator.py` | The request generator |
| `elevator/contract_io.py` | Reads, writes and validates contract files |
| `elevator/metrics.py`, `elevator/benchmark.py` | Scoring and the results tables |
| `elevator/viewer.py` | The GUI |
| `elevator/remote.py`, `elevator/deploy.py` | Talking to the ESP32, and copying the firmware to it |
| `firmware/` | The ESP32 boot script and server |
| `contract/` | The class contract, unchanged |
| `presentation/` | The ten-slide web page |
| `scenarios/` | Our office building |
| `tests/` | The test suite |

</details>

---
Built for Introduction to Software Engineering, Exercise 3.
