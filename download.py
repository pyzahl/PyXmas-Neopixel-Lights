#!/usr/bin/env python3
"""Copy the whole filesystem of a CircuitPython board to a local folder over the serial REPL.

usage: download.py [--port /dev/ttyACM0] [dest_dir]     (default dest: current dir)
"""
import argparse
import binascii
import os
import sys
import time

import serial

from upload import enter_raw, exec_raw

LIST_CODE = """
import os
def walk(p):
    for n in os.listdir(p):
        f = (p.rstrip('/') + '/' + n)
        st = os.stat(f)
        if st[0] & 0x4000:
            print('D', f)
            walk(f)
        else:
            print('F', st[6], f)
walk('/')
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("dest", nargs="?", default=".")
    a = ap.parse_args()

    s = serial.Serial(a.port, 115200, timeout=0.1)
    enter_raw(s)

    for line in exec_raw(s, LIST_CODE).splitlines():
        parts = line.strip().split(" ", 2)
        if parts[0] == "D":
            os.makedirs(os.path.join(a.dest, parts[1].lstrip("/")), exist_ok=True)
            continue
        if parts[0] != "F":
            continue
        size, remote = int(parts[1]), parts[2]
        exec_raw(s, f"import binascii\nf=open({remote!r},'rb')\n")
        data = b""
        while True:
            out = exec_raw(s, "c=f.read(768)\nprint(binascii.b2a_base64(c).decode().strip() if c else '#EOF')\n").strip()
            if out == "#EOF":
                break
            data += binascii.a2b_base64(out)
        exec_raw(s, "f.close()\n")
        local = os.path.join(a.dest, remote.lstrip("/"))
        os.makedirs(os.path.dirname(local) or ".", exist_ok=True)
        with open(local, "wb") as fh:
            fh.write(data)
        status = "OK" if len(data) == size else f"SIZE MISMATCH ({len(data)}/{size})"
        print(f"{remote} -> {local} ({size} bytes) {status}")

    s.write(b"\x02\r\x04")  # friendly REPL + soft reboot (restart code.py)
    s.close()


if __name__ == "__main__":
    sys.exit(main())
