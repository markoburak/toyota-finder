from pathlib import Path
from finder.filter import safety_check, passes_basic, haversine_km, ASK_BSM
from finder.labels import text_badges, apply_history, OFF_LEASE, ONE_OWNER, EX_RENTAL
from finder.models import Car, Config
from finder.score import score_model, trim_tier


def car(**kw) -> Car:
    base = dict(vin="v1", series="RAH", year=2021, description="RAV4 Hybrid XLE AWD",
                package="", hybrid=True, drivetrain="AWD", km=50000, price=30000,
                dealer="D", city="Toronto", lat=43.65, lon=-79.38, detail_ok=True)
    base.update(kw)
    return Car(**base)


# --- basic filters -------------------------------------------------------

def test_basic_filters_and_distance():
    cfg = Config()
    assert passes_basic(c := car(), cfg) and c.model_name == "RAV4" and c.distance_km < 5
    assert not passes_basic(car(price=36000), cfg)
    assert not passes_basic(car(year=2024), cfg)
    assert passes_basic(car(lat=45.42, lon=-75.69), cfg)       # Ottawa: no hard limit by default
    assert not passes_basic(car(lat=45.42, lon=-75.69), Config(max_distance_km=50))
    assert not passes_basic(car(series="COR"), cfg)
    assert 340 < haversine_km(43.6426, -79.3871, 45.42, -75.69) < 360


# --- safety --------------------------------------------------------------

def test_rav4_2018_dropped_2019_kept():
    cfg = Config()
    assert safety_check(car(year=2018), cfg) == (False, None)
    assert safety_check(car(year=2019), cfg) == (True, None)


def test_camry_2020_dropped():
    assert safety_check(car(series="CAM", year=2020, description="Camry XSE"), Config())[0] is False


def test_rsa_switch_off_keeps_2020_camry():
    cfg = Config(require_road_sign_assist=False)
    assert safety_check(car(series="CAM", year=2020, description="Camry XSE"), cfg) == (True, None)


def test_extra_filters():
    from finder.filter import passes_extra
    assert passes_extra(car(powertrain="hev"), Config(powertrain="hybrid"))
    assert not passes_extra(car(powertrain="gas"), Config(powertrain="hybrid"))
    assert not passes_extra(car(drivetrain="FWD"), Config(drive="AWD"))
    assert not passes_extra(car(), Config(only_off_lease=True))
    assert passes_extra(car(badges=["Off-lease"]), Config(only_off_lease=True))
    assert not passes_extra(car(badges=["Ex-rental"]), Config(hide_ex_rental=True))


def test_family_names():
    from finder.fetch import family_of
    assert family_of("RAV4 Plug-in Hybrid") == "RAV4"
    assert family_of("Camry Hybrid") == "Camry"
    assert family_of("Corolla Cross Hybrid") == "Corolla Cross"
    assert family_of("GR86") == "GR86"


def test_camry_2022_le_without_bsm_kept_with_badge():
    c = car(series="CAM", year=2022, description="Camry LE", features_text="lane departure")
    assert safety_check(c, Config()) == (True, ASK_BSM)


def test_camry_2022_xse_and_le_with_bsm_no_badge():
    assert safety_check(car(series="CAM", year=2022, description="Camry XSE"), Config()) == (True, None)
    c = car(series="CAM", year=2022, description="Camry LE", features_text="blind spot monitor")
    assert safety_check(c, Config()) == (True, None)


def test_safety_off_keeps_everything():
    cfg = Config(require_blind_spot=False, require_road_sign_assist=False)
    assert safety_check(car(series="CAM", year=2018, description="Camry LE"), cfg) == (True, None)


# --- labels --------------------------------------------------------------

def test_off_lease_phrases():
    for t in ["Off-Lease vehicle!", "OFF LEASE", "Lease return, clean", "came off lease last week",
              "Previously leased by one customer"]:
        assert OFF_LEASE in text_badges(t), t


