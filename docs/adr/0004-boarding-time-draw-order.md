# One boarding-time draw per Passenger, in Request order

The contract requires that the same seed gives the same run "in any simulator", but it doesn't fix
how the random numbers are drawn. We seed one generator with `config.seed`. We draw one
standard-normal value `z` per **Passenger**, in the order of their first **Request** in
`requests.csv`. That **Passenger**'s boarding and alighting time on an **Elevator** is
`max(min, mean + std·z)`, using that **Elevator**'s `boarding_time_s`. Every **Allocation method**
therefore sees identical randomness, even though different methods put the same **Passenger** on
different **Elevators**. The draw happens before the **Passenger** knows which **Elevator** they get,
so the order cannot depend on the method. A **Re-request** reuses its **Passenger**'s draw.
