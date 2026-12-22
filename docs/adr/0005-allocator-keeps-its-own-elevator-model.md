# The Allocator keeps its own model of each Elevator

The contract's **Elevator State** gives only the last floor passed, the **Stop** queue and,
optionally, a head count. That is too little to predict **Journey times**. So the **Allocator**
keeps its own **Plan** for each **Elevator** and corrects it from every report. Several rules
make this work:

- **Shared code**: the **Allocator** and the simulator use the same **Collective control**
  insertion code.
- **Rebuild**: each report's queue rebuilds the **Plan**.
- **Served Stops**: when the queue is a suffix of the previous **Plan**, the **Stops** it no
  longer contains have been served.
- **Otherwise**: each **Passenger**'s status is derived again, and the on-board **Passengers**
  are trimmed to the reported head count.
- **Doors**: an **Elevator** whose next **Stop** is its current floor has its doors open.
- **Movement**: a moving **Elevator** is assumed to be cruising, so it can stop no sooner than
  one floor plus its braking distance ahead.

This duplicates simulator logic on purpose. The same code must run on the ESP32, where the
**Allocator** sees nothing but contract messages.

## Considered options
- **Trust the queue alone and keep no status tracking.** The prototype measured this. Stale
  **Passengers** built up, prediction error reached about 36 s, and **ETD** lost to **ETA**.
  With tracking, the standard deviation of the error in predicted **Pick-up** times was 2–5 s.
