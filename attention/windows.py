"""What Windows tells about the person at this PC: the app in front and how long there was no input."""
import ctypes
import ctypes.wintypes as wt
import os
import uuid

from aula import cable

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
