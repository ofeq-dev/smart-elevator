# Results and conclusion (brief item 12)

## Setup
- **Buildings**:
  - the class contract's example: 23 floors, two **Elevators**, one of them an express that serves
    only 0 and 10–20, and 900 occupants
  - our 13-floor office with four **Elevators** and 720 occupants
    ([config](../scenarios/office.config.json))
- **Traffic**: five **Traffic profiles**, an hour each. Each building runs at a rate it can just
  about carry:
  - **office**: 12% of occupants per 5 minutes, the usual design peak for offices
  - **contract example**: 3%, because two cars can't carry more
- **Seeds**: 1–5. For each building, profile and seed, every method sees the *same* **Requests**
  and the same boarding times ([ADR 0004](adr/0004-boarding-time-draw-order.md)).
- **Methods**: **Nearest**, **ETA**, **ETD**, and ETD with α = 2 (the "pain index", waiting
  weighted double).
- **Metric**: **Journey time**, from a **Passenger**'s *first* **Request** to arriving
  ([ADR 0003](adr/0003-journeys-scored-from-first-request.md)). It is scored from the contract
  `output.csv` alone.

Reproduce every number below with `python3 -m elevator benchmark --out tables.md`. It takes
about 30 s.

## Tables

### Contract example (2 Elevators, one express), 3% of occupants per 5 minutes

Mean **Journey time**, s: mean ± SD over 5 seeds [mean 90th percentile]. Best per row in bold.

| Traffic | nearest | eta | etd | etd α=2 |
|---|---:|---:|---:|---:|
| Up-peak (330 calls) | 122.6 ± 10.6 [227] | 69.1 ± 4.8 [122] | **56.8 ± 3.8 [97]** | 58.9 ± 3.6 [100] |
| Lunch (323 calls) | 112.4 ± 10.1 [219] | 75.7 ± 3.0 [145] | **67.0 ± 2.8 [123]** | 69.0 ± 1.8 [127] |
| Down-peak (328 calls) | 339.5 ± 95.7 [900] | 63.7 ± 3.7 [105] | **56.0 ± 1.9 [89]** | 56.6 ± 1.5 [91] |
| Inter-floor (333 calls) | 170.8 ± 6.9 [322] | 146.2 ± 6.4 [289] | **141.9 ± 1.7 [284]** | 142.2 ± 1.1 [286] |
| Workday (328 calls) | 146.3 ± 14.1 [252] | 68.8 ± 3.5 [122] | **59.3 ± 3.2 [100]** | 60.7 ± 2.9 [104] |

Mean **Waiting time** / mean **Transit time**, s, and **Re-requests** per run.

| Traffic | nearest | eta | etd | etd α=2 |
|---|---:|---:|---:|---:|
| Up-peak | 73.0 / 49.6 / 16 | 36.4 / 32.7 / 0 | 30.3 / 26.5 / 0 | 31.2 / 27.7 / 0 |
| Lunch | 74.3 / 38.1 / 0 | 47.0 / 28.7 / 0 | 41.9 / 25.0 / 0 | 43.4 / 25.6 / 0 |
| Down-peak | 275.7 / 63.8 / 349 | 35.2 / 28.5 / 1 | 30.7 / 25.3 / 0 | 30.7 / 25.8 / 0 |
| Inter-floor | 118.9 / 51.8 / 1 | 99.2 / 47.0 / 0 | 96.0 / 45.9 / 1 | 96.4 / 45.8 / 0 |
| Workday | 98.4 / 47.9 / 43 | 39.7 / 29.1 / 0 | 33.9 / 25.3 / 0 | 34.6 / 26.1 / 0 |

### Office (13 floors, 4 Elevators), 12% of occupants per 5 minutes

Mean **Journey time**, s: mean ± SD over 5 seeds [mean 90th percentile]. Best per row in bold.

| Traffic | nearest | eta | etd | etd α=2 |
|---|---:|---:|---:|---:|
| Up-peak (1049 calls) | 149.9 ± 29.8 [380] | 55.1 ± 1.8 [95] | 48.1 ± 0.8 [75] | **47.2 ± 0.6 [75]** |
| Lunch (1048 calls) | 84.3 ± 3.2 [165] | 55.0 ± 1.7 [96] | 48.9 ± 1.0 [80] | **48.8 ± 1.4 [81]** |
| Down-peak (1052 calls) | 558.9 ± 163.2 [1888] | 53.3 ± 1.6 [85] | 46.5 ± 0.8 [73] | **45.4 ± 0.6 [71]** |
| Inter-floor (1061 calls) | 96.7 ± 3.8 [198] | 65.0 ± 2.6 [118] | 55.2 ± 1.9 [93] | **54.3 ± 1.8 [93]** |
| Workday (1048 calls) | 128.0 ± 16.5 [230] | 55.5 ± 1.3 [92] | 47.9 ± 0.8 [75] | **47.5 ± 1.2 [75]** |

