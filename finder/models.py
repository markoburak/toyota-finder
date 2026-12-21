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
    drivetrain: str             # AWD / FWD / "" (unknown)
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
