"""Attention service: Windows notifications -> AULA F108 Pro keys and screen, for any app.

  .venv\\Scripts\\pythonw.exe -m attention run   the service (one at a time; pythonw: no window)
  .venv\\Scripts\\python.exe  -m attention run   the same, logging to the console too
  .venv\\Scripts\\python.exe  -m attention status
  .venv\\Scripts\\python.exe  -m attention cards  render every app card into state\\cards (png + bin)
  (from the repository folder; the log is state\\attention.log)

attention\\attention.json names the apps, up to 10; all of them are treated alike:
  {"colour": "orange",        the keys while something waits (aula.dongle.Dongle.PAINT, RAM only)
   "screen": false,           true: also the app's card on the screen while it waits (wears flash, below)
   "font": "bahnschrift.ttf", the card: the app's name on white, centred (a font in C:\\Windows\\Fonts)
   "font_style": "SemiLight Condensed",  a named style of a variable font (optional)
   "cap_px": 36,              height of its capital letters; a long name is made smaller to fit
   "apps": [{"name": "Telegram", "aumid": "...", "rgb": [36, 161, 222]},
            {"name": "My program", "aumid": "...", "exe": ["program.exe"]}]}
   "aumid" is the app's id in Windows, its notifications carry it (PowerShell: Get-StartApps).
   "exe": the program's file names, only for an app whose window Windows gives no aumid for (it is not a
   Store package and does not name its windows): without it that app is not recognised in the
   foreground. "rgb": colour of the name on the card.
   The service reads the file again when it changes: no restart needed. A broken file is logged and
   the old settings stay.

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
import asyncio
import ctypes
import ctypes.wintypes as wt
import json
import msvcrt
import os
import queue
import sys
import time
import uuid

from aula import cable, dongle, screen_record

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the repository folder
STATE = os.path.join(ROOT, "state")
CARDS = os.path.join(STATE, "cards")
STATUS = os.path.join(STATE, "status.json")
LOCK = os.path.join(STATE, "attention.lock")
LOG = os.path.join(STATE, "attention.log")
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attention.json")

MAX_APPS = 10
PAINT_EVERY = 2.0    # a 0B paint lasts 5-10 s
RETRY = 1.0          # no answer: one lost echo is normal over the air, so ask again soon
SILENT = 3.0         # no answer for this long: the keyboard is asleep, off or out of range
ASLEEP_RETRY = 5.0   # a card for a sleeping keyboard: ask this often
NOLINK = 30.0        # no dongle (and no cable): look again this often
UPLOAD_PAUSES = (10.0, 60.0, 600.0)  # after the 1st, 2nd, 3rd and later failed upload in a row
AWAY = 300.0         # no input on this PC for this long: leave the keyboard alone, let it sleep
TICK = 0.25
POLL = 1.0           # only without the NotificationChanged event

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


def load_config():
    """attention.json with the defaults filled in, or SystemExit that says what is wrong with it."""
    def need(ok, what):
        if not ok:
            raise SystemExit(f"attention.json: {what}")

    need(os.path.exists(CONFIG), "not found, take the one from the repository as an example")
    with open(CONFIG, encoding="utf-8-sig") as f:  # -sig: Notepad and PowerShell may put a BOM first
        cfg = {"colour": "orange", "screen": False, "font": "segoeuil.ttf", "cap_px": 44, "apps": [], **json.load(f)}
    colours = dongle.Dongle.PAINT
    need(cfg["colour"] in list(colours), f'"colour" must be one of {", ".join(colours)}, not {cfg["colour"]!r}')
    need(isinstance(cfg["screen"], bool), f'"screen" must be true or false, not {cfg["screen"]!r}')
    apps = cfg["apps"]
    need(isinstance(apps, list) and all(isinstance(a, dict) for a in apps), '"apps" must be a list of {...}')
    need(len(apps) <= MAX_APPS, f"{len(apps)} apps, at most {MAX_APPS}")
    seen = {}
    for a in apps:
        need(all(isinstance(a.get(k), str) and a[k] for k in ("name", "aumid")), f"every app needs a name and an aumid: {a}")
        exe = a.get("exe", [])
        exe = [exe] if isinstance(exe, str) else exe
        need(isinstance(exe, list) and all(isinstance(e, str) and e and e == os.path.basename(e) for e in exe),
             f'{a["name"]}: "exe" must be file names without a folder, like ["program.exe"], not {a.get("exe")!r}')
        a["exe"] = [e.lower() for e in exe]
        rgb = a.get("rgb", [0, 0, 0])
        need(isinstance(rgb, list) and len(rgb) == 3 and all(isinstance(v, int) and 0 <= v <= 255 for v in rgb),
             f'{a["name"]}: "rgb" must be three numbers 0..255, like [36, 161, 222], not {rgb!r}')
        for what, v in [("name (letters and digits)", card_key(a).lower()), ("aumid", a["aumid"])] + [("exe", e) for e in a["exe"]]:
            other = seen.setdefault((what, v), a)
            need(other is a, f'{other["name"]!r} and {a["name"]!r} have the same {what}, they cannot be told apart: {v}')
    return cfg


def describe(cfg):
    return (f"{len(cfg['apps'])} apps, colour {cfg['colour']}, screen "
            + (f"on ({cfg['font']} {cfg['cap_px']} px)" if cfg["screen"] else "off"))


# ------------------------------------------------------------------ foreground window

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.GetApplicationUserModelId.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_uint32), wt.LPWSTR]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
EnumChildProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumChildWindows.argtypes = [wt.HWND, EnumChildProc, wt.LPARAM]
shell32 = ctypes.WinDLL("shell32")
ole32 = ctypes.WinDLL("ole32")


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", cable.GUID), ("pid", wt.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3), ("text", ctypes.c_wchar_p), ("rest", ctypes.c_void_p)]


def _guid(s):
    return cable.GUID.from_buffer_copy(uuid.UUID(s).bytes_le)


IID_IPropertyStore = _guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")
PKEY_AppUserModel_ID = PROPERTYKEY(_guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)
VT_LPWSTR = 31
shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long
shell32.SHGetPropertyStoreForWindow.argtypes = [wt.HWND, ctypes.POINTER(cable.GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.PropVariantClear.argtypes = [ctypes.POINTER(PROPVARIANT)]
_GetValue = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))
_Release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)


def window_aumid(hwnd):
    """The AppUserModelId a program gave this window, or None. Chrome, for one, names its windows "Chrome"
    while its process has no aumid. Two apps that run in the same program can differ only here."""
    store = ctypes.c_void_p()
    if shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(IID_IPropertyStore), ctypes.byref(store)) < 0 or not store:
        return None
    vtable = ctypes.cast(ctypes.cast(store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    v = PROPVARIANT()
    try:  # IPropertyStore: 2 Release, 5 GetValue
        if _GetValue(vtable[5])(store, ctypes.byref(PKEY_AppUserModel_ID), ctypes.byref(v)) < 0:
            return None
        return v.text if v.vt == VT_LPWSTR else None
    finally:
        ole32.PropVariantClear(ctypes.byref(v))
        _Release(vtable[2])(store)


def _pid_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _process_ids(pid):
    """(AppUserModelId or None, exe file name in lower case or None) of a process."""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None, None
    try:
        n = ctypes.c_uint32(512)
        buf = ctypes.create_unicode_buffer(512)
        aumid = buf.value if kernel32.GetApplicationUserModelId(h, ctypes.byref(n), buf) == 0 else None
        size = wt.DWORD(1024)
        path = ctypes.create_unicode_buffer(1024)
        exe = os.path.basename(path.value).lower() if kernel32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size)) else None
        return aumid, exe
    finally:
        kernel32.CloseHandle(h)


def foreground():
    """((the window's aumid, its process's aumid), exe) of the app in front, None for what Windows does not
    tell; a UWP app framed by ApplicationFrameHost is looked up inside."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return (None, None), None
    pid = _pid_of(hwnd)
    aumid, exe = _process_ids(pid)
    if exe == "applicationframehost.exe":
        found = []

        def cb(child, _):
            p = _pid_of(child)
            if p != pid:
                found.append(p)
                return False
            return True
        user32.EnumChildWindows(hwnd, EnumChildProc(cb), 0)
        if found:
            aumid, exe = _process_ids(found[0])
    return (window_aumid(hwnd), aumid), exe


