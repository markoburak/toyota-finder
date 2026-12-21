"""Remember what each car's detail page said, so a run only opens new listings.

Price, km and the main photo come from the search page every run; the cache
holds only the slow-changing detail facts. Entries are refreshed after
MAX_AGE_DAYS and dropped when the car leaves the inventory.
"""
from __future__ import annotations

import re
from datetime import date

from .models import Car

MAX_AGE_DAYS = 30
_SAFETY = re.compile(r"blind|road sign|\brsa\b|\bbsm\b", re.I)


def to_entry(car: Car, today: str) -> dict:
    # Keep only the feature lines the safety rules look at (the full list is large).
    feats = " | ".join(p for p in car.features_text.split(" | ") if _SAFETY.search(p))
    return {
        "fetched": today,
        "features": feats or ("-" if car.features_text else ""),
        "dealer_text": car.dealer_text[:4000],
        "photo": car.photo if car.photo_is_real else "",
        "photo_count": car.photo_count,
        "drivetrain": car.drivetrain,
        "carfax": car.carfax,
    }


def is_fresh(entry: dict | None, today: str) -> bool:
    if not entry:
        return False
    try:
        age = (date.fromisoformat(today) - date.fromisoformat(entry["fetched"])).days
    except (KeyError, ValueError):
        return False
    return age <= MAX_AGE_DAYS


def apply_entry(car: Car, entry: dict) -> None:
    """Fill a search-only Car with cached detail facts."""
    car.features_text = entry.get("features", "")
    car.dealer_text = entry.get("dealer_text", "")
    car.drivetrain = entry.get("drivetrain") or car.drivetrain
    car.carfax = car.carfax or entry.get("carfax", "")
    # Search page may already have a real photo; otherwise use the cached real one.
    if not car.photo_is_real and entry.get("photo"):
        car.photo, car.photo_is_real = entry["photo"], True
    if car.photo_is_real:
        car.photo_count = max(entry.get("photo_count", 0), 1)
    car.detail_ok = True
