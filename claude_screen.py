"""Claude Code hooks -> AULA F108 Pro backlight and screen.

  python claude_screen.py hook      called by Claude Code hooks, JSON on stdin; returns at once
  python claude_screen.py worker    background worker (started by the hook)
  python claude_screen.py status
  python claude_screen.py push working|idle|neutral [full]   upload a screen now, ignoring state
                                                     (full: whole image, not just what differs)
  python claude_screen.py light working|idle          set the backlight now (test; no lock)
  python claude_screen.py paint orange|blue|...        paint the keys for 5-10 s (test)

config.json:
  "light"  — the backlight shows the state (2.4G only, at once). "enabled": false leaves it alone.
             "method": "ram" (default): the keyboard keeps "working" as its saved lighting and your
             turn is painted over the keys with command 0B ("idle_paint", renewed every RAM_REFRESH s,
             nothing written to the keyboard's flash). "working_paint" clears it at once (null: it
             fades by itself within 5-10 s). The side strips and the arrow bar keep "working".
             "method": "save": every change sends the "idle" / "working" settings with command 05,
             which the keyboard saves to its flash each time (a 1 KB page erased per change).
  "screen_switching" — false: the screen shows neutral.bin for good. true: it shows working.bin /
             idle.bin too. The three differ only in the bottom 16 rows (make_images.py), so over 2.4G
             a switch sends just the last two 4 KB sectors (~4 s; text turning black needs no erase).
             The keyboard blanks its backlight while it takes an image.

Each busy session has a file in state/sessions holding the time its turn started; the
screen should say "working" while any of them was touched in the last STALE seconds.
One worker at a time owns the keyboard (state/worker.lock).

Over the 2.4G dongle a whole screen takes ~37 s (a switch between the prepared screens ~4 s), so the worker
  - leaves the screen alone for turns shorter than WORK_DELAY,
  - waits for a sleeping keyboard to wake up instead of giving up,
  - abandons an upload as soon as the wanted state changes and starts the other one.
With the cable in wired mode the same image goes up in about a second.
"""
import json
import msvcrt
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
SESS = os.path.join(STATE, "sessions")
CURRENT = os.path.join(STATE, "current")
CURRENT_BIN = os.path.join(STATE, "current.bin")
HOLD = os.path.join(STATE, "hold")  # "<screen> <time>" from push: the worker keeps that screen PUSH_HOLD s  # the image now in the keyboard; missing = unknown
OFFLINE = os.path.join(STATE, "offline")
LOCK = os.path.join(STATE, "worker.lock")
RETIRED = os.path.join(STATE, "retired")  # present: attention.py owns the keyboard, hooks and worker do nothing
LOG = os.path.join(HERE, "screen.log")
LIGHT_CUR = os.path.join(STATE, "light")
LIGHT_BASE = os.path.join(STATE, "light_base")  # method "ram": the "working" settings saved in the keyboard
CONFIG = os.path.join(HERE, "config.json")
OLD_LIGHT_CFG = os.path.join(HERE, "light.json")  # before config.json; folded in once

# modes: 0 off, 1 Static, 7 Breath, ... (CAPABILITIES.md); brightness and speed 0..5
DEFAULT_LIGHT = {
    "enabled": True,
    "method": "ram",
    "idle_paint": "orange",   # aula_24g.Dongle.PAINT
    "working_paint": "blue",
    "idle": {"mode": 7, "rgb": [255, 90, 0], "brightness": 5, "speed": 3, "direction": 0, "colorful": 0},
    # the AULA app's stored setting at install time: Static, COLORREF 16711680 = blue
    "working": {"mode": 1, "rgb": [0, 0, 255], "brightness": 5, "speed": 3, "direction": 0, "colorful": 0},
}
DEFAULT_CONFIG = {"screen_switching": False, "light": DEFAULT_LIGHT}

