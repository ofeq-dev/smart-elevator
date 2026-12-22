# Journeys are scored from the first Request

The contract says a **Passenger** left behind by a full **Elevator** makes a new **Request** with a
new id. It scores each **Request** separately, which would hide the cost of being left behind. We
score each **Passenger**'s **Journey**, from their first **Request** to their final **Drop-off**.
The **Re-request** id (`R17` → `R17.2`) links the **Requests** without adding a column to
`output.csv`. We also report the number of **Re-requests**. A saturated building can produce
thousands of them, and we report that as a result rather than suppressing it.

## Consequences
A **Request** whose **Passenger** was left behind has only its `ASSIGN` row in `output.csv`, not
the usual three. Its **Re-request** has its own three rows. Inventing `PICKUP` and `DROPOFF` rows
for a boarding that never happened would be false.
