#!/usr/bin/env python3
"""Copy files to a CircuitPython board over the serial REPL (no USB drive needed).

usage: upload.py [--port /dev/ttyACM0] local[:remote] ...
  e.g. upload.py code.py lib/neopixel.py:/lib/neopixel.py
"""
import argparse
import binascii
import os
import sys
import time

import serial


def wait_for(s, token, timeout=5):
    buf = b""
    end = time.time() + timeout
    while time.time() < end:
        buf += s.read(4096)
        if token in buf:
            return buf
    raise TimeoutError(f"waiting for {token!r}, got {buf[-200:]!r}")


def enter_raw(s, tries=5):
    """Interrupt running code and enter raw REPL (retries: code.py may need time to stop)."""
    for _ in range(tries):
        s.write(b"\r\x03\x03")
        time.sleep(1.0)
        s.read(65536)
        s.write(b"\x01")
        try:
            wait_for(s, b"to exit\r\n>", timeout=2)
            return
        except TimeoutError:
            s.write(b"\x02")
    raise TimeoutError("could not enter raw REPL")


def exec_raw(s, code):
    """Run code in raw REPL mode (Ctrl-A ... Ctrl-D); return output."""
    s.write(code.encode() + b"\x04")
    out = wait_for(s, b"\x04>", timeout=15)
    ok, _, rest = out.partition(b"OK")
    result, _, err = rest.partition(b"\x04")
    err = err.rstrip(b"\x04>")
    if err.strip():
        raise RuntimeError(err.decode(errors="replace"))
    return result.decode(errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()

    s = serial.Serial(a.port, 115200, timeout=0.1)
    enter_raw(s)

    for spec in a.files:
        local, _, remote = spec.partition(":")
        remote = remote or "/" + os.path.basename(local)
        data = open(local, "rb").read()
        d = os.path.dirname(remote)
        if d and d != "/":
            exec_raw(s, f"import os\ntry:\n os.mkdir({d!r})\nexcept OSError:\n pass\n")
        exec_raw(s, f"import binascii\nf=open({remote!r},'wb')\n")
        for i in range(0, len(data), 512):
            chunk = binascii.b2a_base64(data[i:i + 512]).strip().decode()
            exec_raw(s, f"f.write(binascii.a2b_base64({chunk!r}))\n")
        exec_raw(s, "f.close()\n")
        size = exec_raw(s, f"import os\nprint(os.stat({remote!r})[6])\n").strip()
        status = "OK" if size == str(len(data)) else f"SIZE MISMATCH ({size})"
        print(f"{local} -> {remote} ({len(data)} bytes) {status}")

    s.write(b"\x02")  # back to friendly REPL
    if not a.no_reset:
        time.sleep(0.2)
        s.write(b"\r\x04")  # soft reboot -> runs code.py
    s.close()


if __name__ == "__main__":
    sys.exit(main())
