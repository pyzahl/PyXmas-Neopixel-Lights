# Random colorful WS2812 light show - Adafruit Feather ESP32 V2, CircuitPython 10
# Wiring: strip powered from its own external 5V USB supply.
#         strip DIN -> PIXEL_PIN (D12, ~330 ohm series resistor recommended)
#         strip GND -> Feather GND (common ground is required!)
#         Feather does NOT power the strip; BRIGHTNESS can go higher if the
#         external supply allows (~60 mA per LED at full white).
import time
import math
import random
import board
import analogio
import neopixel
import supervisor
import wifi

wifi.radio.enabled = False

PIXEL_PIN = board.D12      # data pin for the strip
NUM_PIXELS = 24
BRIGHTNESS = 0.6           # 0.0 .. 1.0 (keep low on USB power)
SHOW_SECONDS = 8           # how long each effect runs before switching
BATTERY_LOG = "/battery_log.csv"   # set to None to disable runtime logging
LOG_EVERY = 60             # seconds between log entries

# ---------------- power saving (matters on battery) ----------------
POWER_SAVE = True          # radios off + lower CPU clock
CPU_MHZ = 160              # 240 = full speed, 160 = smooth effects, 80 = effects slow down

if POWER_SAVE:
    import microcontroller
    try:
        import wifi
        wifi.radio.enabled = False          # no Wi-Fi (Web Workflow unavailable)
    except Exception as e:
        print("wifi off failed:", e)
    try:
        import _bleio
        _bleio.adapter.enabled = False      # no BLE (BLE file workflow unavailable)
    except Exception as e:
        print("ble off failed:", e)
    try:
        microcontroller.cpu.frequency = CPU_MHZ * 1_000_000
    except Exception as e:
        print("cpu clock change failed:", e)
    try:                                    # on-board NeoPixel + STEMMA I2C rail off
        import digitalio
        _rail = digitalio.DigitalInOut(board.NEOPIXEL_I2C_POWER)
        _rail.switch_to_output(False)
    except Exception as e:
        print("rail off failed:", e)
    try:
        print("Power save: wifi=%s ble=%s cpu=%d MHz" % (
            wifi.radio.enabled, _bleio.adapter.enabled,
            microcontroller.cpu.frequency // 1_000_000))
    except Exception:
        pass

pixels = neopixel.NeoPixel(PIXEL_PIN, NUM_PIXELS, brightness=BRIGHTNESS,
                           auto_write=False, pixel_order=neopixel.GRB)


def wheel(pos):
    """0..255 -> rainbow color."""
    pos %= 256
    if pos < 85:
        return (255 - pos * 3, pos * 3, 0)
    if pos < 170:
        pos -= 85
        return (0, 255 - pos * 3, pos * 3)
    pos -= 170
    return (pos * 3, 0, 255 - pos * 3)


def rand_color():
    return wheel(random.randint(0, 255))


def dim(c, f):
    return (int(c[0] * f), int(c[1] * f), int(c[2] * f))


# ---------------- effects: each is a generator yielding a frame delay ------

def rainbow_cycle():
    step = random.choice((2, 4, 6))
    j = 0
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = wheel(i * 256 // NUM_PIXELS + j)
        j += step
        yield 0.02


def sparkle():
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = dim(pixels[i], 0.75)
        for _ in range(random.randint(1, 3)):
            pixels[random.randrange(NUM_PIXELS)] = rand_color()
        yield 0.04


def comet():
    color = rand_color()
    pos, d = 0, 1
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = dim(pixels[i], 0.6)
        pixels[pos] = color
        pos += d
        if pos in (0, NUM_PIXELS - 1):
            d = -d
            color = rand_color()
        yield 0.03


def theater_chase():
    color = rand_color()
    q = 0
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = color if (i + q) % 3 == 0 else (0, 0, 0)
        q = (q + 1) % 3
        if q == 0 and random.random() < 0.15:
            color = rand_color()
        yield 0.08


def color_wipe():
    while True:
        color = rand_color()
        order = range(NUM_PIXELS) if random.random() < 0.5 else range(NUM_PIXELS - 1, -1, -1)
        for i in order:
            pixels[i] = color
            yield 0.03


def breathe():
    period = 80                                    # frames per breath
    n = 0
    while True:
        if n % period == 0:
            color = rand_color()
        x = (n % period) / period                  # 0..1
        level = (1 - abs(2 * x - 1)) ** 2          # 0..1..0
        pixels.fill(dim(color, level))
        n += 1
        yield 0.02


def confetti_fire():
    hue = random.randint(0, 255)
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = dim(wheel(hue + random.randint(-20, 20)), random.uniform(0.2, 1.0))
        hue += 1
        yield 0.05


def two_comets():
    c1, c2 = rand_color(), rand_color()
    a, b = 0, NUM_PIXELS - 1
    while True:
        for i in range(NUM_PIXELS):
            pixels[i] = dim(pixels[i], 0.55)
        pixels[a] = c1
        pixels[b] = c2
        a = (a + 1) % NUM_PIXELS
        b = (b - 1) % NUM_PIXELS
        yield 0.04


# ---------------- smooth running / fading effects ----------------------------
# These draw "soft" dots at fractional positions (anti-aliased), so motion
# glides between LEDs instead of hopping.

def add(a, b):
    return (min(255, a[0] + b[0]), min(255, a[1] + b[1]), min(255, a[2] + b[2]))


def mix(a, b, t):
    """Linear blend a -> b, t in 0..1."""
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def fade_all(f):
    for i in range(NUM_PIXELS):
        pixels[i] = dim(pixels[i], f)


def soft_dot(pos, color, width=1.5):
    """Add a glowing dot centred at float position pos."""
    lo = max(0, int(pos - width))
    hi = min(NUM_PIXELS - 1, int(pos + width) + 1)
    for i in range(lo, hi + 1):
        d = abs(i - pos)
        if d < width:
            pixels[i] = add(pixels[i], dim(color, 1 - d / width))


def larson_scanner():
    """Smooth back-and-forth scanner eye with a fading trail."""
    color = random.choice(((255, 0, 0), rand_color()))
    t = 0.0
    speed = random.uniform(0.05, 0.09)
    while True:
        pos = (1 - math.cos(t)) / 2 * (NUM_PIXELS - 1)   # eases at the ends
        fade_all(0.72)
        soft_dot(pos, color, 1.8)
        t += speed
        yield 0.015


def bouncing_balls():
    """Several glowing balls with different speeds bouncing between the ends."""
    balls = []
    for _ in range(random.randint(2, 4)):
        balls.append([random.uniform(0, NUM_PIXELS - 1),
                      random.choice((-1, 1)) * random.uniform(0.15, 0.45),
                      rand_color()])
    while True:
        fade_all(0.6)
        for b in balls:
            b[0] += b[1]
            if b[0] <= 0 or b[0] >= NUM_PIXELS - 1:
                b[1] = -b[1]
                b[0] = max(0, min(NUM_PIXELS - 1, b[0]))
                b[2] = rand_color()            # new color on every bounce
            soft_dot(b[0], b[2], 1.6)
        yield 0.02


def rainbow_wave():
    """Rainbow running sideways with a travelling brightness wave on top."""
    direction = random.choice((-1, 1))
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            x = i * direction
            level = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(x * 0.5 - t * 2.0))
            pixels[i] = dim(wheel(int(x * 10 - t * 40)), level)
        t += 0.05
        yield 0.015


def gradient_sweep():
    """A new color sweeps in with a soft edge, alternating left / right."""
    old = rand_color()
    pixels.fill(old)
    edge = 6.0                                  # width of the soft blend zone
    while True:
        new = rand_color()
        from_left = random.random() < 0.5
        p = -edge
        while p < NUM_PIXELS + edge:
            for i in range(NUM_PIXELS):
                x = i if from_left else NUM_PIXELS - 1 - i
                t = min(1.0, max(0.0, (p - x) / edge + 0.5))
                pixels[i] = mix(old, new, t)
            p += 0.35
            yield 0.015
        old = new


def meteor_rain():
    """Bright meteor head with a sparkly, randomly decaying tail."""
    while True:
        color = rand_color()
        direction = random.choice((-1, 1))
        pos = 0.0 if direction > 0 else NUM_PIXELS - 1.0
        for _ in range(int((NUM_PIXELS + 14) / 0.4)):
            for i in range(NUM_PIXELS):
                if random.random() < 0.5:
                    pixels[i] = dim(pixels[i], random.uniform(0.55, 0.85))
            if 0 <= pos < NUM_PIXELS:
                soft_dot(pos, color, 1.3)
                soft_dot(pos, (255, 255, 255), 0.6)   # white-hot core
            pos += 0.4 * direction
            yield 0.02


def center_ripple():
    """Rings of color spreading from the middle out to both ends."""
    mid = (NUM_PIXELS - 1) / 2
    rings = []
    n = 0
    while True:
        if n % random.choice((18, 25, 35)) == 0:
            rings.append([0.0, rand_color()])
        fade_all(0.7)
        for r in rings:
            soft_dot(mid - r[0], r[1], 1.5)
            soft_dot(mid + r[0], r[1], 1.5)
            r[0] += 0.3
        rings = [r for r in rings if r[0] < mid + 2]
        n += 1
        yield 0.02


def wave_interference():
    """Two colored sine waves running in opposite directions and blending."""
    c1, c2 = rand_color(), rand_color()
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            a = 0.5 + 0.5 * math.sin(i * 0.55 - t)
            b = 0.5 + 0.5 * math.sin(i * 0.4 + t * 1.3)
            pixels[i] = add(dim(c1, a * a), dim(c2, b * b))
        t += 0.12
        if random.random() < 0.004:
            c1, c2 = c2, rand_color()
        yield 0.015


def fill_and_drain():
    """Color pours in from one side with a soft front, then drains away."""
    while True:
        color = rand_color()
        from_left = random.random() < 0.5
        for phase in (0, 1):                     # 0 = fill, 1 = drain
            p = 0.0
            while p < NUM_PIXELS + 2:
                for i in range(NUM_PIXELS):
                    x = i if from_left else NUM_PIXELS - 1 - i
                    on = min(1.0, max(0.0, p - x))      # 1 px soft front
                    level = on if phase == 0 else 1 - on
                    pixels[i] = dim(color, level)
                p += 0.3
                yield 0.012
            from_left = not from_left            # drain toward the other side


def aurora():
    """Slow drifting curtains of green / teal / purple light."""
    palette = random.choice((
        ((0, 255, 80), (0, 120, 255), (160, 0, 255)),     # aurora
        ((255, 40, 0), (255, 140, 0), (255, 0, 80)),      # lava
        ((0, 40, 255), (0, 200, 200), (180, 255, 255)),   # ocean
    ))
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            s1 = 0.5 + 0.5 * math.sin(i * 0.3 + t)
            s2 = 0.5 + 0.5 * math.sin(i * 0.17 - t * 0.7 + 2)
            base = mix(palette[0], palette[1], s1)
            c = mix(base, palette[2], s2 * s2)
            pixels[i] = dim(c, 0.3 + 0.7 * s1 * (0.5 + 0.5 * s2))
        t += 0.06
        yield 0.02


# ---------------- sparkling Christmas lights ----------------------------------
XMAS_BULBS = ((255, 0, 0), (0, 200, 0), (0, 40, 255),
              (255, 140, 0), (255, 0, 120), (255, 180, 80))  # red grn blu gold pink warm
WARM_WHITE = (255, 150, 50)
RED, GREEN, WHITE, GOLD = (255, 0, 0), (0, 180, 0), (255, 255, 255), (255, 120, 0)


def xmas_twinkle():
    """Old-school multicolor bulbs, each slowly twinkling at its own pace,
    plus occasional bright white glints."""
    colors = [random.choice(XMAS_BULBS) for _ in range(NUM_PIXELS)]
    phase = [random.uniform(0, 6.28) for _ in range(NUM_PIXELS)]
    speed = [random.uniform(0.04, 0.12) for _ in range(NUM_PIXELS)]
    while True:
        for i in range(NUM_PIXELS):
            phase[i] += speed[i]
            level = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(phase[i])) ** 2
            pixels[i] = dim(colors[i], level)
        if random.random() < 0.15:
            pixels[random.randrange(NUM_PIXELS)] = WHITE
        yield 0.02


def warm_glitter():
    """Warm-white fairy lights with crisp white glitter pops."""
    glow = [0.0] * NUM_PIXELS
    while True:
        for _ in range(random.randint(0, 2)):
            glow[random.randrange(NUM_PIXELS)] = 1.0
        for i in range(NUM_PIXELS):
            base = dim(WARM_WHITE, 0.25 + 0.05 * math.sin(i + (now_ms() % 60000) * 0.003))
            pixels[i] = mix(base, WHITE, glow[i])
            glow[i] *= 0.8
        yield 0.025


def candy_cane():
    """Red / white stripes scrolling smoothly sideways."""
    direction = random.choice((-1, 1))
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            s = 0.5 + 0.5 * math.sin((i * direction + t) * 0.8)
            pixels[i] = mix(RED, WHITE, min(1.0, max(0.0, (s - 0.35) * 3.3)))
        t += 0.12
        yield 0.02


def red_green_chase():
    """Red and green blocks running along, with gold sparkles on top."""
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            s = math.sin((i - t) * math.pi / 3)        # blocks of 3
            pixels[i] = dim(RED, s * s) if s > 0 else dim(GREEN, s * s)
        for _ in range(random.randint(0, 2)):
            pixels[random.randrange(NUM_PIXELS)] = GOLD
        t += 0.08
        yield 0.02


def snowfall():
    """Icy blue night with white snowflakes drifting and glinting."""
    flakes = []
    while True:
        if random.random() < 0.12:
            flakes.append([random.choice((-1.0, NUM_PIXELS + 0.0)), random.uniform(0.08, 0.25)])
            if flakes[-1][0] > 0:
                flakes[-1][1] = -flakes[-1][1]
        for i in range(NUM_PIXELS):
            pixels[i] = (0, 4, 30)
        for f in flakes:
            f[0] += f[1]
            soft_dot(f[0], dim(WHITE, random.uniform(0.6, 1.0)), 1.2)
        flakes = [f for f in flakes if -2 < f[0] < NUM_PIXELS + 2]
        yield 0.02


def gold_shimmer():
    """Champagne gold that shimmers in waves, with bright sparkle bursts."""
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            s = 0.5 + 0.5 * math.sin(i * 0.7 + t) * math.sin(i * 0.23 - t * 0.6)
            pixels[i] = dim(GOLD, 0.2 + 0.6 * s)
        if random.random() < 0.3:
            p = random.randrange(NUM_PIXELS)
            pixels[p] = (255, 230, 160)
        t += 0.1
        yield 0.02


def slow_glo():
    """Like a classic light-chain controller: bulb groups fade up and down in turn."""
    colors = [XMAS_BULBS[i % 4] for i in range(NUM_PIXELS)]   # R G B Gold repeating
    t = 0.0
    while True:
        for i in range(NUM_PIXELS):
            s = 0.5 + 0.5 * math.sin(t - (i % 4) * math.pi / 2)
            pixels[i] = dim(colors[i], s * s)
        t += 0.07
        yield 0.02


EFFECTS = (rainbow_cycle, sparkle, comet, theater_chase,
           color_wipe, breathe, confetti_fire, two_comets,
           larson_scanner, bouncing_balls, rainbow_wave, gradient_sweep,
           meteor_rain, center_ripple, wave_interference, fill_and_drain,
           aurora,
           xmas_twinkle, warm_glitter, candy_cane, red_green_chase,
           snowfall, gold_shimmer, slow_glo)

# ---------------- battery runtime logger ----------------
# Appends "uptime_min,volts" every LOG_EVERY s. Each boot starts with a
# "# boot" line, so the last line before the next boot = runtime of that run.
vbat_pin = analogio.AnalogIn(board.VOLTAGE_MONITOR)


def battery_volts(n=32):
    total = 0
    for _ in range(n):
        total += vbat_pin.value
    return total / n * vbat_pin.reference_voltage / 65535 * 2   # /2 divider


def log_line(text):
    if not BATTERY_LOG:
        return
    try:
        with open(BATTERY_LOG, "a") as f:
            f.write(text + "\n")
    except OSError as e:                # read-only fs (e.g. Web Workflow)
        print("log failed:", e)


# ---------------- clock ----------------
# time.monotonic() is a low-precision float in CircuitPython: after ~1 day it
# can't resolve 20 ms frame delays and around 72 h it effectively stops, which
# froze the show after 3 days of non-stop running. Use the integer
# supervisor.ticks_ms() counter instead (wraps every 2**29 ms ~ 6.2 days) and
# unwrap it into an ever-growing integer millisecond uptime.
_TICKS_MASK = (1 << 29) - 1
_last_ticks = supervisor.ticks_ms()
_uptime_ms = 0


def now_ms():
    """Milliseconds since boot as an unbounded int (never loses precision)."""
    global _last_ticks, _uptime_ms
    t = supervisor.ticks_ms()
    _uptime_ms += (t - _last_ticks) & _TICKS_MASK
    _last_ticks = t
    return _uptime_ms


log_line("# boot, %.3f V" % battery_volts())
next_log = LOG_EVERY * 1000

# ---------------- main loop ----------------
last = None
while True:
    if now_ms() >= next_log:
        next_log += LOG_EVERY * 1000
        v = battery_volts()
        log_line("%.1f,%.3f" % (now_ms() / 60000, v))
        print("Battery: %.3f V" % v)
    effect = random.choice([e for e in EFFECTS if e is not last])
    last = effect
    print("Effect:", effect.__name__)
    end = now_ms() + SHOW_SECONDS * 1000
    frame_end = now_ms()
    for delay in effect():
        pixels.show()
        # frame pacing: compute time is taken out of the delay, so effects keep
        # their speed at lower CPU clocks
        frame_end += int(delay * 1000)
        now = now_ms()
        if frame_end > now:
            time.sleep((frame_end - now) / 1000)
        else:
            frame_end = now
        if now >= end:
            break
    # quick fade-out between effects
    for _ in range(12):
        for i in range(NUM_PIXELS):
            pixels[i] = dim(pixels[i], 0.7)
        pixels.show()
        time.sleep(0.02)
