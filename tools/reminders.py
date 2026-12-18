"""Reminders and timers. Saved to a file, so they survive a restart."""
import datetime as dt
import json
import threading
import time
from pathlib import Path

import hooks

FILE = Path(__file__).parent.parent / "reminders.json"
_lock = threading.RLock()


def _load() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else []


def _save(items: list[dict]):
    FILE.write_text(json.dumps(items, indent=1), encoding="utf-8")


def set_reminder(text: str, seconds_from_now: int = 0, at: str = "") -> str:
    """Set a reminder or timer that Sally speaks out loud. Give seconds_from_now ('in 10 minutes' is 600), or at as a local time like '2026-12-31T19:00'. text is what to remind about."""
    now = dt.datetime.now()
    due = now + dt.timedelta(seconds=seconds_from_now) if seconds_from_now > 0 else dt.datetime.fromisoformat(at)
    due = due.replace(tzinfo=None)
    if due <= now:
        return "That time is already in the past."
    with _lock:
        _save(_load() + [{"text": text, "due": due.isoformat(timespec="seconds")}])
    return f"Reminder set for {due:%A %d %B, %H:%M:%S}: {text}"


def list_reminders() -> str:
    """List the reminders that are still to come."""
    return "\n".join(f"{r['due']}: {r['text']}" for r in sorted(_load(), key=lambda r: r["due"])) or "No reminders."


def cancel_reminder(text: str) -> str:
    """Cancel the reminders whose text contains this."""
    with _lock:
        items = _load()
        keep = [r for r in items if text.lower() not in r["text"].lower()]
        if not text.strip() or len(keep) == len(items):
            return "No reminder matches that."
        _save(keep)
    return f"Cancelled {len(items) - len(keep)} reminder(s)."


def _watch():
    while True:
        try:
            with _lock:
                items, now = _load(), dt.datetime.now().isoformat()
                due = [r for r in items if r["due"] <= now]
                if due:
                    _save([r for r in items if r["due"] > now])
            for r in due:
                hooks.notify(f"Reminder, sir: {r['text']}.")
        except Exception as e:
            print(f"[reminders] {e}")
        time.sleep(1)


def start():
    threading.Thread(target=_watch, daemon=True).start()
