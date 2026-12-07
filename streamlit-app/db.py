"""Data layer for Dua Wall (Streamlit version). Uses only the standard library."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
SEED = json.loads((HERE / "seed_duas.json").read_text(encoding="utf-8"))

WEEK = timedelta(days=7)
MAX_TEXT = 1000
MIN_PASSWORD = 8
MAX_PASSWORD = 200
MAX_FAILED_LOGINS = 5
LOCKOUT = timedelta(minutes=15)
PBKDF2_ROUNDS = 200_000
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")


class DuaError(Exception):
    """A user-facing error, shown in the app as a message."""


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_failures (
    username TEXT NOT NULL,
    failed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS circles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    owner_id TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS circle_members (
    circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL,
    PRIMARY KEY (circle_id, user_id)
);
CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY,
    circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
    author_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    for_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    text TEXT NOT NULL,
    photo BLOB,
    far_from_home INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ameens (
    post_id TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    from_id TEXT NOT NULL,
    post_id TEXT,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_posts_circle ON posts(circle_id, created_at);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures(username, failed_at);
"""


def connect(path: str | os.PathLike) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


# ---------- Users and passwords ----------


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def clean_username(username: str) -> str:
    username = (username or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise DuaError("Username: 3 to 30 letters, numbers, or underscores.")
    return username


def check_password_length(password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise DuaError(f"Password must be at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise DuaError(f"Password must be under {MAX_PASSWORD} characters.")


def create_account(conn, username: str, name: str, password: str) -> dict:
    username = clean_username(username)
    display = (name or "").strip()
    if not display or len(display) > 60:
        raise DuaError("Your name is required (up to 60 characters).")
    check_password_length(password)
    if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise DuaError("That username is taken. Try another.")
    user = {
        "id": new_id(),
        "username": username,
        "name": display,
        "created_at": iso(now_utc()),
    }
    conn.execute(
        "INSERT INTO users (id, username, name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
        (user["id"], username, display, hash_password(password), user["created_at"]),
    )
    conn.commit()
    return user


def _recent_failures(conn, username: str) -> int:
    since = iso(now_utc() - LOCKOUT)
    return conn.execute(
        "SELECT COUNT(*) FROM login_failures WHERE username = ? AND failed_at > ?",
        (username, since),
    ).fetchone()[0]


def sign_in(conn, username: str, password: str) -> dict:
    """Return the account for a correct username and password.

    Wrong attempts are counted per username. After MAX_FAILED_LOGINS in LOCKOUT,
    sign-in is refused until the older attempts age out.
    """
    username = (username or "").strip().lower()
    if not username or not password:
        raise DuaError("Enter your username and password.")
    if _recent_failures(conn, username) >= MAX_FAILED_LOGINS:
        raise DuaError("Too many wrong tries. Wait 15 minutes, or ask your circle owner to reset your password.")

    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        conn.execute(
            "INSERT INTO login_failures (username, failed_at) VALUES (?, ?)",
            (username, iso(now_utc())),
        )
        conn.commit()
        raise DuaError("Wrong username or password.")

    conn.execute("DELETE FROM login_failures WHERE username = ?", (username,))
    conn.commit()
    return {"id": row["id"], "username": row["username"], "name": row["name"], "created_at": row["created_at"]}


def user_name(conn, user_id: str | None) -> str:
    if not user_id:
        return "Someone"
    row = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["name"] if row else "Someone"


def delete_account(conn, user_id: str) -> None:
    """Hand owned circles to another member, or delete circles the user was alone in."""
    owned = conn.execute("SELECT id FROM circles WHERE owner_id = ?", (user_id,)).fetchall()
    for circle in owned:
        nxt = conn.execute(
            """SELECT user_id FROM circle_members WHERE circle_id = ? AND user_id != ?
               ORDER BY joined_at LIMIT 1""",
            (circle["id"], user_id),
        ).fetchone()
        if nxt:
            conn.execute("UPDATE circles SET owner_id = ? WHERE id = ?", (nxt["user_id"], circle["id"]))
        else:
            conn.execute("DELETE FROM circles WHERE id = ?", (circle["id"],))
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()


def reset_password(conn, owner_id: str, circle_id: str, target_id: str, new_password: str) -> str:
    """Let a circle owner set a new password for a member of their circle. Returns the member's name."""
    circle = conn.execute("SELECT * FROM circles WHERE id = ?", (circle_id,)).fetchone()
    if not circle:
        raise DuaError("Circle not found.")
    if circle["owner_id"] != owner_id:
        raise DuaError("Only the circle owner can reset passwords.")
    if not is_member(conn, circle_id, target_id):
        raise DuaError("That person is not in this circle.")
    check_password_length(new_password)

    target = conn.execute("SELECT username, name FROM users WHERE id = ?", (target_id,)).fetchone()
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), target_id)
    )
    conn.execute("DELETE FROM login_failures WHERE username = ?", (target["username"],))
    conn.commit()
    return target["name"]


