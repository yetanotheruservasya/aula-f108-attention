"""The attention service without the keyboard: settings, which app waits, the keys and the cards, with fake
notifications, a fake dongle and a fake cable. Every path the service writes to points into a
temporary folder."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from helpers import A, L, forbid_hardware, make_card

import attention.cards as K  # noqa: E402  (helpers puts the repo on sys.path)
import attention.config as C  # noqa: E402
import attention.notifications as N  # noqa: E402
import attention.service as T  # noqa: E402
from aula import screen_record as R  # noqa: E402

STORE = {"name": "Store app", "aumid": "Vendor.App_abc!App"}       # its process tells the aumid
NAMED = {"name": "Browser", "aumid": "Browser"}                    # ... its window does
DESKTOP = {"name": "Desktop app", "aumid": "com.vendor.app", "exe": ["App.exe"]}  # ... only the exe name
IN_FRONT = {"Store app": ((None, "Vendor.App_abc!App"), "host.exe"), "Browser": (("Browser", None), "browser.exe"),
            "Desktop app": ((None, None), "app.exe")}


class Base(unittest.TestCase):
    def setUp(self):
        forbid_hardware(self)
        self.tmp = tempfile.mkdtemp(prefix="aula-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        j = lambda *p: os.path.join(self.tmp, *p)  # noqa: E731
        for mod, paths in ((T, {"STATE": j(), "CARDS": j("cards"), "STATUS": j("status.json"),
                                "LOCK": j("attention.lock"), "LOG": j("attention.log")}),
                           (C, {"CONFIG": j("attention.json"), "EXAMPLE": j("attention.example.json")}),
                           (R, {"STATE": j(), "IMAGE": j("current.bin"), "LABEL": j("current")})):
            for name, path in paths.items():
                self.patch(mod, name, path)

    def patch(self, *a, **k):
        p = mock.patch.object(*a, **k)
        self.addCleanup(p.stop)
        return p.start()

    def write_config(self, **over):
        with open(C.CONFIG, "w", encoding="utf-8") as f:
            json.dump(over, f)

    def log_text(self):
        try:
            with open(T.LOG, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""


class Config(Base):
    def test_screen_is_off_unless_asked_for(self):
        self.write_config(apps=[STORE])
        cfg = C.load_config()
        self.assertIs(cfg["screen"], False)
        self.assertEqual(C.describe(cfg), "1 apps, colour orange, screen off")

    def test_refused(self):
        for bad, words in (({"screen": "yes"}, "true or false"),
                           ({"apps": [{"name": "X"}]}, "aumid"),
                           ({"apps": [{"name": "X", "exe": ["x.exe"]}]}, "aumid"),  # would never wait
                           ({"apps": [{"name": str(i), "aumid": str(i)} for i in range(11)]}, "at most"),
                           ({"apps": None}, "must be a list"),
                           ({"colour": "orang"}, "one of"),
                           ({"apps": [dict(STORE, exe=None)]}, "exe"),
                           ({"apps": [dict(STORE, exe=["C:\\Apps\\x.exe"])]}, "without a folder"),
                           ({"apps": [dict(STORE, rgb="#24A1DE")]}, "rgb"),
                           ({"apps": [dict(STORE, rgb=[1, 2, 300])]}, "rgb"),
                           # two apps that could not be told apart
                           ({"apps": [{"name": "Work-Chat", "aumid": "a"}, {"name": "Work Chat", "aumid": "b"}]}, "same name"),
                           ({"apps": [STORE, dict(STORE, name="Other")]}, "same aumid"),
                           ({"apps": [DESKTOP, dict(NAMED, exe=["APP.EXE"])]}, "same exe")):
            with self.subTest(bad=bad):
                self.write_config(**bad)
                with self.assertRaises(SystemExit) as e:
                    C.load_config()
                self.assertIn(words, str(e.exception))

    def test_exe_may_be_one_name(self):
        self.write_config(apps=[dict(STORE, exe="Chrome.exe"), dict(DESKTOP, exe=["a.exe", "A.exe"])])
        self.assertEqual([a["exe"] for a in C.load_config()["apps"]], [["chrome.exe"], ["a.exe", "a.exe"]])

    def test_saved_with_a_bom(self):
        with open(C.CONFIG, "w", encoding="utf-8-sig") as f:  # PowerShell 5.1: Set-Content -Encoding utf8
            json.dump({"apps": [STORE]}, f)
        self.assertEqual(len(C.load_config()["apps"]), 1)

    def test_missing(self):
        with self.assertRaises(SystemExit):
            C.load_config()

    def test_the_example_loads(self):
        """attention\\attention.example.json, the settings in git, passes the same checks the service makes."""
        self.patch(C, "CONFIG", os.path.join(os.path.dirname(C.__file__), "attention.example.json"))
        C.load_config()

    def test_made_from_the_example_once(self):
        """The first start copies the example; after that the user's file is never touched."""
        with open(C.EXAMPLE, "w", encoding="utf-8") as f:
            json.dump({"apps": [STORE]}, f)
        self.assertTrue(C.create_from_example())
        self.assertEqual([a["name"] for a in C.load_config()["apps"]], ["Store app"])
        self.write_config(apps=[NAMED])
        self.assertFalse(C.create_from_example())
        self.assertEqual([a["name"] for a in C.load_config()["apps"]], ["Browser"])


