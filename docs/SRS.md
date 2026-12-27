# Software requirements specification

What the system must do, and how each requirement is checked. Terms in bold are defined in the
[glossary](../GLOSSARY.md). The full user stories are in
[issue #1](https://github.com/ofeq-dev/smart-elevator/issues/1).

## 1. Introduction

### 1.1 Purpose
In a building with several elevators, a **Passenger** enters a destination floor on the landing.
The system must choose, at once and for good, which **Elevator** serves them. The aim is the
shortest total **Journey time**, from the first call to arrival
([formal definition](PROBLEM.md)).

### 1.2 Scope
| In scope | Out of scope |
|---|---|
| Choosing an **Elevator** for each **Request**, on a PC and on an ESP32 | Real elevator hardware, motors and safety systems |
| Simulating the building, its **Elevators** and **Passengers** | Changing an allocation once it has been made |
| Generating **Requests**, scoring runs and showing them in a GUI | Calls without a destination (up/down buttons) |
| Reading and writing the class contract's formats | Any file format the class has not agreed on |
| | Forecasting demand, or parking idle **Elevators** ahead of it |
| | Speed, vibration and door-obstruction sensors: the contract does not report them |

### 1.3 Users
| User | Needs |
|---|---|
| **Passenger** | To reach their floor soon, and to know at once which **Elevator** to take |
| Developer of an **Allocation method** | To test a method fairly against others, on identical **Requests** |
| Another team | To swap in their own config, **Requests**, output or **Allocator** |
| Grader | To run the system and check its claims in minutes |

### 1.4 Constraints
- **Contract:** the class's JSON/CSV contract ([`contract/`](../contract/)) is used unchanged
  ([ADR 0002](adr/0002-class-contract-formats-only.md)).
- **Platform:** Python 3.8 or newer, standard library only. The allocation core must also run on
  MicroPython.
- **Hardware:** an ESP32, connected to the PC over Wi-Fi.

## 2. External interfaces
| Interface | Format | Defined in |
|---|---|---|
| Building and **Elevators**, in | `config.json` | [`contract/`](../contract/) |
| **Requests**, in and out | `requests.csv` | [`contract/`](../contract/) |
| Allocations and **Stops**, out | `output.csv` | [`contract/`](../contract/) |
| Simulator ↔ **Allocator** | The contract's Elevator State, Request and Response messages | [`contract/`](../contract/) |
| PC ↔ ESP32 | The same messages, one JSON object per line, over TCP | [DESIGN.md](DESIGN.md#esp32-design-item-11) |
| User ↔ system | Command line, and a self-contained HTML page | [README](../README.md#run-it) |

## 3. Functional requirements
Test names are files in [`tests/`](../tests/), with the class where it helps.

### Input and output
| ID | The system shall… | Checked by |
|---|---|---|
| FR-1 | validate a config against the contract's schema and its extra rules, reporting every problem at once | `test_validation.ConfigTest` |
| FR-2 | check a request list for order, unique ids, `src ≠ dst` and servability, naming the line of each problem | `test_validation.RequestsTest` |
| FR-3 | write `output.csv` in the contract's columns and order | `test_contract_io`, `test_simulator.RunTest` |
| FR-4 | generate a request list from a config and a named **Traffic profile** | `test_generator` |

### Simulation
| ID | The system shall… | Checked by |
|---|---|---|
| FR-5 | move **Elevators** by the contract's motion model, with door and boarding times | `test_simulator` |
| FR-6 | move every **Elevator** by **Collective control**, so that methods differ only in allocation | `test_collective_control` |
| FR-7 | respect **Capacity**, and have a **Passenger** who is left behind make a **Re-request** | `test_capacity` |
| FR-8 | reach the **Allocator** only through contract messages, and reject an invalid Response | `test_simulator.AllocatorMessagesTest` |
| FR-9 | run until every **Passenger** has arrived | `test_capacity.OverloadTest` |

### Allocation
| ID | The system shall… | Checked by |
|---|---|---|
| FR-10 | answer every **Request** with exactly one **Elevator** that serves both floors | `test_allocators.EtaTest`, `test_etd.CapacityPenaltyTest` |
| FR-11 | with **ETD**, choose the lowest sum of the **Passenger**'s own **Journey time** and the **Delay to others** | `test_etd.FredTest`, the paper's worked example |
| FR-12 | group **Passengers** going to the same floors | `test_etd.GroupingTest` |
| FR-13 | offer **Nearest** and **ETA** as baselines | `test_allocators.EtaTest` |

### Results, GUI and hardware
| ID | The system shall… | Checked by |
|---|---|---|
| FR-14 | score any contract `output.csv` by **Journey time**, **Waiting time** and **Transit time** | `test_metrics` |
| FR-15 | compare several methods on the same **Requests** with one command | `test_cli.CompareCommandTest` |
| FR-16 | replay runs side by side in a GUI that works offline | `test_viewer` |
| FR-17 | run the allocation on an ESP32 that answers the PC over Wi-Fi | `test_firmware`, `test_firmware_main`, and the [hardware run](RESULTS.md#esp32-hardware-in-the-loop) |

## 4. Non-functional requirements
| ID | Requirement | Measured | Checked by |
|---|---|---|---|
| NFR-1 | **Speed:** simulate 500 **Requests** on 4 **Elevators** in under 2 s | About 0.1–0.3 s | `test_collective_control.ManyElevatorsTest` |
| NFR-2 | **Memory:** a long run fits in a 96 KB MicroPython heap | About 35 KB, flat | `test_micropython.MemoryTest` |
| NFR-3 | **Repeatability:** the same inputs give byte-identical output | Identical | `test_simulator.RunTest`, `test_generator` |
| NFR-4 | **Portability:** the core runs unchanged on the PC and the ESP32, with the same output | Identical on all five **Traffic profiles** | `test_micropython.CoreTest`, and the [hardware run](RESULTS.md#esp32-hardware-in-the-loop) |
| NFR-5 | **Prediction accuracy:** predicted pick-ups are within 3 s of the simulator's on average | About 1 s | `test_allocators.PredictionAccuracyTest` |
| NFR-6 | **No dependencies:** nothing to install on the PC | Standard library only | The [test workflow](../.github/workflows/tests.yml) installs no packages |
| NFR-7 | **Contract integrity:** the contract files are unmodified | SHA-256 match | `test_contract_files` |

## 5. Brief to deliverable
| Brief item | Requirements | Where |
|---|---|---|
| 1. Repository | | This repository |
| 2. Optimisation problem | FR-10, FR-11 | [PROBLEM.md](PROBLEM.md) |
| 3. High-level design | | [DESIGN.md](DESIGN.md#high-level-design-item-3) |
| 4. Low-level design | | [DESIGN.md](DESIGN.md#low-level-design-item-4) |
| 5. Allocation method | FR-10 to FR-13 | [DESIGN.md](DESIGN.md#allocation-method-item-5-etd) |
| 6. Simulation parameters in JSON | FR-1 | [DESIGN.md](DESIGN.md#simulation-parameters-item-6) |
| 7. Request list and generator | FR-2, FR-4 | [`generator.py`](../elevator/generator.py) |
| 8. Simulation and GUI | FR-5 to FR-9, FR-14 to FR-16 | [`simulator.py`](../elevator/simulator.py), [`viewer.py`](../elevator/viewer.py) |
| 9. Testing strategy | | [TESTING.md](TESTING.md) |
| 10. Output format | FR-3 | [DESIGN.md](DESIGN.md#output-item-10) |
| 11. ESP32 | FR-17, NFR-2, NFR-4 | [firmware/README.md](../firmware/README.md) |
| 12. Conclusion | | [RESULTS.md](RESULTS.md#conclusion) |
