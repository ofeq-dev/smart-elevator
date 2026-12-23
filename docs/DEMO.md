# Demo video script (about 2 min 40 s)

**Goal:** in under three minutes, show the system working end to end, on the PC and on the
real ESP32, and *why* ETD wins.

## Before recording
1. **Terminal:** about 20 pt font and roughly 110 columns, so the `compare` table fits on one
   line. Open it at the repo root.
2. **Board:** turn on the phone hotspot, put the PC on it, and plug the board in. It starts the
   server by itself. If the address below doesn't answer, press the board's reset button and
   read the new one from its console:
   `uvx mpremote connect /dev/ttyACM0 repl` (Ctrl+] to leave).
3. **Set up and rehearse the board run:** paste this. It should end with `board ready`.
   ```bash
   export BOARD=10.247.231.9:3333      # the address the board printed
   PS1='$ '; mkdir -p out
   python3 -m elevator generate --config scenarios/office.config.json --profile up_peak \
       --duration 180 --out out/board.csv
   python3 -m elevator simulate --config scenarios/office.config.json --requests out/board.csv \
       --method etd --out out/pc-output.csv
   python3 -m elevator simulate --config scenarios/office.config.json --requests out/board.csv \
       --remote $BOARD --out out/board-output.csv
   cmp out/pc-output.csv out/board-output.csv && echo board ready
   clear
   ```
4. **Browser:** one window with two tabs: the README on GitHub, and `out/race.html`, zoomed so
   the three panels and the time slider all fit. If `race.html` doesn't exist yet, run the
   `generate` and `compare` commands from the script first.
5. **Commands:** paste them from the script rather than typing them.

## Script
Record each row as its own clip if that's easier, then join them. The narration is about 320
words, an unhurried pace for the time.

| Time | Show | Say |
|---|---|---|
| 0:00 | README: the results table | "This is a smart elevator allocator for Exercise 3. A passenger enters their destination, and the system picks an elevator straight away. That choice is final. The goal is the shortest time from call to arrival." |
| 0:14 | README: scroll to the layout | "The method is ETD, from a paper by Smith and Peters. Every file follows the class contract, so any team's building, calls or allocator can be swapped in." |
| 0:25 | Terminal: command 1, `validate` | "First, the building: a 13-floor office with four elevators, checked against the contract." |
| 0:32 | Terminal: command 2, `generate` | "Twenty minutes of morning rush hour: 357 calls, most of them from the lobby. The seed makes it reproducible." |
| 0:41 | Terminal: command 3, `compare`. Point at the "journey mean" column | "Three methods get the same calls. Nearest sends the closest car. ETA sends the car that arrives first. ETD also counts how much a new passenger would delay everyone already on that car. Mean journey: 106 seconds, 55, and 48." |
| 1:00 | Browser: `race.html`. Press **Restart** at 16×, then after about 4 s switch the speed to 64× | "Here is the same rush hour, side by side. The dots are people waiting. Nearest ignores how busy a car is, so a queue builds up at the lobby." |
| 1:18 | Press **Pause** near 16:40, then use ← and → (10 s each) to land close to it. Point at the Nearest lobby, then at ETA's E2, then at the ETD panel | "Here, 38 people are stuck in Nearest's lobby. The notches show where riders are going. This ETA car has nine people heading to six floors. ETD's cars have three at most: people for the same floors ride together. Nobody coded that. It comes from pricing the delay to others." |
| 1:38 | Press **Play** and let it run to the end, about 6 s, until the "fastest" badge shows | "ETD finishes first, with the lowest mean journey." |
| 1:45 | Terminal: command 4, `simulate --remote`. It takes about 17 s. Hold up the board, or cut to a phone shot of it | "Now the real hardware. The same allocation code runs on this ESP32, under MicroPython. The PC sends it each call over Wi-Fi, and the board answers with an elevator." |
| 2:03 | Point at the latency line, then command 5, `cmp` | "That takes about 0.3 seconds per call. And the output is identical to the PC's, byte for byte." |
| 2:11 | Terminal: command 6, the tests (about 6 s) | "More than 140 tests, written test-first: hand-worked timings, the paper's own example, and every contract rule." |
| 2:20 | README: back to the results table | "Across two buildings, five traffic patterns and five seeds, ETD beats ETA by 11 to 18 percent in nine of ten cases, with a lower 90th percentile in all ten. Thanks for watching." |
| 2:36 | End | |

### Commands
```bash
# 1
python3 -m elevator validate --config scenarios/office.config.json
# 2
python3 -m elevator generate --config scenarios/office.config.json --profile up_peak --duration 1200 --out out/demo.csv
# 3
python3 -m elevator compare --config scenarios/office.config.json --requests out/demo.csv --methods nearest,eta,etd --html out/race.html
# 4
python3 -m elevator simulate --config scenarios/office.config.json --requests out/board.csv --remote $BOARD --out out/board-output.csv
# 5
cmp out/pc-output.csv out/board-output.csv && echo identical
# 6
python3 -m unittest discover -s tests -t .
```

## Notes
- **The replay starts by itself** when the page loads, which is why the script says Restart.
- **At 16:40** the screen should read 41, 0 and 6 waiting. ETA has the emptiest lobby at that
  moment and still loses, because its cars stop at more floors. That is the trade ETD makes.
- **If the board fails on the day:** a dropped connection stops the run with an error. Press
  reset on the board, wait a few seconds and run command 4 again.

## After recording
- **Upload:** put the video on YouTube as *Unlisted*. Open the link in a private window to check
  it plays.
- **README:** replace the "link to come" placeholder with the video link.
- **Submission form:** paste the link into "Additional materials". The form requires that field.
