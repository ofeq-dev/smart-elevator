# Smart Elevator (Intro2SE Ex3)

[![tests](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml)

When a passenger calls a lift and enters a destination, this system chooses which elevator to
send. It decides online, the moment the call arrives. The choice is final, and the aim is the
shortest time from call to arrival. The method is **ETD**, Smith & Peters' *Estimated Time to
Destination*: send the elevator that minimises the new passenger's own time to destination
plus the delay it causes everyone already assigned to that elevator.

**See how it chooses:** [ofeq-dev.github.io/smart-elevator](https://ofeq-dev.github.io/smart-elevator/)
follows one real call through three methods, in ten short slides.

- **Shared formats.** Every input and output follows the class's JSON/CSV contract
  ([`contract/`](contract/)), so any team's config, request list, output or allocator can be
  swapped in.
- **Where it runs.** On a PC simulator with a GUI, and, through the same core code, on an
  ESP32 over Wi-Fi.
- **Language.** Python 3.8+, standard library only. There is nothing to install.

Brief: [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md). Due 27.12.2026.

## Results
On a 13-floor, 4-elevator office at the 12% design peak, the mean journey time (call to
arrival, in seconds) over 5 seeds is:

| Traffic | Nearest | ETA | **ETD** |
|---|---:|---:|---:|
| Up-peak | 149.9 | 55.1 | **48.1** |
| Lunch | 84.3 | 55.0 | **48.9** |
| Down-peak | 558.9 | 53.3 | **46.5** |
| Inter-floor | 96.7 | 65.0 | **55.2** |
| Workday | 128.0 | 55.5 | **47.9** |

- **ETD beats ETA**, the focus paper's baseline, by 11–18% in nine of the ten building and
  traffic cases. Its 90th percentile is lower everywhere.
- **Grouping:** passengers bound for the same floors share a car. Nothing in the code does
  this deliberately; it falls out of pricing the delay to others.
- **More:** the full tables, the second building and the conclusion are in
  [docs/RESULTS.md](docs/RESULTS.md).

**Demo video:** _link to come_.

## Quick start
```bash
# check a config (and a request list) against the class contract
python3 -m elevator validate --config scenarios/office.config.json

# generate an hour of traffic (up_peak, lunch, down_peak, interfloor or workday)
mkdir -p out
python3 -m elevator generate --config scenarios/office.config.json --profile workday \
    --out out/requests.csv

# race the methods on the same calls and open the replay in a browser
python3 -m elevator compare --config scenarios/office.config.json --requests out/requests.csv \
    --methods nearest,eta,etd --html out/race.html

# one method -> the contract output.csv (one row per event; rows sharing elevator, floor
# and time form one stop)
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv \
    --method etd --out out/output.csv

# the allocator as a TCP service (the ESP32 protocol), and a simulation that uses it
python3 -m elevator serve --method etd --port 3333 &
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv \
    --remote 127.0.0.1:3333 --out out/output-remote.csv

# on an ESP32 (see firmware/README.md): deploy, then simulate --remote <board-ip>:3333
python3 -m elevator deploy --port /dev/ttyUSB0 --dry-run

# regenerate the results tables (about 30 s)
python3 -m elevator benchmark --out out/tables.md

# the presentation page, as one offline HTML file
python3 -m presentation.build --out out/presentation.html

# tests (under 10 s)
python3 -m unittest discover -s tests -t .
```

## Documents
| Brief item | Where |
|---|---|
| 1. Repo | This repository |
| 2. Optimisation problem | [docs/PROBLEM.md](docs/PROBLEM.md) |
| 3–6, 10. Design, classes, allocation method, parameters, output | [docs/DESIGN.md](docs/DESIGN.md) |
| 7. Request list and generator | `generate` command; [DESIGN.md § Simulation parameters](docs/DESIGN.md#simulation-parameters-item-6) |
| 8. Simulation and GUI | `simulate`, `compare --html` |
| 9. Testing strategy | [docs/TESTING.md](docs/TESTING.md) |
| 11. ESP32 | [DESIGN.md § ESP32 design](docs/DESIGN.md#esp32-design-item-11); setup, flashing and deploy in [firmware/README.md](firmware/README.md). On an ESP32-S3 the output is identical to the PC's: [RESULTS.md](docs/RESULTS.md#esp32-hardware-in-the-loop). |
| 12. Conclusion | [docs/RESULTS.md](docs/RESULTS.md) |
| Vocabulary and decisions | [GLOSSARY.md](GLOSSARY.md), [docs/adr/](docs/adr/) |
| Research and focus paper | [docs/RESEARCH.md](docs/RESEARCH.md) |
| Demo video script | [docs/DEMO.md](docs/DEMO.md) |

## Layout
| Path | What |
|---|---|
| `contract/` | The class contract, copied unchanged, with checksums |
| `elevator/core/` | Kinematics, collective control, the allocator's model of each elevator, the allocation methods and the remote service. MicroPython-compatible. |
| `elevator/simulator.py` | Event-driven building simulator. It talks to allocators only through contract messages. |
| `elevator/generator.py` | Request generator for the traffic profiles |
| `elevator/contract_io.py` | Contract readers, writers and validation |
| `elevator/metrics.py` | Journey metrics from any `output.csv` |
| `elevator/viewer.py` | The GUI: a self-contained HTML race replay |
| `elevator/remote.py` | Remote allocator over TCP, and a loopback server |
| `elevator/benchmark.py` | The benchmark behind the results |
| `elevator/deploy.py` | Copies the firmware to an ESP32 (`deploy` command) |
| `firmware/` | ESP32 boot script and TCP server ([README](firmware/README.md)) |
| `presentation/` | The presentation page and [project site](https://ofeq-dev.github.io/smart-elevator/): `build.py` makes one HTML file from real runs |
| `scenarios/` | Our office building |
| `tests/` | `unittest` suite |
