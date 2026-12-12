"""Upload planning (aula_24g.plan_chunks, upload_plan) against a simulated flash."""
import unittest
from unittest import mock

from helpers import A, L, ROW, flash_after, forbid_hardware, make_bin, make_card, size_for


class Geometry(unittest.TestCase):
    def test_chunks_do_not_line_up_with_sectors(self):
        self.assertEqual(list(A._sectors(146)), [0, 1])  # the chunk that crosses into sector 1
        self.assertEqual(A._starts(146), 1)              # ... and so erases it when sent
        self.assertIsNone(A._starts(147))
        self.assertEqual([s for s in range(1, 8) if s * A.SECTOR % A.CHUNK == 0], [7])


class Cards(unittest.TestCase):
    """One-frame cards on white, over a known or an unknown image."""

    def setUp(self):
        forbid_hardware(self)

    def check(self, new, old):
        raw, send, erase = A.upload_plan(new, old=old)
        flash = old if old is not None else make_bin(1, seed=7)  # unknown: anything at all
        self.assertEqual(flash_after(flash, raw, send)[:len(raw)], raw)
        self.assertEqual({A._starts(i) for i in send} - {None}, erase)
        self.assertEqual(send[-1], len(raw) // A.CHUNK - 1, "the last chunk shows the image")
        return send, erase

    def test_same_card_sends_only_the_last_chunk(self):
        c = make_card(range(10, 20))
        last = -(-(L.HEADER + L.FRAME_BYTES) // A.CHUNK) - 1
        self.assertEqual(self.check(c, c), ([last], set()))

    def test_another_card_erases_where_bits_go_up(self):
        a, b = make_card(range(10, 20)), make_card(range(40, 50))
        send, erase = self.check(b, a)
        lit = {(L.HEADER + r * ROW) // A.SECTOR for r in range(10, 20)}  # black in a, white in b
        self.assertTrue(lit <= erase)
        self.assertLess(len(erase), size_for(1) // A.SECTOR)

    def test_unknown_flash_erases_everything_but_skips_white(self):
        c = make_card(range(60, 70))
        send, erase = self.check(c, None)
        self.assertEqual(erase, set(range(size_for(1) // A.SECTOR)))
        self.assertLess(len(send), 200)  # of 2324 chunks: only the black rows and sector starts

    def test_old_with_another_frame_count_is_not_trusted(self):
        send, erase = self.check(make_bin(1), make_bin(2))
        self.assertEqual(erase, set(range(size_for(1) // A.SECTOR)))

    def test_check_bin_limits(self):
        for bad in (make_bin(1)[:-1], bytes([0]) + make_bin(1)[1:], bytes([142]) + make_bin(1)[1:]):
            with self.assertRaises(L.AulaError):
                L.check_bin(bad)
        L.check_bin(make_bin(2))


class FakeIO:
    """The dongle's HID handle: echoes every packet but the last chunk's. Time passes only in read()."""

    def __init__(self, last, alive):
        self.last, self.alive, self.now, self.queue, self.sent = last, alive, 0.0, [], []

    def clock(self):
        return self.now

    def flush(self):
        self.queue.clear()

    def write(self, buf):
        buf = bytes(buf)
        if buf[1] == 0x7F:
            self.sent.append("header")
        elif buf[1] & 0x80:
            i = (buf[1] & 0x0F) << 16 | buf[3] << 8 | buf[2]
            self.sent.append(i)
            if i == self.last:
                return
        elif not self.alive:
            return
        self.queue.append(buf)

    def read(self, n, timeout_ms):
        if self.queue:
            return self.queue.pop(0)
        self.now += max(timeout_ms, 1) / 1000
        return None


class LastChunk(unittest.TestCase):
    """The last chunk sent twice under one header once hung the keyboard."""

    def upload(self, alive):
        forbid_hardware(self)
        data = make_card(range(60, 70))
        last = -(-(L.HEADER + L.FRAME_BYTES) // A.CHUNK) - 1
        d = object.__new__(A.Dongle)
        d.io = FakeIO(last, alive)
        with mock.patch.object(A.time, "perf_counter", d.io.clock), self.assertRaises(L.AulaError):
            d.upload_fast(data)
        return d.io, last

    def test_never_twice_under_one_header(self):
        io, last = self.upload(alive=True)
        rounds, n = [], 0
        for x in io.sent + ["header"]:
            if x == "header":
                rounds.append(n)
                n = 0
            elif x == last:
                n += 1
        self.assertEqual(rounds, [0, 1, 1])  # before the first header, then once under each
        self.assertGreaterEqual(io.now, 6.0)  # its echo is late: 3 s of waiting each time

    def test_not_again_when_the_keyboard_is_silent(self):
        io, last = self.upload(alive=False)
        self.assertEqual((io.sent.count("header"), io.sent.count(last)), (1, 1))


if __name__ == "__main__":
    unittest.main()
