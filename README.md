# ESPT – WS2812 light show on an Adafruit Feather ESP32 V2

A random, colorful light show for a 24-LED WS2812 (NeoPixel) strip, running on
CircuitPython. It picks one of 24 effects at random every few seconds and fades
between them.

## Hardware

| Item | Details |
|------|---------|
| Board | Adafruit Feather ESP32 V2 (ESP32-PICO-V3-02, 8 MB flash, 2 MB PSRAM) |
| USB-serial | CH9102 → `/dev/ttyACM0` |
| Firmware | CircuitPython 10.3.2 (`adafruit_feather_esp32_v2`, en_US) |
| Strip | 24 × WS2812, GRB order |
| Battery | LiPo on the JST connector (charged over USB) |

### Wiring

The strip is powered by its own external 5 V USB supply. Only data and ground
go to the Feather:

```
Strip DIN  ── ~330 Ω ──  D12   (GPIO 12)
Strip GND  ───────────── GND   (common ground is required)
Strip 5V   ───────────── external 5 V supply (not the Feather)
```

- Each LED draws up to about 60 mA at full white, so 24 LEDs need about 1.4 A at
  brightness 1.0.
- D12 is an ESP32 strapping pin. If the board ever fails to boot with the strip
  connected, move the data line to D13, D14 or D27 and change `PIXEL_PIN`.
- If you see random flicker, add a 74AHCT125 level shifter. The ESP32's 3.3 V
  data signal is marginal for a 5 V strip.
- `board.NEOPIXEL` is the Feather's single on-board LED, not the strip.

## Files

| File | Purpose |
|------|---------|
| `code.py` | The light show. Runs automatically at boot. |
| `lib/neopixel.py` | Adafruit NeoPixel library v6.4.2 (WS2812 driver). |
| `settings.toml` | Wi-Fi / Web Workflow template (all lines commented out). |
| `sd/placeholder.txt` | Mount point for an optional SD card. |
| `upload.py` | Copies files from the PC to the board over serial. |
| `download.py` | Copies the board's whole filesystem to the PC over serial. |

## Settings (top of `code.py`)

```python
PIXEL_PIN = board.D12      # data pin for the strip
NUM_PIXELS = 24
BRIGHTNESS = 0.3           # 0.0 .. 1.0
SHOW_SECONDS = 8           # how long each effect runs before switching
```

If the colors look swapped, change `pixel_order=neopixel.GRB` to `neopixel.RGB`.

## Effects

| Group | Effects |
|-------|---------|
| Classic | `rainbow_cycle`, `sparkle`, `comet`, `theater_chase`, `color_wipe`, `breathe`, `confetti_fire`, `two_comets` |
| Running / fading | `larson_scanner`, `bouncing_balls`, `rainbow_wave`, `gradient_sweep`, `meteor_rain`, `center_ripple`, `wave_interference`, `fill_and_drain`, `aurora` |
| Sparkling Christmas lights | `xmas_twinkle`, `warm_glitter`, `candy_cane`, `red_green_chase`, `snowfall`, `gold_shimmer`, `slow_glo` |

The running and fading effects place soft, anti-aliased dots at fractional
positions using `soft_dot()`, so motion glides between LEDs instead of hopping.

### Adding an effect

Write a generator that sets `pixels[...]` and yields the frame delay in seconds,
then add it to the `EFFECTS` tuple:

```python
def my_effect():
    color = rand_color()
    while True:
        fade_all(0.8)
        pixels[random.randrange(NUM_PIXELS)] = color
        yield 0.03

EFFECTS = (..., my_effect)
```

Don't call `pixels.show()` in an effect; the main loop does that after each
frame.

Helpers you can use: `wheel(pos)`, `rand_color()`, `dim(c, f)`, `mix(a, b, t)`,
`add(a, b)`, `fade_all(f)` and `soft_dot(pos, color, width)`.

## Working with the board

The original ESP32 has no native USB, so the board **does not appear as a
`CIRCUITPY` drive**. Linux only sees the serial port `/dev/ttyACM0`. Your user
must be in the `dialout` group to open it.

All commands below are run from this folder.

