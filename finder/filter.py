"""Config filters, distance and the blind-spot / Road Sign Assist rules."""
from __future__ import annotations

import math
import re

from .models import Car, Config

RAV4_SERIES = {"RAV", "RAH", "RAP"}
CAMRY_SERIES = {"CAM", "CAH"}
ASK_BSM = "Ask dealer about blind spot"
CHECK_SAFETY = "Check safety features with dealer"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def passes_basic(car: Car, cfg: Config) -> bool:
    """Model, year, price, km and distance. Sets car.distance_km and model_name."""
    model = cfg.model_for_series(car.series)
    if model is None:
        return False
    car.model_name = model.name
    if not (cfg.year_min <= car.year <= cfg.year_max):
        return False
    if cfg.price_min and car.price < cfg.price_min:
        return False
    if cfg.price_max and car.price > cfg.price_max:
        return False
    if cfg.max_km and car.km > cfg.max_km:
        return False
    if car.lat is not None and car.lon is not None:
        car.distance_km = haversine_km(cfg.home_lat, cfg.home_lon, car.lat, car.lon)
    if cfg.max_distance_km:
        if car.distance_km is None or car.distance_km > cfg.max_distance_km:
            return False
    return True


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def _has_bsm(text: str) -> bool:
    return "blind spot" in text or "blind-spot" in text or "bsm" in _words(text)


def _has_rsa(text: str) -> bool:
    return "road sign assist" in text or "rsa" in _words(text)


def safety_status(car: Car) -> tuple[bool, bool, str]:
    """(blind spot ok, Road Sign Assist ok, warning). Feature list first, then model-year rules."""
    text = car.features_text + " " + car.dealer_text.lower()
    bsm, rsa = _has_bsm(text), _has_rsa(text)

    if car.series in RAV4_SERIES:
        # 2019+ (5th gen, TSS 2.0): Road Sign Assist + blind spot standard in Canada.
        if car.year >= 2019:
            return True, True, ""
        return bsm, rsa, ""

    if car.series in CAMRY_SERIES:
        # 2018-2020 Camry: TSS-P, no Road Sign Assist.
        rsa_ok = rsa or car.year >= 2021
        if bsm:
            return True, rsa_ok, ""
        words = _words(car.description)
        base_trim = bool(words & {"le", "se"}) and not (words & {"xle", "xse", "trd", "upgrade"})
        # Higher trims have blind spot standard; LE/SE: keep but flag.
        return True, rsa_ok, (ASK_BSM if base_trim else "")

    # Any other model: trust the feature list; without one, keep and flag.
    if not car.detail_ok or not car.features_text:
        return True, True, CHECK_SAFETY
    return bsm, rsa, ""


def apply_safety(car: Car) -> None:
    car.bsm_ok, car.rsa_ok, car.safety_warn = safety_status(car)


def safety_check(car: Car, cfg: Config) -> tuple[bool, str | None]:
    """(keep, warning badge) under the config's requirements."""
    bsm, rsa, warn = safety_status(car)
    if cfg.require_blind_spot and not bsm:
        return False, None
    if cfg.require_road_sign_assist and not rsa:
        return False, None
    shows_warn = warn and (cfg.require_blind_spot or cfg.require_road_sign_assist)
    return True, (warn if shows_warn else None)


def passes_extra(car: Car, cfg: Config) -> bool:
    """Powertrain, drive and badge filters (needs badges already set)."""
    pt = cfg.powertrain
    if pt == "gas" and car.powertrain != "gas":
        return False
    if pt == "hybrid" and car.powertrain not in ("hev", "phev"):
        return False
    if pt in ("phev", "bev") and car.powertrain != pt:
        return False
    if cfg.drive != "any" and car.drivetrain.upper() != cfg.drive:
        return False
    if cfg.only_off_lease and "Off-lease" not in car.badges:
        return False
    if cfg.only_one_owner and "1 owner" not in car.badges:
        return False
    if cfg.only_real_photos and not car.photo_is_real:
        return False
    if cfg.dealer and car.dealer.lower() != cfg.dealer.lower():
        return False
    if cfg.hide_ex_rental and "Ex-rental" in car.badges:
        return False
    return True
