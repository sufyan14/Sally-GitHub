"""Apps, websites, sound and PC status. The docstrings tell the brain when to use each tool."""
import difflib
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from functools import lru_cache
from pathlib import Path

import psutil

import hooks
from tools.windows import close_windows

# Other names people say -> the name in the Start menu.
NICKNAMES = {"vs code": "visual studio code", "vscode": "visual studio code", "explorer": "file explorer",
             "files": "file explorer", "cmd": "command prompt", "powershell": "windows powershell"}

# Apps missing from the Start menu: name -> full path.
EXTRA_APPS = {"visual studio code": os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe")}


@lru_cache(maxsize=1)
def _start_menu() -> dict[str, str]:
    """Every app in the Start menu: lowercase name -> launch id."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"],
                         capture_output=True, text=True, encoding="utf-8").stdout
    apps = {a["Name"].lower(): a["AppID"] for a in json.loads(out) if "uninstall" not in a["Name"].lower()}
    return {name: f"shell:AppsFolder\\{app_id}" for name, app_id in apps.items()} | {
        name: path for name, path in EXTRA_APPS.items() if os.path.exists(path)}


def open_app(name: str) -> str:
    """Open any installed application, e.g. 'notepad', 'spotify', 'discord', 'settings'."""
    apps, want = _start_menu(), name.lower().strip()
    want = NICKNAMES.get(want, want)
    squashed = {a.replace(" ", ""): a for a in apps}
    hit = (want if want in apps else None) or squashed.get(want.replace(" ", "")) \
        or min((a for a in apps if want and want in a), key=len, default=None) \
        or next(iter(difflib.get_close_matches(want, apps, 1, 0.75)), None)
    if not hit:
        return f"No installed app is called '{name}'."
    os.startfile(apps[hit])
    return f"Opening {hit}."


def close_app(name: str, delay_seconds: float = 0) -> str:
    """Close an application's windows, e.g. 'notepad'. To close it later, e.g. 'close it after 3 seconds', set delay_seconds."""
    name = NICKNAMES.get(name.lower().strip(), name.lower().strip())
    if delay_seconds <= 0:
        return close_windows(name)

    def later():
        result = close_windows(name)
        print(f"\n[tools] {result}")
        if not result.startswith("Closed"):
            hooks.notify(result)

    timer = threading.Timer(delay_seconds, later)
    timer.daemon = True
    timer.start()
    return f"Scheduled: {name} will close in {delay_seconds:g} seconds."


def open_website(url: str) -> str:
    """Open a website in the default browser. Example: 'youtube.com'."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opened {url}."


def search_web(query: str) -> str:
    """Show Google results in the browser. Only for when the user wants to see a search page; to answer a question, use look_up."""
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
    return f"Opened a search for {query}."


def set_volume(percent: int) -> str:
    """Set the speaker volume from 0 to 100. Use 0 to mute. To turn it up or down, call pc_status first for the current volume."""
    percent = max(0, min(100, int(percent)))
    volume = _volume()
    volume.SetMasterVolumeLevelScalar(percent / 100, None)
    volume.SetMute(percent == 0, None)
    return f"Volume is now {percent} percent."


def _volume():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetSpeakers().EndpointVolume


def media_control(action: str) -> str:
    """Control music or video that is playing. action is 'play_pause', 'next' or 'previous'."""
    import keyboard
    key = {"play_pause": "play/pause media", "next": "next track", "previous": "previous track"}.get(action)
    if not key:
        return "action must be play_pause, next or previous."
    keyboard.send(key)
    return f"Pressed {key}."


def pc_status() -> str:
    """Get battery, disk space, memory, processor use and volume of this PC."""
    memory, disk, battery = psutil.virtual_memory(), psutil.disk_usage("C:\\"), psutil.sensors_battery()
    lines = [f"C drive: {disk.free / 2**30:.0f} GB free of {disk.total / 2**30:.0f} GB",
             f"Memory: {memory.percent:.0f}% used of {memory.total / 2**30:.0f} GB",
             f"Processor: {psutil.cpu_percent(0.5):.0f}% busy"]
    if battery:
        lines.append(f"Battery: {battery.percent:.0f}%, {'plugged in' if battery.power_plugged else 'on battery'}")
    try:
        lines.append(f"Volume: {_volume().GetMasterVolumeLevelScalar() * 100:.0f}%")
    except Exception:
        lines.append("Volume: unknown")
    return "\n".join(lines)


def find_files(name: str) -> str:
    """Find files or folders on the PC whose name contains this text. Looks in the user's own folders."""
    if not hooks.approve_private(f"search your file names for '{name}'"):
        return hooks.REFUSED
    words, want = re.findall(r"\w+", name.lower()), "".join(re.findall(r"\w+", name.lower()))
    if not words:
        return "Give part of the file's name."
    skip, hits, close = {"appdata", "node_modules", "venv", ".venv", "__pycache__", "site-packages", "anaconda3",
                         "miniconda3"}, [], []
    end = time.time() + 15
    for root, folders, files in os.walk(Path.home()):
        folders[:] = [f for f in folders if f.lower() not in skip and not f.startswith(".")]
        for f in folders + files:
            low = f.lower()
            if all(w in low for w in words):
                hits.append(os.path.join(root, f))
            else:  # spoken names get misheard: "fruit bus kit" should still find "fruit basket"
                match = difflib.SequenceMatcher(None, want, "".join(re.findall(r"\w+", low.rsplit(".", 1)[0])))
                if match.real_quick_ratio() > 0.75 and match.quick_ratio() > 0.75 and match.ratio() > 0.75:
                    close.append((match.ratio(), os.path.join(root, f)))
        if len(hits) >= 20 or time.time() > end:
            break
    if hits:
        return "\n".join(hits[:20])
    if close:
        return "No exact match. Closest names:\n" + "\n".join(path for _, path in sorted(close, reverse=True)[:5])
    return f"No file or folder has '{name}' in its name."


def open_file(path: str) -> str:
    """Open a file or folder by its full path, e.g. one found with find_files."""
    target = Path(path).expanduser()
    if not target.exists():
        return f"{path} does not exist."
    if target.is_file() and target.suffix.lower() in {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".lnk",
                                                      ".reg", ".scr", ".com", ".hta", ".wsf", ".jse", ".vbe", ".pif"}:
        if not hooks.approve(f"run the program {target}", f"That file is a program called {target.name}. I'll run it"):
            return hooks.REFUSED
    elif not hooks.approve(f"open {target}", f"I'll open {target.name}"):
        return hooks.REFUSED
    os.startfile(target)
    return f"Opened {target.name}."