Mean **Waiting time** / mean **Transit time**, s, and **Re-requests** per run.

| Traffic | nearest | eta | etd | etd α=2 |
|---|---:|---:|---:|---:|
| Up-peak | 100.6 / 49.4 / 494 | 9.4 / 45.7 / 51 | 19.5 / 28.7 / 0 | 14.3 / 32.9 / 0 |
| Lunch | 48.7 / 35.7 / 1 | 21.6 / 33.4 / 1 | 23.8 / 25.1 / 0 | 21.2 / 27.6 / 0 |
| Down-peak | 505.0 / 53.9 / 3974 | 22.1 / 31.2 / 4 | 22.2 / 24.3 / 0 | 19.4 / 26.0 / 0 |
| Inter-floor | 63.4 / 33.4 / 2 | 34.2 / 30.8 / 0 | 32.0 / 23.2 / 0 | 28.3 / 26.1 / 0 |
| Workday | 83.0 / 44.9 / 318 | 18.5 / 37.0 / 21 | 21.7 / 26.2 / 0 | 18.6 / 29.0 / 0 |

### ESP32 hardware-in-the-loop
An ESP32-S3 (MicroPython 1.29.0, `ESP32_GENERIC_S3` build) ran ETD over Wi-Fi on the office
building, 10 minutes of traffic per profile at the default rate. Measured on 2026-12-23.

| Traffic profile | Requests | Mean latency, ms | Max latency, ms | `output.csv` vs PC |
|---|---|---|---|---|
| Up-peak | 195 | 285 | 867 | identical |
| Lunch | 183 | 294 | 838 | identical |
| Down-peak | 183 | 275 | 833 | identical |
| Inter-floor | 157 | 286 | 829 | identical |
| Workday | 182 | 303 | 866 | identical |

Latency is the round trip per **Request**, measured on the PC. A ping to the board averaged
16 ms (max 115 ms), so most of the latency is probably the board's own work rather than the
link. The simulation clock is paused meanwhile, so latency does not affect the results.

## Conclusion
- **ETD is the best method in every building and traffic profile.** It beats ETA, the paper's
  own baseline, by 11–18% in mean **Journey time** in nine of the ten cases. The tenth,
  inter-floor traffic in the two-car building, gains 3%. ETD's 90th percentile is lower than
  ETA's everywhere. Its spread across seeds is smaller than ETA's, so the gain is not noise. **Nearest** is far
  behind. It ignores how busy an **Elevator** is, so in down-peak traffic it collapses into
  thousands of **Re-requests**.
- **Grouping is where the gain comes from,** as Smith & Peters found. In the office up-peak,
  ETA picks **Passengers** up sooner than ETD (9 s against 20 s on average). But it puts them
  in cars that stop at many floors, so their ride takes 46 s against ETD's 29 s. ETD waits a
  little to put **Passengers** for the same floors together, and wins overall. Nothing in the
  code asks for grouping: it falls out of pricing the **Delay to others**.
- **The benefit depends on the building as well as the traffic.** In the two-car building
  the paper's pattern holds:
  - The gain is largest where many **Passengers** share a source floor: up-peak (18%), the
    workday (14%) and down-peak (12%).
  - It nearly vanishes for inter-floor traffic (3%), because there is little to group.

  In the four-car office, inter-floor traffic still gains 15%. With more cars to choose from,
  pricing the **Delay to others** keeps **Passengers** off cars that already have many
  **Stops**, even when no two **Passengers** share a floor.
- **Waiting matters more to people than riding** [2]. In the office, ETD with α = 2 cuts
  mean waiting time by 11–27% and is even slightly better on **Journey time**, within the
  seed-to-seed spread. In the two-car building it costs up to 4% of **Journey time**. It is a
  reasonable default where waiting is what people notice most.
- **Limits:**
  - **Simulation only:** every number comes from our simulator, under the contract's motion
    model.
  - **Allocator's view:** the **Allocator** sees only the contract's **Elevator State**, and its
    predictions are within a few seconds of what actually happens
    ([ADR 0005](adr/0005-allocator-keeps-its-own-elevator-model.md)).
  - **Final allocations:** as the contract requires, assignments are never reconsidered, so a
    poor early choice can't be undone.
  - **No idle positioning:** idle **Elevators** are not moved anywhere in anticipation of
    demand, for example to the lobby before the morning peak.

## References
1. R. Smith, R. Peters, "ETD Algorithm with Destination Dispatch and Booster Options,"
   ELEVCON 2002.
2. R. Smith, R. Peters, "Enhancements to the ETD Dispatcher Algorithm," ELEVCON 2004.
