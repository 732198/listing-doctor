"""Keep the listing fresh: seasonal variants and a manual A/B test plan.

Seasonal refresh: one Gemini call in live mode, templates from the host's own facts in demo mode.
A/B planner: no AI call. The host tracks results by hand from Airbnb's own stats; nothing here
connects to Airbnb.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel

from .models import Listing

SEASONS = ["Summer", "Fall", "Off-season"]
TEST_DAYS = 14
MIN_VIEWS = 100  # below this per variant, call it too early


class SeasonVariant(BaseModel):
    season: str
    title: str
    opening: str


class SeasonalSet(BaseModel):
    variants: list[SeasonVariant]


def _facts(L: Listing) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", L.house_facts) if s.strip()]


def _first(facts, words):
    return next((f for f in facts if any(w in f.lower() for w in words)), "")


def demo_seasonal(L: Listing) -> SeasonalSet:
    """Template variants built only from the host's facts and amenities: no invented events or distances."""
    town = L.location.split(",")[0].strip() or "Your town"
    facts = _facts(L)
    beach = _first(facts, ["beach", "walk"])
    outdoor = _first(facts, ["outdoor", "bikes", "patio", "deck"])
    has_kitchen = {"kitchen", "washer and dryer"} <= {a.lower() for a in L.amenities}
    longstay = "Full kitchen and washer and dryer for longer stays." if has_kitchen else _first(facts, ["washer", "kitchen"])
    sleeps = _first(facts, ["sleeps"])
    walk_town = _first(facts, ["walk to", "walking"])
    out = [
        SeasonVariant(season="Summer", title=(f"{town} Summer Base · Beach Days" if beach else f"{town} Summer Stay")[:50],
                      opening=" ".join(x for x in (f"Summer in {town}.", beach, outdoor) if x)),
        SeasonVariant(season="Fall", title=(f"{town} Fall Getaway · Walk Everywhere" if walk_town else f"{town} Fall Getaway")[:50],
                      opening=" ".join(x for x in (f"Fall in {town}.", sleeps, longstay) if x)),
        SeasonVariant(season="Off-season", title=f"{town} Longer Stays · Full Kitchen"[:50] if longstay else f"{town} Off-season Stay"[:50],
                      opening=" ".join(x for x in (f"An off-season base in {town}.", longstay, sleeps) if x)),
    ]
    return SeasonalSet(variants=out)


@dataclass
class ABPlan:
    a_title: str
    a_opening: str
    b_title: str
    b_opening: str
    hypothesis: str
    days: int = TEST_DAYS

    def as_text(self) -> str:
        return "\n".join([
            "A/B TEST PLAN (manual; nothing connects to Airbnb)", "",
            f"Variant A (run first, {self.days} days)", f"  Title: {self.a_title}", f"  Opening: {self.a_opening}", "",
            f"Variant B (run next, {self.days} days)", f"  Title: {self.b_title}", f"  Opening: {self.b_opening}", "",
            f"Hypothesis: {self.hypothesis}", "",
            "What to watch: in Airbnb's performance stats, note search views and booking requests for each "
            f"{self.days}-day period. Keep price and photos the same during the test.",
            f"Record: enter both periods' views and bookings in Listing Doctor. Fewer than {MIN_VIEWS} views per "
            "variant is too early to call.", "",
        ])


def plan_ab(current_title, current_opening, alt_title, alt_opening, alt_label: str) -> ABPlan:
    return ABPlan(current_title, current_opening, alt_title, alt_opening,
                  f"The {alt_label} version turns more search views into booking requests than the current one.")


def ab_result(a_views: int, a_bookings: int, b_views: int, b_bookings: int) -> str:
    """Plain verdict from the host's own numbers. Rates are what they recorded, not a forecast."""
    if min(a_views, b_views) < MIN_VIEWS:
        return f"Too early to call: each variant needs at least {MIN_VIEWS} views."
    ra, rb = a_bookings / a_views, b_bookings / b_views
    if abs(ra - rb) < 0.005:
        return f"No clear winner: A converted {ra:.1%}, B {rb:.1%} of views. Keep A, or run longer."
    win = "B" if rb > ra else "A"
    return f"{win} did better in your numbers: A converted {ra:.1%}, B {rb:.1%} of views. One test can be luck; repeat before deciding for good."
