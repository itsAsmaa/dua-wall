"""Dua Wall, Streamlit version: a private family and friends circle for making dua for each other."""

from __future__ import annotations

import html
import io
import os
import time
from datetime import datetime
from pathlib import Path

import streamlit as st
from PIL import Image

import db
from characters import character_html

DB_PATH = os.environ.get("DATA_FILE", str(Path(__file__).parent / "data.db"))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

st.set_page_config(page_title="Dua Wall", page_icon="🤲", layout="centered")

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Amiri:wght@400;700&family=Nunito:wght@400;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Nunito', sans-serif; }
.arabic { font-family: 'Amiri', serif; font-size: 1.5rem; line-height: 1.9; direction: rtl; text-align: right; }
.dw-dua { font-family: 'Amiri', serif; font-size: 1.2rem; line-height: 1.8; white-space: pre-wrap; }
.dw-muted { color: #7a7267; font-size: 0.9rem; }
.dw-badge { background: #fbf0d6; color: #7a5a14; border-radius: 999px; padding: 2px 8px; font-size: 0.8rem; font-weight: 700; }
.dw-char { position: relative; width: 120px; }
.dw-char svg { width: 100%; height: auto; display: block; }
.dw-char.dw-sm { width: 70px; }
.dw-char.happy svg, .dw-char.wave svg { animation: dwbob 2.8s ease-in-out infinite; }
.dw-char.dua svg { animation: dwsway 3.6s ease-in-out infinite; }
.dw-char.cheer svg { animation: dwcheer 0.9s ease 2; }
@keyframes dwbob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-5px); } }
@keyframes dwsway { 0%,100% { transform: rotate(-1.5deg); } 50% { transform: rotate(1.5deg); } }
@keyframes dwcheer { 0% { transform: scale(1); } 30% { transform: scale(1.08) translateY(-8px); } 100% { transform: scale(1); } }
.dw-bubble { position: absolute; top: -10px; right: -20px; background: #fff; border: 1px solid #ece4d3;
  border-radius: 14px; padding: 4px 10px; font-weight: 800; font-size: 0.85rem; color: #1f5f5a; }
.dw-hero { display: flex; gap: 8px; justify-content: center; align-items: flex-end; }
"""
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


@st.cache_resource
def get_conn():
    return db.connect(DB_PATH)


conn = get_conn()


def text_html(value: str) -> str:
    """Escape user-written text for display, keeping line breaks."""
    return html.escape(value).replace("\n", "<br>")


def resize_photo(raw: bytes) -> bytes:
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    img.thumbnail((1024, 1024))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=80)
    return out.getvalue()


def fmt_time(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone().strftime("%b %d, %Y %I:%M %p")


def current_user() -> dict | None:
    return st.session_state.get("user")


def sign_out() -> None:
    st.session_state.pop("user", None)
    st.session_state.pop("circle_id", None)


# ---------- Views ----------


def login_view() -> None:
    st.markdown(
        f"<div class='dw-hero'>{character_html('hijabi', 'wave', size='sm')}"
        f"{character_html('boy', 'wave', size='sm')}</div>",
        unsafe_allow_html=True,
    )
    st.title("Dua Wall")
    st.write("Make dua for the people you love, and say Ameen together.")

    sign_in_tab, create_tab = st.tabs(["Sign in", "Create account"])
    with sign_in_tab, st.form("sign-in"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            try:
                account = db.sign_in(conn, username, password)
                st.session_state.user = {"id": account["id"], "name": account["name"]}
                st.rerun()
            except db.DuaError as err:
                st.error(str(err))
        st.caption("Forgot your password? Ask the owner of your circle to reset it.")

    with create_tab, st.form("create-account"):
        name = st.text_input("Your name", placeholder="As your family knows you")
        new_username = st.text_input("Choose a username", help="3 to 30 letters, numbers, or underscores.")
        new_password = st.text_input("Choose a password", type="password", help="At least 8 characters.")
        if st.form_submit_button("Create account", type="primary"):
            try:
                account = db.create_account(conn, new_username, name, new_password)
                st.session_state.user = {"id": account["id"], "name": account["name"]}
                st.rerun()
            except db.DuaError as err:
                st.error(str(err))
    st.caption("Your password is stored as a salted hash, never in plain text. Anyone with your username can't sign in without it.")


def sidebar() -> None:
    user = current_user()
    with st.sidebar:
        st.markdown(f"**Signed in as {user['name']}**")
        unread = db.unread_count(conn, user["id"])
        st.markdown(f"🔔 Notifications{f' ({unread} new)' if unread else ''}")
        if st.button("All circles"):
            st.session_state.circle_id = None
            st.rerun()
        st.button("Sign out", on_click=sign_out)

        st.divider()
        st.caption("Delete account")
        confirm = st.checkbox("I understand this cannot be undone")
        if st.button("Delete my account", disabled=not confirm):
            db.delete_account(conn, user["id"])
            sign_out()
            st.rerun()


def notifications_view() -> None:
    user = current_user()
    items = db.notifications_for(conn, user["id"])
    st.subheader("Notifications")
    if not items:
        st.caption("Nothing yet. When someone makes dua for you, it shows up here.")
        return
    if unread := db.unread_count(conn, user["id"]):
        if st.button(f"Mark {unread} as read"):
            db.mark_all_read(conn, user["id"])
            st.rerun()
    for n in items:
        text = (
            f"**{n['from']}** made a dua for you"
            if n["kind"] == "posted_for"
            else f"**{n['from']}** made dua for you"
        )
        with st.container(border=True):
            st.markdown(text + ("  🔵" if not n["is_read"] else ""))
            if n["post_text"]:
                st.caption(n["post_text"])
            st.markdown(f"<span class='dw-muted'>{fmt_time(n['created_at'])}</span>", unsafe_allow_html=True)


def home_view() -> None:
    user = current_user()
    circles = db.circles_for_user(conn, user["id"])

    st.subheader("Your circles")
    if circles:
        for circle in circles:
            count = len(db.members_of(conn, circle["id"]))
            label = f"{circle['name']} · {count} members · {db.post_count(conn, circle['id'])} duas"
            if st.button(label, key=f"open-{circle['id']}", use_container_width=True):
                st.session_state.circle_id = circle["id"]
                st.rerun()
    else:
        st.info("No circles yet. Create one for your family, or join with a code.")

    left, right = st.columns(2)
    with left, st.form("create-circle", clear_on_submit=True):
        st.markdown("**Create a circle**")
        circle_name = st.text_input("Circle name", placeholder="e.g. Hamadneh family")
        if st.form_submit_button("Create"):
            try:
                circle = db.create_circle(conn, user["id"], circle_name)
                st.session_state.circle_id = circle["id"]
                st.rerun()
            except db.DuaError as err:
                st.error(str(err))
    with right, st.form("join-circle", clear_on_submit=True):
        st.markdown("**Join with a code**")
        code = st.text_input("Invite code", placeholder="6 characters")
        if st.form_submit_button("Join"):
            try:
                circle = db.join_circle(conn, user["id"], code)
                st.session_state.circle_id = circle["id"]
                st.rerun()
            except db.DuaError as err:
                st.error(str(err))

    st.divider()
    notifications_view()


def do_ameen(post_id: str) -> None:
    try:
        db.toggle_ameen(conn, post_id, current_user()["id"])
        st.session_state.cheer_until = time.time() + 2
    except db.DuaError as err:
        st.session_state.flash = str(err)


def do_made_for(post_id: str) -> None:
    try:
        name = db.made_dua_for_author(conn, post_id, current_user()["id"])
        st.session_state.flash = f"Sent to {name}: you made dua for them."
    except db.DuaError as err:
        st.session_state.flash = str(err)


def do_delete_post(post_id: str) -> None:
    try:
        db.delete_post(conn, post_id, current_user()["id"])
        st.session_state.flash = "Dua deleted."
    except db.DuaError as err:
        st.session_state.flash = str(err)


def do_remove_member(circle_id: str, target_id: str) -> None:
    try:
        db.remove_member(conn, circle_id, current_user()["id"], target_id)
        st.session_state.flash = "Member removed."
    except db.DuaError as err:
        st.session_state.flash = str(err)


def do_reset_password(circle_id: str, target_id: str) -> None:
    key = f"pw-{target_id}"
    new_password = st.session_state.get(key, "")
    try:
        name = db.reset_password(conn, current_user()["id"], circle_id, target_id, new_password)
        st.session_state.flash = f"Password reset for {name}. Tell them the new one in person."
        st.session_state[key] = ""
    except db.DuaError as err:
        st.session_state.flash = str(err)


def circle_view(circle_id: str) -> None:
    user = current_user()
    try:
        circle = db.require_member(conn, circle_id, user["id"])
    except db.DuaError as err:
        st.error(str(err))
        st.session_state.circle_id = None
        return

    members = db.members_of(conn, circle_id)
    others = [m for m in members if m["id"] != user["id"]]
    is_owner = circle["owner_id"] == user["id"]

    if flash := st.session_state.pop("flash", None):
        st.info(flash)

    st.header(circle["name"])
    st.caption(f"Invite code **{circle['code']}** · share it with family")
    for m in members:
        row_left, row_right = st.columns([3, 1])
        row_left.write(m["name"] + (" (owner)" if m["id"] == circle["owner_id"] else ""))
        if is_owner and m["id"] != circle["owner_id"]:
            if row_right.button("Remove", key=f"rm-{m['id']}"):
                do_remove_member(circle_id, m["id"])
                st.rerun()
    if is_owner and members:
        with st.expander("Reset a member's password"):
            st.caption("Set a new password for a member who is locked out, then tell them in person.")
            target = st.selectbox(
                "Member",
                [m["id"] for m in members],
                format_func=lambda uid: next(m["name"] for m in members if m["id"] == uid),
                key="reset-target",
            )
            st.text_input("New password", type="password", key=f"pw-{target}")
            st.button(
                "Reset password",
                key=f"reset-{target}",
                on_click=do_reset_password,
                args=(circle_id, target),
            )

    # Dua of the day, with a character
    cheering = time.time() < st.session_state.get("cheer_until", 0)
    daily = db.daily_dua(conn, circle_id)
    left, right = st.columns([1, 3])
    with left:
        st.markdown(
            character_html("boy", "cheer" if cheering else "happy", "Ameen!" if cheering else ""),
            unsafe_allow_html=True,
        )
    with right:
        st.markdown("**Dua of the day**")
        if daily["origin"] == "circle":
            who = f" for {daily['for_name']}" if daily["for_name"] else ""
            st.markdown(f"<div class='dw-dua'>{text_html(daily['text'])}</div>", unsafe_allow_html=True)
            st.caption(f"From {daily['author_name']}{who}, from your circle this week")
        else:
            st.markdown(f"<div class='arabic'>{html.escape(daily['arabic'])}</div>", unsafe_allow_html=True)
            st.markdown(f"*{daily['transliteration']}*")
            st.write(daily["translation"])
            st.caption(daily["source"])

    # Compose
    st.divider()
    with st.form("compose", clear_on_submit=True):
        st.markdown("**Make dua**")
        text = st.text_area("Write a dua in Arabic, English, or both", max_chars=1000)
        options = {"For the whole circle": None}
        options.update({f"For {m['name']}": m["id"] for m in others})
        target_label = st.selectbox("For", list(options.keys()))
        far = st.checkbox("Far from home")
        photo_file = st.file_uploader("Photo (optional)", type=["png", "jpg", "jpeg", "webp"])
        if st.form_submit_button("Post dua", type="primary"):
            try:
                photo = None
                if photo_file is not None:
                    if photo_file.size > MAX_UPLOAD_BYTES:
                        raise db.DuaError("That photo is too large. Try one under 10 MB.")
                    photo = resize_photo(photo_file.getvalue())
                db.create_post(
                    conn,
                    circle_id,
                    user["id"],
                    text,
                    for_user_id=options[target_label],
                    photo=photo,
                    far_from_home=far,
                )
                st.session_state.flash = "Dua posted. Ameen, everyone."
                st.rerun()
            except db.DuaError as err:
                st.error(str(err))
            except Exception:
                st.error("That photo could not be read. Try a JPG or PNG.")

    # Feed
    st.subheader("Duas")
    posts = db.list_posts(conn, circle_id, user["id"])
    if not posts:
        st.caption("No duas yet. Be the first to make dua for someone.")
    for post in posts:
        with st.container(border=True):
            head = f"<strong>{html.escape(post['author'])}</strong>"
            if post["for_name"]:
                head += f" → <strong>{html.escape(post['for_name'])}</strong>"
            if post["far_from_home"]:
                head += "  <span class='dw-badge'>far from home</span>"
            st.markdown(head, unsafe_allow_html=True)
            st.caption(fmt_time(post["created_at"]))
            if post["photo"]:
                st.image(post["photo"], use_container_width=True)
            st.markdown(f"<div class='dw-dua'>{text_html(post['text'])}</div>", unsafe_allow_html=True)

            ameen_text = (
                f"Ameen from {', '.join(post['ameen_names'])}" if post["ameen_names"] else "No Ameen yet"
            )
            c1, c2, c3 = st.columns([1, 2, 1])
            with c1:
                st.button(
                    "Ameen 🤲" if not post["ameened_by_me"] else "Ameen ✓ (undo)",
                    key=f"ameen-{post['id']}",
                    on_click=do_ameen,
                    args=(post["id"],),
                )
            with c2:
                st.caption(ameen_text)
            with c3:
                if post["author_id"] != user["id"]:
                    st.button(
                        f"I made dua for {post['author']}",
                        key=f"madefor-{post['id']}",
                        on_click=do_made_for,
                        args=(post["id"],),
                    )
                if post["can_delete"]:
                    st.button(
                        "Delete",
                        key=f"del-{post['id']}",
                        on_click=do_delete_post,
                        args=(post["id"],),
                    )


# ---------- Main ----------

if current_user() is None:
    login_view()
else:
    sidebar()
    if st.session_state.get("circle_id"):
        circle_view(st.session_state.circle_id)
    else:
        home_view()
