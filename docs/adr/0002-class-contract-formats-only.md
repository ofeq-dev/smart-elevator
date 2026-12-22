# Only class-contract file formats

Every file we read or write is a class-contract format: `config.json` (`SimulationConfig`),
`requests.csv` and `output.csv`. We add no project-specific file formats, so another team can run
any of our files unchanged. This has two consequences.

- **Generator settings** are command-line options with named **Traffic profiles**, not a
  separate traffic file. The contract config is closed and cannot hold them.
- **"One line per stop"** (brief item 10) is met by the contract's rule that `output.csv` rows
  sharing elevator, floor and time form one **Stop**. We don't write a separate stops file, even
  though `output.csv` cannot show a **Stop** where nobody boards or leaves.

## Considered options
- A separate `traffic.json`, and a separate `stops.csv`, both clearly marked as non-contract. The
  prototype did this, and it was dropped: the class has not agreed on either format.