STALE = 15 * 60      # a busy session with no tool call for this long counts as idle
WORK_DELAY = 10      # turns shorter than this never touch the screen
DEBOUNCE = 1.5
PUSH_HOLD = 120      # a screen pushed by hand stays this long before the worker puts the state back
OFFLINE_RETRY = 30   # no keyboard and no dongle: don't rescan USB more often than this
POLL = 1.0
WAKE_POLL = 2.0      # how often to ask a sleeping keyboard whether it is back
KEEPALIVE = 20       # while showing "working", check the link this often (logs sleep/wake)
RAM_REFRESH = 2      # method "ram": a 0B paint lasts 50 x 200 SysTicks (5-10 s), renew it this often
RAM_RETRY = 1        # ... and this often while the keyboard does not answer (asleep, out of range)
RAM_NOLINK = 30      # ... and this often while there is no dongle or the cable is in wired mode
RAM_AWAY = 300       # no keyboard/mouse input on this PC for this long: stop painting, let the keyboard sleep

BUSY = {"UserPromptSubmit", "PreToolUse", "PostToolUse"}
DONE = {"Stop", "StopFailure", "Interrupt", "SessionEnd"}


def log(msg):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 256 * 1024:
            os.replace(LOG, LOG + ".old")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def read(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def wanted():
    """('working' | 'idle', time the oldest busy turn started)"""
    now = time.time()
    since = None
    try:
        for e in os.scandir(SESS):
            age = now - e.stat().st_mtime
            if age < STALE:
                try:
                    t = float(read(e.path, "0")) or e.stat().st_mtime
                except ValueError:
                    t = e.stat().st_mtime
                since = t if since is None else min(since, t)
            elif age > 86400:
                try:
                    os.remove(e.path)
                except OSError:
                    pass
    except FileNotFoundError:
        pass
    return ("working", since) if since is not None else ("idle", now)


def target():
    """What the screen should show now, with WORK_DELAY applied (None = not decided yet)."""
    h = read(HOLD).split()
    try:
        if len(h) == 2 and time.time() - float(h[1]) < PUSH_HOLD:
            return h[0]
    except ValueError:
        pass
    if not config()["screen_switching"]:
        return "neutral"
    want, since = wanted()
    if want == "working" and time.time() - since < WORK_DELAY:
        return None
    return want


class Lock:
    def __init__(self):
        self.f = None

    def acquire(self):
        f = open(LOCK, "a+")
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            f.close()
            return False
        self.f = f
        return True

    def release(self):
        if self.f:
            try:
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            self.f.close()
            self.f = None


def worker_running():
    lk = Lock()
    if lk.acquire():
        lk.release()
        return False
    return True


def spawn_worker():
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(exe):
        exe = sys.executable
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_PROCESS_GROUP | NO_WINDOW
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              close_fds=True, cwd=HERE)
    try:
        subprocess.Popen([exe, os.path.abspath(__file__), "worker"], creationflags=flags | 0x01000000, **kw)
    except OSError:  # job object without breakaway rights
        subprocess.Popen([exe, os.path.abspath(__file__), "worker"], creationflags=flags, **kw)


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def config():
    if not os.path.exists(CONFIG):
        cfg = {"screen_switching": DEFAULT_CONFIG["screen_switching"],
               "light": {**DEFAULT_LIGHT, **_load_json(OLD_LIGHT_CFG)}}
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            if os.path.exists(OLD_LIGHT_CFG):
                os.remove(OLD_LIGHT_CFG)
        except OSError:
            pass
    cfg = _load_json(CONFIG)
    return {**DEFAULT_CONFIG, **cfg, "light": {**DEFAULT_LIGHT, **cfg.get("light", {})}}


def light_cfg():
    return config()["light"]


def ram_method():
    return light_cfg().get("method", "ram") == "ram"


def base_key():
    return json.dumps(light_cfg()["working"], sort_keys=True)


def base_ok():
    return read(LIGHT_BASE) == base_key()


def paint_code(name):
    import aula_24g
    return None if name is None else aula_24g.Dongle.PAINT[name]


def light_ok():
    """True when the backlight needs nothing more from us."""
    c = light_cfg()
    if not c["enabled"]:
        return True
    want = wanted()[0]
    if ram_method():  # the paint for your turn has to be renewed: never done while idle
        return want == "working" and read(LIGHT_CUR) == "working" and base_ok()
    return read(LIGHT_CUR) == want