# ---------- Circles ----------


def _new_code(conn) -> str:
    while True:
        code = secrets.token_hex(3).upper()
        if not conn.execute("SELECT 1 FROM circles WHERE code = ?", (code,)).fetchone():
            return code


def create_circle(conn, owner_id: str, name: str) -> dict:
    name = (name or "").strip()
    if not name or len(name) > 60:
        raise DuaError("Circle name is required (up to 60 characters).")
    circle = {
        "id": new_id(),
        "name": name,
        "code": _new_code(conn),
        "owner_id": owner_id,
        "created_at": iso(now_utc()),
    }
    conn.execute(
        "INSERT INTO circles (id, name, code, owner_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (circle["id"], circle["name"], circle["code"], circle["owner_id"], circle["created_at"]),
    )
    conn.execute(
        "INSERT INTO circle_members (circle_id, user_id, joined_at) VALUES (?, ?, ?)",
        (circle["id"], owner_id, iso(now_utc())),
    )
    conn.commit()
    return circle


def join_circle(conn, user_id: str, code: str) -> dict:
    code = (code or "").strip().upper()
    circle = conn.execute("SELECT * FROM circles WHERE code = ?", (code,)).fetchone()
    if not circle:
        raise DuaError("No circle with that code.")
    if not is_member(conn, circle["id"], user_id):
        conn.execute(
            "INSERT INTO circle_members (circle_id, user_id, joined_at) VALUES (?, ?, ?)",
            (circle["id"], user_id, iso(now_utc())),
        )
        conn.commit()
    return dict(circle)


def is_member(conn, circle_id: str, user_id: str) -> bool:
    return bool(
        conn.execute(
            "SELECT 1 FROM circle_members WHERE circle_id = ? AND user_id = ?", (circle_id, user_id)
        ).fetchone()
    )


def require_member(conn, circle_id: str, user_id: str) -> dict:
    circle = conn.execute("SELECT * FROM circles WHERE id = ?", (circle_id,)).fetchone()
    if not circle:
        raise DuaError("Circle not found.")
    if not is_member(conn, circle_id, user_id):
        raise DuaError("You are not in this circle.")
    return dict(circle)


