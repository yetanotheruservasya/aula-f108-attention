"""What the keyboard's screen holds. The keyboard cannot be read, so whoever uploads a picture writes it
down here:
  state\\current.bin   the picture as it was sent; no file: unknown
  state\\current       what it is: "card:Telegram", "image:photo.gif" or "unknown"
The service sends only the pieces that differ from this record, so a wrong one leaves parts of the old
picture on the screen. Hence: forget() before any upload, remember() only after one that worked.
A picture set with the AULA app is not seen here: delete state\\current.bin after that.
"""
import os

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state")  # in the repository folder
IMAGE = os.path.join(STATE, "current.bin")
LABEL = os.path.join(STATE, "current")


def write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb" if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as f:
        f.write(data)
    os.replace(tmp, path)


def read():
    """The picture now on the screen, or None if unknown."""
    try:
        with open(IMAGE, "rb") as f:
            return f.read()
    except OSError:
        return None


def label():
    """What that picture is; "unknown" without the picture itself."""
    try:
        with open(LABEL, encoding="utf-8") as f:
            return f.read().strip() if os.path.exists(IMAGE) else "unknown"
    except OSError:
        return "unknown"


def forget():
    """Call before an upload: from here on the screen holds neither the old picture nor the new one.
    Raises OSError if that cannot be written down; then do not upload."""
    os.makedirs(STATE, exist_ok=True)
    write_atomic(LABEL, "unknown")
    if os.path.exists(IMAGE):
        os.remove(IMAGE)


def remember(data, what):
    write_atomic(IMAGE, data)
    write_atomic(LABEL, what)