def input_idle():
    """Seconds since the last keyboard or mouse input in this Windows session (0 if unknown)."""
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def apply_light(d, state):
    s = light_cfg()[state]
    r = d.set_lighting(s["mode"], tuple(s.get("rgb", (0, 0, 255))), s.get("brightness", 5),
                       s.get("speed", 3), s.get("direction", 0), s.get("colorful", 0))
    if r is None:
        return False
    write(LIGHT_CUR, state)
    log(f"light: {state} (mode {s['mode']})")
    return True


_light_try = [0.0]
_ram = {"next": 0.0, "for": None, "link": None, "misses": 0, "away": False}


def sync_light_ram():
    """Method "ram": keep the saved lighting at "working" and paint your turn over it with 0B.
    Returns True when nothing is left to do for now."""
    if light_ok():
        return True
    now, want, c = time.time(), wanted()[0], light_cfg()
    if _ram["for"] != want:  # the state changed: act now, unless there is no link at all
        _ram["for"] = want
        if _ram["link"] is not False:
            _ram["next"] = 0.0
    if now < _ram["next"]:
        return False
    away = want == "idle" and input_idle() > RAM_AWAY
    if away != _ram["away"]:
        _ram["away"] = away
        log("light: " + (f"no input for {RAM_AWAY // 60} min, paint stopped so the keyboard can sleep"
                         if away else "input again, painting"))
    if away:  # the paint fades to the saved lighting and the keyboard may sleep
        _ram["next"] = now + POLL
        return False
    import aula_lcd
    import aula_24g
    try:
        if aula_lcd.find_interfaces():  # cable in wired mode: the dongle won't reach the keyboard
            raise aula_lcd.NotConnected("keyboard is in wired mode")
        with aula_24g.Dongle(log=log) as d:
            ok = True
            if not base_ok():  # one 05 command, saved in the keyboard's flash; only when the setting changes
                ok = apply_light(d, "working")
                if ok:
                    write(LIGHT_BASE, base_key())
            name = c["idle_paint"] if want == "idle" else c.get("working_paint")
            if ok and name is not None:
                ok = d.paint(paint_code(name)) is not None
    except Exception as e:  # no dongle, wired mode, unplugged mid-way: lighting is best effort
        if _ram["link"] is not False:
            log(f"light: no 2.4G link ({e})")
        _ram["link"], _ram["misses"] = False, 0
        _ram["next"] = now + RAM_NOLINK
        if want == "working":
            write(LIGHT_CUR, "working")  # nothing to clear: the keyboard shows its saved lighting
        return want == "working"
    if _ram["link"] is False:
        log("light: 2.4G link back")
    _ram["link"] = True
    if not ok:
        _ram["misses"] += 1
        if _ram["misses"] == 3:  # one lost ack now and then is normal over the air
            log("light: keyboard not answering (asleep?)")
        _ram["next"] = now + RAM_RETRY
        return False
    if _ram["misses"] >= 3:
        log("light: keyboard answering again")
    _ram["misses"] = 0
    if read(LIGHT_CUR) != want:
        log(f"light: {want} (paint {name})")
    write(LIGHT_CUR, want)
    _ram["next"] = now + RAM_REFRESH
    return want == "working"


def sync_light(d=None):
    """Bring the backlight in line with the wanted state. d: an open Dongle, or None to open one.
    Returns True when nothing is left to do (or lighting can't apply: no dongle / wired mode)."""
    if light_cfg()["enabled"] and ram_method():
        return sync_light_ram()
    if light_ok():
        return True
    if time.time() - _light_try[0] < WAKE_POLL:  # don't hammer a sleeping keyboard
        return False
    _light_try[0] = time.time()
    want = wanted()[0]
    try:
        if d is not None:
            return apply_light(d, want)
        import aula_lcd
        import aula_24g
        if aula_lcd.find_interfaces():  # cable in wired mode: the dongle won't reach it
            write(LIGHT_CUR, want)
            return True
        with aula_24g.Dongle(log=log) as dd:
            return apply_light(dd, want)
    except Exception as e:  # no dongle, unplugged mid-way: lighting is best effort
        log(f"light: {want} not set: {e!r}")
        write(LIGHT_CUR, want)
        return True