class EntryPoint(unittest.TestCase):
    """The ways the service is started, in a fresh Python each. An unknown command only prints the help, so
    nothing here opens the keyboard or writes to state."""
    REPO = os.path.dirname(os.path.dirname(os.path.abspath(T.__file__)))

    def start(self, *args):
        with tempfile.TemporaryDirectory() as cwd:  # anywhere but the repository, like the autostart
            r = subprocess.run([sys.executable, *args, "help"], cwd=cwd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("Attention service", r.stdout)
        self.assertIn('"apps"', r.stdout)  # the settings are explained too
        return r

    def test_the_folder_as_the_autostart_runs_it(self):
        self.start(os.path.join(self.REPO, "attention"))

    def test_the_file_without_its_folder_on_the_path(self):
        self.start("-P", os.path.join(self.REPO, "attention", "__main__.py"))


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

    def battery(self):
        return 80 if self.awake else None

    def paint(self, code, ack_timeout_ms=300):
        self.paints.append(code)
        return b"echo" if self.awake else None

    def upload_fast(self, data, old=None, keep=None, progress=None):
        self.uploads.append((data, old))
        if self.fail:
            raise L.AulaError("keyboard stopped answering")
        return 1, 1, 0


class FakeCable:
    plugged, misses = True, 0
    uploads = []

    def __init__(self, log=None):
        if not self.plugged:
            raise L.NotConnected("not on the cable")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def upload(self, data):
        self.uploads.append(data)
        return 16, self.misses


class ServiceBase(Base):
    def setUp(self):
        super().setUp()
        self.patch(N, "Notifications", FakeNotes)
        self.dongle = self.patch(T.dongle, "Dongle", type("Dongle", (FakeDongle,), {"paints": [], "uploads": []}))
        self.cable = self.patch(T.cable, "Keyboard", type("Cable", (FakeCable,), {"uploads": [], "plugged": False}))
        self.pictures = {"Store app": make_card(range(10, 20)), "Browser": make_card(range(25, 35)),
                         "Desktop app": make_card(range(40, 50))}
        self.now = 1_000_000.0
        self.patch(T.time, "time", lambda: self.now)
        self.patch(K, "render_card", lambda app, cfg: (mock.Mock(), self.pictures[app["name"]]))

    def service(self, **over):
        self.write_config(**{"apps": [STORE, NAMED, DESKTOP], **over})
        return T.Service()

    def name(self, data):
        """Which picture this is: failures name it instead of comparing 64 KB of bytes."""
        return data and next((k for k, v in self.pictures.items() if v == data), "another picture")

    def sent(self):
        """Uploads over the dongle since the last call: (picture, the one it was sent against)."""
        out = [(self.name(data), self.name(old)) for data, old in self.dongle.uploads]
        self.dongle.uploads.clear()
        return out

    def ticks(self, s, seconds):
        """The service's loop for this long, without its other inputs."""
        end = self.now + seconds
        while self.now < end:
            s.keyboard()
            self.now += T.TICK

    def tell(self, s, kind, app, n_id=1, front=None):
        s.notes.queue.append((kind, n_id, app["aumid"]))
        s.on_notifications(front)


class AnyApp(ServiceBase):
    """Every app in the settings gets the same treatment, whatever it is."""

    def test_waits_until_its_window_is_in_front(self):
        s = self.service()
        for app in (STORE, NAMED, DESKTOP):
            with self.subTest(app=app["name"]):
                self.tell(s, "added", app)
                self.assertEqual([w["app"]["name"] for w in s.waiting.values()], [app["name"]])
                s.on_foreground(s.app_of(("Other", "Other!App"), "other.exe"))
                self.assertTrue(s.waiting)
                s.on_foreground(s.app_of(*IN_FRONT[app["name"]]))
                self.assertFalse(s.waiting)

    def test_waits_until_all_its_notifications_are_gone(self):
        s = self.service()
        for app in (STORE, NAMED, DESKTOP):
            with self.subTest(app=app["name"]):
                self.tell(s, "added", app, 1)
                self.tell(s, "added", app, 2)
                self.tell(s, "removed", app, 1)
                self.assertTrue(s.waiting)
                self.tell(s, "removed", app, 2)
                self.assertFalse(s.waiting)

    def test_ignored_while_in_front_or_not_in_the_settings(self):
        s = self.service()
        for app in (STORE, NAMED, DESKTOP):
            self.tell(s, "added", app, front=s.app_of(*IN_FRONT[app["name"]]))
        self.tell(s, "added", {"aumid": "Stranger!App"})
        self.tell(s, "added", {"aumid": None})
        self.assertFalse(s.waiting)

    def test_settings_change_keeps_who_waits(self):
        s = self.service()
        self.tell(s, "added", STORE)
        self.tell(s, "added", DESKTOP)
        self.write_config(apps=[dict(DESKTOP, rgb=[1, 2, 3])], colour="blue")
        s.apply_config(C.load_config())
        self.assertEqual([w["app"].get("rgb") for w in s.waiting.values()], [[1, 2, 3]])
        self.assertEqual(s.code, A.Dongle.PAINT["blue"])

    def test_window_name_says_more_than_the_program(self):
        """Two apps in one program, e.g. a browser and a site installed from it."""
        s = self.service(apps=[dict(NAMED, exe=["browser.exe"]), {"name": "Site", "aumid": "Browser._crx_1"}])
        name = lambda *w: s.app_of(*w)["name"]  # noqa: E731
        self.assertEqual(name(("Browser._crx_1", None), "browser.exe"), "Site")
        self.assertEqual(name(("Browser", None), "browser.exe"), "Browser")
        self.assertEqual(name((None, None), "browser.exe"), "Browser")
        self.assertIsNone(s.app_of((None, None), None))

    def test_broken_settings_change_nothing(self):
        s = self.service(screen=True)
        self.tell(s, "added", DESKTOP)
        before = dict(vars(s))
        self.patch(K, "render_card", mock.Mock(side_effect=OSError("cannot open resource")))  # e.g. a wrong font
        for bad in ({"apps": [STORE], "screen": True}, {"apps": [dict(STORE, exe=None)]}):
            self.write_config(**bad)
            s.cfg_mtime = None  # changed
            s.reload_config()
            self.assertIn("old settings kept", self.log_text())
            for name, v in before.items():
                if name != "cfg_mtime":
                    self.assertIs(vars(s)[name], v, name)

    def test_settings_file_is_read_again_when_it_changes(self):
        s = self.service()
        s.reload_config()
        self.assertNotIn("reloaded", self.log_text())
        self.write_config(apps=[NAMED], colour="blue")
        os.utime(C.CONFIG, (1, 1))
        s.reload_config()
        self.assertEqual((list(s.apps), s.code), (["Browser"], A.Dongle.PAINT["blue"]))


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
        self.ticks(s, T.PAINT_EVERY + 1)
        self.assertEqual(len(self.dongle.paints), 2)
        self.assertEqual(self.dongle.uploads, [])      # the screen is not touched

    def test_asleep_keyboard_is_asked_again(self):
        s = self.service(screen=True)
        self.dongle.awake = False
        self.tell(s, "added", STORE)
        self.ticks(s, 60)
        self.assertFalse(s.painting)
        self.assertEqual(self.dongle.uploads, [])      # no upload into a sleeping keyboard
        self.assertEqual(self.log_text().count("not answering"), 1)
        self.dongle.awake = True
        self.ticks(s, T.ASLEEP_RETRY + 1)
        self.assertTrue(s.painting)
        self.assertEqual(len(self.dongle.uploads), 1)

    def test_falls_asleep_while_painted(self):
        s = self.service()
        self.tell(s, "added", STORE)
        s.keyboard()
        self.dongle.awake = False
        self.ticks(s, T.PAINT_EVERY + 1)               # one lost echo is nothing yet
        self.assertTrue(s.painting)
        self.ticks(s, 10)
        self.assertFalse(s.painting)
        self.assertEqual(self.log_text().count("not answering"), 1)

    def check_remembered(self, s, app):
        name, key = app["name"], K.card_key(app)
        self.assertEqual((self.name(s.current), self.name(R.read()), R.label()), (name, name, "card:" + key))
        again = T.Service()                            # a restart knows which card is there
        self.assertEqual((again.last, self.name(again.current)), (key, name))

    def test_card_over_the_dongle(self):
        s = self.service(screen=True)
        for app, old in ((STORE, None), (DESKTOP, STORE)):
            self.tell(s, "added", app)
            self.ticks(s, 60)                          # the same card is not uploaded twice
            self.assertEqual(self.sent(), [(app["name"], old and old["name"])])
            self.check_remembered(s, app)

    def test_card_over_the_cable(self):
        """Without a dongle, and with one that the keyboard does not answer because it is on the cable."""
        self.cable.plugged = True
        for plugged, app in ((False, STORE), (True, DESKTOP)):
            with self.subTest(dongle=plugged):
                self.dongle.plugged, self.dongle.awake = plugged, False
                s = self.service(screen=True)
                self.tell(s, "added", app)
                self.ticks(s, 60)
                self.assertEqual([self.name(u) for u in self.cable.uploads], [app["name"]])
                self.assertEqual(self.sent(), [])
                self.check_remembered(s, app)
                self.cable.uploads.clear()

    def test_pages_lost_on_the_cable(self):
        """The picture is not trusted: nothing is written down, and the next wait sends it again."""
        self.dongle.plugged, self.cable.plugged, self.cable.misses = False, True, 2
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        self.ticks(s, 60)
        self.assertEqual(len(self.cable.uploads), 1)
        self.assertIsNone(self.name(R.read()))
        self.assertIn("2 not acknowledged", self.log_text())
        self.tell(s, "removed", STORE)
        self.tell(s, "added", STORE)
        self.ticks(s, 60)
        self.assertEqual(len(self.cable.uploads), 2)

    def test_broken_upload(self):
        """The image is unknown then; the tries get rarer and stop until an app starts waiting."""
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.keyboard()
        self.dongle.fail = True
        self.dongle.uploads.clear()
        self.tell(s, "added", DESKTOP)
        self.ticks(s, 5)
        self.assertEqual(len(self.dongle.uploads), 1)
        self.assertEqual((self.name(s.current), self.name(R.read()), R.label()), (None, None, "unknown"))
        self.assertTrue(s.painting)                    # the keys go on
        self.ticks(s, 3600)
        self.assertEqual(len(self.dongle.uploads), 3)
        self.tell(s, "added", NAMED)
        self.ticks(s, 3600)
        self.assertEqual(len(self.dongle.uploads), 4)
        self.dongle.fail = False
        self.tell(s, "removed", NAMED)
        self.tell(s, "added", NAMED)
        self.ticks(s, 5)
        self.check_remembered(s, NAMED)

    def test_no_upload_while_nobody_is_at_the_pc(self):
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.idle = s.away = True
        self.ticks(s, 600)
        self.assertEqual((self.dongle.paints, self.sent()), ([], []))
        s.idle = s.away = False
        self.ticks(s, 1)
        self.assertEqual(len(self.dongle.uploads), 1)

    def test_record_cannot_be_written(self):
        """Before the upload: it does not start and what is on the screen stays known. After it: the card
        is on the screen all the same, it is not sent again."""
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.keyboard()
        self.dongle.uploads.clear()
        with open(R.IMAGE, "rb"):                      # Windows does not delete a file somebody reads
            self.tell(s, "added", DESKTOP)
            self.ticks(s, 30)
        self.assertEqual((self.sent(), self.name(s.current)), ([], "Store app"))
        self.assertLessEqual(self.log_text().count("not sent"), 3)
        with mock.patch.object(R, "remember", side_effect=PermissionError("in use")):
            self.ticks(s, 3600)
        self.assertEqual(self.sent(), [("Desktop app", "Store app")])

    def test_picture_uploaded_by_hand(self):
        """aula.dongle upload while the service runs: the next card is sent against that picture, even if
        it is the card that was there before."""
        s = self.service(screen=True)
        self.tell(s, "added", STORE)
        s.keyboard()
        self.pictures["photo"] = make_card(range(100, 120))
        path = os.path.join(self.tmp, "photo.bin")
        with open(path, "wb") as f:
            f.write(self.pictures["photo"])
        with mock.patch("builtins.print"):
            self.assertEqual(A.main(["aula.dongle", "upload", path]), 0)
        self.assertEqual((self.name(R.read()), R.label()), ("photo", "image:photo.bin"))
        self.dongle.uploads.clear()
        self.ticks(s, 60)
        self.assertEqual(self.sent(), [])              # it stays until somebody waits again
        self.tell(s, "removed", STORE)
        self.tell(s, "added", STORE)
        self.ticks(s, 60)
        self.assertEqual(self.sent(), [("Store app", "photo")])

    def test_picture_uploaded_by_hand_over_the_cable(self):
        path = os.path.join(self.tmp, "photo.bin")
        with open(path, "wb") as f:
            f.write(make_card(range(100, 120)))
        self.cable.plugged = True
        for misses, label in ((0, "image:photo.bin"), (1, "unknown")):
            self.cable.misses = misses
            L.upload_file(path, log=lambda m: None)
            self.assertEqual(R.label(), label)


if __name__ == "__main__":
    unittest.main()