def input_idle():
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


# ------------------------------------------------------------------ notifications

class Notifications:
    """Toasts from the official listener: events when the process has package identity, else polling.
    changes() yields ("added" | "removed", id, aumid or None)."""

    def __init__(self):
        from winrt.windows.ui.notifications.management import (
            UserNotificationListener, UserNotificationListenerAccessStatus)
        self.l = UserNotificationListener.current
        st = self.l.get_access_status()
        if st != UserNotificationListenerAccessStatus.ALLOWED:
            raise SystemExit(f"notification access is {st}: allow it in Settings > Privacy > Notifications")
        self.q = queue.Queue()
        self.known = {n_id: a for n_id, a in self._list()}  # toasts there before we started: not new
        self.token = None
        try:
            self.token = self.l.add_notification_changed(self._on_change)
            self.mode = "events"
        except OSError as e:
            self.mode = f"polling every {POLL:.0f} s (no events: {e})"
        self._next_poll = 0.0

    def _aumid(self, n):
        try:
            return n.app_info.app_user_model_id
        except OSError:  # e.g. a desktop app without package or shortcut identity
            return None

    def _list(self):
        from winrt.windows.ui.notifications import NotificationKinds

        async def get():
            return [(n.id, self._aumid(n)) for n in await self.l.get_notifications_async(NotificationKinds.TOAST)]
        return asyncio.run(get())

    def _on_change(self, sender, e):  # a WinRT thread
        self.q.put((int(e.change_kind), e.user_notification_id))

    def changes(self):
        out = []
        if self.token is None:
            if time.time() >= self._next_poll:
                self._next_poll = time.time() + POLL
                now = dict(self._list())
                out += [("added", i, a) for i, a in now.items() if i not in self.known]
                out += [("removed", i, a) for i, a in self.known.items() if i not in now]
                self.known = now
            return out
        while True:
            try:
                kind, n_id = self.q.get_nowait()
            except queue.Empty:
                return out
            if kind == 0:  # UserNotificationChangedKind.ADDED
                aumid = None
                try:
                    n = self.l.get_notification(n_id)
                    aumid = self._aumid(n) if n is not None else None
                except OSError:
                    pass
                self.known[n_id] = aumid
                out.append(("added", n_id, aumid))
            else:
                out.append(("removed", n_id, self.known.pop(n_id, None)))


