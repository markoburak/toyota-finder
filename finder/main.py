"""Run the whole check:  python -m finder.main [--config config.yaml] [--no-email]

Collects every certified car in the province, works out each car's facts
(safety, badges, deal vs. fair price, distance, NEW, price drop) and writes a
page that filters and ranks them in the browser. The default sections (from
config.yaml) are also computed here for the email.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from . import cache as cache_mod
from . import fetch as fetch_mod
from .config import load_config
from .filter import apply_safety, haversine_km, passes_basic, passes_extra, safety_check
from .labels import apply_history, text_badges
from .mailer import send_email
from .notify import send_push
from .models import Car, Config
from .render import Meta, Section, render_email, render_page
from .score import score_cars, set_all_deals

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "state.json"
SNAPSHOT = ROOT / "data" / "cars.json"
DETAILS = ROOT / "data" / "details.json"
SITE = ROOT / "site" / "index.html"

# Fields the page needs for each car (keeps the embedded data small).
CLIENT_FIELDS = ["vin", "series", "series_name", "family", "year", "description", "hybrid",
                 "powertrain", "drivetrain", "km", "price", "dealer", "city", "distance_km",
                 "color", "photo", "photo_is_real", "photo_count", "url", "carfax", "badges",
                 "bsm_ok", "rsa_ok", "safety_warn", "deal", "is_new", "price_drop"]


def _now() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Toronto"))
    except Exception:
        return datetime.now(timezone.utc)


def _fmt(now: datetime) -> str:
    return f"{now:%a %b} {now.day}, {now.hour % 12 or 12}:{now:%M} {'AM' if now.hour < 12 else 'PM'}"


def page_url() -> str:
    if os.environ.get("PAGE_URL"):
        return os.environ["PAGE_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return ""


def collect_all(cfg: Config, state: dict, today: str, log=print,
                cache: dict | None = None) -> tuple[list[Car], dict[str, str]]:
    """Every usable car in the province with all facts filled in.

    `cache` (vin -> detail facts) is read and updated in place: only cars that
    are new or whose entry is stale get their detail page opened.
    """
    cache = {} if cache is None else cache
    raw, names = fetch_mod.fetch_search_full(cfg.province)
    todo = [r for r in raw if not cache_mod.is_fresh(cache.get(r["vin"]), today)]
    log(f"{len(raw)} certified listings in {cfg.province}; "
        f"{len(todo)} new or stale detail pages to read ({fetch_mod.WORKERS} at a time)")
    with ThreadPoolExecutor(max_workers=fetch_mod.WORKERS) as pool:
        details = dict(zip((r["vin"] for r in todo),
                           pool.map(fetch_mod.fetch_detail, [r["vin"] for r in todo])))
    cars: list[Car] = []
    for r in raw:
        if r["vin"] in details:
            detail = details[r["vin"]]
            car = fetch_mod.to_car(r, detail, names)
            if car is not None and car.detail_ok:
                cache[r["vin"]] = cache_mod.to_entry(car, today)
        else:
            car = fetch_mod.to_car(r, None, names)
            if car is not None:
                cache_mod.apply_entry(car, cache[r["vin"]])
        if car is None:
            continue
        if car.lat is not None and car.lon is not None:
            car.distance_km = round(haversine_km(cfg.home_lat, cfg.home_lon, car.lat, car.lon), 1)
        apply_safety(car)
        car.badges = text_badges(car.dealer_text)
        cars.append(car)
    live = {r["vin"] for r in raw}
    for vin in [v for v in cache if v not in live]:
        del cache[vin]
    log(f"{len(cars)} usable listings, {sum(c.detail_ok for c in cars)} with detail facts")
    set_all_deals(cars)
    new_state = apply_history(cars, state, today)
    state.clear()
    state.update(new_state)
    return cars, names


def default_sections(cfg: Config, cars: list[Car]) -> list[Section]:
    """What config.yaml asks for: used by the email."""
    sections = []
    for m in cfg.models:
        picked = []
        for c in cars:
            if c.series not in m.series or not passes_basic(c, cfg) or not passes_extra(c, cfg):
                continue
            ok, warn = safety_check(c, cfg)
            if ok:
                c.warn_badges = [warn] if warn else []
                picked.append(c)
        score_cars(picked, cfg.year_min, cfg.distance_cost_per_10km)
        picked.sort(key=lambda c: c.score, reverse=True)
        sections.append(Section(m.name, len(picked), picked[:cfg.top_n],
                                picked[cfg.top_n:cfg.top_n + cfg.more_n]))
    return sections


def defaults_for_page(cfg: Config) -> dict:
    return {
        "series": [s for m in cfg.models for s in m.series],   # config order = section order
        "yearMin": cfg.year_min, "yearMax": cfg.year_max,
        "priceMin": cfg.price_min, "priceMax": cfg.price_max,
        "maxKm": cfg.max_km, "maxDistance": cfg.max_distance_km,
        "distanceCost": cfg.distance_cost_per_10km,
        "powertrain": cfg.powertrain, "drive": cfg.drive,
        "requireBsm": cfg.require_blind_spot, "requireRsa": cfg.require_road_sign_assist,
        "onlyOffLease": cfg.only_off_lease, "onlyOneOwner": cfg.only_one_owner,
        "onlyRealPhotos": cfg.only_real_photos, "hideExRental": cfg.hide_ex_rental, "dealer": cfg.dealer,
        "sort": cfg.sort, "topN": cfg.top_n, "moreN": cfg.more_n,
    }


def page_data(cfg: Config, cars: list[Car], names: dict, updated: str, error: str = "",
              last_good: str = "") -> dict:
    return {
        "updated": updated, "error": error, "lastGood": last_good,
        "repo": os.environ.get("GITHUB_REPOSITORY", ""),
        "province": cfg.province, "home": cfg.home_label,
        "homeLat": cfg.home_lat, "homeLon": cfg.home_lon, "emailEnabled": cfg.email_enabled,
        "names": names,
        "defaults": defaults_for_page(cfg),
        "cars": [{k: getattr(c, k) for k in CLIENT_FIELDS} for c in cars],
    }


def _load_snapshot() -> tuple[list[Car], dict, str]:
    if not SNAPSHOT.exists():
        return [], {}, ""
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Car)}
    cars = [Car(**{k: v for k, v in c.items() if k in known}) for c in data["cars"]]
    return cars, data.get("names", {}), data.get("updated", "")


def run(config_path: Path, send: bool = True, log=print) -> int:
    cfg = load_config(config_path)
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    now = _now()
    updated = _fmt(now)
    error, last_good = "", ""
    cache = json.loads(DETAILS.read_text(encoding="utf-8")) if DETAILS.exists() else {}
    try:
        cars, names = collect_all(cfg, state, now.date().isoformat(), log, cache)
    except Exception as e:  # site down, blocked, layout changed
        error = str(e) or e.__class__.__name__
        log(f"FAILED: {error}")
        cars, names, last_good = _load_snapshot()

    if not error:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
        DETAILS.write_text(json.dumps(cache, indent=0, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        SNAPSHOT.write_text(json.dumps({"updated": updated, "names": names,
                                        "cars": [asdict(c) for c in cars]}), encoding="utf-8")

    data = page_data(cfg, cars, names, updated, error, last_good)
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(render_page(data), encoding="utf-8")
    for f in (Path(__file__).parent / "static").iterdir():   # favicon, home-screen icon
        shutil.copy2(f, SITE.parent / f.name)

    sections = default_sections(cfg, cars)
    total = sum(s.total for s in sections)
    log(f"Page written: {SITE} ({len(cars)} cars in data; {total} match config.yaml)")

    if send and not error:
        log(send_push(sections, page_url()))
    if send and cfg.email_enabled:
        meta = Meta(updated=updated, province=cfg.province, years=f"{cfg.year_min}–{cfg.year_max}",
                    price=f"${cfg.price_min:,.0f}–${cfg.price_max:,.0f}",
                    where=f"near {cfg.home_label}", total=total, error=error, last_good=last_good,
                    new_count=sum(c.is_new for s in sections for c in s.top + s.more),
                    drop_count=sum(bool(c.price_drop) for s in sections for c in s.top + s.more))
        subject, html = render_email(sections, meta, page_url())
        log(send_email(subject, html))
    return 1 if error else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Toyota certified used-car finder")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--no-email", action="store_true")
    a = ap.parse_args(argv)
    return run(Path(a.config), send=not a.no_email)


if __name__ == "__main__":
    sys.exit(main())
