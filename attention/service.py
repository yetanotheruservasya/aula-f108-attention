"""Attention service: Windows notifications -> AULA F108 Pro keys and screen, for any app.

  .venv\\Scripts\\pythonw.exe -m attention run   the service (one at a time; pythonw: no window)
  .venv\\Scripts\\python.exe  -m attention run   the same, logging to the console too
  .venv\\Scripts\\python.exe  -m attention status
  .venv\\Scripts\\python.exe  -m attention cards  render every app card into state\\cards (png + bin)
  (from the repository folder; the log is state\\attention.log)

attention\\attention.json holds the settings (below); the first run makes it from attention.example.json.

How it works:
  - UserNotificationListener (WinRT, the official API) reports each toast added or removed. Its
    NotificationChanged event needs package identity: the Microsoft Store Python has it (verified
    2026-12-11; a plain unpackaged .exe gets 0x80070490). Without it the list is read every second.
  - A new toast from an app in the list makes the app wait, unless the app is in the foreground then.
  - It stops waiting when its window comes to the foreground or all its toasts are gone.
  - While anything waits, the keys are painted `colour` with command 0B (RAM only, lasts 5-10 s,
    renewed every PAINT_EVERY s). Nothing waits: no paint, the keyboard shows its own saved lighting.
  - With "screen": true, the screen shows the card of the app that started waiting last and keeps it
    after (turned back on, it shows that card at once); nothing is
    uploaded when waiting ends. Cards are white (erased flash is white): a change sends only the
    14-pixel pieces of rows the letters touch (aula.dongle.plan_chunks), so the time grows with the
    name's height x width and not with how thick its letters are: narrow letters are faster.
    Measured: Segoe UI Light 44 px 6.5-7.4 s, Segoe UI 36 px 5.3 s for "Claude".
    Each upload's last chunk also makes the keyboard rewrite its settings page (internal flash 0x8000,
    fw 1.07 analysis). An upload cut off there once broke the light bar and side strips until a
    factory reset (FN+Esc held), hence "screen": false by default.
  - The card on the screen at start (aula.screen_record) is drawn again when the settings change.
  - An upload starts only when the keyboard answers: over the dongle, else over the cable. One that fails
    is tried again after UPLOAD_PAUSES, each try wears the flash; after the last pause only when an app
    starts waiting.
  - No keyboard/mouse input for AWAY s: no painting and no uploads, so the keyboard can sleep.
"""
import json
import msvcrt
import os
import sys
import time

from attention import cards, config, notifications, windows
from aula import cable, dongle, screen_record

STATE = screen_record.STATE  # one state folder for the screen record and the service: <repository>\state
CARDS = os.path.join(STATE, "cards")
STATUS = os.path.join(STATE, "status.json")
LOCK = os.path.join(STATE, "attention.lock")
LOG = os.path.join(STATE, "attention.log")

PAINT_EVERY = 2.0    # a 0B paint lasts 5-10 s
RETRY = 1.0          # no answer: one lost echo is normal over the air, so ask again soon
SILENT = 3.0         # no answer for this long: the keyboard is asleep, off or out of range
ASLEEP_RETRY = 5.0   # a card for a sleeping keyboard: ask this often
NOLINK = 30.0        # no dongle (and no cable): look again this often
UPLOAD_PAUSES = (10.0, 60.0, 600.0)  # after the 1st, 2nd, 3rd and later failed upload in a row
AWAY = 300.0         # no input on this PC for this long: leave the keyboard alone, let it sleep
TICK = 0.25

PRINT = False  # also print log lines (run from a console)


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if PRINT:
        print(line, flush=True)