def test_finance_lease_wording_is_not_off_lease():
    for t in ["FINANCE OR LEASE PROMO PRICE: $39,900 + Finance/Lease Fee",
              "Ask about our lease rates", "great lease payments available"]:
        assert OFF_LEASE not in text_badges(t), t


def test_owner_and_rental():
    assert ONE_OWNER in text_badges("NO ACCIDENT | 1 OWNER")
    assert ONE_OWNER in text_badges("CARFAX Canada One Owner")
    assert EX_RENTAL in text_badges("Previous Rental")
    assert EX_RENTAL in text_badges("Daily Rental Why Buy Here?")
    assert text_badges("") == []


# --- history -------------------------------------------------------------

def test_first_run_marks_nothing_new():
    c = car()
    st = apply_history([c], {}, "2026-12-20")
    assert not c.is_new and "v1" in st


def test_new_and_price_drop():
    a, b = car(vin="a", price=29000), car(vin="b")
    st = apply_history([a, b], {"a": {"price": 30000, "first_seen": "2026-12-01",
                                      "last_seen": "2026-12-19"}}, "2026-12-20")
    assert a.price_drop == 1000 and not a.is_new
    assert b.is_new
    assert st["a"]["first_seen"] == "2026-12-01"


def test_unseen_pruned_after_14_days():
    st = apply_history([], {"old": {"price": 1, "last_seen": "2026-12-01"},
                            "recent": {"price": 1, "last_seen": "2026-12-15"}}, "2026-12-20")
    assert "old" not in st and "recent" in st


# --- score ---------------------------------------------------------------

def test_trim_tier():
    assert trim_tier("RAV4 LE FWD") == 0
    assert trim_tier("RAV4 Hybrid XLE AWD") == 1
    assert trim_tier("RAV4 Hybrid Limited AWD") == 2


def _market(n=40):
    out = []
    for i in range(n):
        yr = 2019 + i % 5
        km = 20000 + (i * 7919) % 100000
        price = 20000 + (yr - 2019) * 2500 - km * 0.05 + (i % 3) * 500
        out.append(car(vin=f"m{i}", year=yr, km=km, price=price))
    return out


def test_cheaper_identical_car_scores_higher():
    # market value of a 2021 / 50,000 km car here is ≈ $23,000
    cheap, dear = car(vin="c", price=21000), car(vin="d", price=26000)
    score_model([cheap, dear], _market(), 2018)
    assert cheap.score > dear.score
    assert "below" in cheap.deal_text
    assert "above" in dear.deal_text


def test_far_car_ranks_lower_by_distance_cost():
    near, far = car(vin="n", distance_km=5), car(vin="f", distance_km=165)
    score_model([near, far], _market(), 2018, dist_cost_per_10km=200)
    # 160 km farther at $200 per 10 km = $3,200 = 3.2 score points
    assert abs((near.score - far.score) - 3.2) < 1e-6


def test_fallback_when_few_listings():
    a, b = car(vin="a", price=28000), car(vin="b", price=28000, km=90000)
    score_model([a, b], _market(10), 2018)
    assert a.score > b.score and "few listings" in a.deal_text


def test_small_price_gaps_read_as_fair():
    from finder.score import deal_text
    assert deal_text(-726) == "About fair price for similar cars"
    assert deal_text(999) == "About fair price for similar cars"
    assert "below" in deal_text(1200) and "above" in deal_text(-1500)


def test_dealer_filter(tmp_path):
    from finder.config import load_config
    from finder.filter import passes_extra
    src = (Path(__file__).parent / "fixtures" / "config.yaml").read_text(encoding="utf-8")
    p = tmp_path / "c.yaml"
    p.write_text(src + "filters:\n  dealer: \"Ken Shaw Toyota\"\n", encoding="utf-8")
    cfg = load_config(p)
    assert cfg.dealer == "Ken Shaw Toyota"
    c = car()
    c.dealer = "ken shaw toyota"
    assert passes_extra(c, cfg)
    c.dealer = "Downtown Toyota"
    assert not passes_extra(c, cfg)
