"""Review mining helpers: split pasted reviews, rule-based themes for demo mode."""
from __future__ import annotations

import re

from .models import DATA_DIR, Diagnosis, ReviewInsights, ReviewTheme


def split_reviews(text: str) -> list[str]:
    """One review per non-blank line; a leading 'Fictional sample' note line is skipped."""
    return [x.strip() for x in text.splitlines() if x.strip() and not x.lower().startswith("fictional sample")]


def load_sample_reviews() -> str:
    return (DATA_DIR / "sample_reviews.txt").read_text(encoding="utf-8")


def with_review_praise(diagnosis: Diagnosis, insights: ReviewInsights) -> Diagnosis:
    """Diagnosis copy that also asks the rewrite to feature what guests praise."""
    extra = [f"Guests praise this, so feature it: {t.theme}" for t in insights.praise[:3]]
    return diagnosis.model_copy(update={"issues": list(diagnosis.issues) + extra})


PRAISE = {
    "Walk to the beach and town": ["walk", "close to the beach", "location"],
    "Clean, bright home": ["spotless", "clean", "bright"],
    "Bikes and outdoor shower": ["bikes", "outdoor shower"],
    "Quick, helpful host": ["answered", "responsive", "within minutes"],
    "Easy parking": ["parking", "driveway"],
    "Good for families": ["family"],
}
COMPLAINTS = {
    "Slow or dropping Wi-Fi": (["wifi was slow", "wifi dropped"],
                               "Add a mesh extender for the back bedroom and list the speed."),
    "Street noise": (["noise"], "Mention it honestly and leave earplugs and a fan in the bedrooms."),
    "Firm beds": (["firm"], "Add mattress toppers, or say the beds are firm in the listing."),
}
LINES = {
    "Walk to the beach and town": "Guests walk everywhere: the beach is five minutes away.",
    "Bikes and outdoor shower": "Bikes for town and an outdoor shower for after the beach.",
    "Quick, helpful host": "Hosts who answer within minutes.",
    "Clean, bright home": "Guests call it spotless and bright.",
}


def _first_sentence_with(reviews, words):
    for r in reviews:
        for sent in re.split(r"(?<=[.!?])\s+", r):
            if any(w in sent.lower() for w in words):
                return sent
    return ""


def keyword_insights(reviews: list[str]) -> ReviewInsights:
    def count(words):
        return sum(1 for r in reviews if any(w in r.lower() for w in words))

    praise = [ReviewTheme(theme=t, count=count(w), quote=_first_sentence_with(reviews, w))
              for t, w in PRAISE.items() if count(w)]
    complaints = [ReviewTheme(theme=t, count=count(w), quote=_first_sentence_with(reviews, w), fix=f)
                  for t, (w, f) in COMPLAINTS.items() if count(w)]
    praise.sort(key=lambda x: -x.count)
    complaints.sort(key=lambda x: -x.count)
    lines = [LINES[p.theme] for p in praise if p.theme in LINES][:3]
    return ReviewInsights(praise=praise, complaints=complaints, listing_lines=lines)
