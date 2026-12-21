from finder import notify
from finder.render import Section
from finder.models import Car


def car(i, **kw):
    base = dict(vin=f"v{i}", series="RAH", year=2022, description="RAV4 Hybrid XLE AWD", package="",
                hybrid=True, drivetrain="AWD", km=48000, price=31900, dealer="D", city="Mississauga",
                lat=0, lon=0, url="https://u")
    base.update(kw)
    return Car(**base)


def test_nothing_changed_sends_nothing(monkeypatch):
    monkeypatch.setenv("NTFY_TOPIC", "t")
    monkeypatch.setattr(notify.requests, "post", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    assert "nothing new" in notify.send_push([Section("RAV4", 1, [car(1)])], "https://p")


def test_message_lists_new_and_drops():
    s = [Section("RAV4", 2, [car(1, is_new=True)], [car(2, price_drop=1000)]), Section("Camry", 0)]
    title, body = notify.build_message(s)
    assert title == "Toyota finder: 1 new, 1 price drop"
    assert "RAV4: 1 new, 1 price drop" in body
    assert "New: 2022 RAV4 Hybrid XLE AWD, $31,900, 48,000 km, Mississauga" in body
    assert "↓ $1,000" in body and "Camry" not in body


def test_push_posts_json(monkeypatch):
    sent = {}
    monkeypatch.setenv("NTFY_TOPIC", "my-topic")

    class R:
        ok, status_code = True, 200

    def post(url, json, timeout):
        sent.update(json, url=url)
        return R()
    monkeypatch.setattr(notify.requests, "post", post)
    assert notify.send_push([Section("RAV4", 1, [car(1, is_new=True)])], "https://p") == "Push sent."
    assert sent["topic"] == "my-topic" and sent["click"] == "https://p" and sent["url"] == "https://ntfy.sh"


def test_no_topic_skips(monkeypatch):
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    assert "not set" in notify.send_push([], "https://p")