# ------------------------------------------------------------------ cards

def card_key(app):
    return "".join(c if c.isalnum() else "_" for c in app["name"])


def render_card(app, cfg):
    """240x135 white, the app's name centred in its colour. Returns (PIL image, bin bytes)."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, K = 240, 135, 4  # drawn 4x larger, then scaled down: smooth letters
    path = cfg["font"] if os.path.isabs(cfg["font"]) else os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", cfg["font"])
    name = app["name"]

    def font(sz):
        f = ImageFont.truetype(path, int(sz))
        if cfg.get("font_style"):
            f.set_variation_by_name(cfg["font_style"])
        return f
    cap = int(cfg["cap_px"]) * K
    size = cap * 1.45
    for _ in range(4):  # capital letters cap_px tall, whatever the font
        f = font(size)
        _, ct, _, cb = f.getbbox("H")
        size *= cap / (cb - ct)
    while True:
        f = font(size)
        l, t, r, b = f.getbbox(name)
        if r - l <= (W - 16) * K or size < 8 * K:
            break
        size *= 0.97
    cl, ct, cr, cb = f.getbbox("H")
    big = Image.new("RGB", (W * K, H * K), (255, 255, 255))
    ImageDraw.Draw(big).text(((W * K - (r - l)) / 2 - l, H * K / 2 - (ct + cb) / 2), name, font=f,
                             fill=tuple(app.get("rgb", (40, 40, 40))))
    img = big.resize((W, H), Image.LANCZOS)
    # smoothing leaves near-white pixels around the letters: make them white, each would cost a packet
    img = img.point(lambda v: 255 if v > 235 else v)
    return img, cable.frames_to_bin([img], [1000])


# ------------------------------------------------------------------ the service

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
        self.cfg_mtime = os.path.getmtime(CONFIG) if os.path.exists(CONFIG) else None
        self.apply_config(load_config())
        self.notes = Notifications()
        on = screen_record.label()  # the card on screen now: drawn again if the settings changed since
        if on.startswith("card:") and any(card_key(a) == on[5:] for a in self.cfg["apps"]):
            self.last = on[5:]
        log(f"start: {describe(self.cfg)}, notifications by {self.notes.mode}")

    def apply_config(self, cfg):
        # what a wrong setting can break comes first: then the old settings stay, all of them
        code = dongle.Dongle.PAINT[cfg["colour"]]
        by_key = {card_key(a): a for a in cfg["apps"]}
        cards = {k: render_card(a, cfg)[1] for k, a in by_key.items()} if cfg["screen"] else {}
        self.cfg = cfg
        self.apps = {a["aumid"]: a for a in cfg["apps"]}
        self.by_exe = {e: a for a in cfg["apps"] for e in a["exe"]}
        self.code = code
        self.keep = dongle.Dongle.paint_payload(code)
        self.cards = cards  # card_key -> bin bytes; none with "screen": false
        self.waiting = {k: {**w, "app": by_key[k]} for k, w in self.waiting.items() if k in by_key}
        if self.last not in by_key:
            self.last = None
        self.next_paint = self.next_upload = 0.0
        self.upload_fails = 0  # in a row
        self.gave_up = False   # no more tries until an app starts waiting

    def reload_config(self):
        try:
            m = os.path.getmtime(CONFIG)
        except OSError:
            return
        if m == self.cfg_mtime:
            return
        self.cfg_mtime = m
        try:
            self.apply_config(load_config())
            log(f"config: reloaded, {describe(self.cfg)}")
        except (Exception, SystemExit) as e:
            log(f"config: not loaded, old settings kept: {e!r}")

    def app_of(self, aumids, exe):
        """The app of a window, see foreground(). Its aumid says more than the file name."""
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
            k = card_key(app)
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
            k = card_key(fg_app)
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
                fg_app = self.app_of(*foreground())
                self.on_notifications(fg_app)
                self.on_foreground(fg_app)
            except Exception as e:  # one bad notification must not stop the service
                log(f"inputs: {e!r}")
            self.idle = input_idle() > AWAY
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
        cfg = load_config()
        os.makedirs(CARDS, exist_ok=True)
        for a in cfg["apps"]:
            k = card_key(a)
            img, data = render_card(a, cfg)
            img.save(os.path.join(CARDS, k + ".png"))
            with open(os.path.join(CARDS, k + ".bin"), "wb") as f:
                f.write(data)
            print(k, "ok")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
