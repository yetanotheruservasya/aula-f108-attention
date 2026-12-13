"""AULA F108 Pro over the 2.4G dongle (05AC:024F, interface MI_03, usage page FF60).

Reverse engineered from DeviceDriver.exe 1.0.0.2:
  sender  FUN_0044f4e0: 33-byte output report = report id 0 + 31 payload bytes + checksum
          (sum of bytes 0..31) at index 32; ack = input report whose bytes 1..3 echo ours.
  clock   FUN_00423c40: 0C 10 00 00 | slot | 5A | yy mm dd hh mi ss | 00 | dow | 00 00 00 | AA 55
  LCD     FUN_004233f0: header 7F 03 00 | slot | chunk count (24-bit LE),
          then chunk i: (0x80 | i>>16) | i & 0xFF | (i>>8) & 0xFF | 28 data bytes.
          Data is the same buffer as the wired upload (256-byte header + RGB565 frames),
          padded with 0xFF to a multiple of 28.

DANGEROUS, read before sending anything of your own (details and sources: docs/CAPABILITIES.md):
  - 1F is "Reset Keyboard": it wipes all the keyboard's data. Never sent by us, not implemented here.
  - The last chunk of an upload, sent again without a new header, hung our keyboard. upload_fast() and
    _commit() are built around this: do not add a retry there, and do not cut an upload off at its end.
  - 07 10, 09, 03 and 0D overwrite settings, macros and key maps. The keyboard cannot be read, so the old
    values are lost. Never tried.
  - 05 10 (set_lighting) erases flash pages every time, and so does every upload: never in a loop
    (the chip's data sheet promises 20 thousand erases at least).
  - The keyboard echoes codes it does not know, so an echo proves nothing. Do not try codes at random.

CLI:
  python -m aula.dongle probe
  python -m aula.dongle clock
  python -m aula.dongle upload <file.bin | file.gif>
  python -m aula.dongle stop | play   the uploaded animation stands still or runs: ~2 s, see switch_frames
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

from aula import cable as L
from aula import screen_record

VID, PID = 0x05AC, 0x024F
UP_CMD = 0xFF60
REPORT = 33
CHUNK = 28
KEEP_EVERY = 2.0  # upload_fast: how often the keep payload goes out
SECTOR = 4096     # SPI flash erase unit


def _sectors(i):
    """Sectors chunk i writes into (one, or two when it crosses a boundary)."""
    a = i * CHUNK
    return range(a // SECTOR, (a + CHUNK - 1) // SECTOR + 1)


def _starts(i):
    """The sector whose first byte chunk i writes (writing it erases that sector), or None."""
    a = i * CHUNK
    s = -(-a // SECTOR)
    return s if s * SECTOR < a + CHUNK else None


def plan_chunks(raw, oraw):
    """Chunks to send so that flash holding oraw (None: unknown) ends up holding raw, and the sectors
    that erases. Flash rules (firmware 1.07): writing a sector's first byte erases the sector to 0xFF
    first; otherwise a write can only clear bits.
      - a sector is erased when some new byte sets a bit (new & ~old != 0), or when a chunk that must
        be sent anyway holds its first byte (chunks do not line up with sectors);
      - in an erased sector only chunks that are not all 0xFF are sent: erased flash is already 0xFF,
        which is white in RGB565, so white costs nothing;
      - in a sector left alone only chunks that differ are sent (they only clear bits);
      - the last chunk is always sent: it makes the keyboard show the image.
    Returns (sorted chunk indexes, set of erased sectors)."""
    chunks = len(raw) // CHUNK
    nsec = -(-len(raw) // SECTOR)
    last = chunks - 1
    if oraw is None:
        erase = set(range(nsec))
    else:
        erase = {s for s in range(nsec)
                 if any(x & ~y & 0xFF for x, y in zip(raw[s * SECTOR:(s + 1) * SECTOR], oraw[s * SECTOR:(s + 1) * SECTOR]))}
    while True:
        send = []
        for i in range(chunks):
            need = i == last
            s0 = _starts(i)
            for s in _sectors(i):
                lo, hi = max(i * CHUNK, s * SECTOR), min((i + 1) * CHUNK, (s + 1) * SECTOR)
                if s in erase:
                    need = need or s == s0 or raw[lo:hi] != b"\xff" * (hi - lo)
                else:
                    need = need or raw[lo:hi] != oraw[lo:hi]
            if need:
                send.append(i)
        grow = {_starts(i) for i in send} - {None} - erase
        if not grow:
            return send, erase
        erase |= grow


def upload_plan(data, old=None, flash=None):
    """What upload_fast(data, old=old, flash=flash) sends: (raw, chunk indexes, erased sectors). raw is the
    image cut to its frames and padded to whole chunks: from flash when that is given, so the padding
    writes what is there already, else with 0xFF."""
    L.check_bin(data)
    n = data[0]
    raw = data[:L.HEADER + L.FRAME_BYTES * n]
    size = -(-len(raw) // CHUNK) * CHUNK
    if flash is not None:
        if len(flash) < size:
            raise ValueError(f"flash holds {len(flash)} bytes, the image needs {size}")
        oraw = flash[:size]
        raw += flash[len(raw):size]
    else:
        pad = b"\xff" * (size - len(raw))
        known = old is not None and old[0] == n and len(old) >= len(raw)
        oraw = old[:len(raw)] + pad if known else None
        raw += pad
    send, erase = plan_chunks(raw, oraw)
    return raw, send, erase


# Bytes 4088..4095: the part of sector 0 in the chunk that holds sector 1's first byte (4096 is not a
# multiple of 28, so that chunk crosses the boundary).
SEAM = (SECTOR // CHUNK * CHUNK, SECTOR)


def white_seam(data):
    """data with the white dot: the SEAM bytes set to 0xFF, 4 pixels of frame 1 (row 7, x 236..239).
    The number of frames is byte 0 of sector 0, so changing it erases sector 0. The chunk that ends
    sector 0 also holds sector 1's first byte: sending it erases sector 1, whose last chunk erases
    sector 2, and so on up to sector 7, which starts on a chunk boundary (7 * 4096 = 1024 * 28). That is
    7 sectors and ~15 s. Erased flash is white already, so with the SEAM white that chunk need not be
    sent: sector 0 alone, ~140 chunks, ~2 s (both measured 2026-12-12)."""
    lo, hi = SEAM
    return data[:lo] + b"\xff" * (hi - lo) + data[hi:]


class HidIO:
    """Overlapped HID handle with timeouts."""

    def __init__(self, path):
        self.h = L._k32.CreateFileW(path, L.GENERIC_RW, L.SHARE_RW, None, L.OPEN_EXISTING,
                                    L.FILE_FLAG_OVERLAPPED, None)
        if self.h in (None, L.INVALID):
            raise L.AulaError(f"cannot open {path} (err {ctypes.get_last_error()})")
        self.ev = L._k32.CreateEventW(None, True, False, None)

    def _io(self, fn, buf, n, timeout_ms):
        ov = L.OVERLAPPED()
        L._k32.ResetEvent(self.ev)
        ov.hEvent = self.ev
        got = wt.DWORD()
        if not fn(self.h, buf, n, None, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != L.ERROR_IO_PENDING:
                raise L.AulaError(f"HID I/O failed (err {err})")
            if L._k32.WaitForSingleObject(self.ev, timeout_ms) != L.WAIT_OBJECT_0:
                L._k32.CancelIoEx(self.h, ctypes.byref(ov))
                L._k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), True)
                return None
        if not L._k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), True):
            raise L.AulaError(f"HID I/O result failed (err {ctypes.get_last_error()})")
        return got.value

    def write(self, data, timeout_ms=500):
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(bytes(data))
        if self._io(L._k32.WriteFile, buf, len(data), timeout_ms) is None:
            raise L.AulaError("write timed out")

    def read(self, n, timeout_ms):
        buf = (ctypes.c_ubyte * n)()
        got = self._io(L._k32.ReadFile, buf, n, timeout_ms)
        return None if got is None else bytes(buf)[:got]

    def flush(self):
        L._hid.HidD_FlushQueue(self.h)

    def close(self):
        for h in (self.h, self.ev):
            if h:
                L._k32.CloseHandle(h)
        self.h = self.ev = None


def find_dongle():
    tag = f"vid_{VID:04x}&pid_{PID:04x}"
    for p in L._hid_paths():
        if tag in p.lower():
            r = L._caps(p)
            if r and r[1].UsagePage == UP_CMD:
                return p, r[1]
    return None, None


class Dongle:
    def __init__(self, log=print):
        self.log = log
        path, caps = find_dongle()
        if not path:
            raise L.NotConnected("F108 Pro 2.4G dongle not found")
        if caps.OutputReportByteLength != REPORT:
            raise L.AulaError(f"unexpected report size {caps.OutputReportByteLength}")
        self.io = HidIO(path)
        self.io.flush()

    def close(self):
        self.io.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def send(self, payload, ack_timeout_ms=300):
        """payload = bytes 1..31 of the report. Returns the ack report or None."""
        buf = self._packet(payload)
        self.io.write(buf)
        deadline = time.perf_counter() + ack_timeout_ms / 1000
        while True:
            left = int((deadline - time.perf_counter()) * 1000)
            if left <= 0:
                return None
            r = self.io.read(REPORT, left)
            if r is None:
                return None
            if r[1:4] == bytes(buf[1:4]):
                return r

    def sync_clock(self, slot=1):
        t = time.localtime()
        p = bytearray(31)
        p[0:4] = b"\x0c\x10\x00\x00"
        p[4] = slot
        p[5] = 0x5A
        p[6:12] = bytes([t.tm_year % 100, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec])
        p[13] = (t.tm_wday + 1) % 7  # SYSTEMTIME: 0 = Sunday
        p[17:19] = b"\xaa\x55"
        return self.send(p)

    def battery(self):
        """Charge in %, or None while the keyboard sleeps (only an awake keyboard answers)."""
        r = self.send(b"\x20\x01", 500)
        return None if r is None else r[4]

    def set_lighting(self, mode, rgb=(0, 0, 255), brightness=5, speed=3, direction=0, colorful=0):
        """Whole-keyboard backlight, one packet (FUN_0042b1e0). mode: 0 off, 1 Static, 7 Breath,
        see docs/CAPABILITIES.md. brightness and speed 0..5. colorful=1 means rainbow instead of rgb.
        Overwrites the keyboard's current lighting and erases two flash pages on every call, even when
        nothing changes (firmware 1.07): for a rare change of mode, not for effects. paint() is free.
        Returns the echo or None."""
        p = bytearray(31)
        p[0:3] = b"\x05\x10\x00"
        p[3] = mode
        if mode:
            p[4:7] = bytes(rgb)  # R G B (the app stores COLORREF 0x00BBGGRR, low byte first)
            p[11] = colorful
            p[12] = brightness
            p[13] = speed
            p[14] = direction
        p[17:19] = b"\xaa\x55"
        return self.send(p)

    # Fixed colours of command 0B (firmware 1.07, f_6ae6). 1-3 colour by row, 4-5 read RAM state not decoded.
    PAINT = {"off": 0, "white": 6, "red": 7, "orange": 8, "yellow": 9, "blue": 10, "green": 11}

    def paint(self, code, ack_timeout_ms=300):
        """Paint the 21x6 key matrix one fixed colour with command 0B, the AULA app's "Real-time Lighting"
        packet (FUN_00432b60). Nothing is stored: the firmware writes the LED colours in RAM, keeps them
        for 50 ticks of 200 SysTicks (5-10 s; a 15 s refresh flickered), then the saved lighting returns. Send it again
        to keep it. The side strips and the bar above the arrows are not covered.
        code: see PAINT; 8 orange (255,127,0), 10 blue (0,0,255). Returns the echo or None."""
        if code not in self.PAINT.values():
            raise ValueError(f"paint code {code}: use one of {sorted(self.PAINT.values())}")
        return self.send(self.paint_payload(code), ack_timeout_ms)

    @staticmethod
    def paint_payload(code):
        p = bytearray(27)
        p[0:3] = b"\x0b\x1c\x00"
        p[3] = code  # cells whose column level is above the row
        p[4] = code  # the other cells
        p[6:27] = bytes([6]) * 21  # 21 column levels, 6 = full height
        return bytes(p)

    @staticmethod
    def _packet(payload):
        buf = bytearray(REPORT)
        buf[1:1 + len(payload)] = payload
        buf[32] = sum(buf[:32]) & 0xFF
        return buf

    def upload_fast(self, data, step_ms=12, progress=None, slot=1, old=None, keep=None, flash=None):
        """Upload an image. Chunks go at a fixed pace without waiting for each echo, and the ones whose
        echo did not come are sent again (but never the last one, see below).
        - The radio passes one packet per ~11 ms slot; bursts or shorter steps are mostly dropped
          (measured 2026-12-11: 12 ms 95 % echoed, 10 ms 51 %, 6 ms 26 %).
        - Chunks land at 0x740000 + 28*i in any order (firmware 1.07, 0x5dba), but the firmware erases a
          4 KB sector when a write reaches its first word (f_6fac; SPI 0x20 is its only erase command).
          So the chunk holding a sector start is sent alone and waited for, and the next sector starts
          only when every chunk of this one was echoed: sending it again later would wipe the sector.
        - The last chunk makes the firmware show the image (count reached, f_e13e): it goes last.
        old: the image now in the keyboard (what was uploaded last), or None if unknown. Only the chunks
          plan_chunks() picks are sent: what differs, and in erased sectors only what is not white
          (0xFFFF, the erased state). A white picture with a small icon costs about the icon.
        flash: what the flash holds from the picture's start on, when that is known exactly and is at least
          as long as the new image; used instead of old. See switch_frames().
        progress(i, n) is called after each erase and may raise to abandon.
        keep: a payload (e.g. paint_payload) written every KEEP_EVERY s while uploading and just before
          the last chunk, without waiting for its echo, so a 0B paint never runs out mid-upload.
        The last chunk is never sent twice in one upload: on 2026-12-11 a partial upload whose last chunk
        got no echo (and was resent) left the keyboard hung on its progress number "99" until it was
        restarted by hand. Firmware 1.07 sends the echo only after it has handled the packet, and
        handling the last chunk is the whole commit (settings page, picture, backlight timers): its echo
        is late, not lost. The resent chunk was committed again and drew "99" over the picture; why the
        keyboard then stopped is not visible in the code (docs/CAPABILITIES.md). Without an echo the keyboard
        is asked whether it is alive, and if so the header and the last chunk go once more.
        Returns (chunks sent, sectors erased, resent)."""
        raw, send, erase = upload_plan(data, old, flash)
        chunks = len(raw) // CHUNK

        def pkt(i):
            p = bytearray(REPORT)  # report id 0 + 31 payload bytes + checksum, as _packet() builds
            p[1] = 0x80 | (i >> 16)
            p[2] = i & 0xFF
            p[3] = (i >> 8) & 0xFF
            p[4:4 + CHUNK] = raw[i * CHUNK:(i + 1) * CHUNK]
            p[32] = sum(p[:32]) & 0xFF
            return bytes(p)

        hdr = bytearray(31)
        hdr[0:3] = b"\x7f\x03\x00"
        hdr[3] = slot
        hdr[4:7] = chunks.to_bytes(3, "little")
        self.io.flush()
        # the header only opens the upload (the commit recovery sends it again too), so a lost one is
        # sent again: on 2026-12-11 one went unanswered 6 s after an upload while the keyboard was fine
        if not any(self.send(hdr, 1000) is not None for _ in range(3)):
            raise L.AulaError("LCD header not acknowledged (keyboard asleep or off 2.4G?)")
        last = chunks - 1
        done = bytearray(chunks)
        st = {"ndone": 0, "resent": 0}

        def take(r):
            if r is None or len(r) < 4 or not r[1] & 0x80:
                return
            i = ((r[1] & 0x0F) << 16) | (r[3] << 8) | r[2]
            if i < chunks and not done[i]:
                done[i] = 1
                st["ndone"] += 1

        kept = [0.0]

        def keepalive(force=False):
            if keep is not None and (force or time.perf_counter() - kept[0] > KEEP_EVERY):
                self.io.write(self._packet(keep))
                kept[0] = time.perf_counter()

        def send_wait(i):
            keepalive()
            for attempt in range(8):
                if attempt:
                    st["resent"] += 1
                self.io.write(pkt(i))
                deadline = time.perf_counter() + 0.3
                while time.perf_counter() < deadline and not done[i]:
                    take(self.io.read(REPORT, 30))
                if done[i]:
                    return
            raise L.AulaError(f"keyboard stopped answering (chunk {i}/{chunks})")

        def paced(todo):
            for rnd in range(10):
                if rnd:
                    st["resent"] += len(todo)
                t0 = time.perf_counter()
                for k, i in enumerate(todo):
                    keepalive()
                    self.io.write(pkt(i))
                    deadline = t0 + (k + 1) * step_ms / 1000
                    while True:
                        left = int((deadline - time.perf_counter()) * 1000)
                        if left <= 0:
                            break
                        take(self.io.read(REPORT, left))
                end = time.perf_counter() + 0.1  # late echoes
                while time.perf_counter() < end and not all(done[i] for i in todo):
                    take(self.io.read(REPORT, 20))
                todo = [i for i in todo if not done[i]]
                if not todo:
                    return
            raise L.AulaError(f"{len(todo)} chunks never acknowledged")

        for i in range(chunks):
            done[i] = 1
        for i in send:
            done[i] = 0
        st["ndone"] = sum(done)
        seg = []
        for i in send:
            if i == last:
                continue
            if _starts(i) is not None:  # erases a sector: what came before must be in, then this one alone
                if seg:
                    paced(seg)
                    seg = []
                send_wait(i)
                if progress:
                    progress(st["ndone"], chunks)
            else:
                seg.append(i)
        if seg:
            paced(seg)
        keepalive(force=True)
        if not self._commit(pkt(last), hdr, done, take, last):
            raise L.AulaError("keyboard went silent after the last chunk (hung? restart it)")
        if progress:
            progress(chunks, chunks)
        return len(send), len(erase), st["resent"]

    def _commit(self, last_pkt, hdr, done, take, last):
        """Send the last chunk once and wait for its echo. If none comes but the keyboard still
        answers, open the upload again (header) and send the last chunk once more."""
        for round_ in range(2):
            if round_:
                if not any(self.send(b"\x20\x01", 500) is not None for _ in range(3)):
                    return False
                if self.send(hdr, 1000) is None:
                    return False
            self.io.write(last_pkt)
            deadline = time.perf_counter() + 3.0  # the echo comes after the whole commit, so late
            while time.perf_counter() < deadline and not done[last]:
                take(self.io.read(REPORT, 50))
            if done[last]:
                return True
        return False


def switch_frames(d, play):
    """Stop (frame 1 stands still) or play the animation that is on the screen. Its frames stay in flash,
    only their number in the header changes; white_seam() keeps that to one sector. Works on a picture
    that screen_record knows. Each switch also makes the keyboard rewrite its settings page, as every
    upload does, so not for frequent events.
    Returns upload_fast()'s result, or None when the screen is in that state already."""
    flash = screen_record.read()
    total = (len(flash) - L.HEADER) // L.FRAME_BYTES if flash else 0
    if total < 2:
        raise L.AulaError("no animation on record: upload one with python -m aula.dongle upload <file.gif> first")
    n = total if play else 1
    if flash[0] == n:
        return None
    target = bytes([n]) + white_seam(flash)[1:]
    data = target[:-(-(L.HEADER + L.FRAME_BYTES * n) // L.PAGE) * L.PAGE]
    if flash[0] == 0:  # the last switch broke off (below): all 0x00 makes the plan rewrite sector 0 whole
        flash = bytes(SECTOR) + flash[SECTOR:]
    _, send, erase = upload_plan(data, flash=flash)
    if erase != {0} or any((i + 1) * CHUNK > SECTOR for i in send[:-1]):
        raise L.AulaError(f"would erase sectors {sorted(erase)}, not only the first: nothing sent")
    if d.battery() is None:
        raise L.AulaError("the keyboard does not answer (asleep or off 2.4G?): nothing sent")
    label = screen_record.label()
    screen_record.forget()
    try:
        result = d.upload_fast(data, flash=flash)
    except Exception:
        # Only sector 0 was being written, and how far it got is unknown. On record as 0 frames: the next
        # switch writes the whole sector again, and a card takes such a picture for an unknown one.
        screen_record.remember(bytes([0]) + target[1:], label)
        raise
    screen_record.remember(target, label)
    return result


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "probe":
        p, c = find_dongle()
        print(p and f"dongle: in={c.InputReportByteLength} out={c.OutputReportByteLength}  {p}" or "dongle not found")
        return 0 if p else 2
    if cmd == "clock":
        with Dongle() as d:
            t = time.perf_counter()
            r = d.sync_clock()
            print(f"ack: {r.hex() if r else None}  ({(time.perf_counter() - t) * 1000:.0f} ms)")
        return 0
    if cmd == "upload" and len(argv) == 3:
        path = argv[2]
        data = L.load_image(path)
        t = time.perf_counter()

        def prog(i, n):
            print(f"  {i}/{n} chunks, {time.perf_counter() - t:.1f}s", flush=True)

        with Dongle() as d:
            screen_record.forget()
            sent, erased, resent = d.upload_fast(data, progress=prog)
        screen_record.remember(data, "image:" + os.path.basename(path))
        print(f"done: {sent} chunks in {time.perf_counter() - t:.1f}s, {erased} sectors erased, resent {resent}")
        return 0
    if cmd in ("stop", "play") and len(argv) == 2:
        t = time.perf_counter()
        with Dongle() as d:
            r = switch_frames(d, cmd == "play")
        print(f"done: {r[0]} chunks in {time.perf_counter() - t:.1f}s, {r[1]} sector erased, resent {r[2]}"
              if r else f"nothing to do: the record says {cmd} already")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
