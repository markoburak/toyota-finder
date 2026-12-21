from pathlib import Path

from finder import main as main_mod
from finder.config import load_config
from finder.fetch import extract_model

FIX = Path(__file__).parent / "fixtures"
CFG = load_config(Path(__file__).parent / "fixtures" / "config.yaml")


def _fake_site(monkeypatch, calls):
    results = extract_model((FIX / "search.html").read_text(encoding="utf-8"), "results")["results"]
    detail = extract_model((FIX / "detail.html").read_text(encoding="utf-8"), "detail")["detail"]
    detail = dict(detail, description="Off-lease, 1 OWNER", photos=["https://pics.example/real.jpg"] * 3)
    monkeypatch.setattr(main_mod.fetch_mod, "fetch_search_full", lambda p: (results, {"RAH": "RAV4 Hybrid"}))

    def fetch_detail(vin):
        calls.append(vin)
        return detail
    monkeypatch.setattr(main_mod.fetch_mod, "fetch_detail", fetch_detail)


def _facts(cars):
    return {c.vin: (c.bsm_ok, c.rsa_ok, c.safety_warn, tuple(c.badges), c.photo_is_real,
                    c.photo_count, c.drivetrain, c.price) for c in cars}


def test_second_run_reads_no_detail_pages_and_matches_first(monkeypatch):
    calls, cache = [], {}
    _fake_site(monkeypatch, calls)
    first, _ = main_mod.collect_all(CFG, {}, "2026-12-21", lambda *_: None, cache)
    n_first = len(calls)
    assert n_first == 8 and len(cache) == 7          # the no-price listing isn't cached
    second, _ = main_mod.collect_all(CFG, {}, "2026-12-22", lambda *_: None, cache)
    assert len(calls) - n_first == 1                  # only the unusable (no-price) one is retried
    assert _facts(first) == _facts(second)
    assert all("Off-lease" in c.badges for c in second)


def test_stale_entries_refetched_and_gone_cars_dropped(monkeypatch):
    calls = []
    _fake_site(monkeypatch, calls)
    cache = {"gone": {"fetched": "2026-12-01"}}
    main_mod.collect_all(CFG, {}, "2026-12-21", lambda *_: None, cache)
    assert "gone" not in cache
    calls.clear()
    main_mod.collect_all(CFG, {}, "2027-02-01", lambda *_: None, cache)   # 40 days later
    assert len(calls) == 8
