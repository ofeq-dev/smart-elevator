# Smart Elevator

[![tests](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ofeq-dev/smart-elevator/actions/workflows/tests.yml)

**You're in the lobby and want floor 2. Four elevators could come. Which one should?**

Our system picks one the moment you call, weighing your trip against the delay to everyone
else. It runs on a PC simulator and on a real ESP32.

[![One real call, answered by three methods: Nearest, ETA and ETD](docs/assets/three-methods.gif)](https://ofeq-dev.github.io/smart-elevator/)

### [▶ Watch the demo](https://ofeq-dev.github.io/smart-elevator/demo.mp4) &nbsp;·&nbsp; [▶ Click through it](https://ofeq-dev.github.io/smart-elevator/) &nbsp;·&nbsp; [▶ Try the simulator](https://ofeq-dev.github.io/smart-elevator/race.html)

## How it chooses
> **cost = your wait + your ride + the delay to everyone else**

The lowest cost wins. We compare three methods:

- **Nearest** sends the closest elevator, even if it's going the other way.
- **ETA** sends the first to reach you, even if that holds up everyone on board.
- **ETD** sends the lowest total cost. This is our method, from Smith and Peters (2002).

## Results
![Mean journey time by kind of traffic: ETD is lower than ETA in all five](docs/assets/results.png)

*Average seconds from call to arrival. 13 floors, 4 elevators, an hour of traffic, 5 seeds.*

- **Quicker trips:** ETD beats ETA by 11–18% in nine of the ten cases we tested, and by 3% in the other.
- **Fewer long ones:** 90th-percentile times are lower in every case too.
- **Same answers on the ESP32:** its output matched the PC's byte for byte.

<details>
<summary><b>Exact numbers</b></summary>

| Traffic | Nearest | ETA | **ETD** |
|---|---:|---:|---:|
| Up-peak | 149.9 | 55.1 | **48.1** |
| Lunch | 84.3 | 55.0 | **48.9** |
| Down-peak | 558.9 | 53.3 | **46.5** |
| Inter-floor | 96.7 | 65.0 | **55.2** |
| Workday | 128.0 | 55.5 | **47.9** |

</details>

More in [the full results](docs/RESULTS.md).

## Run it
All you need is **Python 3.8+**.

```bash
git clone https://github.com/ofeq-dev/smart-elevator
cd smart-elevator && mkdir -p out

# make an hour of office traffic
python3 -m elevator generate --config scenarios/office.config.json --out out/requests.csv

# race the three methods on it
python3 -m elevator compare --config scenarios/office.config.json --requests out/requests.csv --html out/race.html
```

Open `out/race.html` in your browser:

[![The GUI: three methods serving the same calls side by side](docs/assets/gui-race.png)](https://ofeq-dev.github.io/smart-elevator/race.html)

<details>
<summary><b>More commands</b></summary>

```bash
# check files against the class contract
python3 -m elevator validate --config scenarios/office.config.json --requests out/requests.csv

# run one method and write output.csv
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv --method etd --out out/output.csv

# reproduce all our results (about 30 s)
python3 -m elevator benchmark --out out/tables.md

# run the tests (a few seconds)
python3 -m unittest discover -s tests -t .
```

</details>

## On the ESP32
```mermaid
flowchart LR
  P["PC: simulates the building"] -->|"call, over Wi-Fi"| E["ESP32: picks an elevator"]
  E -->|"answer, in about 0.3 s"| P
```

- **Set it up:** follow the [firmware guide](firmware/README.md).
- **No board?** Run `python3 -m elevator serve --method etd`, then add `--remote 127.0.0.1:3333`
  to `simulate` in a second terminal.

## Try your own algorithm
Everything uses the [class JSON/CSV contract](contract/), so other teams' files work here too.
A new method is one function:

```python
from elevator import contract_io, metrics
from elevator.core.allocators import Allocator
from elevator.simulator import simulate

class ShortestQueue(Allocator):
    def cost(self, elevator_id, request):
        return len(self.states[elevator_id]["queue"])   # lowest cost wins

config = contract_io.load_config("scenarios/office.config.json")
requests = contract_io.read_requests("out/requests.csv", config)
run = simulate(config, requests, ShortestQueue())
print(metrics.score(run.rows)["journey_mean"])
```

## Documents
- **[Requirements (SRS)](docs/SRS.md):** what it must do, and the test behind each requirement
- **[Problem](docs/PROBLEM.md):** the optimisation problem, formally
- **[Design](docs/DESIGN.md):** components, classes, the method, parameters and output
- **[Testing](docs/TESTING.md):** how we test, and what the tests cover
- **[Results](docs/RESULTS.md):** every table, and our conclusion
- **[ESP32 firmware](firmware/README.md):** flashing, deploying and running

Background: [glossary](GLOSSARY.md) · [design decisions](docs/adr/) ·
[research](docs/RESEARCH.md) · [the brief](docs/ASSIGNMENT.md)

<details>
<summary><b>Where the code is</b></summary>

- `elevator/core/`: the methods and elevator model, shared by the PC and the ESP32
- `elevator/`: simulator, request generator, scoring, GUI and command line
- `firmware/`: the ESP32 boot script and server
- `contract/`: the class contract, unchanged
- `presentation/`: the web page
- `scenarios/`: our office building
- `tests/`: the test suite

</details>

---
Introduction to Software Engineering, Exercise 3.
