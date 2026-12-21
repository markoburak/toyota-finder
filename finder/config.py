from __future__ import annotations

from pathlib import Path

import yaml

from .models import Config, Model


def load_config(path: str | Path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    c = Config()
    prov = raw.get("province", c.province)
    if prov is True:          # YAML reads a bare ON as boolean true
        prov = "ON"
    c.province = str(prov).upper()
    home = raw.get("home") or {}
    c.home_label = home.get("label", c.home_label)
    c.home_lat = float(home.get("lat", c.home_lat))
    c.home_lon = float(home.get("lon", c.home_lon))
    c.max_distance_km = float(raw.get("max_distance_km", c.max_distance_km) or 0)
    c.distance_cost_per_10km = float(raw.get("distance_cost_per_10km", c.distance_cost_per_10km) or 0)
    price = raw.get("price") or {}
    c.price_min = float(price.get("min", c.price_min) or 0)
    c.price_max = float(price.get("max", c.price_max) or 0)
    years = raw.get("years") or {}
    c.year_min = int(years.get("min", c.year_min))
    c.year_max = int(years.get("max", c.year_max))
    c.max_km = float(raw.get("max_km", c.max_km) or 0)
    if raw.get("models"):
        c.models = [
            Model(str(m["name"]), [str(s).upper() for s in m["series"]])
            for m in raw["models"]
        ]
    safety = raw.get("safety") or {}
    c.require_blind_spot = bool(safety.get("require_blind_spot", c.require_blind_spot))
    c.require_road_sign_assist = bool(
        safety.get("require_road_sign_assist", c.require_road_sign_assist))
    f = raw.get("filters") or {}
    c.powertrain = str(f.get("powertrain", c.powertrain)).lower()
    drive = str(f.get("drive", c.drive))
    c.drive = "any" if drive.lower() == "any" else drive.upper()
    c.only_off_lease = bool(f.get("only_off_lease", c.only_off_lease))
    c.only_one_owner = bool(f.get("only_one_owner", c.only_one_owner))
    c.only_real_photos = bool(f.get("only_real_photos", c.only_real_photos))
    c.hide_ex_rental = bool(f.get("hide_ex_rental", c.hide_ex_rental))
    c.dealer = str(f.get("dealer") or "").strip()
    c.sort = str(raw.get("sort", c.sort))
    c.top_n = int(raw.get("top_n", c.top_n))
    c.more_n = int(raw.get("more_n", c.more_n))
    c.email_enabled = bool((raw.get("email") or {}).get("enabled", c.email_enabled))
    if c.year_min > c.year_max:
        raise ValueError("years.min is greater than years.max in config.yaml")
    return c
