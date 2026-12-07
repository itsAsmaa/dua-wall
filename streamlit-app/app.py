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
import mail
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


def resize_photo(raw: bytes) -> bytes:
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    img.thumbnail((1024, 1024))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=80)
    return out.getvalue()


def text_html(value: str) -> str:
    """Escape user-written text for display, keeping line breaks."""
    return html.escape(value).replace("\n", "<br>")


def fmt_time(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone().strftime("%b %d, %Y %I:%M %p")


def current_user() -> dict | None:
    return st.session_state.get("user")


# ---------- Views ----------


def verify_view(pending: dict) -> None:
    st.subheader("Check your email")
    st.write(f"We sent a 6-digit code to **{pending['email']}**. It expires in 10 minutes.")
    if pending.get("dev_code"):
        st.warning(f"Local testing only, email is not set up. Your code is {pending['dev_code']}.")

    with st.form("verify"):
        code = st.text_input("6-digit code", max_chars=6)
        verify_pressed = st.form_submit_button("Verify and create account", type="primary")
    if st.button("Cancel"):
        st.session_state.pending = None
        st.rerun()

    if verify_pressed:
        try:
            db.confirm_verification(conn, pending["email"], code)
            user = db.create_account(conn, pending["name"], pending["email"], pending["pin"])
            st.session_state.pending = None
            st.session_state.user = {"id": user["id"], "name": user["name"]}
            st.rerun()
        except db.DuaError as err:
            st.error(str(err))


def login_view() -> None:
    st.markdown(
        f"<div class='dw-hero'>{character_html('hijabi', 'wave', size='sm')}"
        f"{character_html('boy', 'wave', size='sm')}</div>",
        unsafe_allow_html=True,
    )
    st.title("Dua Wall")
    st.write("Make dua for the people you love, and say Ameen together.")

    pending = st.session_state.get("pending")
    if pending:
        verify_view(pending)
        return

    with st.form("login"):
        email = st.text_input("Email")
        pin = st.text_input("PIN (4 to 8 digits)", type="password")
        name = st.text_input("Your name (only for a new account)")
        submitted = st.form_submit_button("Enter the wall", type="primary")

    if submitted:
        try:
            if db.account_exists(conn, email):
                user = db.sign_in_or_create(conn, name, email, pin)
                st.session_state.user = {"id": user["id"], "name": user["name"]}
                st.rerun()
            else:
                clean = db.clean_email(email)
                db.validate_pin(pin)
                if not (name or "").strip():
                    raise db.DuaError("Enter your name to create an account.")
                code = db.start_verification(conn, clean)
                sent = mail.send_code(clean, code)
                st.session_state.pending = {
                    "email": clean,
                    "name": name.strip(),
                    "pin": pin.strip(),
                    "dev_code": None if sent else code,
                }
                st.rerun()
        except (db.DuaError, mail.MailError) as err:
            st.error(str(err))

    st.caption(
        "Your PIN protects your account. Pick one only you know. "
        "Your email is used to find your account; it is not verified yet."
    )


def sidebar() -> None:
    user = current_user()
    with st.sidebar:
        st.markdown(f"**Signed in as {user['name']}**")
        unread = db.unread_count(conn, user["id"])
        st.markdown(f"🔔 Notifications{f' ({unread} new)' if unread else ''}")
        if st.button("All circles"):
            st.session_state.circle_id = None
            st.rerun()
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()

        st.divider()
        st.caption("Delete account")
        confirm = st.checkbox("I understand this cannot be undone")
        if st.button("Delete my account", disabled=not confirm):
            db.delete_account(conn, user["id"])
            st.session_state.clear()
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
