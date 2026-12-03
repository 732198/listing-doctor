"""Fix-First Impact Board: turn every finding into ranked, evidence-backed fix cards.

Deterministic rules, no AI call. Every card cites its evidence (listing text, photo,
competitor gap, guest review, a guest question Airbnb's AI can't answer, or a question guests keep
asking). No evidence, no card.

Ranking: impact (High > Medium > Low), then what guests see first (title and cover before the
opening lines, before the stay itself, before photos further down, before amenity cleanup),
then effort (Quick before Moderate before Project).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .models import Diagnosis, Listing, MarketReport, PhotoReview, ReviewInsights

if TYPE_CHECKING:
    from .readiness import ReadinessReport
    from .searchcard import TitleIssue

IMPACT = {"High": 0, "Medium": 1, "Low": 2}
EFFORT = {"Quick": 0, "Moderate": 1, "Project": 2}
AREA = {"Title": 0, "Cover photo": 0, "Opening lines": 1, "The stay": 2, "Description": 3, "Photos": 4,
        "Amenities": 5}


@dataclass
class FixCard:
    fix: str
    evidence: str
    source: str   # Listing text, Photo, Competitor gap or Guest review
    impact: str
    effort: str
    area: str

    @property
    def key(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.fix.lower()).strip("-")[:60]

    def rank_key(self):
        return (IMPACT[self.impact], AREA[self.area], EFFORT[self.effort])


def _first_lines(text: str, n: int = 2) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])


def _issue_card(issue: str, L: Listing) -> FixCard:
    i = issue.lower()
    title_ev = f'Title: "{L.title}"'
    open_ev = f'Opening lines: "{_first_lines(L.description)}"'
    if "title" in i:
        return FixCard(issue, title_ev, "Listing text", "High", "Quick", "Title")
    if any(w in i for w in ("location", "distance", "walk", "open", "first")):
        return FixCard(issue, open_ev, "Listing text", "High", "Quick", "Opening lines")
    if any(w in i for w in ("adjective", "vague", "generic", "wording", "tone")):
        return FixCard(issue, open_ev, "Listing text", "Low", "Quick", "Description")
    if "amenit" in i:
        return FixCard(issue, f"Amenities: {', '.join(L.amenities) or 'none'}", "Listing text", "Medium", "Quick",
                       "Amenities")
    return FixCard(issue, open_ev, "Listing text", "Medium", "Quick", "Description")


# Title rules the diagnosis already covers in its own words (rule -> words in an existing Title card)
_TITLE_COVERED = {"length": ("50 char", "too long", "longer than"), "generic": ("generic", "standout"),
                  "generic_word": ("generic",)}
# Readiness topic -> words that mean an existing card already deals with it
_TOPIC_WORDS = {"Wi-Fi and workspace": ("wi-fi", "wifi"), "Noise": ("noise", "quiet"),
                "Beach and town": ("walking distance", "walk", "distance"), "Parking": ("parking",),
                "Beds": ("bed",), "Check-in": ("check-in",), "Kids and crib": ("crib", "pack-and-play"),
                "Stairs and access": ("stairs", "step"), "AC and heat": ("air conditioning", "heat"),
                "Laundry": ("washer", "laundry"), "Kitchen": ("kitchen",), "Pets": ("pet",)}


def _covered(cards: list[FixCard], words, area: str | None = None) -> bool:
    """True if an existing card (in `area`, or any non-photo area) already deals with these words."""
    return any((c.area == area if area else c.area not in ("Photos", "Cover photo"))
               and any(w in c.fix.lower() for w in words) for c in cards)


def build_cards(L: Listing, D: Diagnosis, confirmed_extras=(), photos: PhotoReview | None = None,
                market: MarketReport | None = None, reviews: ReviewInsights | None = None,
                readiness: "ReadinessReport | None" = None, title_problems: "list[TitleIssue] | None" = None,
                asked_questions=None) -> list[FixCard]:
    """Ranked, de-duplicated fix cards.

    readiness: gaps in what Airbnb's AI can answer become cards (area "The stay" or "Description").
    title_problems: High and Medium title rule breaks become "Title" cards.
    asked_questions: questions real guests asked (flagged or taught); a topic asked twice or more
    becomes a High card, because repeat questions mean the listing should answer them up front.
    All three are optional, so older callers get exactly the old cards.
    """
    cards = [_issue_card(x, L) for x in D.issues]

    for extra in D.photo_extras:
        if extra in confirmed_extras:
            cards.append(FixCard(f"List the {extra.lower()} guests can see in your photos",
                                 f"Photo scan: {extra} seen in your photos, not in your listing", "Photo",
                                 "High", "Quick", "Amenities"))
        else:
            cards.append(FixCard(f"Confirm whether guests can use the {extra.lower()}",
                                 f"Photo scan: {extra} seen in your photos", "Photo", "Medium", "Quick", "Amenities"))

    if photos and L.photos:
        order = photos.clean_order(len(L.photos))
        cover = photos.note(order[0])
        if order[0] != 0:
            cards.append(FixCard(f"Make {L.photos[order[0]].name} your cover photo",
                                 f"Photo coach: {cover.caption} ({cover.score:g}/10, an estimate)" if cover
                                 else "Photo coach cover pick", "Photo", "High", "Quick", "Cover photo"))
        for k, p in enumerate(L.photos):
            n = photos.note(k)
            if n and n.score < 6 and n.fix:
                cards.append(FixCard(f"Retake {p.name}: {n.fix}", f"Photo coach: {n.caption} ({n.score:g}/10)",
                                     "Photo", "Medium", "Moderate", "Photos"))

    if market:
        for g in market.gaps:
            maybe = "if you have it" in g
            area = "Title" if "title" in g else "Amenities" if maybe else "Opening lines"
            cards.append(FixCard(f"Add {g}", f"Competitor gap: competitors show {g.replace(' (if you have it)', '')}",
                                 "Competitor gap", "Low" if maybe else "Medium", "Quick", area))

    if reviews:
        for t in reviews.complaints:
            repeated = t.count >= 2
            cards.append(FixCard(f"Fix: {t.theme}. {t.fix}".strip(), f'Guest review ({t.count}x): "{t.quote}"',
                                 "Guest review", "High" if repeated else "Low",
                                 "Moderate" if repeated else "Quick", "The stay"))
        for t in reviews.praise:
            if t.count >= 2:
                cards.append(FixCard(f"Lead with what guests praise: {t.theme}",
                                     f'Guest review ({t.count}x): "{t.quote}"', "Guest review",
                                     "Medium", "Quick", "Opening lines"))

    if title_problems:
        for t in title_problems:
            if t.severity not in ("High", "Medium") or _covered(cards, _TITLE_COVERED.get(t.rule, ()), "Title"):
                continue
            cards.append(FixCard(f"Title: {t.message}", f'Title: "{L.title}" (Airbnb title guidelines)',
                                 "Listing text", t.severity, "Quick", "Title"))

    if asked_questions:
        from .readiness import repeated_topics
        for r in repeated_topics(asked_questions):
            if _covered(cards, (f"{r.topic.lower()} asked",)):
                continue
            examples = "; ".join(f'"{q}"' for q in r.examples)
            cards.append(FixCard(f"{r.topic} asked {r.count}x: {r.fix}", f"Guest questions ({r.count}x): {examples}",
                                 "Guest review", "High", "Quick", "Description"))

    if readiness:
        asked = {t.lower() for t in _asked_topics(asked_questions)}
        for g in readiness.gaps:
            if g.topic.lower() in asked or _covered(cards, _TOPIC_WORDS.get(g.topic, (g.topic.lower(),))):
                continue
            cards.append(FixCard(g.fix, f'Airbnb\'s AI can\'t answer guests who ask: "{g.question}"',
                                 "Listing text", "Medium", "Quick",
                                 g.area if g.area in ("The stay", "Description") else "Description"))

    seen, out = set(), []
    for c in sorted(cards, key=FixCard.rank_key):  # sorted() is stable, so ties keep input order
        if c.evidence and c.key not in seen:
            seen.add(c.key)
            out.append(c)
    return out


def _asked_topics(asked_questions) -> list[str]:
    if not asked_questions:
        return []
    from .readiness import repeated_topics
    return [r.topic for r in repeated_topics(asked_questions)]


def with_fixes(D: Diagnosis, cards: list[FixCard]) -> Diagnosis:
    """Diagnosis copy whose issues are the host's chosen fixes, so the rewrite works on them first."""
    chosen = [f"{c.fix} (evidence: {c.evidence})" for c in cards]
    rest = [i for i in D.issues if i not in {c.fix for c in cards}]
    return D.model_copy(update={"issues": chosen + rest})
