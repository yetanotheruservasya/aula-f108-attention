"""Upload planning (aula.dongle.plan_chunks, upload_plan, white_seam, switch_frames) against a simulated flash."""
import os
import tempfile
import unittest
from unittest import mock

from helpers import A, L, ROW, flash_after, forbid_hardware, make_bin, make_card, size_for, with_frames

FULL = 12


def sector0_only(send):
    """Every chunk but the last one lies wholly in sector 0."""
    return all((i + 1) * A.CHUNK <= A.SECTOR for i in send[:-1])


class Geometry(unittest.TestCase):
    def test_chunks_do_not_line_up_with_sectors(self):
        self.assertEqual(list(A._sectors(146)), [0, 1])  # the chunk that crosses into sector 1
        self.assertEqual(A._starts(146), 1)              # ... and so erases it when sent
        self.assertIsNone(A._starts(147))
        self.assertEqual([s for s in range(1, 8) if s * A.SECTOR % A.CHUNK == 0], [7])

    def test_white_seam_is_four_pixels_of_the_first_frame(self):
        d = make_bin(2)
        w = A.white_seam(d)
        self.assertEqual(len(w), len(d))
        changed = {(k - L.HEADER) // 2 for k in range(len(d)) if w[k] != d[k]}
        self.assertEqual({(p // L.W, p % L.W) for p in changed}, {(7, x) for x in range(236, 240)})
        self.assertEqual(w[4088:4096], b"\xff" * 8)


class FrameSwitch(unittest.TestCase):
    """An animation stopped and started by the number of frames in its header."""

    def setUp(self):
        forbid_hardware(self)
        self.plain = make_bin(FULL)
        self.anim = A.white_seam(self.plain)

    def switch(self, flash, n, data=None):
        whole, part = with_frames(data or self.anim, n)
        raw, send, erase = A.upload_plan(part, flash=flash)
        after = flash_after(flash, raw, send)
        self.assertEqual(after[:len(raw)], raw, "flash does not end up holding the image")
        self.assertEqual(after[len(raw):], flash[len(raw):], "the other frames were touched")
        self.assertEqual({A._starts(i) for i in send} - {None}, erase, "plan and erases disagree")
        return whole, send, erase, after

    def test_stop_and_play_rewrite_sector_0_only(self):
        flash = self.anim
        for n in (1, FULL, 1, FULL):
            whole, send, erase, flash = self.switch(flash, n)
            self.assertEqual(erase, {0})
            self.assertTrue(sector0_only(send))
            self.assertLessEqual(len(send), A.SEAM[0] // A.CHUNK + 1)
            self.assertEqual(flash, whole)

    def test_first_switch_puts_the_seam_in(self):
        whole, send, erase, after = self.switch(self.plain, 1)
        self.assertEqual(erase, {0})
        self.assertTrue(sector0_only(send))
        self.assertEqual(after, whole)

    def test_without_the_seam_the_erase_cascades_to_sector_6(self):
        _, send, erase, _ = self.switch(self.plain, 1, data=self.plain)
        self.assertEqual(erase, set(range(7)))

    def test_flash_must_hold_the_padding(self):
        _, part = with_frames(self.anim, 1)
        with self.assertRaises(ValueError):
            A.upload_plan(part, flash=self.anim[:len(part) - A.SECTOR])


class FakeDongle:
    """Takes uploads into a simulated flash. fail: the radio goes silent mid-upload."""

    def __init__(self, flash):
        self.flash, self.fail, self.asleep, self.uploads = flash, False, False, 0

    def battery(self):
        return None if self.asleep else 80

    def upload_fast(self, data, flash=None):
        self.uploads += 1
        raw, send, erase = A.upload_plan(data, flash=flash)
        self.flash = flash_after(self.flash, raw, send[:40] if self.fail else send)
        if self.fail:
            raise L.AulaError("keyboard stopped answering")
        return len(send), len(erase), 0


class StopAndPlay(unittest.TestCase):
    """switch_frames: what goes to the keyboard and what is written down about it."""

    def setUp(self):
        forbid_hardware(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        R = self.record = A.screen_record
        for name, path in (("STATE", tmp.name), ("IMAGE", os.path.join(tmp.name, "current.bin")),
                           ("LABEL", os.path.join(tmp.name, "current"))):
            p = mock.patch.object(R, name, path)
            p.start()
            self.addCleanup(p.stop)
        self.plain = make_bin(FULL)
        self.d = FakeDongle(self.plain)
        R.forget()
        R.remember(self.plain, "image:a.gif")

    def same(self, frames):
        want = bytes([frames]) + A.white_seam(self.plain)[1:]
        self.assertTrue(self.d.flash == want, "the keyboard holds something else")
        self.assertTrue(self.record.read() == want, "the record says something else")
        self.assertEqual(self.record.label(), "image:a.gif")

    def test_stop_play_stop(self):
        for play, frames in ((False, 1), (True, FULL), (False, 1)):
            sent, erased, _ = A.switch_frames(self.d, play)
            self.assertEqual(erased, 1)
            self.assertLess(sent, 150)
            self.same(frames)

    def test_the_same_state_sends_nothing(self):
        self.assertIsNone(A.switch_frames(self.d, True))
        A.switch_frames(self.d, False)
        self.assertIsNone(A.switch_frames(self.d, False))
        self.assertEqual(self.d.uploads, 1)

    def test_a_broken_switch_is_repaired_by_the_next_one(self):
        for play, frames in ((False, 1), (True, FULL)):
            self.d.fail = True
            with self.assertRaises(L.AulaError):
                A.switch_frames(self.d, play)
            self.d.fail = False
            self.assertEqual(self.record.read()[0], 0)
            A.switch_frames(self.d, play)
            self.same(frames)

    def test_asleep_or_unknown_or_a_still_picture_sends_nothing(self):
        self.d.asleep = True
        with self.assertRaises(L.AulaError):
            A.switch_frames(self.d, False)
        self.assertTrue(self.record.read() == self.plain)
        self.d.asleep = False
        self.record.remember(make_bin(1), "card:X")
        with self.assertRaises(L.AulaError):
            A.switch_frames(self.d, False)
        self.record.forget()
        with self.assertRaises(L.AulaError):
            A.switch_frames(self.d, True)
        self.assertEqual(self.d.uploads, 0)

    def test_a_card_over_a_stopped_animation_is_right(self):
        A.switch_frames(self.d, False)
        card = make_card(range(60, 70))
        raw, send, _ = A.upload_plan(card, old=self.record.read())
        self.assertTrue(flash_after(self.d.flash, raw, send)[:len(raw)] == raw)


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
