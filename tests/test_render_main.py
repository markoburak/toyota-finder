import json
import re
from pathlib import Path

from finder import main as main_mod
from finder.config import load_config
from finder.models import Car
from finder.render import Meta, Section, render_email, render_page

CFG = load_config(Path(__file__).parent / "fixtures" / "config.yaml")


def car(i, **kw):
    base = dict(vin=f"v{i}", series="RAH", year=2021, description="RAV4 Hybrid XLE AWD", package="",
                hybrid=True, drivetrain="AWD", km=40000 + i, price=30000 + i, dealer="Dealer", city="Toronto",
                lat=43.6, lon=-79.4, photo="https://x/p.jpg", url=f"https://u/{i}", deal=1000.0,
                series_name="RAV4 Hybrid", family="RAV4", powertrain="hev")
    base.update(kw)
    return Car(**base)


def _embedded(html: str) -> dict:
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_page_embeds_all_cars_and_defaults():
    cars = [car(i) for i in range(30)] + [car(99, description="Evil </script><b>x</b>")]
    html = render_page(main_mod.page_data(CFG, cars, {"RAH": "RAV4 Hybrid"}, "Sun Dec 20"))
    data = _embedded(html)
    assert len(data["cars"]) == 31
    assert data["defaults"]["series"] == ["RAV", "RAH", "CAM", "CAH"]
    assert data["defaults"]["yearMin"] == CFG.year_min
    assert data["cars"][-1]["description"] == "Evil </script><b>x</b>"   # escaped, survives
    assert "Search settings" in html and 'id="save"' in html and 'id="refresh"' in html


def test_failure_banner():
    html = render_page(main_mod.page_data(CFG, [], {}, "Sun Dec 20", error="HTTP 403", last_good="Sat Dec 19"))
    assert "Today's update failed: HTTP 403" in html


def test_default_sections_follow_config():
    near = car(1, distance_km=5.0)
    far_camry = car(2, series="CAM", year=2022, description="Camry XSE", price=34500, distance_km=163.0,
                    series_name="Camry", family="Camry", hybrid=False, powertrain="gas")
    old_camry = car(3, series="CAM", year=2020, description="Camry XSE", price=30000,
                    series_name="Camry", family="Camry", hybrid=False, powertrain="gas")
    for c in (near, far_camry, old_camry):
        main_mod.apply_safety(c)
    secs = {s.name: s for s in main_mod.default_sections(CFG, [near, far_camry, old_camry])}
    assert secs["RAV4"].total == 1
    assert [c.vin for c in secs["Camry"].top] == ["v2"]       # 2020 dropped by Road Sign Assist


def test_email_subject():
    m = Meta(updated="Sun Dec 20", province="ON", years="2018–2023", price="$25,000–$35,000",
             where="near Toronto", total=26, new_count=2, drop_count=1)
    subject, html = render_email([Section("RAV4", 1, [car(1)])], m, "https://p/")
    assert subject == "🚗 Toyota: 26 matches, 2 new, 1 price drop"
    assert "Open full list" in html


def test_fetch_failure_keeps_old_data_and_exits_1(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(main_mod, "SNAPSHOT", tmp_path / "cars.json")
    monkeypatch.setattr(main_mod, "SITE", tmp_path / "site" / "index.html")
    monkeypatch.setattr(main_mod, "DETAILS", tmp_path / "details.json")
    from dataclasses import asdict
    (tmp_path / "cars.json").write_text(json.dumps({"updated": "Sat Dec 19", "names": {},
                                                    "cars": [asdict(car(1))]}), encoding="utf-8")

    def boom(_):
        raise RuntimeError("HTTP 403")
    monkeypatch.setattr(main_mod.fetch_mod, "fetch_search_full", boom)
    rc = main_mod.run(Path(Path(__file__).parent / "fixtures" / "config.yaml"), send=False, log=lambda *_: None)
    assert rc == 1
    html = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert (tmp_path / "site" / "icon.svg").exists()
    assert "Today's update failed: HTTP 403" in html and "Sat Dec 19" in html
    assert len(_embedded(html)["cars"]) == 1
    assert not (tmp_path / "state.json").exists()


def test_page_links_icons_and_run_copies_them(tmp_path, monkeypatch):
    html = render_page(main_mod.page_data(CFG, [car(1)], {}, "today"))
    assert 'href="icon.svg"' in html and 'href="apple-touch-icon.png"' in html
    static = Path(main_mod.__file__).parent / "static"
    assert (static / "icon.svg").exists() and (static / "apple-touch-icon.png").exists()
