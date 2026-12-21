"""Run the whole check:  python -m finder.main [--config config.yaml] [--no-email]"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import fetch as fetch_mod
from .config import load_config
from .filter import passes_basic, safety_check
from .labels import apply_history, text_badges
from .mailer import send_email
from .models import Car, Config
from .render import Meta, Section, render_email, render_page
from .score import score_model

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "state.json"
SNAPSHOT = ROOT / "data" / "last_results.json"
SITE = ROOT / "site" / "index.html"


def _now() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Toronto"))
    except Exception:
        return datetime.now(timezone.utc)


def page_url() -> str:
    if os.environ.get("PAGE_URL"):
        return os.environ["PAGE_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return ""


def build_meta(cfg: Config, sections: list[Section]) -> Meta:
    now = _now()
    cars = [c for s in sections for c in s.top + s.more]
    safety = []
    if cfg.require_blind_spot:
        safety.append("blind spot monitor")
    if cfg.require_road_sign_assist:
        safety.append("Road Sign Assist")
    return Meta(
        updated=now.strftime("%a %b %-d, %-I:%M %p") if os.name != "nt" else now.strftime("%a %b %d, %I:%M %p"),
        province=cfg.province,
        years=f"{cfg.year_min}–{cfg.year_max}",
        price=f"${cfg.price_min:,.0f}–${cfg.price_max:,.0f}",
        where=(f"within {cfg.max_distance_km:.0f} km of {cfg.home_label}" if cfg.max_distance_km
               else f"anywhere in {cfg.province}, closer to {cfg.home_label} ranked higher"),
        km=f"under {cfg.max_km:,.0f} km" if cfg.max_km else "",
        safety=("With " + " and ".join(safety)) if safety else "",
        total=sum(s.total for s in sections),
        new_count=sum(c.is_new for c in cars),
        drop_count=sum(bool(c.price_drop) for c in cars),
    )


def collect(cfg: Config, state: dict, today: str, log=print) -> list[Section]:
    raw = fetch_mod.fetch_search(cfg.province)
    log(f"{len(raw)} certified listings in {cfg.province}")
    all_cars = [c for c in (fetch_mod.to_car(r) for r in raw) if c]
    by_vin = {r["vin"]: r for r in raw}

    candidates = [c for c in all_cars if passes_basic(c, cfg)]
    log(f"{len(candidates)} pass model/year/price/km/distance; reading their detail pages")
    kept: list[Car] = []
    for c in candidates:
        detail = fetch_mod.fetch_detail(c.vin)
        full = fetch_mod.to_car(by_vin[c.vin], detail) or c
        full.distance_km, full.model_name = c.distance_km, c.model_name
        ok, warn = safety_check(full, cfg)
        if not ok:
            continue
        full.badges = text_badges(full.dealer_text)
        if warn:
            full.warn_badges.append(warn)
        kept.append(full)
    log(f"{len(kept)} have the required safety features")

    new_state = apply_history(kept, state, today)
    state.clear()
    state.update(new_state)

    sections = []
    for m in cfg.models:
        cars = [c for c in kept if c.model_name == m.name]
        # Fair price learned from every listing of this model in the province,
        # limited to nearby model years so new cars don't skew it.
        train = [c for c in all_cars if c.series in m.series
                 and cfg.year_min - 2 <= c.year <= cfg.year_max + 2]
        score_model(cars, train, cfg.year_min, cfg.distance_cost_per_10km)
        cars.sort(key=lambda c: c.score, reverse=True)
        sections.append(Section(m.name, len(cars), cars[:cfg.top_n],
                                cars[cfg.top_n:cfg.top_n + cfg.more_n]))
    return sections


def _load_snapshot() -> tuple[list[Section], str]:
    if not SNAPSHOT.exists():
        return [], ""
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    secs = [Section(s["name"], s["total"], [Car(**c) for c in s["top"]], [Car(**c) for c in s["more"]])
            for s in data["sections"]]
    return secs, data.get("updated", "")


def run(config_path: Path, send: bool = True, log=print) -> int:
    cfg = load_config(config_path)
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    today = _now().date().isoformat()
    error = ""
    try:
        sections = collect(cfg, state, today, log)
    except Exception as e:  # site down, blocked, layout changed
        error = str(e) or e.__class__.__name__
        log(f"FAILED: {error}")
        sections, last_good = _load_snapshot()

    meta = build_meta(cfg, sections)
    if error:
        meta.error, meta.last_good = error, last_good
    else:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
        SNAPSHOT.write_text(json.dumps({"updated": meta.updated,
                                        "sections": [asdict(s) for s in sections]}, indent=1),
                            encoding="utf-8")
    SITE.parent.mkdir(parents=True, exist_ok=True)
    SITE.write_text(render_page(sections, meta), encoding="utf-8")
    log(f"Page written: {SITE} ({meta.total} matches, {meta.new_count} new, {meta.drop_count} price drops)")

    if send and cfg.email_enabled:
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