def circles_for_user(conn, user_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT c.* FROM circles c JOIN circle_members m ON m.circle_id = c.id
           WHERE m.user_id = ? ORDER BY c.created_at""",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def members_of(conn, circle_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT u.id, u.name FROM circle_members m JOIN users u ON u.id = m.user_id
           WHERE m.circle_id = ? ORDER BY m.joined_at""",
        (circle_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def remove_member(conn, circle_id: str, owner_id: str, target_id: str) -> None:
    circle = require_member(conn, circle_id, owner_id)
    if circle["owner_id"] != owner_id:
        raise DuaError("Only the circle owner can remove members.")
    if target_id == circle["owner_id"]:
        raise DuaError("The owner can't be removed.")
    conn.execute("DELETE FROM circle_members WHERE circle_id = ? AND user_id = ?", (circle_id, target_id))
    conn.commit()


def post_count(conn, circle_id: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM posts WHERE circle_id = ?", (circle_id,)).fetchone()[0]


# ---------- Posts ----------


def create_post(
    conn,
    circle_id: str,
    author_id: str,
    text: str,
    for_user_id: str | None = None,
    photo: bytes | None = None,
    far_from_home: bool = False,
) -> dict:
    circle = require_member(conn, circle_id, author_id)
    text = (text or "").strip()
    if not text:
        raise DuaError("Write a dua first.")
    if len(text) > MAX_TEXT:
        raise DuaError(f"Keep it under {MAX_TEXT} characters.")
    if for_user_id and not is_member(conn, circle["id"], for_user_id):
        raise DuaError("That person is not in this circle.")

    post = {
        "id": new_id(),
        "circle_id": circle_id,
        "author_id": author_id,
        "for_user_id": for_user_id or None,
        "text": text,
        "photo": photo,
        "far_from_home": 1 if far_from_home else 0,
        "created_at": iso(now_utc()),
    }
    conn.execute(
        """INSERT INTO posts (id, circle_id, author_id, for_user_id, text, photo, far_from_home, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (post["id"], post["circle_id"], post["author_id"], post["for_user_id"],
         post["text"], post["photo"], post["far_from_home"], post["created_at"]),
    )
    if post["for_user_id"] and post["for_user_id"] != author_id:
        _notify(conn, post["for_user_id"], author_id, post["id"], "posted_for")
    conn.commit()
    return post


def list_posts(conn, circle_id: str, viewer_id: str, limit: int = 200) -> list[dict]:
    circle = conn.execute("SELECT owner_id FROM circles WHERE id = ?", (circle_id,)).fetchone()
    rows = conn.execute(
        "SELECT * FROM posts WHERE circle_id = ? ORDER BY created_at DESC LIMIT ?", (circle_id, limit)
    ).fetchall()
    result = []
    for row in rows:
        ameens = conn.execute(
            """SELECT u.id, u.name FROM ameens a JOIN users u ON u.id = a.user_id
               WHERE a.post_id = ? ORDER BY a.created_at""",
            (row["id"],),
        ).fetchall()
        result.append({
            "id": row["id"],
            "text": row["text"],
            "photo": row["photo"],
            "far_from_home": bool(row["far_from_home"]),
            "created_at": row["created_at"],
            "author_id": row["author_id"],
            "author": user_name(conn, row["author_id"]),
            "for_user_id": row["for_user_id"],
            "for_name": user_name(conn, row["for_user_id"]) if row["for_user_id"] else None,
            "ameen_names": [a["name"] for a in ameens],
            "ameened_by_me": any(a["id"] == viewer_id for a in ameens),
            "can_delete": row["author_id"] == viewer_id or bool(circle and circle["owner_id"] == viewer_id),
        })
    return result


def _post_for_member(conn, post_id: str, user_id: str) -> dict:
    post = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if not post:
        raise DuaError("That dua no longer exists.")
    require_member(conn, post["circle_id"], user_id)
    return dict(post)


def toggle_ameen(conn, post_id: str, user_id: str) -> bool:
    _post_for_member(conn, post_id, user_id)
    exists = conn.execute(
        "SELECT 1 FROM ameens WHERE post_id = ? AND user_id = ?", (post_id, user_id)
    ).fetchone()
    if exists:
        conn.execute("DELETE FROM ameens WHERE post_id = ? AND user_id = ?", (post_id, user_id))
        result = False
    else:
        conn.execute(
            "INSERT INTO ameens (post_id, user_id, created_at) VALUES (?, ?, ?)",
            (post_id, user_id, iso(now_utc())),
        )
        result = True
    conn.commit()
    return result


def made_dua_for_author(conn, post_id: str, user_id: str) -> str:
    post = _post_for_member(conn, post_id, user_id)
    if post["author_id"] == user_id:
        raise DuaError("You can't make dua for your own post.")
    _notify(conn, post["author_id"], user_id, post_id, "made_for")
    conn.commit()
    return user_name(conn, post["author_id"])


def delete_post(conn, post_id: str, user_id: str) -> None:
    post = _post_for_member(conn, post_id, user_id)
    circle = conn.execute("SELECT owner_id FROM circles WHERE id = ?", (post["circle_id"],)).fetchone()
    if post["author_id"] != user_id and circle["owner_id"] != user_id:
        raise DuaError("You can only delete your own duas.")
    conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    conn.commit()


# ---------- Notifications ----------


def _notify(conn, user_id: str, from_id: str, post_id: str | None, kind: str) -> None:
    exists = conn.execute(
        """SELECT 1 FROM notifications WHERE user_id = ? AND from_id = ?
           AND post_id IS ? AND kind = ?""",
        (user_id, from_id, post_id, kind),
    ).fetchone()
    if exists:
        return
    conn.execute(
        """INSERT INTO notifications (id, user_id, from_id, post_id, kind, created_at, is_read)
           VALUES (?, ?, ?, ?, ?, ?, 0)""",
        (new_id(), user_id, from_id, post_id, kind, iso(now_utc())),
    )


def notifications_for(conn, user_id: str, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    items = []
    for row in rows:
        post = conn.execute("SELECT text FROM posts WHERE id = ?", (row["post_id"],)).fetchone() if row["post_id"] else None
        items.append({
            "id": row["id"],
            "kind": row["kind"],
            "from": user_name(conn, row["from_id"]),
            "created_at": row["created_at"],
            "is_read": bool(row["is_read"]),
            "post_text": post["text"][:140] if post else None,
        })
    return items


def unread_count(conn, user_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0", (user_id,)
    ).fetchone()[0]


def mark_all_read(conn, user_id: str) -> None:
    conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
    conn.commit()


# ---------- Daily dua ----------


def phase_for(now: datetime) -> str:
    local = now.astimezone()
    if local.hour < 5:
        return "sahoor"
    if 17 <= local.hour < 20:
        return "iftar"
    return "any"


def daily_dua(conn, circle_id: str, now: datetime | None = None) -> dict:
    now = now or now_utc()
    day = int(now.timestamp() // 86400)
    recent = conn.execute(
        "SELECT * FROM posts WHERE circle_id = ? AND created_at > ? ORDER BY created_at",
        (circle_id, iso(now - WEEK)),
    ).fetchall()
    if recent and day % 2 == 0:
        post = recent[day % len(recent)]
        return {
            "origin": "circle",
            "text": post["text"],
            "author_name": user_name(conn, post["author_id"]),
            "for_name": user_name(conn, post["for_user_id"]) if post["for_user_id"] else None,
        }
    phase = phase_for(now)
    pool = [d for d in SEED if d["phase"] in (phase, "any")]
    return {"origin": "seed", **pool[day % len(pool)]}
