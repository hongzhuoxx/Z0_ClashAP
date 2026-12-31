"""Linux evdev keyboard reader tailored for Cardputer Zero 46-key keyboard + USB keyboards."""

from __future__ import annotations

import glob
import os
import select
import struct

# 64-bit Linux struct input_event: timeval(tv_sec: q, tv_usec: q), type: H, code: H, value: i
EVENT_FMT = "<qqHHi"
EVENT_SIZE = struct.calcsize(EVENT_FMT)
EV_KEY = 0x01

# Linux input-event-codes.h
KEY_ESC = 1
KEY_1 = 2
KEY_2 = 3
KEY_3 = 4
KEY_4 = 5
KEY_BACKSPACE = 14
KEY_TAB = 15
KEY_Q = 16
KEY_R = 19
KEY_T = 20
KEY_ENTER = 28
KEY_LEFTCTRL = 29
KEY_F = 33
KEY_G = 34
KEY_L = 38
KEY_Z = 44
KEY_X = 45
KEY_C = 46
KEY_SPACE = 57
KEY_KPENTER = 96
KEY_RIGHTCTRL = 97
KEY_UP = 103
KEY_LEFT = 105
KEY_RIGHT = 106
KEY_DOWN = 108

KEY_MAP = {
    KEY_UP: "UP",
    KEY_F: "UP",
    KEY_DOWN: "DOWN",
    KEY_X: "DOWN",
    KEY_LEFT: "LEFT",
    KEY_Z: "LEFT",
    KEY_RIGHT: "RIGHT",
    KEY_C: "RIGHT",
    KEY_ENTER: "ENTER",
    KEY_KPENTER: "ENTER",
    KEY_ESC: "ESC",
    KEY_BACKSPACE: "BACK",
    KEY_SPACE: "SPACE",
    KEY_TAB: "TAB",
    KEY_T: "TEST",
    KEY_G: "GROUP",
    KEY_R: "REFRESH",
    KEY_L: "LANG",
    KEY_1: "TAB1",
    KEY_2: "TAB2",
    KEY_3: "TAB3",
    KEY_4: "TAB4",
}


class KeyboardInput:
    def __init__(self) -> None:
        self.fds: list[int] = []
        self._ctrl_down = False
        self._open_devices()

    def _open_devices(self) -> None:
        for path in sorted(glob.glob("/dev/input/event*")):
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                self.fds.append(fd)
            except OSError:
                continue

    def read_key(self, timeout: float = 0.25) -> str | None:
        if not self.fds:
            return None
        rlist, _, _ = select.select(self.fds, [], [], timeout)
        for fd in rlist:
            try:
                data = os.read(fd, EVENT_SIZE * 16)
            except BlockingIOError:
                continue
            except OSError:
                continue
            for offset in range(0, len(data) - (len(data) % EVENT_SIZE), EVENT_SIZE):
                _, _, ev_type, code, value = struct.unpack_from(EVENT_FMT, data, offset)
                if ev_type != EV_KEY:
                    continue
                if code in (KEY_LEFTCTRL, KEY_RIGHTCTRL):
                    self._ctrl_down = value != 0
                    continue
                # Trigger on press (1) or repeat (2)
                if value not in (1, 2):
                    continue
                if code == KEY_Q and self._ctrl_down:
                    return "QUIT"
                if code == KEY_L and value == 2:
                    continue  # Toggle language once per press.
                if code in KEY_MAP:
                    return KEY_MAP[code]
        return None

    def close(self) -> None:
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds.clear()
