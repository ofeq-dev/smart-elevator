# Smart Elevator (Intro2SE Ex3)

End-to-end design of a smart elevator allocation system: optimization, simulator, GUI, and an
ESP32 implementation that will connect over Wi-Fi.

- **Allocation**: destination dispatch with **ETD**, Smith & Peters' *Estimated Time to
  Destination*. Each call goes to the car that minimises the caller's own time to destination
  plus the delay added for everyone already assigned to that car.
- **Formats**: all inputs and outputs follow the class's shared JSON/CSV contract
  ([`contract/`](contract/)), so any team's config, requests or allocator can be swapped in.

See [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md) for the brief. Due 27.12.2026.

## Quick start
Needs Python 3.8 or newer. There are no dependencies.

```bash
# check files against the class contract
python3 -m elevator validate --config scenarios/office.config.json

# generate a time-based request list (time, src, dst) from a traffic profile
python3 -m elevator generate --config scenarios/office.config.json \
    --traffic scenarios/workday.traffic.json --out out/requests.csv

# simulate one method: contract output.csv, one line per stop, GUI page
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv \
    --method etd --out out/output.csv --stops out/stops.csv --html out/run.html

# race several methods on the same requests (open out/race.html in a browser)
python3 -m elevator compare --config scenarios/office.config.json --requests out/requests.csv \
    --methods nearest,eta,etd --html out/race.html

# tests
python3 -m unittest discover -s tests -t .
```

Create `out/` first (`mkdir -p out`); it is git-ignored.

## Results so far
Building: [`scenarios/office.config.json`](scenarios/office.config.json), 13 floors and 4 cars.
Each profile runs 30–60 minutes at 10–12% of the population per 5 minutes. Numbers are the
**mean time from call to arrival at the destination, in seconds**, as mean ± SD over 5 seeds,
with the 90th percentile in brackets.

| Traffic | nearest | eta | **etd** |
|---|---|---|---|
| Up-peak | 84.9 ± 12.3 [166] | 45.5 ± 2.3 [75] | **39.7 ± 1.4 [60]** |
| Lunch | 70.0 ± 5.9 [136] | 43.6 ± 1.5 [76] | **42.3 ± 1.9 [69]** |
| Down-peak | 99.8 ± 12.1 [181] | 42.3 ± 1.4 [70] | **42.4 ± 1.1 [67]** |
| Inter-floor | 74.1 ± 4.6 [152] | 43.4 ± 2.1 [75] | **43.3 ± 1.3 [70]** |
| Workday (up → lunch → down) | 93.1 ± 4.1 [178] | 50.3 ± 2.0 [85] | **46.4 ± 1.0 [73]** |

- **vs nearest**: ETD halves the total time.
- **vs ETA**: ETD wins clearly in up-peak (−13%) and over the workday (−8%). In down-peak and
  inter-floor traffic the means are within noise, but ETD has the best 90th percentile in every
  profile.
- This matches the focus paper: grouping pays off most when many people share a source floor.

## Layout

| Path | What |
|---|---|
| `contract/` | The class contract, copied unchanged (see `SOURCE.md`). |
| `elevator/core/` | Kinematics, stop planning, allocators. MicroPython-compatible, so they can run on the ESP32. |
| `elevator/simulator.py` | Event-driven building simulator; talks to allocators only through contract messages. |
| `elevator/generator.py` | Request generator: a Poisson process whose rate changes with time, plus traffic mixes. |
| `elevator/contract_io.py` | Contract readers, writers and validator. |
| `elevator/metrics.py` | Metrics computed from `output.csv`. |
| `elevator/viewer.py` | GUI: self-contained HTML replay. |
| `scenarios/` | Example building and traffic profiles. |
| `docs/` | [Problem](docs/PROBLEM.md) · [Design](docs/DESIGN.md) · [Testing](docs/TESTING.md) · [Research](docs/RESEARCH.md) |
| `tests/` | `unittest` suite. |

## Status
Items 1–10 and the testing strategy are done. Still to do:
- **Item 11**: the ESP32 allocator over Wi-Fi.
- **Item 12**: the final conclusion.
