from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import json

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .models import Car

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True, lstrip_blocks=True,
)
_env.globals["money"] = lambda v: f"${v:,.0f}"
_env.globals["kms"] = lambda v: f"{v:,.0f} km"


@dataclass
class Section:
    name: str
    total: int
    top: list[Car] = field(default_factory=list)
    more: list[Car] = field(default_factory=list)


@dataclass
class Meta:
    updated: str
    province: str
    years: str
    price: str
    where: str
    km: str = ""
    safety: str = ""
    total: int = 0
    new_count: int = 0
    drop_count: int = 0
    error: str = ""
    last_good: str = ""


def render_page(data: dict) -> str:
    """The filter app; `data` (from main.page_data) is embedded as JSON."""
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return _env.get_template("page.html.j2").render(data_json=Markup(blob), data=data)


def render_email(sections: list[Section], meta: Meta, page_url: str) -> tuple[str, str]:
    parts = [f"{meta.total} match{'es' if meta.total != 1 else ''}"]
    if meta.new_count:
        parts.append(f"{meta.new_count} new")
    if meta.drop_count:
        parts.append(f"{meta.drop_count} price drop{'s' if meta.drop_count != 1 else ''}")
    subject = "🚗 Toyota: " + ", ".join(parts)
    if meta.error:
        subject = "🚗 Toyota: update failed"
    html = _env.get_template("email.html.j2").render(sections=sections, meta=meta, page_url=page_url)
    return subject, html
