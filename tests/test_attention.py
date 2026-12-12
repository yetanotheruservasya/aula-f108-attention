"""attention.py without the keyboard: settings, the Claude Code hook, and the animation switch with
a fake dongle. Every path the service writes to points into a temporary folder."""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from helpers import A, flash_after, forbid_hardware, make_bin, make_card, size_for

import attention as T  # noqa: E402  (helpers puts the repo on sys.path)

FULL = 12


class Base(unittest.TestCase):
    def setUp(self):
        forbid_hardware(self)
        self.tmp = tempfile.mkdtemp(prefix="aula-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        j = lambda *p: os.path.join(self.tmp, *p)  # noqa: E731
        paths = {"STATE": j(), "CARDS": j("cards"), "CURRENT_BIN": j("current.bin"), "CURRENT": j("current"),
                 "STATUS": j("status.json"), "LOCK": j("attention.lock"), "LOG": j("attention.log"),
                 "CONFIG": j("attention.json"), "SESSIONS": j("sessions")}
        for name, path in paths.items():
            p = mock.patch.object(T, name, path)
            p.start()
            self.addCleanup(p.stop)

    def write_config(self, **over):
        cfg = dict({"apps": [], "screen": False, "animation": None, "animate_after_s": 10}, **over)
        with open(T.CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def hook(self, event, sid="test-session"):
        ev = dict(event, session_id=sid)
        stdin = io.TextIOWrapper(io.BytesIO(json.dumps(ev, ensure_ascii=False).encode("utf-8")), encoding="cp1251")
        with mock.patch.object(sys, "stdin", stdin):
            return T.hook()

    def read(self, path, mode="r"):
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
            return f.read()


class Config(Base):
    def test_defaults_written_when_missing(self):
        cfg = T.load_config()
        self.assertTrue(os.path.exists(T.CONFIG))
        self.assertEqual((cfg["screen"], cfg["animation"], cfg["animate_after_s"]), (True, None, 10))

    def test_refused(self):
        for bad, words in (({"screen": "yes"}, "true or false"),
                           ({"screen": True, "animation": "cat"}, "needs"),
                           ({"animation": "..\\x"}, "name"),
                           ({"animate_after_s": -1}, "seconds"),
                           ({"animate_after_s": True}, "seconds"),
                           ({"apps": [{"name": "X"}]}, "aumid"),
                           ({"apps": [{"name": str(i), "exe": ["a.exe"]} for i in range(11)]}, "at most")):
            with self.subTest(bad=bad):
                self.write_config(**bad)
                with self.assertRaises(SystemExit) as e:
                    T.load_config()
                self.assertIn(words, str(e.exception))

    def test_describe(self):
        self.write_config(animation="cat_anim")
        self.assertEqual(T.describe(T.load_config()), "0 apps, colour orange, screen off, animation cat_anim after 10 s of work")
        self.write_config()
        self.assertEqual(T.describe(T.load_config()), "0 apps, colour orange, screen off")

    def test_the_real_settings_load(self):
        """attention.json next to attention.py passes the same checks the service makes."""
        path = os.path.join(os.path.dirname(T.__file__), "attention.json")
        with mock.patch.object(T, "CONFIG", path):
            T.load_config()


class Hook(Base):
    def test_a_turn(self):
        self.assertEqual(self.hook({"hook_event_name": "UserPromptSubmit", "prompt": "привет, кот"}), 0)
        t0 = T.busy_since()
        self.assertAlmostEqual(t0, time.time(), delta=2)
        steps = ((({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion"}), None),  # asks the user
                 (({"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion"}), t0),   # answered
                 (({"hook_event_name": "PreToolUse", "tool_name": "Bash"}), t0),
                 (({"hook_event_name": "Notification"}), None),                                # a permission
                 (({"hook_event_name": "PostToolUse"}), t0),                                   # allowed
                 (({"hook_event_name": "Stop"}), None),
                 (({"hook_event_name": "PostToolUse"}), None),     # async: landed after the Stop
                 (({"hook_event_name": "Notification"}), None))    # idle prompt after the turn
        for ev, want in steps:
            with self.subTest(ev=ev):
                self.assertEqual(self.hook(ev), 0)
                self.assertEqual(T.busy_since(), want)

    def test_never_starts_a_turn_without_a_prompt(self):
        self.hook({"hook_event_name": "PostToolUse"}, sid="never-prompted")
        self.assertIsNone(T.busy_since())

    def test_bad_input_is_harmless(self):
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"\xff not json"))):
            self.assertEqual(T.hook(), 0)
        self.assertEqual(self.hook({"hook_event_name": "UserPromptSubmit"}, sid="../../evil"), 0)
        self.assertEqual(os.listdir(T.SESSIONS), ["evil"])  # only letters, digits, - and _ kept

    def test_old_stale_and_day_old_files(self):
        os.makedirs(T.SESSIONS)
        with open(os.path.join(T.SESSIONS, "old-format"), "w") as f:
            f.write(str(time.time()))
        self.assertIsNone(T.busy_since())
        dead = os.path.join(T.SESSIONS, "dead")
        with open(dead, "w") as f:
            f.write(f"busy {time.time() - 3600}")
        os.utime(dead, (time.time() - T.STALE - 5,) * 2)
        self.assertIsNone(T.busy_since())  # died mid-turn: does not count
        os.utime(dead, (time.time() - 90000,) * 2)
        T.busy_since()
        self.assertFalse(os.path.exists(dead))


class FakeDongle:
    """Answers like the dongle; uploads go into a simulated flash."""

    def __init__(self, flash, awake=True, fail=False):
        self.flash, self.awake, self.fail, self.uploads = flash, awake, fail, 0

    def battery(self):
        return 90 if self.awake else None

    def upload_fast(self, data, flash=None, keep=None, **kw):
        assert flash is not None and not kw, "a switch must plan from the known flash"
        self.uploads += 1
        raw, send, erase = A.upload_plan(data, flash=flash)
        if self.fail:
            raise OSError("no echo")
        self.flash = flash_after(self.flash, raw, send)
        return len(send), len(erase), 0


class Animation(Base):
    def setUp(self):
        super().setUp()
        self.plain = make_bin(FULL)
        with open(os.path.join(T.STATE, "anim.bin"), "wb") as f:
            f.write(self.plain)
        self.write_config(animation="anim")
        s = object.__new__(T.Service)  # without __init__: that one opens the notification listener
        s.cfg = T.load_config()
        s.anim = T.load_animation("anim")
        s.current = self.plain  # in the keyboard: uploaded without the seam
        s.switch_waits, s.painting, s.keep, s.next_switch, s.next_paint = False, False, None, 0.0, 0.0
        self.s = s

    def working(self, seconds):
        self.hook({"hook_event_name": "UserPromptSubmit"})
        return time.time() + seconds

    def test_load_animation(self):
        self.assertEqual(self.s.anim[A.SEAM[0]:A.SEAM[1]], b"\xff" * 8)
        with open(os.path.join(T.STATE, "one.bin"), "wb") as f:
            f.write(make_bin(1))
        for name in ("one", "missing"):
            with self.assertRaises(SystemExit):
                T.load_animation(name)

    def test_anim_here(self):
        self.assertTrue(self.s.anim_here())
        self.s.current = bytes(A.SECTOR) + self.plain[A.SECTOR:]  # sector 0 unknown
        self.assertTrue(self.s.anim_here())
        self.s.current = make_card(range(5))
        self.assertFalse(self.s.anim_here())
        self.s.current = None
        self.assertFalse(self.s.anim_here())

    def test_want_frames(self):
        s = self.s
        self.assertEqual(s.want_frames(time.time()), 1)            # nobody works, 12 shown
        s.current = bytes([1]) + s.anim[1:]
        self.assertIsNone(s.want_frames(time.time()))              # ... 1 shown already
        now = self.working(0)
        self.assertIsNone(s.want_frames(now))                      # a short turn: no switch yet
        self.assertEqual(s.want_frames(now + 11), FULL)            # worked 11 s
        s.current = make_card(range(5))
        self.assertIsNone(s.want_frames(now + 11))                 # a card in the keyboard

    def test_switch_and_back(self):
        d = FakeDongle(self.plain)
        for n in (1, FULL):
            self.s.switch_frames(d, n)
            self.assertEqual(self.s.current, bytes([n]) + self.s.anim[1:])
            self.assertEqual(d.flash, self.s.current)  # the model matches the simulated flash
            self.assertEqual(self.read(T.CURRENT_BIN, "rb"), self.s.current)
            self.assertEqual(self.read(T.CURRENT), f"image:anim frames={n}")
        self.assertEqual(d.uploads, 2)

    def test_asleep_waits(self):
        d = FakeDongle(self.plain, awake=False)
        self.s.switch_frames(d, 1)
        self.assertEqual(d.uploads, 0)
        self.assertIs(self.s.current, self.plain)
        self.assertTrue(self.s.switch_waits)
        self.assertAlmostEqual(self.s.next_switch, time.time() + T.ASLEEP_RETRY, delta=1)

    def test_failed_upload_marks_sector_0_unknown(self):
        d = FakeDongle(self.plain, fail=True)
        with self.assertRaises(OSError):
            self.s.switch_frames(d, 1)
        self.assertEqual(self.read(T.CURRENT), "image:anim sector 0 unknown")
        self.assertEqual(self.s.current[:A.SECTOR], bytes(A.SECTOR))
        # next time it is still the animation, and a switch rewrites sector 0 whole, nothing more
        self.assertTrue(self.s.anim_here())
        part = (bytes([1]) + self.s.anim[1:])[:size_for(1)]
        _, send, erase = A.upload_plan(part, flash=self.s.current)
        self.assertEqual(erase, {0})

    def test_refuses_a_switch_that_would_erase_more(self):
        self.s.anim = self.plain  # no white seam: the erase would cascade to sector 6
        d = FakeDongle(self.plain)
        self.s.switch_frames(d, 1)
        self.assertEqual(d.uploads, 0)
        self.assertEqual(self.s.next_switch, float("inf"))
        self.assertIn("not switching", self.read(T.LOG))


if __name__ == "__main__":
    unittest.main()
