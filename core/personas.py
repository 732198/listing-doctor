"""Guest persona and scroll-past simulator.

Guests in search see only the cover photo, title, first lines and amenities. This simulates
three guest types reacting to exactly that. Live: one Gemini call for all three. Demo: rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Listing, MarketReport, PersonaPanel, PersonaReaction, Photo, PhotoReview, ReviewInsights
from .trust import DISTANCE

PERSONAS = ["Family Weekend", "Remote Worker", "Couple Getaway"]
VERDICTS = ["Scroll Past", "Maybe", "Book"]
FEATURE_WORDS = ["beach", "walk", "view", "pool", "hot tub", "waterfront", "ocean", "harbor", "steps", "bikes"]


@dataclass
class GuestView:
    """Exactly what a guest sees before clicking."""
    title: str
    opening: str
    amenities: list[str]
    cover: Photo | None = None
    cover_caption: str = ""
    praise: list[str] = field(default_factory=list)
    complaints: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)

    @property
    def shown_text(self) -> str:
        return f"{self.title} {self.opening} {' '.join(self.amenities)}".lower()

    def shows(self, text: str) -> bool:
        """True if text is something the guest was actually shown."""
        shown = [self.title, self.opening, "Amenities: " + ", ".join(self.amenities)]
        return text.startswith("cover photo") or any(text and text in s for s in shown)


def opening_lines(text: str, n: int = 2) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:n])


def guest_view(L: Listing, photos: PhotoReview | None = None, reviews: ReviewInsights | None = None,
               market: MarketReport | None = None) -> GuestView:
    cover, caption = (L.photos[0] if L.photos else None), ""
    if photos and L.photos:
        i = photos.clean_order(len(L.photos))[0]
        cover, n = L.photos[i], photos.note(i)
        caption = n.caption if n else ""
    return GuestView(
        L.title, opening_lines(L.description), list(L.amenities), cover, caption,
        [t.theme for t in reviews.praise] if reviews else [],
        [t.theme for t in reviews.complaints] if reviews else [],
        list(market.gaps) if market else [],
    )


def _has(text, words):
    return any(w in text for w in words)


def _verdict(points: int) -> str:
    return VERDICTS[max(0, min(points - 1, 2))]


def demo_personas(v: GuestView) -> PersonaPanel:
    t = v.shown_text
    title_l = v.title.lower()
    specific_title = _has(title_l, FEATURE_WORDS)
    distance = bool(DISTANCE.search(f"{v.title} {v.opening}")) or "walk" in f"{title_l} {v.opening.lower()}"
    cover = f"cover photo ({v.cover_caption or (v.cover.name if v.cover else 'none')})"
    wifi_complaint = any("wi-fi" in c.lower() or "wifi" in c.lower() for c in v.complaints)
    amenities_line = "Amenities: " + ", ".join(v.amenities)
    out = []

    # Family Weekend: room for the family, how far the beach is, a title that says why
    fam = _has(t, ["family", "families", "sleeps", "bedroom", "3br", "kids", "pack-and-play"])
    out.append(PersonaReaction(
        persona="Family Weekend", verdict=_verdict(fam + distance + specific_title),
        reason_to_book="Room for the family" if fam else "",
        blocker="" if distance else "Can't tell how far the beach is",
        first_question="Is there a crib or pack-and-play?" if distance else "How far is the beach on foot with kids?",
        trigger=v.opening if fam and not distance else v.title))

    # Remote Worker: Wi-Fi listed, a workspace, no review complaints about Wi-Fi
    wifi = _has(t, ["wifi", "wi-fi"])
    work = _has(t, ["workspace", "desk", "remote work"])
    blocker = ("Past guests said the Wi-Fi was slow" if wifi_complaint else
               "No workspace or desk mentioned" if not work else "" if wifi else "Wi-Fi isn't listed")
    out.append(PersonaReaction(
        persona="Remote Worker", verdict=_verdict(wifi + work + (not wifi_complaint)) if wifi else "Scroll Past",
        reason_to_book="Wi-Fi is listed" if wifi else "",
        blocker=blocker,
        first_question="What's the Wi-Fi speed, and is there a desk?",
        trigger=amenities_line if v.amenities else v.title))

    # Couple Getaway: a title with a reason, walkable, something charming in view
    charm = _has(t, ["town", "dining", "restaurants", "bellevue", "outdoor shower", "patio", "bikes", "porch"])
    out.append(PersonaReaction(
        persona="Couple Getaway", verdict=_verdict(specific_title + distance + charm),
        reason_to_book="Walkable to town" if distance and charm else ("Something special in view" if charm else ""),
        blocker="" if specific_title else "Title sounds like every other listing",
        first_question="Can we walk to restaurants in the evening?",
        trigger=cover if specific_title else v.title))
    return PersonaPanel(reactions=out)


def tally(panel: PersonaPanel) -> dict[str, int]:
    return {v: sum(r.verdict == v for r in panel.reactions) for v in VERDICTS}
