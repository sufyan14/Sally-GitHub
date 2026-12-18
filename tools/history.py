"""Every conversation, kept in a file on this PC, so Sally remembers after a restart."""
import datetime as dt
import sqlite3
from pathlib import Path

import hooks

FILE = Path(__file__).parent.parent / "conversations.db"


def _db() -> sqlite3.Connection:
    db = sqlite3.connect(FILE, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS talk (at TEXT, who TEXT, text TEXT)")
    return db


def _run(sql: str, values=()) -> list:
    db = _db()
    try:
        with db:
            return db.execute(sql, values).fetchall()
    finally:
        db.close()


def save(who: str, text: str):
    from tools.general import hide_secrets
    _run("INSERT INTO talk VALUES (?, ?, ?)", (dt.datetime.now().isoformat(" ", "seconds"), who, hide_secrets(text)))


def recent(lines: int = 30) -> str:
    """The last things said, oldest first."""
    rows = _run("SELECT at, who, text FROM talk ORDER BY rowid DESC LIMIT ?", (lines,))
    return "\n".join(f"[{at[:16]}] {who}: {text[:300]}" for at, who, text in reversed(rows))


def recall_conversations(words: str = "", day: str = "") -> str:
    """Search past conversations with the user. words are key words, e.g. 'exam'. day is optional, like '2026-12-19'. Use it when they refer to something said before that you can't see."""
    terms = words.lower().split()
    rows = _run("SELECT at, who, text FROM talk WHERE at LIKE ? ORDER BY rowid DESC LIMIT 5000", (f"{day}%",))
    hits = [r for r in rows if all(t in r[2].lower() for t in terms)] or \
           [r for r in rows if any(t in r[2].lower() for t in terms if len(t) > 3)]
    return "\n".join(f"[{at[:16]}] {who}: {text[:300]}" for at, who, text in reversed(hits[:25])) or "Nothing found."


def erase_conversations() -> str:
    """Delete all saved conversations for good. Only when the user clearly asks for it."""
    if not hooks.approve("delete every saved conversation. This can't be undone.",
                         "I'd like to erase all our conversations", typed_only=True):
        return hooks.REFUSED
    _run("DELETE FROM talk")
    return "All conversations are erased."
