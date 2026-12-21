"""Read certified.toyota.ca. All data sits in JSON inside `data-model` attributes."""
from __future__ import annotations

import html as htmllib
import json
import re
import threading
import time
from html.parser import HTMLParser

import requests

from .models import Car

BASE = "https://certified.toyota.ca"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
MIN_INTERVAL = 0.25  # seconds between request starts, across all threads (≤ 4/sec)
WORKERS = 4          # detail pages read at the same time

_local = threading.local()
_lock = threading.Lock()
_next_slot = [0.0]


def _session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = _local.s = requests.Session()
        s.headers.update({"User-Agent": UA, "Accept-Language": "en-CA,en;q=0.9"})
    return s


def _wait_turn() -> None:
    """Global rate limit shared by all threads."""
    with _lock:
        now = time.monotonic()
        slot = max(now, _next_slot[0])
        _next_slot[0] = slot + MIN_INTERVAL
    if slot > now:
        time.sleep(slot - now)


class _ModelParser(HTMLParser):
    def __init__(self, key: str):
        super().__init__()
        self.key = key
        self.found: dict | None = None

    def handle_starttag(self, tag, attrs):
        if self.found is not None:
            return
        raw = dict(attrs).get("data-model")
        if not raw or self.key not in raw[:2000] and f'"{self.key}"' not in raw:
            return
        try:
            data = json.loads(raw)
        except ValueError:
            return
        if isinstance(data, dict) and self.key in data:
            self.found = data


def extract_model(page_html: str, key: str) -> dict | None:
    """Return the first data-model JSON object that has top-level `key`."""
    p = _ModelParser(key)
    p.feed(page_html)
    return p.found


def _get(url: str) -> str:
    for attempt in range(3):
        _wait_turn()
        try:
            r = _session().get(url, timeout=60)
            if r.status_code == 200:
                return r.text
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = str(e)
        time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"Could not load {url}: {err}")


def fetch_search(province: str) -> list[dict]:
    return fetch_search_full(province)[0]


def fetch_search_full(province: str) -> tuple[list[dict], dict[str, str]]:
    """(results, {series code: Toyota's series name})."""
    page = _get(f"{BASE}/en/search-results.{province}.html")
    model = extract_model(page, "results")
    if model is None:
        raise RuntimeError("Toyota search page had no results data (site layout changed?)")
    return model["results"], series_names(model)


def series_names(model: dict) -> dict[str, str]:
    names: dict[str, str] = {}
    for cat in (model.get("searchForm") or {}).get("categories") or []:
        for sub in cat.get("subCategories") or []:
            if sub.get("all") == "false" and sub.get("subCategoryId"):
                names.setdefault(sub["subCategoryId"], sub.get("name", sub["subCategoryId"]))
    return names


def family_of(series_name: str) -> str:
    """'RAV4 Plug-in Hybrid' -> 'RAV4', 'Camry Hybrid' -> 'Camry'."""
    return re.sub(r"\s+(Plug-in\s+)?Hybrid$", "", series_name.strip(), flags=re.I) or series_name


def fetch_detail(vin: str) -> dict | None:
    try:
        page = _get(details_url(vin))
    except RuntimeError:
        return None
    model = extract_model(page, "detail")
    return model["detail"] if model else None


def details_url(vin: str) -> str:
    return f"{BASE}/en/vehicle-details.{vin}.html"


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _flatten(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            out += _flatten(x)
    elif isinstance(obj, dict):
        for x in obj.values():
            out += _flatten(x)
    return out


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


def is_real_photo(url: str) -> bool:
    return bool(url) and "scene7.com" not in url and "/content/dam/" not in url


def to_car(r: dict, detail: dict | None = None, names: dict[str, str] | None = None) -> Car | None:
    """Normalize a search result (+ optional detail JSON). None if unusable."""
    price = _num(r.get("price"))
    year = _num(r.get("modelYear"))
    if not price or not year:
        return None
    d = detail or {}
    photos = [p for p in (d.get("photos") or []) if p]
    main = r.get("mainImageUrl") or (photos[0] if photos else "")
    real = [p for p in ([main] + photos) if is_real_photo(p)]
    photo = real[0] if real else (main or BASE + (r.get("fallbackImageUrl") or ""))
    desc = (r.get("modelDescription") or "").strip()
    drive = d.get("drivetrain") or ("AWD" if "AWD" in desc else "FWD" if "FWD" in desc else "")
    lat, lon = _num(r.get("latitudeCoordinates")), _num(r.get("longitudeCoordinates"))
    series = r.get("seriesCode", "")
    sname = (names or {}).get(series) or (r.get("tciSeriesDescription") or d.get("tciSeriesDescription") or series)
    pt = (r.get("powertrain") or "").lower() or ("hev" if r.get("hybrid") else "gas")
    return Car(
        powertrain=pt,
        series_name=sname,
        family=family_of(sname),
        vin=r["vin"],
        series=series,
        year=int(year),
        description=desc,
        package=(r.get("packageSuffixDescription") or "").strip(),
        hybrid=bool(r.get("hybrid")) or pt in ("hev", "phev"),
        drivetrain=drive,
        km=_num(r.get("odometer")) or 0.0,
        price=price,
        dealer=r.get("nameOfDealership", ""),
        city=r.get("city", ""),
        lat=lat,
        lon=lon,
        color=r.get("exteriorColor", ""),
        photo=photo,
        photo_is_real=bool(real),
        photo_count=len({p for p in real}),
        url=details_url(r["vin"]),
        carfax=r.get("carfaxReportLink") or d.get("carfaxReportLink") or "",
        features_text=" | ".join(_flatten(d.get("featureList")) + _flatten(d.get("specifications"))).lower(),
        dealer_text=strip_html(d.get("description", "")),
        detail_ok=detail is not None,
    )
