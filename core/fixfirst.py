"""Fix-First Impact Board: turn every finding into ranked, evidence-backed fix cards.

Deterministic rules, no AI call. Every card cites its evidence (listing text, photo,
competitor gap or guest review). No evidence, no card.

Ranking: impact (High > Medium > Low), then what guests see first (title and cover before the
opening lines, before the stay itself, before photos further down, before amenity cleanup),
then effort (Quick before Moderate before Project).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Diagnosis, Listing, MarketReport, PhotoReview, ReviewInsights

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


def build_cards(L: Listing, D: Diagnosis, confirmed_extras=(), photos: PhotoReview | None = None,
                market: MarketReport | None = None, reviews: ReviewInsights | None = None) -> list[FixCard]:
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

    seen, out = set(), []
    for c in sorted(cards, key=FixCard.rank_key):  # sorted() is stable, so ties keep input order
        if c.evidence and c.key not in seen:
            seen.add(c.key)
            out.append(c)
    return out


def with_fixes(D: Diagnosis, cards: list[FixCard]) -> Diagnosis:
    """Diagnosis copy whose issues are the host's chosen fixes, so the rewrite works on them first."""
    chosen = [f"{c.fix} (evidence: {c.evidence})" for c in cards]
    rest = [i for i in D.issues if i not in {c.fix for c in cards}]
    return D.model_copy(update={"issues": chosen + rest})
