# Testing strategy (brief item 9)

Run everything with the standard library only:

```bash
python3 -m unittest discover -s tests -t .
```

There are 47 tests and they take about 1 s.

| Level | What is checked | File |
|---|---|---|
| **Unit: kinematics** | Rest-to-rest time in the trapezoid and triangle cases; continuity at the boundary; monotone position; the braking-point rule used for stopping a moving car. | `test_kinematics.py` |
| **Unit: routing** | Insertion into idle, moving and stopped cars; shared stops for shared destinations; opposite direction goes to the next sweep; an extended sweep never carries anyone away from their destination; reach limit for moving cars; predicted times checked by hand. | `test_route.py` |
| **Unit: contract** | The vendored contract files are unchanged (SHA-256); the class example config is valid; extra keys, missing keys and every section 13 rule are rejected; CSV headers, sort order and round trips. | `test_contract_io.py` |
| **Unit: generator** | Same seed gives the same requests; output passes the contract checks, even with an express car; arrival rate; traffic mixes; segment switching. | `test_generator.py` |
| **Unit: metrics** | Wait, ride and total exactly as contract section 12 defines them. | `test_metrics.py` |
| **Allocator** | The contract response shape; never picks a car that skips a floor; the **paper's worked example** (ETA picks the closest busy car, ETD picks the free one); prediction error stays small; `core/` stays MicroPython-compatible (imports and syntax checked by AST). | `test_allocators.py` |
| **Simulation, hand-checked** | One passenger's exact `PICKUP`/`DROPOFF` times; fetching a caller; grouping three same-destination calls into one stop; doors reopening. | `test_simulator.py` |
| **Simulation, invariants** | On generated traffic, for both buildings, all four mixes and all methods: everyone is served exactly once; `ASSIGN ≤ PICKUP < DROPOFF` on the right floors and car; cars stop only on their floors; capacity is never exceeded; stops never overlap; runs are deterministic. | `test_simulator.py` |

## Still to add
- **ESP32 parity.** Send the same recorded message stream to the board and to the PC allocator
  and require identical answers. Measure round-trip latency.
- **Cross-team check.** Run other teams' contract configs and `requests.csv` files through
  `validate` and `compare`.
- **GUI.** Check the replay page manually: open it, play, scrub. It is generated from the same
  run data the tests cover.