class Service:
    def __init__(self):
        self.waiting = {}      # card_key -> {"app", "since", "ids"}
        self.last = None       # card_key of the app that started waiting last
        self.painting = False
        self.no_dongle = False
        self.silent_since = None  # the keyboard has not answered since then
        self.asleep = False       # ... for SILENT s
        self.idle = False      # no input for AWAY s
        self.away = False      # ... while an app waits
        self.current = screen_record.read()  # the image now in the keyboard
        self.cfg_mtime = os.path.getmtime(config.CONFIG) if os.path.exists(config.CONFIG) else None
        self.apply_config(config.load_config())
        self.notes = notifications.Notifications()
        on = screen_record.label()  # the card on screen now: drawn again if the settings changed since
        if on.startswith("card:") and any(cards.card_key(a) == on[5:] for a in self.cfg["apps"]):
            self.last = on[5:]
        log(f"start: {config.describe(self.cfg)}, notifications by {self.notes.mode}")

    def apply_config(self, cfg):
        # what a wrong setting can break comes first: then the old settings stay, all of them
        code = dongle.Dongle.PAINT[cfg["colour"]]
        by_key = {cards.card_key(a): a for a in cfg["apps"]}
        bins = {k: cards.render_card(a, cfg)[1] for k, a in by_key.items()} if cfg["screen"] else {}
        self.cfg = cfg
        self.apps = {a["aumid"]: a for a in cfg["apps"]}
        self.by_exe = {e: a for a in cfg["apps"] for e in a["exe"]}
        self.code = code
        self.keep = dongle.Dongle.paint_payload(code)
        self.cards = bins  # card_key -> bin bytes; none with "screen": false
        self.waiting = {k: {**w, "app": by_key[k]} for k, w in self.waiting.items() if k in by_key}
        if self.last not in by_key:
            self.last = None
        self.next_paint = self.next_upload = 0.0
        self.upload_fails = 0  # in a row
        self.gave_up = False   # no more tries until an app starts waiting

    def reload_config(self):
        try:
            m = os.path.getmtime(config.CONFIG)
        except OSError:
            return
        if m == self.cfg_mtime:
            return
        self.cfg_mtime = m
        try:
            self.apply_config(config.load_config())
            log(f"config: reloaded, {config.describe(self.cfg)}")
        except (Exception, SystemExit) as e:
            log(f"config: not loaded, old settings kept: {e!r}")

    def app_of(self, aumids, exe):
        """The app of a window, see windows.foreground(). Its aumid says more than the file name."""
        return next((self.apps[a] for a in aumids if a in self.apps), None) or self.by_exe.get(exe)

    def save_status(self):
        st = {"waiting": sorted(self.waiting), "last": self.last, "screen": self.cfg["screen"],
              "painting": self.painting, "away": self.away,
              "notifications": self.notes.mode, "time": time.strftime("%H:%M:%S")}
        try:
            screen_record.write_atomic(STATUS, json.dumps(st, ensure_ascii=False))
        except OSError:
            pass

    # -- inputs
    def on_notifications(self, fg_app):
        for kind, n_id, aumid in self.notes.changes():
            app = self.apps.get(aumid)
            if app is None:
                continue
            k = cards.card_key(app)
            if kind == "added":
                if fg_app is app:
                    log(f"{app['name']}: notification while in front, ignored")
                    continue
                if k not in self.waiting:
                    self.current = screen_record.read()  # somebody may have uploaded a picture by hand
                    self.gave_up = False
                w = self.waiting.setdefault(k, {"app": app, "since": time.time(), "ids": set()})
                w["ids"].add(n_id)
                if self.last != k or len(w["ids"]) == 1:
                    log(f"{app['name']}: waits")
                self.last = k
                self.next_paint = 0.0
            elif k in self.waiting:
                self.waiting[k]["ids"].discard(n_id)
                if not self.waiting[k]["ids"]:
                    del self.waiting[k]
                    log(f"{app['name']}: its notifications are gone, not waiting")

    def on_foreground(self, fg_app):
        if fg_app is not None:
            k = cards.card_key(fg_app)
            if k in self.waiting:
                del self.waiting[k]
                log(f"{fg_app['name']}: in front, not waiting")

    # -- outputs
    def keyboard(self):
        now = time.time()
        want_paint = bool(self.waiting) and not self.away
        card = self.cards.get(self.last)
        want_card = card is not None and card != self.current and not self.gave_up and not self.idle
        if self.painting and not want_paint:
            self.painting = False  # the paint fades by itself within 5-10 s
            self.save_status()
        if not want_paint and not want_card:
            self.silent_since, self.asleep = None, False
            return
        upload = want_card and now >= self.next_upload
        if not upload and not (want_paint and now >= self.next_paint):
            return
        answers = None  # None: no dongle
        try:
            with dongle.Dongle(log=log) as d:
                if self.no_dongle:
                    log("link: dongle back")
                    self.no_dongle = False
                answers = (d.paint(self.code) if want_paint else d.battery()) is not None
                self.heard(answers, now)
                if answers and want_paint:
                    if not self.painting:
                        log(f"keys: {self.cfg['colour']}")
                    self.painting = True
                    self.next_paint = now + PAINT_EVERY
                if answers and upload:
                    self.upload(card, lambda old: self.by_dongle(d, card, old))
        except cable.NotConnected:
            pass
        if answers:
            return
        # silence is not always sleep: the keyboard may be switched to the cable (not tried on ours)
        if upload and self.by_cable(card):
            return
        if answers is None:
            if not self.no_dongle:
                log("link: no dongle" + (" and no cable" if upload else ", the keys are not painted"))
            self.no_dongle, self.painting = True, False
            self.next_paint = now + NOLINK
        else:
            self.next_paint = now + RETRY
        if upload:
            self.next_upload = now + (NOLINK if answers is None else ASLEEP_RETRY if self.asleep else RETRY)

    def heard(self, answers, now):
        if answers:
            self.silent_since, self.asleep = None, False
        elif self.silent_since is None:
            self.silent_since = now
        elif now - self.silent_since >= SILENT and not self.asleep:
            log("keys: keyboard not answering (asleep?)")
            self.asleep, self.painting = True, False

    def by_dongle(self, d, card, old):
        sent, erased, resent = d.upload_fast(card, old=old, keep=self.keep if self.painting else None)
        return f"{sent} chunks, {erased} sectors erased, resent {resent}", True

    def by_cable(self, card):
        """Upload over the cable; False if the keyboard is not on it."""
        def send(old):
            pages, misses = kb.upload(card)
            return f"{pages} pages by cable" + (f", {misses} not acknowledged" if misses else ""), not misses
        try:
            with cable.Keyboard(log=log) as kb:
                self.upload(card, send)
            return True
        except cable.NotConnected:
            return False

    def upload(self, card, send):
        """send(old) uploads the card, old being the image now in the keyboard (None: unknown), and returns
        (words for the log, whether all of it surely arrived). A failure is logged and paused after."""
        k, t = self.last, time.time()
        old = screen_record.read()
        try:
            screen_record.forget()
        except OSError as e:
            log(f"screen: {k} card not sent, cannot write to {screen_record.STATE}: {e!r}")
            self.next_upload = t + UPLOAD_PAUSES[0]
            return
        self.current = None
        try:
            how, sure = send(old)
        except Exception as e:  # e.g. the keyboard fell asleep meanwhile
            self.upload_fails += 1
            self.gave_up = self.upload_fails >= len(UPLOAD_PAUSES)
            pause = UPLOAD_PAUSES[min(self.upload_fails, len(UPLOAD_PAUSES)) - 1]
            self.next_upload = time.time() + pause
            log(f"screen: {k} card failed, {self.upload_fails} in a row, next try in {pause:.0f} s"
                + (" or later, when an app starts waiting" if self.gave_up else "") + f": {e!r}")
            return
        self.current = card  # first: if the record below fails, the card is still there
        self.upload_fails, self.next_upload = 0, 0.0
        self.next_paint = 0.0  # repaint at once: the keyboard may have dropped the paint meanwhile
        log(f"screen: {k} card in {time.time() - t:.1f}s, {how}")
        if sure:
            try:
                screen_record.remember(card, "card:" + k)
            except OSError as e:
                log(f"screen: the card is not written down, the next one goes whole: {e!r}")

    def run(self):
        last_status = 0.0
        while True:
            try:
                fg_app = self.app_of(*windows.foreground())
                self.on_notifications(fg_app)
                self.on_foreground(fg_app)
            except Exception as e:  # one bad notification must not stop the service
                log(f"inputs: {e!r}")
            self.idle = windows.input_idle() > AWAY
            away = bool(self.waiting) and self.idle
            if away != self.away:
                self.away = away
                log("keys: no input for 5 min, paint stopped so the keyboard can sleep" if away else "keys: input again")
            try:
                self.keyboard()
            except Exception as e:  # e.g. the dongle was pulled out while painting: try again later
                log(f"keyboard: {e!r}")
                self.next_paint = time.time() + 5
                self.next_upload = max(self.next_upload, self.next_paint)
            if time.time() - last_status > 2:
                self.reload_config()
                self.save_status()
                last_status = time.time()
            time.sleep(TICK)


