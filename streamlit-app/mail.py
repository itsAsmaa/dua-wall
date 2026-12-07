"""Sends sign-up codes through Resend (https://resend.com).

Configure with environment variables (or Streamlit secrets):
  RESEND_API_KEY   your Resend API key (required to send real email)
  RESEND_FROM      sender, e.g. "Dua Wall <onboarding@resend.dev>" (optional)
  DUA_DEV_SHOW_CODES=1  local testing only: shows the code on screen instead of emailing it
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

RESEND_URL = "https://api.resend.com/emails"
DEFAULT_FROM = "Dua Wall <onboarding@resend.dev>"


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
    key = _setting("RESEND_API_KEY")
    if not key:
        if dev_codes_enabled():
            return False
        raise MailError("Email sign-up is not set up yet. Please try again later.")

    payload = {
        "from": _setting("RESEND_FROM", DEFAULT_FROM),
        "to": [to],
        "subject": "Your Dua Wall sign-up code",
        "text": (
            f"Your Dua Wall code is {code}.\n\n"
            "It expires in 10 minutes. If you did not ask for this, you can ignore this email."
        ),
    }
    request = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            # Some API gateways block requests without a clear User-Agent.
            "User-Agent": "dua-wall/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except urllib.error.HTTPError as err:
        raise MailError(f"The code could not be emailed (error {err.code}). Check the Resend setup.") from err
    except urllib.error.URLError as err:
        raise MailError("The code could not be emailed. Check your internet connection.") from err
    return True
