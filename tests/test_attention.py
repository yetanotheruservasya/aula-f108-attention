"""attention.py without the keyboard: settings, which app waits, the keys and the cards, with fake
notifications, a fake dongle and a fake cable. Every path the service writes to points into a
temporary folder."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from helpers import A, L, forbid_hardware, make_card

import attention as T  # noqa: E402  (helpers puts the repo on sys.path)

STORE = {"name": "Store app", "aumid": "Vendor.App_abc!App"}                   # its window tells the aumid
DESKTOP = {"name": "Desktop app", "aumid": "com.vendor.app", "exe": ["App.exe"]}  # ... only the exe name
IN_FRONT = {"Store app": ("Vendor.App_abc!App", "host.exe"), "Desktop app": (None, "app.exe")}


class Base(unittest.TestCase):
    def setUp(self):
        forbid_hardware(self)
        self.tmp = tempfile.mkdtemp(prefix="aula-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        j = lambda *p: os.path.join(self.tmp, *p)  # noqa: E731
        paths = {"STATE": j(), "CARDS": j("cards"), "CURRENT_BIN": j("current.bin"), "CURRENT": j("current"),
                 "STATUS": j("status.json"), "LOCK": j("attention.lock"), "LOG": j("attention.log"),
                 "CONFIG": j("attention.json")}
        for name, path in paths.items():
            self.patch(T, name, path)

    def patch(self, *a, **k):
        p = mock.patch.object(*a, **k)
        self.addCleanup(p.stop)
        return p.start()

    def write_config(self, **over):
        with open(T.CONFIG, "w", encoding="utf-8") as f:
            json.dump(over, f)

    def read(self, path, mode="r"):
        with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
            return f.read()


class Config(Base):
    def test_screen_is_off_unless_asked_for(self):
        self.write_config(apps=[STORE])
        cfg = T.load_config()
        self.assertIs(cfg["screen"], False)
        self.assertEqual(T.describe(cfg), "1 apps, colour orange, screen off")

    def test_refused(self):
        for bad, words in (({"screen": "yes"}, "true or false"),
                           ({"apps": [{"name": "X"}]}, "aumid"),
                           ({"apps": [{"name": "X", "exe": ["x.exe"]}]}, "aumid"),  # would never wait
                           ({"apps": [{"name": str(i), "aumid": str(i)} for i in range(11)]}, "at most")):
            with self.subTest(bad=bad):
                self.write_config(**bad)
                with self.assertRaises(SystemExit) as e:
                    T.load_config()
                self.assertIn(words, str(e.exception))

    def test_missing(self):
        with self.assertRaises(SystemExit):
            T.load_config()

    def test_the_real_settings_load(self):
        """attention.json next to attention.py passes the same checks the service makes."""
        self.patch(T, "CONFIG", os.path.join(os.path.dirname(T.__file__), "attention.json"))
        T.load_config()


class FakeNotes:
    mode = "test"

    def __init__(self):
        self.queue = []

    def changes(self):
        out, self.queue = self.queue, []
        return out


class FakeDongle(A.Dongle):
    """Answers like the dongle; remembers what it was asked."""
    plugged, awake, fail = True, True, False
    paints, uploads = [], []

    def __init__(self, log=None):
        if not self.plugged:
            raise L.NotConnected("no dongle")

    def close(self):
        pass

    def paint(self, code, ack_timeout_ms=300):
        self.paints.append(code)
        return b"echo" if self.awake else None

    def upload_fast(self, data, old=None, keep=None):
        self.uploads.append((data, old))
        if self.fail:
            raise L.AulaError("keyboard stopped answering")
        return 1, 1, 0


class FakeCable:
    uploads = []

    def __init__(self, log=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def upload(self, data):
        self.uploads.append(data)


class ServiceBase(Base):
    def setUp(self):
        super().setUp()
        self.patch(T, "Notifications", FakeNotes)
        self.dongle = self.patch(T.aula_24g, "Dongle", type("Dongle", (FakeDongle,), {"paints": [], "uploads": []}))
        self.pictures = {"Store app": make_card(range(10, 20)), "Desktop app": make_card(range(40, 50))}
        self.patch(T, "render_card", lambda app, cfg: (mock.Mock(), self.pictures[app["name"]]))

    def service(self, **over):
        self.write_config(**{"apps": [STORE, DESKTOP], **over})
        return T.Service()

    def tell(self, s, kind, app, n_id=1, front=None):
        s.notes.queue.append((kind, n_id, app["aumid"]))
        s.on_notifications(front)


class AnyApp(ServiceBase):
    """Every app in the settings gets the same treatment, whatever it is."""

    def test_waits_until_its_window_is_in_front(self):
        s = self.service()
        for app in (STORE, DESKTOP):
            with self.subTest(app=app["name"]):
                self.tell(s, "added", app)
                self.assertEqual([w["app"] for w in s.waiting.values()], [app])
                s.on_foreground(s.app_of("Other!App", "other.exe"))
                self.assertTrue(s.waiting)
                s.on_foreground(s.app_of(*IN_FRONT[app["name"]]))
                self.assertFalse(s.waiting)

    def test_waits_until_all_its_notifications_are_gone(self):
        s = self.service()
        for app in (STORE, DESKTOP):
            with self.subTest(app=app["name"]):
                self.tell(s, "added", app, 1)
                self.tell(s, "added", app, 2)
                self.tell(s, "removed", app, 1)
                self.assertTrue(s.waiting)
                self.tell(s, "removed", app, 2)
                self.assertFalse(s.waiting)

    def test_ignored_while_in_front_or_not_in_the_settings(self):
        s = self.service()
        for app in (STORE, DESKTOP):
            self.tell(s, "added", app, front=s.app_of(*IN_FRONT[app["name"]]))
        self.tell(s, "added", {"aumid": "Stranger!App"})
        self.tell(s, "added", {"aumid": None})
        self.assertFalse(s.waiting)

    def test_settings_change_keeps_who_waits(self):
        s = self.service()
        self.tell(s, "added", STORE)
        self.tell(s, "added", DESKTOP)
        self.write_config(apps=[dict(DESKTOP, rgb=[1, 2, 3])], colour="blue")
        s.apply_config(T.load_config())
        self.assertEqual([w["app"].get("rgb") for w in s.waiting.values()], [[1, 2, 3]])
        self.assertEqual(s.code, A.Dongle.PAINT["blue"])


class Outputs(ServiceBase):
    def test_keys_only_by_default(self):
        s = self.service()
        s.keyboard()
        self.assertEqual(self.dongle.paints, [])       # nobody waits
        self.tell(s, "added", DESKTOP)
        s.keyboard()
        self.assertEqual(self.dongle.paints, [A.Dongle.PAINT["orange"]])
        s.keyboard()
        self.assertEqual(len(self.dongle.paints), 1)   # renewed every PAINT_EVERY s, not each tick
        self.assertEqual(self.dongle.uploads, [])      # the screen is not touched

    def test_asleep_keyboard_is_asked_again(self):
        s = self.service(screen=True)
        self.dongle.awake = False
        self.tell(s, "added", STORE)
        s.keyboard()
        self.assertFalse(s.painting)
        self.assertEqual(self.dongle.uploads, [])      # no upload into a sleeping keyboard
        self.dongle.awake, s.next_paint = True, 0.0
        s.keyboard()
        self.assertTrue(s.painting)
        self.assertEqual(len(self.dongle.uploads), 1)

    def check_remembered(self, s, app):
        data = self.pictures[app["name"]]
        self.assertEqual(s.current, data)
        self.assertEqual(self.read(T.CURRENT_BIN, "rb"), data)
        self.assertEqual(self.read(T.CURRENT), "card:" + T.card_key(app))
        again = T.Service()                            # a restart knows which card is there
        self.assertEqual((again.last, again.current), (T.card_key(app), data))

    def test_card_over_the_dongle(self):
        s = self.service(screen=True)
        for app, old in ((STORE, None), (DESKTOP, STORE)):
            self.tell(s, "added", app)
            s.keyboard()
            s.keyboard()                               # the same card is not uploaded twice
            self.assertEqual(self.dongle.uploads.pop(), (self.pictures[app["name"]], old and self.pictures[old["name"]]))
            self.assertEqual(self.dongle.uploads, [])
            self.check_remembered(s, app)

    def test_card_over_the_cable(self):
        cable = self.patch(T.aula_lcd, "Keyboard", type("Cable", (FakeCable,), {"uploads": []}))
        self.dongle.plugged = False
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.keyboard()
        self.assertEqual(cable.uploads, [self.pictures["Store app"]])
        self.check_remembered(s, STORE)

    def test_broken_upload_leaves_the_image_unknown(self):
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.keyboard()
        self.dongle.fail = True
        self.tell(s, "added", DESKTOP)
        with self.assertRaises(L.AulaError):
            s.keyboard()
        self.assertIsNone(s.current)
        self.assertFalse(os.path.exists(T.CURRENT_BIN))
        self.assertEqual(self.read(T.CURRENT), "unknown")


if __name__ == "__main__":
    unittest.main()
