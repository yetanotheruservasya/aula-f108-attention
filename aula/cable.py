"""Upload images to the 240x135 LCD of an AULA F108 Pro keyboard (wired mode only).

Protocol from https://github.com/parsiya/f108-pro (reverse engineered vendor driver):
  interface 3 (usage page 0xFF13): 64-byte feature reports  -> begin / header / apply
  interface 2 (usage page 0xFF68): 4096-byte output reports -> image pages, 64-byte ack each

Buffer: 256-byte header (frame count, per-frame delay in 20 ms units, rest 0xFF),
then RGB565 little-endian frames, padded with 0xFF to a multiple of 4096.

CLI:
  python -m aula.cable build  <in.gif> <out.bin>
  python -m aula.cable upload <file.bin | file.gif>
  python -m aula.cable probe
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

from aula import screen_record

VID, PID = 0x0C45, 0x800A
UP_CMD, UP_LCD = 0xFF13, 0xFF68
W, H = 240, 135
FRAME_BYTES = W * H * 2
HEADER = 256
PAGE = 4096
# Vendor config says gif_maxframes=141; the firmware does not check it and going past it
# overwrites the menu graphics in flash. We stay far below that.
HARD_MAX_FRAMES = 141
MAX_FRAMES = 40
CMD_DELAY = 0.035


class AulaError(Exception):
    pass


class NotConnected(AulaError):
    pass


# ---------------------------------------------------------------- image format

def frames_to_bin(frames, delays_ms):
    """frames: list of PIL images (any mode, resized to 240x135). delays_ms: per-frame."""
    import numpy as np
    n = len(frames)
    if not 1 <= n <= MAX_FRAMES:
        raise AulaError(f"{n} frames; allowed 1..{MAX_FRAMES}")
    total = HEADER + FRAME_BYTES * n
    pages = -(-total // PAGE)
    buf = bytearray(b"\xff" * (pages * PAGE))
    buf[0] = n
    for i, ms in enumerate(delays_ms):
        buf[1 + i] = max(1, min(255, round(ms / 20)))
    off = HEADER
    for f in frames:
        f = f.convert("RGB")
        if f.size != (W, H):
            f = f.resize((W, H))
        a = np.asarray(f, dtype=np.uint16)
        px = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
        buf[off:off + FRAME_BYTES] = px.astype("<u2").tobytes()
        off += FRAME_BYTES
    return bytes(buf)


def gif_to_bin(path):
    from PIL import Image, ImageSequence
    im = Image.open(path)
    frames, delays = [], []
    for fr in ImageSequence.Iterator(im):
        delays.append(fr.info.get("duration", 100) or 100)
        frames.append(fr.convert("RGB").copy())
    return frames_to_bin(frames, delays)


def check_bin(buf):
    if not buf or len(buf) % PAGE:
        raise AulaError(f"size {len(buf)} is not a multiple of {PAGE}")
    n = buf[0]
    if not 1 <= n <= HARD_MAX_FRAMES:
        raise AulaError(f"header says {n} frames")
    need = -(-(HEADER + FRAME_BYTES * n) // PAGE) * PAGE
    if len(buf) != need:
        raise AulaError(f"size {len(buf)} does not match {n} frames ({need})")


# ---------------------------------------------------------------- Win32 HID

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_hid = ctypes.WinDLL("hid", use_last_error=True)
_sapi = ctypes.WinDLL("setupapi", use_last_error=True)

INVALID = ctypes.c_void_p(-1).value
GENERIC_RW = 0x80000000 | 0x40000000
SHARE_RW = 0x1 | 0x2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD), ("Reserved", ctypes.c_void_p)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT), ("VersionNumber", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT),
                ("InputReportByteLength", wt.USHORT), ("OutputReportByteLength", wt.USHORT),
                ("FeatureReportByteLength", wt.USHORT), ("Reserved", wt.USHORT * 17),
                ("Counts", wt.USHORT * 10)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


_k32.CreateFileW.restype = wt.HANDLE
_k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.CreateEventW.restype = wt.HANDLE
_k32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_k32.ResetEvent.argtypes = [wt.HANDLE]
_k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.WaitForSingleObject.restype = wt.DWORD
_k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_k32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED)]
_k32.GetOverlappedResult.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
_hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
_hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_hid.HidD_SetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
_hid.HidD_GetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
_hid.HidD_FlushQueue.argtypes = [wt.HANDLE]
_sapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_sapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
_sapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
                                              ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
_sapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                   ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_sapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]


def _hid_paths():
    g = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(g))
    info = _sapi.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x02 | 0x10)
    if info in (None, INVALID):
        raise AulaError("SetupDiGetClassDevsW failed")
    try:
        i = 0
        while True:
            d = SP_DEVICE_INTERFACE_DATA()
            d.cbSize = ctypes.sizeof(d)
            if not _sapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(g), i, ctypes.byref(d)):
                return
            i += 1
            need = wt.DWORD()
            _sapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(d), None, 0, ctypes.byref(need), None)
            if not need.value:
                continue
            buf = ctypes.create_string_buffer(need.value)
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if _sapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(d), buf, need, None, None):
                yield ctypes.wstring_at(ctypes.addressof(buf) + 4)
    finally:
        _sapi.SetupDiDestroyDeviceInfoList(info)


def _caps(path):
    h = _k32.CreateFileW(path, 0, SHARE_RW, None, OPEN_EXISTING, 0, None)
    if h in (None, INVALID):
        return None
    try:
        a = HIDD_ATTRIBUTES()
        a.Size = ctypes.sizeof(a)
        if not _hid.HidD_GetAttributes(h, ctypes.byref(a)):
            return None
        pp = ctypes.c_void_p()
        if not _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            return None
        c = HIDP_CAPS()
        _hid.HidP_GetCaps(pp, ctypes.byref(c))
        _hid.HidD_FreePreparsedData(pp)
        return a, c
    finally:
        _k32.CloseHandle(h)


def find_interfaces():
    """Returns {usage_page: (path, caps)} for the keyboard in wired mode."""
    out = {}
    tag = f"vid_{VID:04x}&pid_{PID:04x}"
    for p in _hid_paths():
        if tag not in p.lower():
            continue
        r = _caps(p)
        if r and r[0].VendorID == VID and r[0].ProductID == PID:
            out[r[1].UsagePage] = (p, r[1])
    return out


class Keyboard:
    def __init__(self, log=print):
        self.log = log
        ifs = find_interfaces()
        if UP_CMD not in ifs or UP_LCD not in ifs:
            raise NotConnected("AULA F108 Pro not found in wired (USB cable) mode")
        cmd_path, self.cmd_caps = ifs[UP_CMD]
        lcd_path, self.lcd_caps = ifs[UP_LCD]
        self.h_cmd = _k32.CreateFileW(cmd_path, GENERIC_RW, SHARE_RW, None, OPEN_EXISTING, 0, None)
        if self.h_cmd in (None, INVALID):
            raise AulaError(f"cannot open command interface (err {ctypes.get_last_error()})")
        self.h_lcd = _k32.CreateFileW(lcd_path, GENERIC_RW, SHARE_RW, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if self.h_lcd in (None, INVALID):
            _k32.CloseHandle(self.h_cmd)
            raise AulaError(f"cannot open LCD interface (err {ctypes.get_last_error()})")
        self.ev = _k32.CreateEventW(None, True, False, None)

    def close(self):
        for h in (self.h_lcd, self.h_cmd, self.ev):
            if h:
                _k32.CloseHandle(h)
        self.h_lcd = self.h_cmd = self.ev = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # feature reports on interface 3 (report id 0 prepended)
    def command(self, payload, readback=True):
        n = self.cmd_caps.FeatureReportByteLength or 65
        buf = (ctypes.c_ubyte * n)()
        for i, b in enumerate(payload[:n - 1]):
            buf[1 + i] = b
        if not _hid.HidD_SetFeature(self.h_cmd, buf, n):
            raise AulaError(f"SetFeature {bytes(payload[:2]).hex()} failed (err {ctypes.get_last_error()})")
        time.sleep(CMD_DELAY)
        if not readback:
            return None
        rb = (ctypes.c_ubyte * n)()
        if not _hid.HidD_GetFeature(self.h_cmd, rb, n):
            raise AulaError(f"GetFeature after {bytes(payload[:2]).hex()} failed (err {ctypes.get_last_error()})")
        time.sleep(CMD_DELAY)
        return bytes(rb)[1:]

    def _io(self, fn, buf, n, timeout_ms):
        ov = OVERLAPPED()
        _k32.ResetEvent(self.ev)
        ov.hEvent = self.ev
        got = wt.DWORD()
        if not fn(self.h_lcd, buf, n, None, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != ERROR_IO_PENDING:
                raise AulaError(f"LCD I/O failed (err {err})")
            if _k32.WaitForSingleObject(self.ev, timeout_ms) != WAIT_OBJECT_0:
                _k32.CancelIoEx(self.h_lcd, ctypes.byref(ov))
                _k32.GetOverlappedResult(self.h_lcd, ctypes.byref(ov), ctypes.byref(got), True)
                return None
        if not _k32.GetOverlappedResult(self.h_lcd, ctypes.byref(ov), ctypes.byref(got), True):
            raise AulaError(f"LCD I/O result failed (err {ctypes.get_last_error()})")
        return got.value

    def write_page(self, page):
        n = self.lcd_caps.OutputReportByteLength or (PAGE + 1)
        buf = (ctypes.c_ubyte * n)()
        ctypes.memmove(ctypes.addressof(buf) + 1, page, len(page))
        if self._io(_k32.WriteFile, buf, n, 3000) is None:
            raise AulaError("page write timed out")

    def read_ack(self):
        n = self.lcd_caps.InputReportByteLength or 65
        buf = (ctypes.c_ubyte * n)()
        if self._io(_k32.ReadFile, buf, n, 300) is None:
            return None
        return bytes(buf)[1:]

    def upload(self, data, progress=None):
        check_bin(data)
        pages = len(data) // PAGE
        _hid.HidD_FlushQueue(self.h_lcd)

        rb = self.command([0x04, 0x18])
        if rb[:2] != b"\x04\x18" or rb[3] != 1:
            raise AulaError(f"begin not acknowledged: {rb[:8].hex()}")
        hdr = [0] * 10
        hdr[0], hdr[1], hdr[2] = 0x04, 0x72, 1
        hdr[8], hdr[9] = pages & 0xFF, pages >> 8
        rb = self.command(hdr)
        if rb[:2] != b"\x04\x72" or rb[3] != 1:
            raise AulaError(f"image header not acknowledged: {rb[:10].hex()}")

        misses = 0
        for i in range(pages):
            self.write_page(data[i * PAGE:(i + 1) * PAGE])
            ack = self.read_ack()
            if ack is None or ack[:2] != b"\x01\x5a":
                misses += 1
                self.log(f"page {i + 1}/{pages}: ack {'timeout' if ack is None else ack[:4].hex()}")
            if progress:
                progress(i + 1, pages)

        rb = self.command([0x04, 0x02])
        if rb[:2] != b"\x04\x02":
            self.log(f"apply readback unexpected: {rb[:8].hex()}")
        return pages, misses


def load_image(path):
    """A .gif, or a .bin made by build."""
    if path.lower().endswith(".gif"):
        return gif_to_bin(path)
    with open(path, "rb") as f:
        return f.read()


def upload_file(path, log=print):
    data = load_image(path)
    t = time.time()
    with Keyboard(log) as kb:
        screen_record.forget()
        pages, misses = kb.upload(data)
    if not misses:
        screen_record.remember(data, "image:" + os.path.basename(path))
    log(f"uploaded {data[0]} frame(s), {pages} pages in {time.time() - t:.1f}s, missed acks: {misses}")


def main(argv):
    if len(argv) >= 2 and argv[1] == "probe":
        ifs = find_interfaces()
        if not ifs:
            print("not found in wired mode (VID 0C45 / PID 800A)")
            return 2
        for up, (p, c) in sorted(ifs.items()):
            print(f"usage page {up:04X}: in={c.InputReportByteLength} out={c.OutputReportByteLength} "
                  f"feature={c.FeatureReportByteLength}  {p}")
        return 0
    if len(argv) == 4 and argv[1] == "build":
        data = gif_to_bin(argv[2])
        open(argv[3], "wb").write(data)
        print(f"{argv[3]}: {data[0]} frames, {len(data) // PAGE} pages")
        return 0
    if len(argv) == 3 and argv[1] == "upload":
        try:
            upload_file(argv[2])
        except NotConnected as e:
            print(e)
            return 2
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