def read_bin(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def write_bin(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


class Changed(Exception):
    pass


def image(state):
    with open(os.path.join(HERE, f"{state}.bin"), "rb") as f:
        return f.read()


def upload(state, still_wanted=lambda: True, full=False):
    """Upload one screen. Returns True when done, False if the keyboard can't be reached
    (no cable, no dongle) or the wanted state changed while waiting / uploading."""
    import aula_lcd
    import aula_24g
    data = image(state)
    t = time.time()
    try:
        with aula_lcd.Keyboard(log=log) as kb:
            pages, misses = kb.upload(data)
        log(f"{state}: wired, {pages} pages in {time.time() - t:.1f}s, missed acks {misses}")
        write_bin(CURRENT_BIN, data)
        return True
    except aula_lcd.NotConnected:
        pass
    with aula_24g.Dongle(log=log) as d:  # NotConnected propagates: nothing to talk to
        asleep_since = None
        while d.send(b"\x20\x01", 500) is None:  # battery query: answered only by an awake keyboard
            if asleep_since is None:
                asleep_since = time.time()
                log(f"{state}: keyboard asleep, waiting for a key press")
            if not still_wanted():
                log(f"{state}: no longer wanted while waiting")
                return False
            time.sleep(WAKE_POLL)
        if asleep_since is not None:
            log(f"{state}: keyboard awake after {time.time() - asleep_since:.0f}s")
        # Only what differs from the image already in the keyboard is sent (aula_24g.upload_fast).
        prev = None if full else read_bin(CURRENT_BIN)
        if prev is not None and prev == data:
            return True

        def check(i, n):  # called once per 4 KB sector
            if prev is None and not still_wanted():  # a switch takes seconds: let it finish
                raise Changed(i, n)

        t = time.time()
        write(CURRENT, "unknown")  # flash is being overwritten from here on
        try:
            os.remove(CURRENT_BIN)
        except OSError:
            pass
        try:
            sent, erased, resent = d.upload_fast(data, progress=check, old=prev, keep=upload_paint(d))
        except Changed as e:
            log(f"{state}: abandoned at chunk {e.args[0]}/{e.args[1]}, state changed")
            return False
        finally:  # the keyboard blanks its backlight while it takes an image: set it again
            write(LIGHT_CUR, "unknown")
            _light_try[0] = _ram["next"] = 0.0
        write_bin(CURRENT_BIN, data)
        log(f"{state}: 2.4G, {sent} chunks in {time.time() - t:.1f}s, {erased} sectors erased, resent {resent}")
        return True


def upload_paint(d):
    """Method "ram": the paint payload for the state now, renewed during an upload so it never lapses
    in the middle of one (see aula_24g.upload_fast). None when the light is off or saved."""
    c = light_cfg()
    if not (c.get("enabled") and ram_method()):
        return None
    name = c["idle_paint"] if wanted()[0] == "idle" else c.get("working_paint")
    return d.paint_payload(paint_code(name)) if name else None


def link_alive():
    import aula_24g
    try:
        with aula_24g.Dongle(log=log) as d:
            return d.send(b"\x20\x01", 500) is not None
    except Exception:
        return None


def run():
    import aula_lcd
    last_ping, alive, failures = 0.0, None, 0
    while True:
        sync_light()  # instant, no WORK_DELAY
        want, cur = target(), read(CURRENT, "unknown")
        if want is None:  # a turn has started; give it WORK_DELAY before the slow upload
            time.sleep(POLL)
            continue
        if want != cur:
            time.sleep(DEBOUNCE)
            if target() != want:
                continue
            try:
                # None = a turn younger than WORK_DELAY: not a reason to drop a running upload
                if upload(want, lambda: target() in (want, None)):
                    write(CURRENT, want)
                    failures = 0
                    if os.path.exists(OFFLINE):
                        os.remove(OFFLINE)
            except aula_lcd.NotConnected:
                write(OFFLINE, str(time.time()))
                log(f"{want}: no keyboard (cable) and no 2.4G dongle, skipped")
                return
            except Exception as e:  # e.g. the keyboard fell asleep mid-upload: wait and redo
                failures += 1
                log(f"{want}: upload failed ({failures}/3): {e!r}")
                if failures >= 3:
                    write(OFFLINE, str(time.time()))
                    return
                time.sleep(5)
            continue
        if wanted()[0] == "idle" and light_ok():  # screen is in place (want == cur here)
            return
        if want == "working" and time.time() - last_ping > KEEPALIVE:  # showing "working": watch the link
            last_ping = time.time()
            now_alive = link_alive()
            if now_alive is not None and now_alive != alive:
                log("link: keyboard " + ("awake" if now_alive else "asleep"))
                alive = now_alive
        time.sleep(POLL)


def worker():
    if os.path.exists(RETIRED):
        return
    lk = Lock()
    while True:
        if not lk.acquire():
            return
        try:
            run()
        finally:
            lk.release()
        # a hook that fired while we were finishing saw the lock held and left the change to us
        if offline_recently() or (target() == read(CURRENT, "unknown") and light_ok()):
            return


def offline_recently():
    try:
        return time.time() - float(read(OFFLINE, "0")) < OFFLINE_RETRY
    except ValueError:
        return False


def hook():
    if os.path.exists(RETIRED):
        return
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return
    name = ev.get("hook_event_name", "")
    sid = "".join(c for c in str(ev.get("session_id", "unknown")) if c.isalnum() or c in "-_")[:80]
    os.makedirs(SESS, exist_ok=True)
    path = os.path.join(SESS, sid)
    if name in BUSY:
        if not read(path):  # new turn (or a file from an older version): remember its start
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(time.time()))
        os.utime(path, None)
    elif name in DONE:
        try:
            os.remove(path)
        except OSError:
            pass
    else:
        return
    want = wanted()[0]
    if want == "idle" and read(CURRENT, "unknown") == target() and light_ok():
        return
    if worker_running() or offline_recently():
        return
    spawn_worker()


def main(argv):
    os.makedirs(SESS, exist_ok=True)
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "hook":
        try:
            hook()
        except Exception as e:  # never break Claude Code because of the keyboard
            log(f"hook error: {e!r}")
        return 0
    if cmd == "worker":
        try:
            worker()
        except Exception as e:
            log(f"worker error: {e!r}")
        return 0
    if cmd == "status":
        busy = [e.name for e in os.scandir(SESS) if time.time() - e.stat().st_mtime < STALE]
        print(f"wanted={wanted()[0]} target={target()} current={read(CURRENT, 'unknown')}"
              f" light={read(LIGHT_CUR, 'unknown')} method={light_cfg().get('method', 'ram')}"
              f" base_saved={'yes' if base_ok() else 'no'} worker={'yes' if worker_running() else 'no'}"
              f" busy_sessions={len(busy)}")
        return 0
    if cmd == "light" and len(argv) == 3 and argv[2] in ("working", "idle"):
        import aula_24g
        with aula_24g.Dongle(log=log) as d:
            ok = apply_light(d, argv[2])
        print("ok" if ok else "no answer: keyboard asleep?")
        return 0 if ok else 1
    if cmd == "paint" and len(argv) == 3:
        import aula_24g
        if argv[2] not in aula_24g.Dongle.PAINT:
            print("colours: " + ", ".join(aula_24g.Dongle.PAINT))
            return 1
        with aula_24g.Dongle(log=log) as d:
            ok = d.paint(aula_24g.Dongle.PAINT[argv[2]]) is not None
        print("ok, lasts 5-10 s" if ok else "no answer: keyboard asleep?")
        return 0 if ok else 1
    if cmd == "push" and len(argv) in (3, 4) and argv[2] in ("working", "idle", "neutral") \
            and argv[3:] in ([], ["full"]):
        lk = Lock()
        if not lk.acquire():
            print("worker is busy, try again in a moment")
            return 1
        try:
            if upload(argv[2], full=argv[3:] == ["full"]):
                write(CURRENT, argv[2])
                write(HOLD, f"{argv[2]} {time.time()}")
        finally:
            lk.release()
        print(read(LOG).splitlines()[-1])
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
