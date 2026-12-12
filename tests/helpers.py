"""Shared bits of the offline tests. Nothing here talks to the keyboard, the dongle or Windows
notifications: images are made up, flash is simulated, and a test that reaches the code opening a
device fails (forbid_hardware)."""
import os
import random
import sys
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import aula_24g  # noqa: E402
import aula_lcd  # noqa: E402

A, L = aula_24g, aula_lcd
ROW = L.W * 2  # bytes in one screen row (RGB565)


def size_for(frames):
    """Bytes of an image file with this many frames: header + frames, in whole 4 KB pages."""
    return -(-(L.HEADER + L.FRAME_BYTES * frames) // L.PAGE) * L.PAGE


def make_bin(frames, seed=1):
    """An image file as the keyboard takes it: frame count, 120 ms delays, then frames of noise
    (noise has no white 28-byte runs, so every chunk counts)."""
    buf = bytearray(b"\xff" * size_for(frames))
    buf[0] = frames
    buf[1:1 + frames] = bytes([6]) * frames
    body = random.Random(seed).randbytes(L.FRAME_BYTES * frames)
    buf[L.HEADER:L.HEADER + len(body)] = body
    return bytes(buf)


def with_frames(data, n):
    """An animation whose header says n frames: (all its bytes, the n-frame image to send)."""
    whole = bytes([n]) + data[1:]
    return whole, whole[:size_for(n)]


def make_card(black_rows):
    """A one-frame card like attention.py draws: white, with these rows (range) black."""
    buf = bytearray(b"\xff" * size_for(1))
    buf[0], buf[1] = 1, 50
    for r in black_rows:
        buf[L.HEADER + r * ROW:L.HEADER + (r + 1) * ROW] = bytes(ROW)
    return bytes(buf)


def flash_after(flash, raw, send):
    """What the SPI flash holds after the keyboard takes these chunks of raw, in order (fw 1.07
    rules): a write that reaches a sector's first byte erases that sector to 0xFF first; a write
    can only clear bits."""
    f = bytearray(flash) + b"\xff" * max(0, len(raw) - len(flash))
    for i in send:
        s = A._starts(i)
        if s is not None:
            lo, hi = s * A.SECTOR, min((s + 1) * A.SECTOR, len(f))
            f[lo:hi] = b"\xff" * (hi - lo)
        for k in range(i * A.CHUNK, (i + 1) * A.CHUNK):
            f[k] &= raw[k]
    return bytes(f)


def _no_device(*a, **k):
    raise AssertionError("a test tried to open the keyboard")


def forbid_hardware(case):
    """Make opening the dongle or the cable fail for the rest of this test."""
    for cls in (A.Dongle, L.Keyboard):
        p = mock.patch.object(cls, "__init__", _no_device)
        p.start()
        case.addCleanup(p.stop)
