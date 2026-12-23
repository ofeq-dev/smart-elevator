# ESP32 firmware

The ESP32 runs the **Allocator** under MicroPython and answers the PC simulator over Wi-Fi.
It uses `elevator/core/` unchanged. The protocol is in
[DESIGN.md § ESP32 design](../docs/DESIGN.md#esp32-design-item-11).

| File | On the board | What it does |
|---|---|---|
| `main.py` | `/main.py` | Boot script: joins Wi-Fi with modem power saving off, prints the IP address, then serves ETD on port 3333 |
| `server.py` | `/server.py` | The TCP loop. It also runs on the PC: `python3 firmware/server.py --port 3333` |
| `wifi_secrets.py` | `/wifi_secrets.py` | Your network name and password. Git-ignored; copy it from `wifi_secrets.example.py` |
| (`elevator/__init__.py`, `elevator/core/*.py`) | `/elevator/...` | The allocation core |

`python3 -m elevator deploy --port <port> --dry-run` prints exactly what is copied.

## 1. Flash MicroPython (once)
```bash
pip install esptool mpremote
# download the ESP32_GENERIC .bin from https://micropython.org/download/ESP32_GENERIC/
esptool.py --chip esp32 --port /dev/ttyUSB0 erase_flash
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 460800 write_flash -z 0x1000 ESP32_GENERIC-*.bin
```
- **Other chips:** an ESP32-S3 or -C3 needs its own firmware, and is written at offset `0`,
  not `0x1000`. For the ESP32-S3 we tested:
  ```bash
  esptool --port /dev/ttyACM0 erase-flash
  esptool --port /dev/ttyACM0 --baud 460800 write-flash 0 ESP32_GENERIC_S3-20260824-v1.29.0.bin
  ```
- **WSL:** attach the USB serial adapter first, with `usbipd attach --wsl --busid <id>` from
  Windows.
- **Finding the port:** it is usually `/dev/ttyUSB0` or `/dev/ttyACM0` (`ls /dev/tty{USB,ACM}*`).

## 2. Deploy
```bash
cp firmware/wifi_secrets.example.py firmware/wifi_secrets.py   # then edit it
python3 -m elevator deploy --port /dev/ttyUSB0
```
- **What it runs:** two `mkdir` commands, which may fail harmlessly if the folders already
  exist. Then one `mpremote` session copies every file, `main.py` last, and resets the board.
- **Without the helper:** `--dry-run` prints the same commands, to run by hand.
- **Wi-Fi:** use a 2.4 GHz network; the ESP32 cannot join a 5 GHz one.

## 3. Read the IP address
```bash
mpremote connect /dev/ttyUSB0 repl     # Ctrl+] to leave
```
Press the board's reset button (EN). The console shows:
```
allocator listening on 192.168.1.42:3333
```
If it can't join within 20 s, it raises `OSError: could not join Wi-Fi network <name>`.
Check `wifi_secrets.py` and the band.

## 4. Run the simulation on the board
```bash
mkdir -p out
python3 -m elevator generate --config scenarios/office.config.json --profile up_peak \
    --duration 600 --out out/requests.csv
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv \
    --remote 192.168.1.42:3333 --timeout 10 --out out/output-esp32.csv
```
The last line reports the round-trip time per **Request**, measured on the PC:
```
latency per request: mean <m> ms, max <x> ms (simulation clock paused)
```
- **Results are unaffected by latency.** The simulation clock waits for each reply.
- **Each line is a full round trip:** Wi-Fi both ways, plus the board's ETD computation.
- **Modem sleep** must be off (`main.py` turns it off). With it on, replies wait for the
  next beacon, which can add up to about 100 ms.

## 5. Check the board matches the PC
```bash
python3 -m elevator simulate --config scenarios/office.config.json --requests out/requests.csv \
    --method etd --out out/output-pc.csv
cmp out/output-pc.csv out/output-esp32.csv && echo identical
```
- **Why they should match:** the board runs ETD with its default weights, so the PC run must
  use `--method etd` with no weight options.
- **Floats are unlikely to break the match.** Generic ESP32 MicroPython builds use
  single-precision floats; the PC uses double. A single-precision Unix build of MicroPython
  1.24.1 still gave byte-identical output on all five **Traffic profiles**.
- **If they differ anyway:**
  - To see how far apart the runs are, compare the `ASSIGN` rows, and score both files with
    `compare`.
  - A double-precision firmware build (`MICROPY_FLOAT_IMPL_DOUBLE`) removes the difference.

## Memory
- **Budget:** the core's live heap stays at about 35 KB however long the run, and an ESP32
  without PSRAM has about 100 KB free.
- **Checking it on the board:** in the REPL, `import gc; gc.collect(); gc.mem_free()`.
- **If a `MemoryError` appears:** look first for anything in `elevator/core/` that keeps
  per-**Request** history.

## Testing without the board
- **The boot script:** `tests/test_firmware_main.py` runs `main.py` against a fake `network`
  module.
- **The server:** `tests/test_firmware.py` runs `server.py` under CPython, and under the
  MicroPython Unix port if `micropython` is installed. On loopback a round trip takes about
  1 ms (max 3 ms). On the board, Wi-Fi adds to that.
- **Memory:** `tests/test_micropython.py` replays an 800-**Request** stream in a 96 KB heap.
- **Building MicroPython without sudo:** see
  [TESTING.md § How to run](../docs/TESTING.md#how-to-run).
- **Deploy:** `tests/test_deploy.py` checks the file list and the `mpremote` commands.
