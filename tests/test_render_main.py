from pathlib import Path

import pytest

from finder import main as main_mod
from finder.models import Car
from finder.render import Meta, Section, render_email, render_page


def car(i, **kw):
    base = dict(vin=f"v{i}", series="RAH", year=2021, description="RAV4 Hybrid XLE AWD", package="",
                hybrid=True, drivetrain="AWD", km=40000 + i, price=30000 + i, dealer="Dealer", city="Toronto",
                lat=43.6, lon=-79.4, photo="https://x/p.jpg", url=f"https://u/{i}", deal_text="≈ $1,000 below similar cars")
    base.update(kw)
    return Car(**base)


META = Meta(updated="Sun Dec 20", province="ON", years="2018–2023", price="$25,000–$35,000",
            where="within 50 km", total=26)


def test_page_has_top_cards_and_more_rows():
    cars = [car(i) for i in range(25)]
    cars[0].is_new, cars[1].price_drop, cars[2].badges = True, 1000, ["Off-lease"]
    html = render_page([Section("RAV4", 26, cars[:5], cars[5:25]), Section("Camry", 0)], META)
    assert html.count('<article class="card') == 5
    assert html.count('<li class="row">') == 20
    assert "Show 20 more RAV4" in html
    assert "↓ $1,000" in html and ">New<" in html and "Off-lease" in html
    assert "No Camry matches today" in html


def test_failure_banner():
    m = Meta(**{**META.__dict__, "error": "HTTP 403", "last_good": "Sat Dec 19"})
    assert "Today's update failed: HTTP 403" in render_page([], m)


def test_email_subject():
    m = Meta(**{**META.__dict__, "new_count": 2, "drop_count": 1})
    subject, html = render_email([Section("RAV4", 1, [car(1)])], m, "https://p/")
    assert subject == "🚗 Toyota: 26 matches, 2 new, 1 price drop"
    assert "Open full list" in html


def test_fetch_failure_keeps_old_page_and_exits_1(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(main_mod, "SNAPSHOT", tmp_path / "last.json")
    monkeypatch.setattr(main_mod, "SITE", tmp_path / "site" / "index.html")

    def boom(_):
        raise RuntimeError("HTTP 403")
    monkeypatch.setattr(main_mod.fetch_mod, "fetch_search", boom)
    rc = main_mod.run(Path(main_mod.ROOT / "config.yaml"), send=False, log=lambda *_: None)
    assert rc == 1
    assert "Today's update failed: HTTP 403" in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert not (tmp_path / "state.json").exists()
