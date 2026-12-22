"""Phone push via ntfy (https://ntfy.sh). Needs only a topic name in the NTFY_TOPIC secret."""
from __future__ import annotations

import os

import requests

from .render import Section

SERVER = "https://ntfy.sh"
MAX_LINES = 3  # per model and kind


def _line(c) -> str:
    return f"{c.title}, ${c.price:,.0f}, {c.km:,.0f} km, {c.city}"


def build_message(sections: list[Section]) -> tuple[str, str]:
    """(title, body): what is new or cheaper, or a short "nothing new" note."""
    new_total = drop_total = 0
    parts = []
    for s in sections:
        cars = s.top + s.more
        new = [c for c in cars if c.is_new]
        drops = [c for c in cars if c.price_drop]
        if not new and not drops:
            continue
        new_total += len(new)
        drop_total += len(drops)
        head = ", ".join(x for x in [f"{len(new)} new" if new else "",
                                     f"{len(drops)} price drop{'s' * (len(drops) > 1)}" if drops else ""] if x)
        lines = [f"{s.name}: {head}"]
        lines += [f"• New: {_line(c)}" for c in new[:MAX_LINES]]
        lines += [f"• ↓ ${c.price_drop:,.0f}: {_line(c)}" for c in drops[:MAX_LINES]]
        if len(new) > MAX_LINES or len(drops) > MAX_LINES:
            lines.append("• more on the page")
        parts.append("\n".join(lines))
    if not parts:
        total = sum(s.total for s in sections)
        return ("Toyota finder: nothing new",
                f"Checked. {total} car{'s' * (total != 1)} match{'es' * (total == 1)} your search; "
                "nothing new or cheaper since the last check.")
    bits = [f"{new_total} new" if new_total else "",
            f"{drop_total} price drop{'s' * (drop_total > 1)}" if drop_total else ""]
    return "Toyota finder: " + ", ".join(b for b in bits if b), "\n\n".join(parts)


def send_push(sections: list[Section], page: str) -> str:
    """Never raises; returns a status line for the log."""
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic:
        return "Push skipped: NTFY_TOPIC secret not set."
    title, body = build_message(sections)
    try:
        r = requests.post(SERVER, json={"topic": topic, "title": title, "message": body,
                                        "click": page, "tags": ["red_car"]}, timeout=30)
        return "Push sent." if r.ok else f"Push failed: HTTP {r.status_code}"
    except requests.RequestException as e:
        return f"Push failed: {e}"
