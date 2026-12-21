"""Deal score: how far below a fair price the car is, nudged by km, year, distance.

Fair price = least-squares fit over all of the province's listings of the same
model (series), on year, km, hybrid, AWD and trim tier.  Too few listings → a
simple fallback formula.
"""
from __future__ import annotations

import re
import statistics

from .models import Car

MIN_FIT = 25            # listings needed for the fair-price fit
W_KM = 0.5              # points per 10,000 km below the model's median
W_YEAR = 0.5            # points per year newer than the median
DIST_COST_PER_10KM = 200  # default: each 10 km away ranks like $200 more on the price
FALLBACK_PER_KM = 0.08  # $ value of each km in the fallback ranking
FALLBACK_PER_YEAR = 1500

TIER2 = {"limited", "platinum", "xse", "trail", "trd", "woodland", "adventure", "nightshade"}
TIER1 = {"xle", "se"}


def trim_tier(description: str) -> int:
    w = set(re.findall(r"[a-z]+", description.lower()))
    if w & TIER2:
        return 2
    if w & TIER1:
        return 1
    return 0


def _row(c: Car) -> list[float]:
    age = 2030 - c.year   # centred-ish so the square term stays well-conditioned
    return [1.0, float(age), float(age * age) / 10, c.km / 10000, float(c.hybrid),
            float(c.drivetrain in ("AWD", "4WD")), float(trim_tier(c.description))]


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        if abs(m[col][col]) < 1e-12:
            continue
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] if abs(m[i][i]) > 1e-12 else 0.0 for i in range(n)]


def fit_fair_price(train: list[Car]):
    """Return f(car) -> fair price, or None when there's too little data."""
    if len(train) < MIN_FIT:
        return None
    x = [_row(c) for c in train]
    y = [c.price for c in train]
    k = len(x[0])
    xtx = [[sum(r[i] * r[j] for r in x) + (1e-6 if i == j else 0) for j in range(k)] for i in range(k)]
    xty = [sum(r[i] * yy for r, yy in zip(x, y)) for i in range(k)]
    beta = _solve(xtx, xty)
    return lambda c: sum(b * v for b, v in zip(beta, _row(c)))


def _money(v: float) -> str:
    return f"${abs(round(v / 100) * 100):,.0f}"


def set_deals(cars: list[Car], train: list[Car]) -> None:
    """car.deal = fair price − price, fitted on `train`; None when too little data."""
    fair = fit_fair_price(train)
    for c in cars:
        c.deal = (fair(c) - c.price) if fair else None


def set_all_deals(all_cars: list[Car]) -> None:
    """Fit one fair-price model per family (RAV4 = RAV4 + Hybrid + Plug-in)."""
    fams: dict[str, list[Car]] = {}
    for c in all_cars:
        fams.setdefault(c.family or c.series, []).append(c)
    for group in fams.values():
        set_deals(group, group)


FAIR_BAND = 1000  # gaps smaller than this are within the estimate's error


def deal_text(deal: float | None) -> str:
    if deal is None:
        return "Ranked on price, km and year (few listings to compare)"
    if deal >= FAIR_BAND:
        return f"≈ {_money(deal)} below similar cars"
    if deal <= -FAIR_BAND:
        return f"≈ {_money(deal)} above similar cars"
    return "About fair price for similar cars"


def score_cars(cars: list[Car], year_min: int,
               dist_cost_per_10km: float = DIST_COST_PER_10KM) -> None:
    """Set score and deal_text from car.deal (higher score = better).

    Score units are thousands of dollars, so distance costs dist_cost/1000 per 10 km.
    The page's JavaScript mirrors this formula; keep the two in step.
    """
    if not cars:
        return
    med_km = statistics.median(c.km for c in cars) / 10000
    med_year = statistics.median(c.year for c in cars)
    for c in cars:
        dist_pen = dist_cost_per_10km / 1000 * ((c.distance_km or 0) / 10)
        if c.deal is not None:
            c.score = c.deal / 1000 - W_KM * (c.km / 10000 - med_km) + W_YEAR * (c.year - med_year) - dist_pen
        else:
            value = c.price + FALLBACK_PER_KM * c.km - FALLBACK_PER_YEAR * (c.year - year_min)
            c.score = -value / 1000 - dist_pen
        c.deal_text = deal_text(c.deal)


def score_model(cars: list[Car], train: list[Car], year_min: int,
                dist_cost_per_10km: float = DIST_COST_PER_10KM) -> None:
    set_deals(cars, train)
    score_cars(cars, year_min, dist_cost_per_10km)
