"""Market check: compare the host's listing with pasted competitor listings."""
from __future__ import annotations

import json

from .models import DATA_DIR, Diagnosis, Listing


def parse_competitor(text: str) -> Listing | None:
    """First line is the title, the rest is the description. Blank input gives None."""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    if not lines:
        return None
    return Listing(title=lines[0], description=" ".join(lines[1:]) or lines[0], amenities=[])


def load_sample_competitors() -> list[Listing]:
    raw = json.loads((DATA_DIR / "sample_competitors.json").read_text(encoding="utf-8"))
    return [Listing(r["title"], r["description"], r.get("amenities", [])) for r in raw]


def competitors_text(comps: list[Listing]) -> str:
    return "\n\n".join(f"Competitor {i + 1}\n{c.as_text()}" for i, c in enumerate(comps))


def with_market_gaps(diagnosis: Diagnosis, gaps: list[str]) -> Diagnosis:
    """Diagnosis copy whose issues also carry the market gaps, so the rewrite can fix them."""
    extra = [f"Competitors show this and you don't: {g}" for g in gaps]
    return diagnosis.model_copy(update={"issues": list(diagnosis.issues) + extra})


# House facts that rule a gap out (the host doesn't have it, so don't suggest it)
RULED_OUT = {"pet friendly": ["no pets"]}

# Things guests compare on, with words that signal each one (used by demo mode)
SIGNALS = {
    "walking distance in the title": None,  # special case
    "a grill or outdoor dining": ["grill", "outdoor dining"],
    "a workspace for remote work": ["workspace", "desk", "remote work"],
    "bikes": ["bike"],
    "a patio or fire pit": ["patio", "fire pit"],
    "beach gear like towels or chairs": ["beach towel", "beach chair"],
    "pet friendly": ["pet friendly", "pets allowed"],
    "bed sizes (king, queen)": ["king"],
    "keyless or self check-in": ["keyless", "self check-in", "keypad"],
}


def keyword_gaps(yours: Listing, comps: list[Listing]) -> tuple[list[str], list[str]]:
    """Rule-based gaps and advantages for demo mode. House facts count as 'you have it'."""
    def text(L):
        return (L.title + " " + L.description + " " + " ".join(L.amenities)).lower()

    def walk_in_title(L):
        t = L.title.lower()
        return "walk" in t or "steps" in t or "min" in t

    mine, facts = text(yours), yours.house_facts.lower()
    gaps, advantages = [], []
    for label, words in SIGNALS.items():
        if words is None:
            they, me = any(walk_in_title(c) for c in comps), walk_in_title(yours)
            have = "walk" in facts or "minute" in facts
        else:
            they = any(any(w in text(c) for w in words) for c in comps)
            me = any(w in mine for w in words)
            have = any(w in facts for w in words)
        if any(x in facts for x in RULED_OUT.get(label, [])):
            continue
        if they and not me:
            gaps.append(label if have else f"{label} (if you have it)")
        elif me and not they:
            advantages.append(label)
    return gaps, advantages
