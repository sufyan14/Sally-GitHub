"""Work with open windows: list, close, read, click and type."""
import ctypes
import time
from ctypes import wintypes

import psutil

import hooks

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = wintypes.HWND
for _name, _args in {"GetWindowTextW": [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int],
                     "GetClassNameW": [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int],
                     "IsWindowVisible": [wintypes.HWND], "IsIconic": [wintypes.HWND], "IsWindow": [wintypes.HWND],
                     "ShowWindow": [wintypes.HWND, ctypes.c_int], "SetForegroundWindow": [wintypes.HWND],
                     "GetWindowThreadProcessId": [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)],
                     "PostMessageW": [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]}.items():
    getattr(user32, _name).argtypes = _args

_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
WM_CLOSE = 0x0010
SHELL = {"Progman", "WorkerW", "Shell_TrayWnd"}  # the desktop and taskbar


def _text(func, hwnd) -> str:
    buf = ctypes.create_unicode_buffer(512)
    func(hwnd, buf, 512)
    return buf.value


def open_windows() -> list[tuple[int, str, str]]:
    """(handle, title, process name) of every visible window."""
    found = []

    def check(hwnd, _):
        title = _text(user32.GetWindowTextW, hwnd)
        if title and user32.IsWindowVisible(hwnd) and _text(user32.GetClassNameW, hwnd) not in SHELL:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                found.append((hwnd, title, psutil.Process(pid.value).name().rsplit(".", 1)[0]))
            except psutil.Error:
                pass
        return True

    user32.EnumWindows(_EnumProc(check), 0)
    return found


def app_windows(name: str) -> list[tuple[int, str, str]]:
    """Windows belonging to an app. Document or tab names don't count, only the app's own name."""
    want = name.lower().replace(" ", "")
    match = []
    for hwnd, title, process in open_windows():
        app = title.replace("\u2014", "-").split(" - ")[-1].lower().replace(" ", "")
        if want and (want == process.lower() or want == app or (len(want) > 3 and want in app)):
            match.append((hwnd, title, process))
    return match


def _find(window_title: str):
    for hwnd, title, _ in app_windows(window_title) + open_windows():
        if window_title.strip() and window_title.lower() in title.lower():
            return hwnd, title
    return None, f"No open window matches '{window_title}'."


def list_windows() -> str:
    """List the windows that are currently open."""
    if not hooks.approve_private("see the titles of your open windows"):
        return hooks.REFUSED
    return "\n".join(f"{t[:80]} ({p})" for _, t, p in open_windows()) or "Nothing is open."


def close_windows(name: str) -> str:
    windows = app_windows(name)
    if not windows:
        return f"{name} has no open window."
    for hwnd, _, _ in windows:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)  # same as clicking X, so unsaved work is still safe
    for _ in range(15):
        time.sleep(0.2)
        left = [t for h, t, _ in windows if user32.IsWindow(h) and user32.IsWindowVisible(h)]
        if not left:
            return f"Closed {name}."
    return f"Asked {name} to close, but it is still open. It may be waiting for the user to save."


def _focus(hwnd) -> bool:
    """Bring a window to the front, the way Windows allows: by joining the current front window's input."""
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    for attempt in range(4):
        front = user32.GetForegroundWindow()
        if front == hwnd:
            return True
        other = user32.GetWindowThreadProcessId(front, None) if front else 0
        joined = bool(other and user32.AttachThreadInput(me, other, True))
        if attempt > 1:
            user32.ShowWindow(hwnd, 6)  # minimising and restoring works when Windows refuses the polite way
            time.sleep(0.2)
        user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)
        user32.SetForegroundWindow(hwnd)
        if joined:
            user32.AttachThreadInput(me, other, False)
        time.sleep(0.4)
    return user32.GetForegroundWindow() == hwnd


def _text_in_focus() -> str | None:
    """Text of the field being typed in, or None if the app doesn't share it. Stays on this PC."""
    import uiautomation as auto
    try:
        field = auto.GetFocusedControl()
        if pattern := field.GetPattern(auto.PatternId.TextPattern):
            return pattern.DocumentRange.GetText(-1)
        if pattern := field.GetPattern(auto.PatternId.ValuePattern):
            return pattern.Value
    except Exception:
        pass
    return None


def type_in_window(window_title: str, text: str = "", keys: str = "") -> str:
    """Type text into an open window, then optionally press keys. window_title is part of the window's title, e.g. 'Notepad'. keys is a shortcut such as 'enter' or 'ctrl+s'."""
    import keyboard

    from tools.general import is_risky
    hwnd, title = _find(window_title)
    if not hwnd:
        return title
    action = f"type into '{title}': {text!r}" + (f", then press {keys}" if keys else "")
    if not hooks.approve(action, f"I'll type that into {title}", typed_only=is_risky(text)):
        return hooks.REFUSED
    if not _focus(hwnd):
        return "Couldn't switch to that window, so nothing was typed."
    if text:
        before = _text_in_focus()
        keyboard.write(text, delay=0.01)
        for _ in range(10):  # apps take a moment to report new text
            time.sleep(0.2)
            after = _text_in_focus()
            if after is None or after != before:
                break
        if user32.GetForegroundWindow() != hwnd:
            return "Another window took over while typing, so the text may be incomplete. No keys were pressed after it."
        if after is not None and after == before:
            return "The text did not go in. No keys were pressed after it."
    if keys:
        time.sleep(0.1)
        keyboard.send(keys)
    return "Typed it."


def _controls(hwnd, limit: int = 150) -> list:
    import uiautomation as auto
    found, todo, end = [], [auto.ControlFromHandle(hwnd)], time.time() + 8
    while todo and len(found) < limit and time.time() < end:
        control = todo.pop(0)
        if control.Name and not control.IsOffscreen:
            found.append(control)
        todo.extend(control.GetChildren())
    return found


def read_window(window_title: str) -> str:
    """Read the text, buttons and fields inside an open window. Use it before click_in_window to learn the exact names."""
    hwnd, title = _find(window_title)
    if not hwnd:
        return title
    if not hooks.approve_private(f"read what is inside the window '{title}'"):
        return hooks.REFUSED
    lines = dict.fromkeys(f"{c.ControlTypeName[:-7]}: {c.Name[:100]}" for c in _controls(hwnd))
    return f"Window '{title}':\n" + "\n".join(lines)


def click_in_window(window_title: str, names: str) -> str:
    """Click buttons, links or menu items in an open window by their exact names from read_window. Click several in order by separating names with a semicolon, e.g. 'One;Plus;Two;Equals'."""
    hwnd, title = _find(window_title)
    if not hwnd:
        return title
    wanted = [n.strip() for n in names.split(";") if n.strip()]
    available = {c.Name.lower(): c for c in reversed(_controls(hwnd, 400))}
    missing = [n for n in wanted if n.lower() not in available]
    if missing or not wanted:
        return f"Nothing clicked: no control called {', '.join(missing) or '(empty)'} in '{title}'."
    if not hooks.approve(f"click in '{title}': {', '.join(wanted)}", f"I'll click {', '.join(wanted[:4])} in {title}"):
        return hooks.REFUSED
    for name in wanted:
        control = available[name.lower()]
        try:
            control.GetInvokePattern().Invoke()  # presses it without moving the mouse
        except Exception:
            if not _focus(hwnd):
                return f"Couldn't bring the window forward to click {name}."
            control.Click(simulateMove=False)
        time.sleep(0.15)
    return f"Clicked {', '.join(wanted)}."
