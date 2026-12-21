from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Model:
    name: str
    series: list[str]


@dataclass
class Config:
    province: str = "ON"
    home_label: str = "Downtown Toronto (M5V 3L9)"
    home_lat: float = 43.6426
    home_lon: float = -79.3871
    max_distance_km: float = 0
    distance_cost_per_10km: float = 200
    price_min: float = 25000
    price_max: float = 35000
    year_min: int = 2018
    year_max: int = 2023
    max_km: float = 0
    models: list[Model] = field(default_factory=lambda: [
        Model("RAV4", ["RAV", "RAH"]),
        Model("Camry", ["CAM", "CAH"]),
    ])
    require_blind_spot: bool = True
    require_road_sign_assist: bool = True
    powertrain: str = "any"       # any | gas | hybrid (hev+phev) | phev | bev
    drive: str = "any"            # any | AWD | FWD
    only_off_lease: bool = False
    only_one_owner: bool = False
    only_real_photos: bool = False
    hide_ex_rental: bool = False
    dealer: str = ""                 # "" = any dealer; else exact dealer name
    sort: str = "best"            # best | price | km | newest | closest
    top_n: int = 5
    more_n: int = 20
    email_enabled: bool = True

    def model_for_series(self, series: str) -> Model | None:
        for m in self.models:
            if series in m.series:
                return m
        return None

    def all_series(self) -> set[str]:
        return {s for m in self.models for s in m.series}


@dataclass
class Car:
    vin: str
    series: str
    year: int
    description: str            # e.g. "RAV4 Hybrid XLE AWD"
    package: str                # e.g. "Standard Package"
    hybrid: bool
    drivetrain: str             # AWD / FWD / 4WD / "" (unknown)
    km: float
    price: float
    dealer: str
    city: str
    lat: float | None
    lon: float | None
    color: str = ""
    photo: str = ""
    photo_is_real: bool = False
    photo_count: int = 0
    url: str = ""
    carfax: str = ""
    features_text: str = ""     # feature list + specs, lower-case
    dealer_text: str = ""       # dealer description, HTML stripped
    detail_ok: bool = False
    powertrain: str = "gas"     # gas | hev | phev | bev
    series_name: str = ""       # Toyota's name for the series, e.g. "RAV4 Hybrid"
    family: str = ""            # series name without Hybrid / Plug-in, e.g. "RAV4"
    bsm_ok: bool = True         # blind spot monitor present (or assumed by rule)
    rsa_ok: bool = True         # Road Sign Assist present (or assumed by rule)
    safety_warn: str = ""       # shown when blind spot is required
    deal: float | None = None   # $ below fair price (negative = above); None = too few to compare
    distance_km: float | None = None
    model_name: str = ""
    badges: list[str] = field(default_factory=list)
    warn_badges: list[str] = field(default_factory=list)
    score: float = 0.0
    deal_text: str = ""
    is_new: bool = False
    price_drop: float = 0.0

    @property
    def title(self) -> str:
        return f"{self.year} {self.description}".strip()
