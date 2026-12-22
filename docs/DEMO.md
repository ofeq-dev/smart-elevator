# Demo video script (about 2½ minutes)

**Goal:** in under three minutes, show the system working end to end, and *why* ETD wins.

## Before recording
- **Repo:** open a terminal at the repo root, run `mkdir -p out`, then `clear`.
- **Terminal:** about 20 pt font, light or dark theme, and the window at roughly 110 columns
  so the `compare` table fits on one line.
- **Browser:** open one, zoomed to fit three panels side by side.
- **Inputs:** make the race page now, so the recording doesn't wait on it:
  ```bash
  python3 -m elevator generate --config scenarios/office.config.json --profile up_peak \
      --duration 1200 --out out/demo.csv
  python3 -m elevator compare --config scenarios/office.config.json --requests out/demo.csv \
      --methods nearest,eta,etd --html out/race.html
  ```
- **Order:** record the terminal part first, then the browser part, then stitch them together.

## Script
| Time | Show | Say |
|---|---|---|
| 0:00 | The README results table | "This is a smart elevator allocator for Ex3. A passenger enters their destination, and the system picks an elevator straight away. That choice is final. The goal is the shortest time from call to arrival." |
| 0:15 | Scroll to the README layout | "It's built on one paper: Smith & Peters' ETD. Every file follows the class contract, so any team's building, calls or allocator can be swapped in." |
| 0:30 | Terminal: `python3 -m elevator validate --config scenarios/office.config.json` | "First, the building: a 13-floor office with four elevators, checked against the contract." |
| 0:40 | Terminal: `python3 -m elevator generate --config scenarios/office.config.json --profile up_peak --duration 1200 --out out/demo.csv` | "Twenty minutes of morning rush hour: 85% of passengers come in at the lobby. The seed makes it reproducible." |
| 0:55 | Terminal: `python3 -m elevator compare --config scenarios/office.config.json --requests out/demo.csv --methods nearest,eta,etd --html out/race.html` | "Three methods get the same calls. Nearest just sends the closest car. ETA sends the car that arrives first. ETD also counts how much a new passenger would delay everyone already on that car." Point at the mean journey column. |
| 1:15 | Browser: open `out/race.html` and press Play at 16× | "Here's the same rush hour replayed, method against method." |
| 1:25 | Point at the lobby dots in the Nearest panel | "Dots are people waiting. Nearest keeps sending the same car, and a queue builds at the lobby." |
| 1:40 | Point at the ETD panel's notches | "Each notch marks where a car's riders are going. ETD's cars have only one or two notches each: people heading to the same floors ride together. Nobody wrote code for that. It comes from pricing the delay to others." |
| 1:55 | Let it run to the end with the "fastest" badge showing, or drag the scrubber | "ETD finishes first, with the lowest mean journey." |
| 2:05 | Back to the README results table | "Across five traffic patterns, two buildings and five seeds, ETD beats ETA by 11–18% in nine of ten cases, with a lower 90th percentile everywhere. That matches the paper." |
| 2:20 | Terminal: `python3 -m unittest discover -s tests -t .` | "More than a hundred tests, written test-first: hand-worked timings, the paper's own example, and every contract rule." |
| 2:30 | Show the DESIGN.md ESP32 section | "The allocator's core runs unchanged on an ESP32, over Wi-Fi, using the same messages. Under MicroPython, even with the ESP32's single-precision floats, the remote output matches the PC run byte for byte." |
| 2:40 | End | |

## After recording
- **Upload:** put the video on YouTube as *Unlisted*.
- **README:** replace the "link to come" placeholder with the video link.
- **Submission form:** paste the link into "Additional materials".
- **ESP32:** if the board arrives before the deadline, add a 20-second segment showing
  `simulate --remote <board-ip>:3333` and the latency line it prints.