def lock():
    os.makedirs(STATE, exist_ok=True)
    f = open(LOCK, "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    return f


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "run":
        lk = lock()
        if lk is None:
            print("attention: already running")
            return 1
        global PRINT
        PRINT = sys.stdout is not None and not sys.executable.lower().endswith("pythonw.exe")
        try:
            if config.create_from_example():
                log("config: attention.json made from attention.example.json, put your apps there")
            Service().run()
        except KeyboardInterrupt:
            log("stop: Ctrl+C")
        except SystemExit as e:
            log(f"stop: {e}")
            raise
        except BaseException as e:
            log(f"stop: crashed: {e!r}")
            raise
        return 0
    if cmd == "status":
        try:
            print(open(STATUS, encoding="utf-8").read())
        except OSError:
            print("no status yet")
        lk = lock()
        print("service:", "not running" if lk else "running")
        return 0
    if cmd == "cards":
        if config.create_from_example():
            print("attention.json made from attention.example.json")
        cfg = config.load_config()
        os.makedirs(CARDS, exist_ok=True)
        for a in cfg["apps"]:
            k = cards.card_key(a)
            img, data = cards.render_card(a, cfg)
            img.save(os.path.join(CARDS, k + ".png"))
            with open(os.path.join(CARDS, k + ".bin"), "wb") as f:
                f.write(data)
            print(k, "ok")
        return 0
    print(__doc__)
    print(config.__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
