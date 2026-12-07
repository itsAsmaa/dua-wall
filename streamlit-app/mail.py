"""Sends sign-up codes through Brevo (https://www.brevo.com).

Configure with Streamlit secrets (on Streamlit Cloud) or environment variables:
  BREVO_API_KEY         your Brevo API key (required to send real email)
  BREVO_SENDER_EMAIL    the sender address; it must be verified in Brevo first
  BREVO_SENDER_NAME     optional display name, defaults to "Dua Wall"
  DUA_DEV_SHOW_CODES=1  local testing only: shows the code on screen instead of emailing it
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
DEFAULT_SENDER_NAME = "Dua Wall"


class MailError(Exception):
    """A user-facing error when the code can't be sent."""


def _setting(name: str, default: str = "") -> str:
    """Read a setting from Streamlit secrets (on Streamlit Cloud) or the environment."""
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return os.environ.get(name, default).strip()


def dev_codes_enabled() -> bool:
    return os.environ.get("DUA_DEV_SHOW_CODES") == "1"


def send_code(to: str, code: str) -> bool:
    """Email a sign-up code. Returns True if sent, False if shown on screen in dev mode."""
    api_key = _setting("BREVO_API_KEY")
    sender_email = _setting("BREVO_SENDER_EMAIL")
    if not api_key or not sender_email:
        if dev_codes_enabled():
            return False
        raise MailError("Email sign-up is not set up yet. Please try again later.")

    payload = {
        "sender": {"name": _setting("BREVO_SENDER_NAME", DEFAULT_SENDER_NAME), "email": sender_email},
        "to": [{"email": to}],
        "subject": "Your Dua Wall sign-up code",
        "textContent": (
            f"Your Dua Wall code is {code}.\n\n"
            "It expires in 10 minutes. If you did not ask for this, you can ignore this email."
        ),
    }
    request = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "content-type": "application/json",
            "accept": "application/json",
            "User-Agent": "dua-wall/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except urllib.error.HTTPError as err:
        raise MailError(f"The code could not be emailed (error {err.code}). Check the Brevo setup.") from err
    except urllib.error.URLError as err:
        raise MailError("The code could not be emailed. Check your internet connection.") from err
    return True
