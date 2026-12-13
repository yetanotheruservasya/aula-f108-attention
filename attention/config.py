"""The settings, attention\\attention.json. It is the user's own and not in git: the service makes it from
attention.example.json at first start, so an update never touches it. It names the apps, up to 10; all of them are treated alike:
  {"colour": "orange",        the keys while something waits (aula.dongle.Dongle.PAINT, RAM only)
   "screen": false,           true: also the app's card on the screen while it waits (wears flash, see service.py)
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
"""
import json
import os
import shutil

from attention.cards import card_key
from aula import dongle

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "attention.json")
EXAMPLE = os.path.join(HERE, "attention.example.json")  # in git
MAX_APPS = 10


def load_config():
    """attention.json with the defaults filled in, or SystemExit that says what is wrong with it."""
    def need(ok, what):
        if not ok:
            raise SystemExit(f"attention.json: {what}")

    need(os.path.exists(CONFIG), "not found, copy attention.example.json next to it to attention.json")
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


def create_from_example():
    """Make attention.json from attention.example.json if there is none yet. True if it made one."""
    if os.path.exists(CONFIG) or not os.path.exists(EXAMPLE):
        return False
    shutil.copyfile(EXAMPLE, CONFIG)
    return True


def describe(cfg):
    return (f"{len(cfg['apps'])} apps, colour {cfg['colour']}, screen "
            + (f"on ({cfg['font']} {cfg['cap_px']} px)" if cfg["screen"] else "off"))
