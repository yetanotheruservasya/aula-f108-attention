"""Attention service: Windows notifications -> AULA F108 Pro keys and screen.

  .venv\\Scripts\\pythonw.exe attention.py run   the service (one at a time; pythonw: no window)
  .venv\\Scripts\\python.exe  attention.py run   the same, logging to the console too
  .venv\\Scripts\\python.exe  attention.py status
  .venv\\Scripts\\python.exe  attention.py cards  render every app card into state\\cards (png + bin)
  .venv\\Scripts\\python.exe  attention.py hook   Claude Code hook: notes which sessions are working

attention.json (up to 10 apps):
  {"colour": "orange",        the keys while something waits (aula_24g.Dongle.PAINT, RAM only)
   "font": "bahnschrift.ttf", the card: the app's name on white, centred (a font in C:\\Windows\\Fonts)
   "font_style": "SemiLight Condensed",  a named style of a variable font (optional)
   "cap_px": 36,              height of its capital letters; a long name is made smaller to fit
   "screen": true,            the app's card on the screen while it waits; false: no cards
   "animation": "cat_anim",   state\\<name>.bin, an animation already in the keyboard: it plays only
                              while Claude Code works (optional, default null: off; needs
                              "screen": false, a card would replace it, and the hooks below)
   "animate_after_s": 10,     ... and only once Claude has worked this long (short turns: no switch)
   "apps": [{"name": "Claude", "aumid": "Claude_pzs8sxrjxfjjc!Claude", "rgb": [217, 119, 87]}, ...]}
   "rgb" is the colour of the name (default dark grey). An app may also give "exe": ["name.exe"] to be
   recognised in the foreground.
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
    14-pixel pieces of rows the letters touch (aula_24g.plan_chunks), so the time grows with the
    name's height x width and not with how thick its letters are: narrow letters are faster.
    Measured: Segoe UI Light 44 px 6.5-7.4 s, Segoe UI 36 px 5.3 s for "Claude".
    Each upload's last chunk also makes the keyboard rewrite its settings page (internal flash 0x8000,
    fw 1.07 analysis). An upload cut off there once broke the light bar and side strips until a
    factory reset (FN+Esc held), hence "screen": false.
  - The card on the screen at start (state\\current) is drawn again when the settings change.
  - No keyboard/mouse input for AWAY s: painting stops so the keyboard can sleep.
  - "animation": all its frames stay in flash; only the frame count (header byte 0) is switched:
    the full count while a Claude Code session has worked animate_after_s, else 1 (frame 1 stands
    still). Notifications cannot tell that Claude works, so Claude Code hooks (settings.json, all
    async, all running "attention.py hook") keep a file per session in state\\sessions: busy from
    the prompt, refreshed after each tool, waiting while Claude asks the user something
    (Notification: a permission; AskUserQuestion, ExitPlanMode), done when the turn or session
    ends (see hook()). A busy file not refreshed for STALE s counts as idle (a session that died).
    A switch rewrites sector 0 only (aula_24g.white_seam: 4 pixels of frame 1, row 7, x 236..239,
    are white for this), ~140 chunks, ~2 s; each also rewrites the settings page 0x8000 once.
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
STATE = os.path.join(HERE, "state")
CARDS = os.path.join(STATE, "cards")
CURRENT_BIN = os.path.join(STATE, "current.bin")  # the image now in the keyboard
CURRENT = os.path.join(STATE, "current")
STATUS = os.path.join(STATE, "attention.json")
LOCK = os.path.join(STATE, "attention.lock")
LOG = os.path.join(HERE, "attention.log")
CONFIG = os.path.join(HERE, "attention.json")
SESSIONS = os.path.join(STATE, "sessions")  # one file per working Claude Code session (hook)

MAX_APPS = 10
PAINT_EVERY = 2.0    # a 0B paint lasts 5-10 s
RETRY = 1.0          # keyboard not answering (asleep, out of range)
NOLINK = 30.0        # no dongle (or cable in wired mode): look again this often
AWAY = 300.0         # no input on this PC for this long: stop painting, let the keyboard sleep
TICK = 0.25
POLL = 1.0           # only without the NotificationChanged event
STALE = 15 * 60      # a working session with no hook event for this long counts as idle
ASLEEP_RETRY = 5.0   # an animation switch waits for a sleeping keyboard, asking this often

# Claude Code hook events (all hooks run async, so they may land out of order: see hook())
DONE = {"Stop", "StopFailure", "Interrupt", "SessionEnd"}
ASKS = {"AskUserQuestion", "ExitPlanMode"}  # PreToolUse of these: a question to the user

DEFAULT_CONFIG = {
    "colour": "orange",
    "font": "segoeuil.ttf",
    "cap_px": 44,
    "apps": [
        {"name": "Claude", "aumid": "Claude_pzs8sxrjxfjjc!Claude", "rgb": [217, 119, 87]},
        {"name": "Telegram", "aumid": "TelegramMessengerLLP.TelegramDesktop_t4vj0pshhgkwm!Telegram.TelegramDesktop.Store", "rgb": [36, 161, 222]},
        {"name": "WhatsApp", "aumid": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", "rgb": [37, 211, 102]},
    ],
}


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


def write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb" if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as f:
        f.write(data)
    os.replace(tmp, path)


def read_bin(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def load_config():
    if not os.path.exists(CONFIG):
        write_atomic(CONFIG, json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False) + "\n")
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    apps = cfg.get("apps", [])
    if len(apps) > MAX_APPS:
        raise SystemExit(f"attention.json: {len(apps)} apps, at most {MAX_APPS}")
    for a in apps:
        if not a.get("name") or not (a.get("aumid") or a.get("exe")):
            raise SystemExit(f"attention.json: every app needs a name and an aumid or exe: {a}")
    cfg.setdefault("colour", "orange")
    cfg.setdefault("font", "segoeuil.ttf")
    cfg.setdefault("cap_px", 44)
    cfg.setdefault("screen", True)
    if not isinstance(cfg["screen"], bool):
        raise SystemExit(f'attention.json: "screen" must be true or false, not {cfg["screen"]!r}')
    cfg.setdefault("animation", None)
    cfg.setdefault("animate_after_s", 10)
    anim = cfg["animation"]
    if anim is not None and not (isinstance(anim, str) and anim and anim == os.path.basename(anim)):
        raise SystemExit(f'attention.json: "animation" must be the name of a file in state (no .bin), not {anim!r}')
    if anim and cfg["screen"]:
        raise SystemExit('attention.json: "animation" needs "screen": false (an app card would replace it)')
    after = cfg["animate_after_s"]
    if isinstance(after, bool) or not isinstance(after, (int, float)) or after < 0:
        raise SystemExit(f'attention.json: "animate_after_s" must be a number of seconds, not {after!r}')
    return cfg


def load_animation(name):
    """state\\<name>.bin with its SEAM white, so a frame count switch rewrites sector 0 only."""
    import aula_24g
    import aula_lcd
    data = read_bin(os.path.join(STATE, name + ".bin"))
    if data is None:
        raise SystemExit(f"attention.json: no state\\{name}.bin")
    try:
        aula_lcd.check_bin(data)
    except aula_lcd.AulaError as e:
        raise SystemExit(f"state\\{name}.bin: {e}")
    if data[0] < 2:
        raise SystemExit(f"state\\{name}.bin has one frame: nothing to animate")
    return aula_24g.white_seam(data)


def describe(cfg):
    return (f"{len(cfg['apps'])} apps, colour {cfg['colour']}, screen "
            + (f"on ({cfg['font']} {cfg['cap_px']} px)" if cfg["screen"] else "off")
            + (f", animation {cfg['animation']} after {cfg['animate_after_s']} s of work" if cfg["animation"] else ""))


# ------------------------------------------------------------------ Claude Code sessions

def read_session(path):
    """('busy' | 'wait' | 'done', when the turn started) from a session file, or (None, None)."""
    try:
        with open(path, encoding="utf-8") as f:
            word, _, t = f.read().strip().partition(" ")
        return (word, float(t or 0)) if word in ("busy", "wait", "done") else (None, None)
    except (OSError, ValueError):
        return None, None


def busy_since():
    """When the oldest turn of a working Claude Code session started, or None if none works."""
    now = time.time()
    since = None
    try:
        entries = list(os.scandir(SESSIONS))
    except FileNotFoundError:
        return None
    for e in entries:
        try:
            mtime = e.stat().st_mtime
        except OSError:
            continue
        if now - mtime > 86400:
            try:
                os.remove(e.path)
            except OSError:
                pass
            continue
        word, t = read_session(e.path)
        if word == "busy" and now - mtime < STALE:
            since = t if since is None else min(since, t)
    return since


def hook():
    """Claude Code hook: state\\sessions\\<session id> holds "busy <turn start>" while the session
    works, "wait <turn start>" while it waits for the user mid-turn, "done" after the turn.
    The hooks run async (no delay for Claude), so a PostToolUse may land after the Stop that
    followed it: PostToolUse only refreshes or resumes a turn, it never starts one, and "done"
    stays done until the next prompt. Never fails: an error here must not get in Claude's way."""
    try:
        ev = json.loads(sys.stdin.buffer.read() or b"{}")  # UTF-8, whatever the console code page
        name = ev.get("hook_event_name", "")
        sid = "".join(c for c in str(ev.get("session_id", "")) if c.isalnum() or c in "-_")[:80]
        if not sid:
            return 0
        os.makedirs(SESSIONS, exist_ok=True)
        path = os.path.join(SESSIONS, sid)
        word, start = read_session(path)
        now = time.time()
        if name == "UserPromptSubmit":
            write_atomic(path, f"busy {now}")
        elif name == "PostToolUse":
            if word == "busy":
                os.utime(path, None)
            elif word == "wait":  # the user answered or allowed a tool: the turn goes on
                write_atomic(path, f"busy {start}")
        elif name == "Notification" or (name == "PreToolUse" and ev.get("tool_name") in ASKS):
            if word == "busy":  # Claude waits for the user (a permission, a question, a plan)
                write_atomic(path, f"wait {start}")
        elif name in DONE:
            write_atomic(path, "done")
    except Exception:
        pass
    return 0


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
    """(aumid, exe) of the app in front; a UWP app framed by ApplicationFrameHost is looked up inside."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, None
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
    return aumid, exe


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
    import aula_lcd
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
    return img, aula_lcd.frames_to_bin([img], [1000])


# ------------------------------------------------------------------ the service

class Service:
    def __init__(self):
        self.cfg_mtime = os.path.getmtime(CONFIG) if os.path.exists(CONFIG) else None
        self.apply_config(load_config())
        self.notes = Notifications()
        self.waiting = {}      # card_key -> {"app", "since", "ids"}
        self.last = None       # card_key of the app that started waiting last
        self.next_paint = 0.0
        self.painting = False
        self.link_bad_since = None
        self.away = False
        self.current = read_bin(CURRENT_BIN)  # the image now in the keyboard
        self.switch_waits = False
        try:  # the card on screen now: drawn again if the settings changed since
            on = open(CURRENT, encoding="utf-8").read().strip()
            if on.startswith("card:") and any(card_key(a) == on[5:] for a in self.cfg["apps"]):
                self.last = on[5:]
        except OSError:
            pass
        os.makedirs(CARDS, exist_ok=True)
        log(f"start: {describe(self.cfg)}, notifications by {self.notes.mode}{self.anim_note()}")

    def apply_config(self, cfg):
        import aula_24g
        code = aula_24g.Dongle.PAINT[cfg["colour"]]  # KeyError: an unknown colour name
        if cfg["apps"] and cfg["screen"]:
            render_card(cfg["apps"][0], cfg)  # a wrong font or style fails here, not in the loop
        self.anim = load_animation(cfg["animation"]) if cfg["animation"] else None
        self.next_switch = 0.0
        self.cfg = cfg
        self.apps = {a.get("aumid"): a for a in cfg["apps"] if a.get("aumid")}
        self.by_exe = {e.lower(): a for a in cfg["apps"] for e in a.get("exe", [])}
        self.code = code
        self.keep = aula_24g.Dongle.paint_payload(code)
        self.cards = {}  # card_key -> bin bytes, drawn again with the new settings
        by_key = {card_key(a): a for a in cfg["apps"]}
        for k in list(getattr(self, "waiting", {})):
            if k in by_key:
                self.waiting[k]["app"] = by_key[k]
            else:
                del self.waiting[k]
        if getattr(self, "last", None) not in by_key:
            self.last = None
        self.next_paint = 0.0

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
            log(f"config: reloaded, {describe(self.cfg)}{self.anim_note()}")
        except (Exception, SystemExit) as e:
            log(f"config: not loaded, old settings kept: {e!r}")

    def app_of(self, aumid, exe):
        a = self.apps.get(aumid) if aumid else None
        return a or (self.by_exe.get(exe) if exe else None)

    def save_status(self):
        st = {"waiting": sorted(self.waiting), "last": self.last, "screen": self.cfg["screen"],
              "claude_working": busy_since() is not None,
              "frames": self.current[0] if self.anim_here() else None,
              "painting": self.painting, "away": self.away,
              "notifications": self.notes.mode, "time": time.strftime("%H:%M:%S")}
        try:
            write_atomic(STATUS, json.dumps(st, ensure_ascii=False))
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
    def card(self, k):
        if k in self.cards:
            return self.cards[k]
        app = self.waiting[k]["app"] if k in self.waiting else next(a for a in self.cfg["apps"] if card_key(a) == k)
        img, data = render_card(app, self.cfg)
        img.save(os.path.join(CARDS, k + ".png"))
        self.cards[k] = data
        return data

    def keyboard(self):
        import aula_24g
        import aula_lcd
        now = time.time()
        if self.link_bad_since and now - self.link_bad_since < NOLINK and now < self.next_paint:
            return
        want_paint = bool(self.waiting) and not self.away
        want_card = self.last if self.cfg["screen"] else None
        data = self.card(want_card) if want_card else None
        need_upload = data is not None and self.current != data
        want_frames = self.want_frames(now)
        need_frames = want_frames is not None and now >= self.next_switch
        if self.painting and not want_paint:
            self.painting = False  # the paint fades by itself within 5-10 s
            self.save_status()
        if not need_upload and not need_frames and not (want_paint and now >= self.next_paint):
            return
        try:
            with aula_24g.Dongle(log=log) as d:
                if self.link_bad_since:
                    log("link: dongle back")
                    self.link_bad_since = None
                if want_paint:
                    if d.paint(self.code) is None:
                        if not self.painting or now - self.next_paint > 3:
                            log("keys: keyboard not answering (asleep?)")
                        self.next_paint = now + RETRY
                        return
                    if not self.painting:
                        log(f"keys: {self.cfg['colour']}")
                    self.painting = True
                    self.next_paint = now + PAINT_EVERY
                if need_upload:
                    self.upload(d, data, want_card)
                if need_frames:
                    self.switch_frames(d, want_frames)
        except aula_lcd.NotConnected:
            if need_upload:
                try:  # wired mode: the screen goes over the cable, the keys are not painted
                    with aula_lcd.Keyboard(log=log) as kb:
                        self.forget_current()
                        kb.upload(data)
                    write_atomic(CURRENT_BIN, data)
                    self.current = data
                    log(f"screen: {want_card} card, wired")
                    return
                except aula_lcd.NotConnected:
                    pass
            if not self.link_bad_since:
                log("link: no dongle and no cable")
            self.link_bad_since = now
            self.next_paint = now + NOLINK

    def forget_current(self):  # flash is being overwritten from here on
        self.current = None
        for p in (CURRENT_BIN,):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            write_atomic(CURRENT, "unknown")
        except OSError:
            pass

    def upload(self, d, data, k):
        prev = self.current
        t = time.time()
        self.forget_current()
        sent, erased, resent = d.upload_fast(data, old=prev, keep=self.keep if self.painting else None)
        write_atomic(CURRENT_BIN, data)
        self.current = data
        write_atomic(CURRENT, "card:" + k)
        log(f"screen: {k} card, {sent} chunks in {time.time() - t:.1f}s, {erased} sectors erased, resent {resent}")
        self.next_paint = 0.0  # repaint at once: the keyboard may have dropped the paint meanwhile

    # -- the animation
    def anim_here(self):
        """The animation is in the keyboard (any frame count): flash matches it past sector 0, which
        every switch rewrites whole."""
        import aula_24g
        c, a = self.current, self.anim
        hc, ha, same = getattr(self, "_here", (None, None, False))
        if hc is not c or ha is not a:  # asked 4 times a second: compare only when either changed
            same = (a is not None and c is not None and len(c) == len(a)
                    and memoryview(c)[aula_24g.SECTOR:] == memoryview(a)[aula_24g.SECTOR:])
            self._here = (c, a, same)
        return same

    def anim_note(self):
        if self.anim is None or self.anim_here():
            return ""
        return f"; animation: the keyboard does not hold state\\{self.cfg['animation']}.bin, frames not switched"

    def want_frames(self, now):
        """The frame count to switch the animation to now, or None."""
        if not self.anim_here():
            return None
        since = busy_since()
        n = self.anim[0] if since is not None and now - since >= self.cfg["animate_after_s"] else 1
        return None if self.current[0] == n else n

    def switch_frames(self, d, n):
        import aula_24g
        import aula_lcd
        if d.battery() is None:  # only an awake keyboard answers; asleep it would not take the upload
            if not self.switch_waits:
                log("animation: keyboard not answering (asleep?), the switch waits for it")
                self.switch_waits = True
            self.next_switch = time.time() + ASLEEP_RETRY
            return
        self.switch_waits = False
        name = self.cfg["animation"]
        flash = self.current
        target = bytes([n]) + self.anim[1:]
        data = target[:-(-(aula_lcd.HEADER + aula_lcd.FRAME_BYTES * n) // aula_lcd.PAGE) * aula_lcd.PAGE]
        _, send, erase = aula_24g.upload_plan(data, flash=flash)
        if erase != {0} or any((i + 1) * aula_24g.CHUNK > aula_24g.SECTOR for i in send[:-1]):
            # never expected (white_seam): refuse rather than wear more flash than planned
            log(f"animation: a switch would erase sectors {sorted(erase)}, not switching")
            self.next_switch = float("inf")
            return
        t = time.time()
        self.forget_current()
        try:
            sent, erased, resent = d.upload_fast(data, flash=flash, keep=self.keep if self.painting else None)
        except Exception:
            # Only sector 0 was being written. Keep it as all 0x00: any frame count sets bits there
            # (the header holds 0xFF bytes), so the next switch erases and rewrites it whole.
            unsure = bytes(aula_24g.SECTOR) + target[aula_24g.SECTOR:]
            write_atomic(CURRENT_BIN, unsure)
            self.current = unsure
            write_atomic(CURRENT, f"image:{name} sector 0 unknown")
            self.next_switch = time.time() + ASLEEP_RETRY
            raise
        write_atomic(CURRENT_BIN, target)
        self.current = target
        write_atomic(CURRENT, f"image:{name} frames={n}")
        log(f"animation: {n} frame(s), {sent} chunks in {time.time() - t:.1f}s, {erased} sector(s) erased, resent {resent}")
        self.next_paint = 0.0

    def run(self):
        last_status = 0.0
        while True:
            try:
                fg_aumid, fg_exe = foreground()
                fg_app = self.app_of(fg_aumid, fg_exe)
                self.on_notifications(fg_app)
                self.on_foreground(fg_app)
            except Exception as e:  # one bad notification must not stop the service
                log(f"inputs: {e!r}")
            away = bool(self.waiting) and input_idle() > AWAY
            if away != self.away:
                self.away = away
                log("keys: no input for 5 min, paint stopped so the keyboard can sleep" if away else "keys: input again")
            try:
                self.keyboard()
            except Exception as e:  # e.g. the keyboard fell asleep mid-upload: try again later
                log(f"keyboard: {e!r}")
                self.next_paint = time.time() + 5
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
    if cmd == "hook":
        return hook()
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
