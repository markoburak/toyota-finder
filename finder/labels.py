"""Badges from the dealer's description, and NEW / price-drop from history."""
from __future__ import annotations

import re

from .models import Car

OFF_LEASE = "Off-lease"
ONE_OWNER = "1 owner"
EX_RENTAL = "Ex-rental"

# Wording about lease *financing*, removed before looking for off-lease.
_FINANCE = re.compile(
    r"(financ\w*\s*(?:or|/|&|and)\s*leas\w*|leas\w*\s*(?:or|/|&|and)\s*financ\w*"
    r"|leas\w*\s+(?:rate|rates|payment|payments|promo|fee|fees|price|pricing|option|options|offer|offers|term|terms))",
    re.I)
_OFF_LEASE = re.compile(
    r"\b(off[\s-]?lease|lease[\s-]?return(?:ed)?|returned\s+(?:from|off)\s+(?:a\s+)?lease"
    r"|came\s+off\s+(?:a\s+|of\s+)?lease|previously\s+leased|ex[\s-]lease|lease\s+turn[\s-]?in)\b", re.I)
_ONE_OWNER = re.compile(r"\b(?:1|one)[\s-]owner\b", re.I)
_RENTAL = re.compile(r"\b(?:previous|daily|ex|former)[\s-]?rental\b|\brental\s+(?:unit|vehicle|car)\b", re.I)


def text_badges(text: str) -> list[str]:
    if not text:
        return []
    out = []
    if _OFF_LEASE.search(_FINANCE.sub(" ", text)):
        out.append(OFF_LEASE)
    if _ONE_OWNER.search(text):
        out.append(ONE_OWNER)
    if _RENTAL.search(text):
        out.append(EX_RENTAL)
    return out


PRUNE_DAYS = 14
MIN_DROP = 100


def apply_history(cars: list[Car], state: dict, today: str) -> dict:
    """Mark is_new / price_drop on cars; return the updated state.

    state = {vin: {"price": float, "first_seen": "YYYY-MM-DD", "last_seen": ...}}
    With an empty state (first run) nothing is marked NEW.
    """
    from datetime import date

    first_run = not state
    new_state = {}
    for c in cars:
        old = state.get(c.vin)
        if old is None:
            c.is_new = not first_run
            new_state[c.vin] = {"price": c.price, "first_seen": today, "last_seen": today}
            continue
        if old.get("price") and old["price"] - c.price >= MIN_DROP:
            c.price_drop = old["price"] - c.price
        new_state[c.vin] = {"price": c.price, "first_seen": old.get("first_seen", today),
                            "last_seen": today}
    t = date.fromisoformat(today)
    for vin, old in state.items():
        if vin in new_state:
            continue
        seen = date.fromisoformat(old.get("last_seen", today))
        if (t - seen).days <= PRUNE_DAYS:
            new_state[vin] = old
    return new_state
