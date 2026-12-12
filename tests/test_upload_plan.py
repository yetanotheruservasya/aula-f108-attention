"""Upload planning (aula_24g.plan_chunks, upload_plan, white_seam) against a simulated flash."""
import unittest

from helpers import A, L, ROW, flash_after, forbid_hardware, make_bin, make_card, size_for, with_frames

FULL = 12


def sector0_only(send):
    """Every chunk but the last one lies wholly in sector 0."""
    return all((i + 1) * A.CHUNK <= A.SECTOR for i in send[:-1])


class Geometry(unittest.TestCase):
    def test_seam_is_the_tail_of_sector_0(self):
        self.assertEqual(A.SEAM, (4088, 4096))
        self.assertEqual(list(A._sectors(146)), [0, 1])  # the chunk that crosses into sector 1
        self.assertEqual(A._starts(146), 1)              # ... and so erases it when sent

    def test_sector_7_is_the_first_to_start_on_a_chunk(self):
        self.assertEqual([s for s in range(1, 8) if s * A.SECTOR % A.CHUNK == 0], [7])

    def test_white_seam_touches_only_the_seam(self):
        d = make_bin(2)
        w = A.white_seam(d)
        lo, hi = A.SEAM
        self.assertEqual(len(w), len(d))
        self.assertEqual(w[:lo], d[:lo])
        self.assertEqual(w[hi:], d[hi:])
        self.assertEqual(w[lo:hi], b"\xff" * (hi - lo))


class FrameSwitch(unittest.TestCase):
    """Switching the animation between FULL frames and 1 by its header byte 0."""

    def setUp(self):
        forbid_hardware(self)
        self.plain = make_bin(FULL)           # as uploaded: the seam is not white
        self.anim = A.white_seam(self.plain)  # as attention.load_animation makes it

    def switch(self, flash, n, data=None):
        whole, part = with_frames(data or self.anim, n)
        raw, send, erase = A.upload_plan(part, flash=flash)
        after = flash_after(flash, raw, send)
        self.assertEqual(after[:len(raw)], raw, "flash does not end up holding the image")
        self.assertEqual(after[len(raw):], flash[len(raw):], "the other frames were touched")
        self.assertEqual({A._starts(i) for i in send} - {None}, erase, "plan and erases disagree")
        return whole, send, erase, after

    def test_stop_and_start_rewrite_sector_0_only(self):
        flash = self.anim
        for n in (1, FULL, 1, FULL):
            whole, send, erase, flash = self.switch(flash, n)
            self.assertEqual(erase, {0})
            self.assertTrue(sector0_only(send))
            self.assertLessEqual(len(send), A.SEAM[0] // A.CHUNK + 1)
            self.assertEqual(flash, whole)

    def test_first_switch_from_unseamed_flash_is_sector_0_only_too(self):
        whole, send, erase, after = self.switch(self.plain, 1)
        self.assertEqual(erase, {0})
        self.assertTrue(sector0_only(send))
        self.assertEqual(after, whole)  # the seam is white now

    def test_without_the_seam_the_erase_cascades_to_sector_6(self):
        _, send, erase, _ = self.switch(self.plain, 1, data=self.plain)
        self.assertEqual(erase, set(range(7)))

    def test_flash_must_hold_the_padding(self):
        _, part = with_frames(self.anim, 1)
        with self.assertRaises(ValueError):
            A.upload_plan(part, flash=self.anim[:len(part) - A.SECTOR])

    def test_old_with_another_frame_count_is_not_trusted(self):
        # without flash= a switch would rewrite all 16 sectors of the frame: why flash= exists
        _, part = with_frames(self.anim, 1)
        _, _, erase = A.upload_plan(part, old=self.anim)
        self.assertEqual(erase, set(range(size_for(1) // A.SECTOR)))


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

    def test_check_bin_limits(self):
        for bad in (make_bin(1)[:-1], bytes([0]) + make_bin(1)[1:], bytes([142]) + make_bin(1)[1:]):
            with self.assertRaises(L.AulaError):
                L.check_bin(bad)
        L.check_bin(make_bin(2))


if __name__ == "__main__":
    unittest.main()
