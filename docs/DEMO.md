# Demo video script (about 1 min 35 s)

**Goal:** show what each method does with one real call, why ETD wins, and that it runs on the
real ESP32.

The video is a screen recording of the presentation page,
[ofeq-dev.github.io/smart-elevator](https://ofeq-dev.github.io/smart-elevator/), with you
talking over it.

## Before recording
1. **Open the page** in a browser at 1920×1080 and press **F11** for full screen. It also works
   offline: `python3 -m presentation.build --out out/presentation.html`, then open that file.
2. **Move the mouse** out of the way and use only the keyboard.
3. **Rehearse once.** **→** goes to the next slide and **←** goes back. Nothing advances by
   itself. To replay a slide's animation, press **←** and then **→**.

## Script
Press **→** once before each row after the first. The narration is about 230 words, an unhurried
pace for the time.

| Time | Slide | On screen | Say |
|---|---|---|---|
| 0:00 | 1 | The question | "This is a smart elevator for a 13-floor office. You're in the lobby and want floor 2. Four elevators could come. The system has to choose one straight away, and the choice is final." |
| 0:14 | 2 | Nearest: the rule | "The simplest rule is Nearest: send the closest elevator. That's E2, four floors away." |
| 0:20 | 3 | Nearest: E2 goes up, then comes down for you | "But E2 is on its way up with five people. You wait 57 seconds before it even reaches you." |
| 0:28 | 4 | ETA: the rule | "ETA is smarter. It sends whichever arrives first: E1, in 13 seconds." |
| 0:33 | 5 | ETA: E1 collects you and four others, then stops at 2 | "That's quick for you. But four other people now stop at your floor on the way to theirs, and that costs them 38 seconds between them." |
| 0:44 | 6 | ETD: the rule. Point at the bars under the elevators | "ETD, from a paper by Smith and Peters, adds both together: your journey, plus the delay you cause everyone else. E4 has the lowest total." |
| 0:55 | 7 | ETD: E4 collects you | "E4 was already stopping at floor 2. You share that stop, so the others lose only eight seconds between them." |
| 1:04 | 8 | The whole rush | "Over a morning rush of 357 calls, that adds up. The average journey takes 106 seconds with Nearest, 55 with ETA, and 48 with ETD." |
| 1:15 | 9 | The board's answers replay | "The same code runs on this ESP32 board. It answers each call over Wi-Fi in about a third of a second, and every answer matches the PC's." |
| 1:26 | 10 | Results | "And it holds for every kind of traffic we tried. ETD beats ETA by 11 to 18 percent in nine of ten cases. Thanks for watching." |
| 1:37 | | End | |

## Optional: show the board
- **On the page:** put a photo or short clip in [`presentation/media/`](../presentation/media/)
  as `board.jpg` or `board.mp4` and rebuild. It appears on slide 9. Commit it to put it on the
  site too.
- **In the video:** or cut to your own phone clip of the board during slide 9.

## Where the numbers come from
- **Slides 1–7:** request R280, 14 min 45 s into the up-peak run below. All three methods judge
  the same moment of the ETD run. The times are the allocator's own predictions.
- **Slide 8:** the "journey mean" column of command 3.
- **Slide 9:** a recorded run, [`board-run.json`](../presentation/data/board-run.json). The page
  replays it at three times its real speed.
- **Slide 10:** [RESULTS.md](RESULTS.md).

On ETA's slide the counter ends at 28 s, and on ETD's at 37 s. Your own trip really is quicker
with ETA. ETD wins because the other passengers lose 8 s instead of 38 s.

### Commands to reproduce them
```bash
mkdir -p out
# 1. the building
python3 -m elevator validate --config scenarios/office.config.json
# 2. twenty minutes of morning rush: 357 calls
python3 -m elevator generate --config scenarios/office.config.json --profile up_peak --duration 1200 --out out/demo.csv
# 3. all three methods on the same calls
python3 -m elevator compare --config scenarios/office.config.json --requests out/demo.csv --methods nearest,eta,etd --html out/race.html
```

The board run, with the board on the same network (setup is in
[firmware/README.md](../firmware/README.md)):
```bash
export BOARD=10.247.231.9:3333      # the address the board printed
python3 -m elevator generate --config scenarios/office.config.json --profile up_peak --duration 180 --out out/board.csv
python3 -m elevator simulate --config scenarios/office.config.json --requests out/board.csv --method etd --out out/pc-output.csv
python3 -m elevator simulate --config scenarios/office.config.json --requests out/board.csv --remote $BOARD --out out/board-output.csv
cmp out/pc-output.csv out/board-output.csv && echo identical
```

## After recording
- **Upload:** put the video on YouTube as *Unlisted*. Open the link in a private window to check
  it plays.
- **README:** replace the "link to come" placeholder with the video link.
- **Submission form:** paste the link into "Additional materials". The form requires that field.
