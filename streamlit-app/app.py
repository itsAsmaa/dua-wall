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
:root {
  --dw-ink: #1d3b35; --dw-ink-soft: #5d7a72; --dw-emerald: #1f7a6d; --dw-deep: #0f4a41;
  --dw-gold: #c9a227; --dw-gold-soft: #e9d79a; --dw-cream: #fbf7ee; --dw-line: #e6d9b0;
  --dw-pattern: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64'><path d='M32 4 L38 24 L58 24 L42 36 L48 56 L32 44 L16 56 L22 36 L6 24 L26 24 Z' fill='none' stroke='%23c9a227' stroke-opacity='.16' stroke-width='1'/></svg>");
}
html, body, [class*="css"] { font-family: 'Nunito', sans-serif; color: var(--dw-ink); }
.stApp {
  background-color: var(--dw-cream);
  background-image: var(--dw-pattern), radial-gradient(circle at 50% -10%, #e4f1ea 0, transparent 45%);
}
h1, h2, h3 { color: var(--dw-deep); font-weight: 800; letter-spacing: -0.01em; }
h1 {
  font-size: 2.6rem !important;
  background: linear-gradient(90deg, #0f4a41, #1f7a6d, #c9a227);
  -webkit-background-clip: text; background-clip: text; color: transparent !important;
}
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0f4a41 0%, #175f53 100%); border-right: 3px solid var(--dw-gold); }
[data-testid="stSidebar"] *, [data-testid="stSidebar"] p { color: #f7f1e1; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: #e9d79a !important; }

/* Arabic and dua text */
.arabic { font-family: 'Amiri', serif; font-size: 1.6rem; line-height: 1.9; direction: rtl; text-align: right; color: #3b3350; }
.dw-dua { font-family: 'Amiri', serif; font-size: 1.25rem; line-height: 1.85; white-space: pre-wrap; color: #3b3350; }
.dw-muted { color: var(--dw-ink-soft); font-size: 0.9rem; }
.dw-badge { background: linear-gradient(135deg, #e9d79a, #c9a227); color: #3d2e05; border-radius: 999px; padding: 3px 10px; font-size: 0.8rem; font-weight: 800; box-shadow: 0 2px 6px rgba(201,162,39,.35); }
.dw-tag { display: inline-block; background: #dcefe7; color: #0f4a41; border: 1px solid #9cc9b8; border-radius: 999px; padding: 3px 12px; font-weight: 800; font-size: 0.85rem; margin: 2px 0; }

/* Characters: bob, sway, cheer, and react when touched */
.dw-char { position: relative; width: 130px; cursor: pointer; transition: transform .2s ease; }
.dw-char:hover { transform: translateY(-4px) scale(1.04); }
.dw-char svg { width: 100%; height: auto; display: block; filter: drop-shadow(0 8px 12px rgba(74,66,88,.14)); }
.dw-char.dw-sm { width: 84px; }
.dw-char.happy svg, .dw-char.wave svg { animation: dwbob 2.8s ease-in-out infinite; }
.dw-char.dua svg { animation: dwsway 3.6s ease-in-out infinite; }
.dw-char.cheer svg { animation: dwcheer 0.9s ease 2; }
.dw-char:hover svg { animation: dwwiggle .6s ease; }
@keyframes dwbob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
@keyframes dwsway { 0%,100% { transform: rotate(-2deg); } 50% { transform: rotate(2deg); } }
@keyframes dwcheer { 0% { transform: scale(1); } 30% { transform: scale(1.1) translateY(-10px); } 100% { transform: scale(1); } }
@keyframes dwwiggle { 0%,100% { transform: rotate(0); } 25% { transform: rotate(-7deg); } 75% { transform: rotate(7deg); } }
@keyframes dwrise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
.dw-bubble { position: absolute; top: -14px; right: -26px; border: 2px solid var(--dw-gold);
  border-radius: 18px 18px 18px 4px; padding: 6px 12px; font-weight: 800; font-size: 0.9rem; color: var(--dw-deep);
  background: linear-gradient(135deg, #fffdf7, #f3ecd6);
  box-shadow: 0 6px 14px rgba(74,66,88,.12); animation: dwrise .4s ease both; white-space: nowrap; }
.dw-hero { display: flex; gap: 14px; justify-content: center; align-items: flex-end; padding: 18px 0 4px; flex-wrap: wrap; }
.dw-row { display: flex; gap: 12px; align-items: center; }

/* Buttons: pill shaped, lift on hover, press on click */
.stButton > button, .stFormSubmitButton > button, .stLinkButton > a {
  border-radius: 999px !important; border: 2px solid var(--dw-gold-soft) !important; background: #fff;
  color: var(--dw-deep); font-weight: 800; padding: 0.35rem 1.1rem;
  transition: transform .15s ease, box-shadow .15s ease, background .15s ease;
}
.stButton > button:hover, .stFormSubmitButton > button:hover, .stLinkButton > a:hover {
  transform: translateY(-2px); box-shadow: 0 8px 16px rgba(201,162,39,.3); border-color: var(--dw-gold) !important; color: var(--dw-deep) !important;
}
.stButton > button:active, .stFormSubmitButton > button:active { transform: scale(.97); }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: linear-gradient(135deg, #1f7a6d, #0f4a41) !important; color: #fbf7ee !important; border: 2px solid var(--dw-gold) !important;
  box-shadow: 0 6px 14px rgba(15,74,65,.3);
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover { color: #fff !important; }
.stButton > button:disabled { opacity: .5; }

/* Inputs */
[data-baseweb="input"] > div, [data-baseweb="textarea"] > div, [data-baseweb="select"] > div {
  border-radius: 14px !important; border: 2px solid var(--dw-line) !important; background: #fff !important;
}
[data-baseweb="input"]:focus-within > div, [data-baseweb="textarea"]:focus-within > div {
  border-color: var(--dw-gold) !important; box-shadow: 0 0 0 4px rgba(201,162,39,.2);
}

/* Tabs */
[data-baseweb="tab-list"] { gap: 8px; }
[data-baseweb="tab"] { font-weight: 800; border-radius: 999px; padding: 6px 14px !important; }
[data-baseweb="tab"][aria-selected="true"] { background: #dcefe7; color: var(--dw-deep) !important; }
[data-baseweb="tab-highlight"] { display: none; }

/* Sidebar navigation */
[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"] {
  border-radius: 999px; margin: 2px 8px; font-weight: 800;
}
[data-testid="stSidebarNavLink"][aria-current="page"] { background: rgba(255,255,255,.14); box-shadow: inset 3px 0 0 var(--dw-gold); }

/* Cards: every bordered container becomes a soft sticker card */
[data-testid="stVerticalBlockBorderWrapper"] > div {
  border-radius: 22px !important; border: 2px solid var(--dw-line) !important;
  box-shadow: 0 10px 24px rgba(74,66,88,.07); animation: dwrise .5s ease both;
}
[data-testid="stVerticalBlockBorderWrapper"] > div { background: #fffdf7 !important; }
[data-testid="stVerticalBlockBorderWrapper"]:nth-child(3n+1) > div { border-color: #9cc9b8 !important; }
[data-testid="stVerticalBlockBorderWrapper"]:nth-child(3n+2) > div { border-color: var(--dw-gold-soft) !important; }
[data-testid="stVerticalBlockBorderWrapper"]:nth-child(3n+3) > div { border-color: #b9d8cd !important; }
[data-testid="stExpander"] { border-radius: 16px !important; border: 2px solid var(--dw-line) !important; background: #fff; }
[data-testid="stAlert"] { border-radius: 16px; }
"""
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


@st.cache_resource
def get_conn():
    return db.connect(DB_PATH)


conn = get_conn()


# ---------- Helpers ----------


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


def mascot(kind: str, mood: str = "happy", bubble: str = "", size: str = "") -> None:
    st.markdown(character_html(kind, mood, bubble, size), unsafe_allow_html=True)


def flash_message() -> None:
    if flash := st.session_state.pop("flash", None):
        st.info(flash)


GREETINGS = [
    "Assalamu alaikum! 🤲",
    "Make dua for someone you love 💛",
    "Ameen! Let's do it together ✨",
    "Don't forget your family in dua 🌙",
    "Welcome, habibi! 🌸",
    "Bismillah, let's begin 🌙",
    "Ahlan wa sahlan! ☪️",
]


def next_greeting() -> None:
    st.session_state.greet = (st.session_state.get("greet", 0) + 1) % len(GREETINGS)


# ---------- Sign-in page ----------


def login_page() -> None:
    greet = st.session_state.get("greet", 0)
    st.markdown(
        f"<div class='dw-hero'>"
        f"{character_html('hijabi', 'wave', GREETINGS[greet])}"
        f"{character_html('boy', 'wave', GREETINGS[(greet + 1) % len(GREETINGS)])}</div>",
        unsafe_allow_html=True,
    )
    st.button("Say salam 👋", on_click=next_greeting, help="Click to hear another greeting")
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


# ---------- Home ----------


def home_page() -> None:
    user = current_user()
    first_name = user["name"].split()[0]
    circles = db.circles_for_user(conn, user["id"])
    unread = db.unread_count(conn, user["id"])

    st.markdown(
        f"<div class='dw-hero'>"
        f"{character_html('hijabi', 'wave', f'Assalamu alaikum, {html.escape(first_name)}!')}"
        f"{character_html('boy', 'happy', 'Let’s make dua 🤲')}</div>",
        unsafe_allow_html=True,
    )
    st.title("☪️ Dua Wall")
    if unread:
        st.markdown(f"<span class='dw-tag'>🔔 {unread} new notification{'s' if unread != 1 else ''}</span>", unsafe_allow_html=True)

    st.subheader("Your circles")
    if circles:
        cols = st.columns(2)
        for i, circle in enumerate(circles):
            count = len(db.members_of(conn, circle["id"]))
            with cols[i % 2], st.container(border=True):
                st.markdown(f"**{html.escape(circle['name'])}**")
                st.caption(f"{count} members · {db.post_count(conn, circle['id'])} duas")
                if st.button("Open circle", key=f"open-{circle['id']}"):
                    st.session_state.circle_id = circle["id"]
                    st.switch_page(CIRCLE)
    else:
        left, right = st.columns([1, 2])
        with left:
            mascot("hijabi", "dua", "Create a circle, habibi!", "sm")
        with right:
            st.info("No circles yet. Create one for your family, or join with a code.")

    left, right = st.columns(2)
    with left, st.form("create-circle", clear_on_submit=True):
        st.markdown("**✨ Create a circle**")
        circle_name = st.text_input("Circle name", placeholder="e.g. Hamadneh family")
        if st.form_submit_button("Create"):
            try:
                circle = db.create_circle(conn, user["id"], circle_name)
                st.session_state.circle_id = circle["id"]
                st.switch_page(CIRCLE)
            except db.DuaError as err:
                st.error(str(err))
    with right, st.form("join-circle", clear_on_submit=True):
        st.markdown("**🤝 Join with a code**")
        code = st.text_input("Invite code", placeholder="6 characters")
        if st.form_submit_button("Join"):
            try:
                circle = db.join_circle(conn, user["id"], code)
                st.session_state.circle_id = circle["id"]
                st.switch_page(CIRCLE)
            except db.DuaError as err:
                st.error(str(err))


# ---------- Circle ----------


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


def circle_page() -> None:
    user = current_user()
    circles = db.circles_for_user(conn, user["id"])
    if not circles:
        mascot("boy", "wave", "Join or create a circle first!", "sm")
        st.info("You're not in a circle yet. Create one or join with a code on the Home page.")
        return

    ids = [c["id"] for c in circles]
    current = st.session_state.get("circle_id")
    if current not in ids:
        current = ids[0]
        st.session_state.circle_id = current
    if len(ids) > 1:
        picked = st.selectbox(
            "Circle",
            ids,
            index=ids.index(current),
            format_func=lambda cid: next(c["name"] for c in circles if c["id"] == cid),
            key="circle-picker",
        )
        if picked != current:
            st.session_state.circle_id = picked
            st.rerun()
    circle_view(st.session_state.circle_id)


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

    flash_message()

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
        mascot("boy", "cheer" if cheering else "dua", "Ameen!" if cheering else "Dua of the day", "sm")
    with right:
        st.markdown("**🌙 Dua of the day**")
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
        st.markdown("**🤲 Make dua**")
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
        mascot("hijabi", "dua", "Be the first to make dua!", "sm")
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


# ---------- Notifications ----------


def notifications_page() -> None:
    user = current_user()
    items = db.notifications_for(conn, user["id"])
    mascot("boy", "wave", "Your duas, delivered 💌" if items else "Nothing yet", "sm")
    st.title("Notifications")
    if not items:
        st.caption("When someone makes dua for you, it shows up here.")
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


# ---------- Account ----------


def account_page() -> None:
    user = current_user()
    mascot("hijabi", "happy", f"Hi, {html.escape(user['name'].split()[0])}!", "sm")
    st.title("Account")
    circles = db.circles_for_user(conn, user["id"])
    st.write(f"Signed in as **{html.escape(user['name'])}**. You're in {len(circles)} circle{'s' if len(circles) != 1 else ''}.")
    if st.button("Sign out", type="primary"):
        sign_out()
        st.rerun()

    st.divider()
    st.subheader("Delete account")
    st.caption("Circles you own go to another member. Circles you're alone in are deleted.")
    confirm = st.checkbox("I understand this cannot be undone")
    if st.button("Delete my account", disabled=not confirm):
        db.delete_account(conn, user["id"])
        sign_out()
        st.rerun()


# ---------- Navigation ----------

LOGIN = st.Page(login_page, title="Sign in", icon="🌙", url_path="sign-in", default=True)
HOME = st.Page(home_page, title="Home", icon="🕌", url_path="home", default=True)
CIRCLE = st.Page(circle_page, title="Circle", icon="🤲", url_path="circle")
NOTIFICATIONS = st.Page(notifications_page, title="Notifications", icon="🔔", url_path="notifications")
ACCOUNT = st.Page(account_page, title="Account", icon="🌸", url_path="account")

if current_user() is None:
    st.navigation([LOGIN], position="hidden").run()
else:
    with st.sidebar:
        user = current_user()
        st.markdown(f"**{html.escape(user['name'])}**")
        unread = db.unread_count(conn, user["id"])
        if unread:
            st.caption(f"🔔 {unread} new notification{'s' if unread != 1 else ''}")
    st.navigation([HOME, CIRCLE, NOTIFICATIONS, ACCOUNT]).run()