```bash
# PC -> board (soft-reboots afterwards so code.py restarts)
python3 upload.py code.py
python3 upload.py lib/neopixel.py:/lib/neopixel.py settings.toml

# Board -> PC (overwrites local copies)
python3 download.py            # into the current folder
python3 download.py /some/dir  # into another folder

# Serial console / REPL (Ctrl-C stops code.py, Ctrl-D soft-reboots)
tio /dev/ttyACM0               # or: screen /dev/ttyACM0 115200
```

Both scripts need `pyserial` and take `--port` if the board is somewhere other
than `/dev/ttyACM0`.

Other ways to edit files on the board:

- **Thonny or Mu:** choose the "CircuitPython (generic)" interpreter on `/dev/ttyACM0`.
- **Web Workflow:** fill in `settings.toml` (Wi-Fi SSID, Wi-Fi password, web API
  password), upload it, then open `http://<board-ip>/` or
  <https://code.circuitpython.org>.
- **Bluetooth:** <https://code.circuitpython.org> in Chrome or Chromium; select the board when prompted.

`code.py` disables the Wi-Fi radio at startup to reduce power use. To use Web
Workflow, remove `wifi.radio.enabled = False` from `code.py` and reboot.

## Battery check

Read the LiPo voltage from the REPL. `VOLTAGE_MONITOR` sits behind a ÷2 divider,
so the reading is doubled:

```python
import board, analogio
vm = analogio.AnalogIn(board.VOLTAGE_MONITOR)
print(vm.value / 65535 * vm.reference_voltage * 2)
```

About 4.2 V means full and about 3.7 V is nominal. Below about 3.4 V, recharge.

Software can't read the charge state. Look at the orange **CHG** LED instead:
on means charging, off means done (or no battery), and fast flicker usually
means no battery is connected.

### Power saving

When `POWER_SAVE = True` (the default, at the top of `code.py`), startup does
the following:

- Turns off the Wi-Fi radio. Web Workflow is unavailable while code.py runs.
- Turns off Bluetooth. The BLE workflow and `CIRCUITPYad62` are unavailable
  while code.py runs.
- Lowers the CPU clock to `CPU_MHZ` (default 160 MHz). The main loop paces
  frames, subtracting compute time from each frame delay, so effects keep
  their speed. At 80 MHz the heavier effects (aurora, bouncing_balls,
  wave_interference) can't keep up and slow down.
- Switches off the on-board NeoPixel/STEMMA I2C power rail (`NEOPIXEL_I2C_POWER`).

The serial console, `upload.py` and `download.py` still work. Set
`POWER_SAVE = False` to keep the radios on, for example to use Web Workflow.

### Battery runtime log

`code.py` appends the uptime in minutes and the battery voltage to
`/battery_log.csv` every `LOG_EVERY` seconds (default 60). Each boot starts
with a `# boot, <V>` line. Set `BATTERY_LOG = None` to turn logging off.

To measure runtime:

1. Charge until the CHG LED goes off.
2. Unplug USB and let the board run until it stops.
3. Plug it back in and run `python3 download.py`.

The last line before the next `# boot` is the runtime. Each line is about 12
bytes, so a full day of logging is only about 17 KB. Delete the file now and
then.

With the strip on external power, the board draws roughly 50–70 mA at full
speed with radios on (4.5–6.3 h on a 350 mAh LiPo). With power saving on, the
draw should be lower and the runtime longer. Measure it with the log.

## Reflashing / updating CircuitPython

Install `esptool` once with `pipx install esptool`, then:

```bash
F=adafruit-circuitpython-adafruit_feather_esp32_v2-en_US-<version>.bin
curl -LO https://downloads.circuitpython.org/bin/adafruit_feather_esp32_v2/en_US/$F
esptool --port /dev/ttyACM0 erase-flash        # wipes all files on the board!
esptool --port /dev/ttyACM0 -b 460800 write-flash -z 0x0 $F
python3 upload.py lib/neopixel.py:/lib/neopixel.py code.py settings.toml
```

You'll find the latest version number at <https://circuitpython.org/board/adafruit_feather_esp32_v2/>.
Back up the board with `python3 download.py` before erasing.
