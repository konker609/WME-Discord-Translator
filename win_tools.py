"""Windows-only integration. No Discord client hooks."""
import ctypes
from ctypes import wintypes
import sys
import time
from pathlib import Path

if sys.platform == 'win32':
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.IsWindow.argtypes = [wintypes.HWND]
    user.GetClipboardSequenceNumber.restype = wintypes.DWORD
    user.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user.GetAsyncKeyState.restype = ctypes.c_short
    user.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_size_t]


def foreground():
    return user.GetForegroundWindow()


def sequence():
    return user.GetClipboardSequenceNumber()


def modifiers_released():
    return not any(user.GetAsyncKeyState(k) & 0x8000 for k in (0x10,0x11,0x12,0x31,0x32,0x33,0x34))


def chord(key):
    user.keybd_event(0x11,0,0,0)
    try:
        user.keybd_event(ord(key),0,0,0)
        user.keybd_event(ord(key),0,2,0)
    finally:
        user.keybd_event(0x11,0,2,0)


def focus(hwnd):
    if not hwnd or not user.IsWindow(hwnd): return False
    user.SetForegroundWindow(hwnd)
    return foreground() == hwnd


def startup(enable=None):
    import winreg
    keypath=r'Software\Microsoft\Windows\CurrentVersion\Run'
    name='WME Discord Translator'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,keypath,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE) as key:
        if enable is None:
            try: return bool(winreg.QueryValueEx(key,name)[0])
            except FileNotFoundError: return False
        if enable:
            exe=Path(sys.executable).with_name('pythonw.exe')
            app=Path(__file__).with_name('app.py').resolve()
            winreg.SetValueEx(key,name,0,winreg.REG_SZ,f'"{exe}" "{app}" --tray')
        else:
            try: winreg.DeleteValue(key,name)
            except FileNotFoundError: pass
    return bool(enable)
