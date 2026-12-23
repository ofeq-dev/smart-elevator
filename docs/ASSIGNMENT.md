# Ex3 — End-to-End Design of a Smart Elevator System

**Due:** 27.12.2026 · **Submit:** https://docs.google.com/forms/d/e/1FAIpQLSezlwi6SciQEW266JQsZBQKbr1Wy_wqXqnZ_jhzR0HenuHvgA/viewform
**Spec (Google Doc):** https://docs.google.com/document/d/1J5LF6BMzixGN7_mXXcP8eMa_RL1XAli6/edit
**Lecture:** Class 5 ("talking about Ex3"): https://ariel-ac-il.zoom.us/rec/share/B4dal1jjt8D0CcIuqAlaGkLmNXX4p7klsqp_kFPAn-wr_REdYoB8LOSqf4EAhSUa.IPaHyCzodONfjqZr?from=hub

## Goal
Design an end-to-end system for smart elevator allocation in a multi-story building with several
elevators. Allocation happens online (real time) when a call arrives. Objective: **minimize overall
waiting time** (from calling the elevator until reaching the destination).
Scope: simulator + optimization + hardware (microcontroller, wireless). Treat it as a *system* challenge.

## Features
- **Destination dispatch** — passengers enter the target floor up front (keypad/keycard/app); the
  system groups people going to the same/adjacent floors into one car.
- **Sensors & real-time monitoring** — speed, position, load, vibration, door obstruction.
- **AI / traffic algorithms** — use passenger patterns and rush hours to assign cars dynamically.

## ToDo (deliverables)
1. Construct a repo.
2. Define the optimization problem (allocating an elevator for a destination request).
3. High-level design: main software components, for both the simulator and an ESP32 implementation.
4. Low-level design: main classes, with their public methods and parameters.
5. Design the allocation method.
6. List all simulation parameters in **JSON** (format to be agreed in class).
7. Define a time-based request list (`time, src, target`) and an auto-generator that takes the simulation JSON as input.
8. Implement a full simulation (building + elevators + request list) that tests the allocation method on total waiting time. A GUI is required; its design is up to you.
9. Define a testing strategy.
10. Simulator output uses the request-list format plus the allocation, and one line per stop (with elevator ID).
11. Implement the allocation method on an **ESP** that talks to the PC simulator over **BLE or WiFi**. The PC sends source/destination requests to the ESP.
12. Conclude: a short description of the results.

## Q&A (from the spec)
- *A repo with all the JSON formats, public benchmarks, etc.?* See
  https://github.com/aviya1221/ASG_3OOP_Algortihms (contact: aviya1221@gmail.com).
  Each student/pair adds a `FirstName_LastName/` folder with
  their algorithm code, an optional README (idea and complexity), and results/logs. Don't touch other
  people's folders, pull before you push, and PRs are optional.
  Ours is posted in `Josh_Hall/`, as a pull request opened on 2026-12-23:
  https://github.com/aviya1221/ASG_3OOP_Algortihms/pull/1

## Submission form fields
- ID (9 digits), required · second ID (partner, optional)
- GitHub repo link, required
- Additional materials (YouTube, Drive, …). The label says "optional", but the form marks the
  field as required (checked 2026-12-23)
- Remarks
- The form says: "Make sure to go over the Q&A at the end of the doc."

## Reading
Papers: [1](https://dl.acm.org/doi/10.1145/3787256.3787267) · [2](https://www.mdpi.com/2571-5577/8/5/132) ·
[3](https://arxiv.org/pdf/2210.00065) · [4](https://ieeexplore.ieee.org/document/11452978) ·
[5](https://www.sciencedirect.com/science/article/abs/pii/S1474034621000409)
Schindler overview (NPR): https://www.npr.org/2007/01/11/6799860/smart-elevators-a-faster-way-up-and-down
General: [Medium – lift scheduling at scale](https://medium.com/@anuragkumbhare2043/designing-a-smart-elevator-system-lift-scheduling-at-scale-b9b26e008e88) ·
[Avigilon](https://www.avigilon.com/blog/smart-touchless-elevator-access-control) ·
[ElevatorMart](https://elevatormart.com/blogs/hidden-technology-that-controls-modern-elevators) ·
[Indeema](https://indeema.com/blog/smart-lift-systems-in-2025-how-office-building-elevators-get-smarter-indeema-software)
Sensors: [BSB Asansor](https://www.bsbasansor.com.tr/en-us/blog/smart-elevators-and-their-development-in-the-world) · ElevatorMart (above)
AI/traffic: [Elmasry](https://elmasryaitaly.com/2024/08/18/smart-elevator-control-systems-how-they-work-and-their-benefits/) · BSB Asansor (above)
Simulation video: https://www.youtube.com/watch?v=CyE4R8T1id0 — compares FCFS, one-way sweep (SCAN)
and same-destination-together (DD) in an "elevator race" (image [`assets/elevator-race.png`](assets/elevator-race.png)).
