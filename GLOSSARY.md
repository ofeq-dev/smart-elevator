# Smart Elevator Allocation

Online allocation of elevators to destination-dispatch calls in a multi-storey building, so that
passengers reach their destinations as soon as possible. Formats follow the class contract.

## People and calls

**Passenger**:
One person who wants to travel from a source floor to a destination floor. A **Passenger** makes
one or more **Requests**.
_Avoid_: user, rider, person

**Request**:
One destination-dispatch call by a **Passenger**: at a time, from `src`, to `dst`. Each has a
unique id within a run.
_Avoid_: call, hall call, trip

**Re-request**:
A new **Request** made by a **Passenger** whose **Assigned Elevator** departed full without them.
Its id is the original id plus `.k` for the k-th **Request** of that **Passenger** (`R17` → `R17.2`).
_Avoid_: retry, re-call

**Journey**:
A **Passenger**'s travel from their first **Request** to their final **Drop-off**. Its duration
(the **Journey time**) is what the system minimises.
_Avoid_: trip, ride

**Waiting time**:
From a **Request** until the doors of its **Assigned Elevator** open at `src` (the **Pick-up**).

**Transit time**:
From the **Pick-up** until the doors open at `dst` (the **Drop-off**).
_Avoid_: ride time, travel time

## Elevators

**Elevator**:
One car in the building, with its own served floors, capacity, door times and motion profile.
_Avoid_: car, lift, cabin

**Assigned Elevator**:
The **Elevator** an **Allocator** chose for a **Request**. The assignment is final.

**Stop**:
An **Elevator** opening its doors at a floor. **Pick-ups** and **Drop-offs** happen at **Stops**;
a **Stop** may have neither.

**Pick-up** / **Drop-off**:
A **Passenger** boarding at `src` / leaving at `dst`, timed at the moment the doors open.

**Capacity**:
The most **Passengers** an **Elevator** carries at once: the lower of its person limit and its
weight limit divided by the assumed mass of a **Passenger** (75 kg).

## Allocation

**Allocator**:
The component that answers each **Request** with an **Assigned Elevator**, seeing the building only
through **Elevator State** reports.
_Avoid_: dispatcher, controller, algorithm

**Elevator State**:
A report of one **Elevator**'s last floor passed, its ordered **Stop** queue and, optionally, its
head count and load.

**Plan**:
An **Allocator**'s prediction of one **Elevator**'s ordered **Stops**, including who boards and
leaves at each one, corrected from every **Elevator State**.
_Avoid_: route, schedule

**Allocation method**:
The rule an **Allocator** uses to choose: **ETD**, **ETA** or **Nearest**.
_Avoid_: strategy, policy, algorithm

**ETD** (Estimated Time to Destination):
The focus **Allocation method**: choose the **Elevator** minimising the new **Passenger**'s
predicted **Journey time** plus the **Delay to others**.

**Delay to others**:
The total increase in predicted **Drop-off** times of **Passengers** already assigned to an
**Elevator**, caused by adding the new **Request** to it. The paper calls it the system
degradation factor (SDF).

**ETA**:
A baseline **Allocation method** choosing the earliest predicted **Pick-up**, ignoring **Delay to
others**.

**Nearest**:
A baseline **Allocation method** choosing the **Elevator** closest to `src`.

**Collective control**:
How every **Elevator** moves, whatever the **Allocation method**: it keeps its direction while it
has **Stops** ahead, then reverses.
_Avoid_: LOOK, SCAN, sweep

## Traffic

**Traffic profile**:
A named pattern of demand: up-peak, lunch, down-peak, inter-floor, or workday (up-peak, then
lunch, then down-peak). Its intensity is given as a percentage of building occupants per five
minutes.
_Avoid_: scenario, load pattern
