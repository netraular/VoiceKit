"""Global shortcuts and simulated typing through the Win32 API."""
import ctypes
from ctypes import wintypes
import threading
import time


user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_QUIT, WM_HOTKEY = 0x12, 0x312
SPI_GETWORKAREA = 0x30
INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x2, 0x4
MODIFIER_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)

# Windows reports AltGr as Ctrl+Alt.
SHORTCUTS = {
    'AltGr+D': (MOD_CONTROL | MOD_ALT, 0x44),
    'Ctrl+Alt+Espacio': (MOD_CONTROL | MOD_ALT, 0x20),
    'Ctrl+Mayús+F9': (MOD_CONTROL | MOD_SHIFT, 0x78),
    'Pausa': (0, 0x13),
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class INPUTDATA(ctypes.Union):
    # Windows checks the size of INPUT, which its largest member sets.
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('data', INPUTDATA)]


user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.argtypes = [*user32.GetMessageW.argtypes, wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


class Hotkey:
    def __init__(self, shortcut, pressed):
        self.shortcut, self.pressed = shortcut, pressed
        self.registered = False
        self.started = threading.Event()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        self.started.wait()

    def listen(self):
        message = wintypes.MSG()
        self.thread_id = kernel32.GetCurrentThreadId()
        # Creates the message queue that stop() posts to.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        modifiers, key = SHORTCUTS[self.shortcut]
        self.registered = bool(user32.RegisterHotKey(None, 1, modifiers | MOD_NOREPEAT, key))
        self.started.set()
        if not self.registered:
            return
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self.pressed()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.registered:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self.thread.join(2)


def work_area():
    area = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
    return area


def modifiers_held():
    return any(user32.GetAsyncKeyState(key) & 0x8000 for key in MODIFIER_KEYS)


def type_text(text):
    data = text.encode('utf-16-le')
    units = [int.from_bytes(data[index:index + 2], 'little') for index in range(0, len(data), 2)]
    # Windows caps its input queue, so long text goes in batches.
    for start in range(0, len(units), 200):
        events = [INPUT(INPUT_KEYBOARD, INPUTDATA(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | release, 0, 0)))
                  for unit in units[start:start + 200] for release in (0, KEYEVENTF_KEYUP)]
        if user32.SendInput(len(events), (INPUT * len(events))(*events), ctypes.sizeof(INPUT)) != len(events):
            raise ctypes.WinError(ctypes.get_last_error())
        time.sleep(0.01)
