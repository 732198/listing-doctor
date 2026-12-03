"""Photo storyboard: story order, before/after strip, retakes and a phone shot list.

Builds on the photo coach result (one Gemini vision call, or demo notes). No extra AI calls.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Listing, PhotoReview

# The first five photos should read as a story, in this order
STORY = ["arrival", "living space", "sleep", "kitchen", "outdoor / detail"]
SLOT_WORDS = {
    "arrival": ["front", "exterior", "entrance", "driveway", "street", "facade"],
    "living space": ["living", "lounge", "sofa", "couch"],
    "sleep": ["bedroom", "bed "],
    "kitchen": ["kitchen"],
    "outdoor / detail": ["backyard", "yard", "patio", "outdoor", "garage", "bike", "shower", "deck", "view", "porch"],
    "workspace": ["workspace", "desk", "office"],
}
HOW = {
    "arrival": "Stand across the street or at the end of the driveway in morning light; show the door and parking.",
    "living space": "Stand in the corner by the doorway, open the curtains, lights on, shoot wide at chest height.",
    "sleep": "Stand in the doorway, open the curtains, make the bed tight, shoot wide at chest height.",
    "kitchen": "Clear the counters, open the blinds, shoot from the end of the counter so the appliances show.",
    "outdoor / detail": "Shoot in late-afternoon light; show the outdoor shower and bikes if guests may use them.",
    "workspace": "Show the desk with its chair and the nearest outlet. Skip it if there's no real workspace.",
}


def slot_of(name: str, caption: str = "") -> str:
    text = f" {name} {caption} ".lower().replace("_", " ")
    for slot, words in SLOT_WORDS.items():
        if any(w in text for w in words):
            return slot
    return "other"


def _slots(listing: Listing, review: PhotoReview) -> list[str]:
    out = []
    for i, p in enumerate(listing.photos):
        n = review.note(i)
        out.append(slot_of(p.name, n.caption if n else ""))
    return out


def story_order(listing: Listing, review: PhotoReview) -> list[int]:
    """Cover first, then the story slots in order (best score first within a slot), then the rest.
    Every photo appears exactly once."""
    n = len(listing.photos)
    if n == 0:
        return []
    cover = review.clean_order(n)[0]
    slots = _slots(listing, review)
    rank = {s: k for k, s in enumerate(STORY + ["workspace", "other"])}

    def key(i):
        note = review.note(i)
        return (rank[slots[i]], -(note.score if note else 0), i)

    return [cover] + sorted((i for i in range(n) if i != cover), key=key)


@dataclass
class StripCell:
    position: int
    photo: int | None  # index into listing.photos, None when the shot is missing
    slot: str


def order_strips(listing: Listing, review: PhotoReview) -> tuple[list[StripCell], list[StripCell]]:
    """Before (as uploaded) and after (story order) strips of the first five photos."""
    slots = _slots(listing, review)
    before = [StripCell(k + 1, i, slots[i]) for k, i in enumerate(range(min(5, len(listing.photos))))]
    after = [StripCell(k + 1, i, "cover" if k == 0 else slots[i])
             for k, i in enumerate(story_order(listing, review)[:5])]
    return before, after


def missing_shots(listing: Listing, review: PhotoReview) -> list[tuple[str, str]]:
    """(shot, how to take it) for each story slot with no photo, plus a workspace and exterior check,
    then any extra shots the coach suggested."""
    have = set(_slots(listing, review))
    out = []
    for slot in STORY + ["workspace"]:
        if slot not in have:
            label = "Workspace (only if you have one)" if slot == "workspace" else slot.capitalize()
            out.append((label, HOW[slot]))
    missing_slots = [s for s in STORY + ["workspace"] if s not in have]
    covered = [w for s in missing_slots for w in SLOT_WORDS[s] + [s]]
    for m in review.missing:
        if not any(w.strip() in m.lower() for w in covered):
            out.append((m, "Shoot in daylight, wide, at chest height."))
    return out


def retakes(listing: Listing, review: PhotoReview, below: float = 6) -> list[tuple[int, str, str]]:
    """(photo index, what's wrong, how to reshoot) for weak photos."""
    slots = _slots(listing, review)
    out = []
    for i in range(len(listing.photos)):
        n = review.note(i)
        if n and n.score < below and n.fix:
            out.append((i, n.fix, HOW.get(slots[i], HOW["living space"])))
    return out


def shot_list_text(listing: Listing, review: PhotoReview) -> str:
    names = [p.name for p in listing.photos]
    lines = ["PHOTO SHOT LIST", "", "NEW ORDER (first is your cover)"]
    lines += [f"  {k + 1}. {names[i]}" for k, i in enumerate(story_order(listing, review))]
    lines += ["", "RETAKE"] + [f"  - {names[i]}: {fix} How: {how}" for i, fix, how in retakes(listing, review)]
    lines += ["", "ADD"] + [f"  - {shot}: {how}" for shot, how in missing_shots(listing, review)]
    return "\n".join(lines) + "\n"
