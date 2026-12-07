"""Original, family-friendly character illustrations as inline SVG."""

from __future__ import annotations

import html
import itertools

_ids = itertools.count(1)


def character_html(kind: str = "hijabi", mood: str = "happy", bubble: str = "", size: str = "") -> str:
    """Return HTML for a character. kind: 'hijabi' or 'boy'. mood: happy, wave, dua, cheer."""
    uid = f"c{next(_ids)}"
    skin = f"{uid}-skin"
    is_hijabi = kind == "hijabi"
    shirt = "#6c9bd2" if is_hijabi else "#7ab87a"
    raised = mood in ("dua", "cheer")
    arm_l = "M36 100 Q22 78 40 56" if raised else "M36 102 Q22 116 28 128"
    if raised:
        arm_r = "M84 100 Q98 78 80 56"
    elif mood == "wave":
        arm_r = "M84 102 Q106 84 100 64"
    else:
        arm_r = "M84 102 Q98 116 92 128"

    if is_hijabi:
        head = f"""
        <path d="M24 76 Q22 22 60 20 Q98 22 96 76 L96 106 Q60 120 24 106 Z" fill="#8fc7a8"/>
        <ellipse cx="60" cy="60" rx="21" ry="23" fill="url(#{skin})"/>
        <path d="M40 52 Q44 36 60 36 Q76 36 80 52" fill="none" stroke="#6fa98a" stroke-width="2"/>"""
        body = f'<path d="M30 146 Q28 96 60 92 Q92 96 90 146 Z" fill="{shirt}"/>'
        label = "Hijabi character"
    else:
        head = f"""
        <ellipse cx="60" cy="60" rx="20" ry="22" fill="url(#{skin})"/>
        <path d="M40 46 Q40 30 60 30 Q80 30 80 46 Q74 38 60 38 Q46 38 40 46 Z" fill="#3a2a2a"/>
        <path d="M42 40 Q60 24 78 40 L78 44 Q60 38 42 44 Z" fill="#ffffff" stroke="#d8d2c4" stroke-width="1"/>"""
        body = f'<path d="M32 146 Q30 98 60 94 Q90 98 88 146 Z" fill="{shirt}"/>'
        label = "Boy character"

    eyes = """
      <circle cx="52" cy="62" r="2.6" fill="#3a2a2a"/>
      <circle cx="68" cy="62" r="2.6" fill="#3a2a2a"/>
      <circle cx="45" cy="72" r="4" fill="#f4a0a0" opacity="0.6"/>
      <circle cx="75" cy="72" r="4" fill="#f4a0a0" opacity="0.6"/>
      <path d="M53 72 Q60 79 67 72" stroke="#7a3b3b" stroke-width="2.2" fill="none" stroke-linecap="round"/>"""

    svg = f"""
    <svg viewBox="0 0 120 150" width="120" role="img" aria-label="{label}">
      <defs>
        <radialGradient id="{skin}" cx="40%" cy="35%" r="70%">
          <stop offset="0" stop-color="#ffe3c8"/>
          <stop offset="1" stop-color="#e2ad86"/>
        </radialGradient>
      </defs>
      <ellipse cx="60" cy="147" rx="34" ry="5" fill="#000" opacity="0.12"/>
      <path d="{arm_l}" stroke="{shirt}" stroke-width="11" fill="none" stroke-linecap="round"/>
      <path d="{arm_r}" stroke="{shirt}" stroke-width="11" fill="none" stroke-linecap="round"/>
      {body}
      {head}
      {eyes}
    </svg>"""

    bubble_html = f'<div class="dw-bubble">{html.escape(bubble)}</div>' if bubble else ""
    size_class = f" dw-{size}" if size else ""
    markup = f'<div class="dw-char {mood}{size_class}">{svg}{bubble_html}</div>'
    # One line with no indentation, so Markdown doesn't show it as a code block.
    return "".join(line.strip() for line in markup.splitlines())
