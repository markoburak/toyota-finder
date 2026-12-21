from pathlib import Path

import pytest

from finder.config import load_config
from finder.fetch import extract_model, to_car, is_real_photo

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent


def test_repo_config_loads_with_expected_values():
    c = load_config(Path(__file__).parent / "fixtures" / "config.yaml")
    assert c.province == "ON"
    assert (c.price_min, c.price_max) == (25000, 35000)
    assert (c.year_min, c.year_max) == (2018, 2023)
    assert c.model_for_series("RAH").name == "RAV4"
    assert c.model_for_series("CAH").name == "Camry"
    assert c.model_for_series("COR") is None


def test_users_config_yaml_still_loads():
    # Whatever the page saved, it must stay readable.
    c = load_config(ROOT / "config.yaml")
    assert c.models and c.year_min <= c.year_max


def test_missing_config_raises():
    with pytest.raises(FileNotFoundError):
        load_config(ROOT / "nope.yaml")


def _results():
    return extract_model((FIX / "search.html").read_text(encoding="utf-8"), "results")["results"]


def test_search_fixture_parses():
    assert len(_results()) == 8


def test_decimal_price_and_empty_price():
    rs = {r["vin"]: r for r in _results()}
    assert to_car(rs["decimalvin"]).price == 41812.5
    assert to_car(rs["nopricevin"]) is None


def test_detail_adds_features_text_and_real_photo():
    detail = extract_model((FIX / "detail.html").read_text(encoding="utf-8"), "detail")["detail"]
    r = dict(_results()[0], mainImageUrl="https://toyotacanada.scene7.com/is/image/x")
    car = to_car(r, detail)
    assert car.detail_ok
    assert car.photo_is_real and "scene7" not in car.photo
    assert car.photo_count > 1
    assert car.drivetrain == "AWD"
    assert "multimedia" in car.features_text
    assert "<br>" not in car.dealer_text


def test_missing_detail_keeps_car_with_search_data():
    r = dict(_results()[0], mainImageUrl="https://toyotacanada.scene7.com/is/image/x")
    car = to_car(r, None)
    assert car is not None and not car.detail_ok
    assert not car.photo_is_real
    assert car.features_text == "" and car.dealer_text == ""


def test_is_real_photo():
    assert not is_real_photo("https://toyotacanada.scene7.com/is/image/toyotacanada/19_x")
    assert is_real_photo("https://prod.pictures.autoscout24.net/listing-images/a.jpg")
