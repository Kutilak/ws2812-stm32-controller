#!/usr/bin/env python3
# WS2812 STM32 Controller - command line client
# Copyright (c) 2026 Tomáš Stránský - https://github.com/Kutilak/ws2812-stm32-controller
# SPDX-License-Identifier: MIT (with attribution requirement, see LICENSE)
"""WS2812 STM32 Controller v1.0.0 - command line client (USB CDC).

  pip install pyserial
  python ws2812_ctl.py COM5 GET
  python ws2812_ctl.py COM5 "MODE 7" "PAL 0 FF0000" "PAL 1 0000FF" SAVE
  python ws2812_ctl.py COM5 --prog effect.txt   # upload an effect script from a file
  python ws2812_ctl.py COM5                     # interactive mode

Interactive mode works like a terminal. If you paste a "PROG BEGIN ... PROG END" block
from an AI (several lines at once), the client sends it as a whole and prints the result
(OK or ERR line N: ...).
"""
import sys
import time
import serial


def send(ser, cmd):
    ser.write((cmd.strip() + "\n").encode())
    while True:
        raw = ser.readline()
        if not raw:                      # timeout (an empty line would be b"\n")
            print("(no reply)")
            return
        line = raw.decode(errors="replace").rstrip()
        print(line)
        if line == "OK" or line.startswith("ERR"):
            return


def upload(ser, lines):
    """Uploads a script: PROG BEGIN, the lines (without waiting for replies), PROG END."""
    send(ser, "PROG BEGIN")
    for ln in lines:
        ser.write((ln.rstrip() + "\n").encode())
        time.sleep(0.004)                # the MCU compiles every line at once; the USB buffer is small
    send(ser, "PROG END")


def script_lines(text):
    """Returns the script lines without the PROG BEGIN/END wrapper and markdown ``` marks."""
    lines = [l.rstrip("\r") for l in text.splitlines()]
    lines = [l for l in lines if not l.strip().startswith("```")]
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and lines[0].strip().upper() == "PROG BEGIN":
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and lines[-1].strip().upper() == "PROG END":
        lines.pop()
    return lines


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    with serial.Serial(sys.argv[1], 115200, timeout=2) as ser:
        # When the port is opened a stray byte may reach the device:
        # terminate any half-written line and discard the reply.
        time.sleep(0.3)
        ser.write(b"\n")
        time.sleep(0.2)
        ser.reset_input_buffer()
        args = sys.argv[2:]
        if args and args[0] == "--prog":
            with open(args[1], encoding="utf-8") as f:
                upload(ser, script_lines(f.read()))
        elif args:
            for c in args:
                send(ser, c)
        else:
            print("Enter a command (HELP, HELP AI, GET, ...). Script: paste PROG BEGIN ... PROG END. Empty line = quit")
            while True:
                c = input("> ")
                if not c:
                    break
                if c.strip().upper() == "PROG BEGIN":
                    body = []
                    while True:
                        ln = input("")
                        if ln.strip().upper() == "PROG END":
                            break
                        body.append(ln)
                    upload(ser, script_lines("\n".join(body)))
                else:
                    send(ser, c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
