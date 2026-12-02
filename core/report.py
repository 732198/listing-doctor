"""Comparison and report logic: tone comparison, score changes, word diff, report text.

Kept out of app.py so it can be tested without the UI.
"""
from __future__ import annotations

import difflib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .models import Diagnosis, Listing, Rewrite


@dataclass
class ToneResult:
    tone: str
    rewrite: Rewrite
    diagnosis: Diagnosis


def compare_tones(service, listing: Listing, diagnosis: Diagnosis, extras, tones) -> list[ToneResult]:
    """Write and re-score one draft per tone. Runs tones in parallel (live calls are slow).

    Returned best first: highest new overall score, ties keep the tone order.
    """
    def one(tone):
        r = service.rewrite(listing, diagnosis, extras, tone)
        return ToneResult(tone, r, service.diagnose(r.to_listing(listing)))

    with ThreadPoolExecutor(max_workers=len(tones)) as pool:
        results = list(pool.map(one, tones))
    return sorted(results, key=lambda x: -x.diagnosis.overall)


@dataclass
class ScoreChange:
    name: str
    before: float
    after: float

    @property
    def delta(self) -> float:
        return round(self.after - self.before, 1)


def score_changes(before: Diagnosis, after: Diagnosis) -> list[ScoreChange]:
    b, a = before.scores, after.scores
    return [
        ScoreChange("Overall", before.overall, after.overall),
        ScoreChange("Title", b.title, a.title),
        ScoreChange("Description", b.description, a.description),
        ScoreChange("Amenities", b.amenities, a.amenities),
    ]


def word_diff(old: str, new: str) -> list[tuple[str, str]]:
    """Word-level diff as (op, text) pairs; op is 'same', 'removed' or 'added'."""
    a, b = old.split(), new.split()
    out: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.append(("same", " ".join(a[i1:i2])))
            continue
        if i2 > i1:
            out.append(("removed", " ".join(a[i1:i2])))
        if j2 > j1:
            out.append(("added", " ".join(b[j1:j2])))
    return out


def added_amenities(original: Listing, rewrite: Rewrite) -> list[str]:
    have = {x.lower() for x in original.amenities}
    return [x for x in rewrite.amenities if x.lower() not in have]


def build_report(original: Listing, before: Diagnosis, rewrite: Rewrite, after: Diagnosis, tone: str) -> str:
    """Plain-text before and after report the host can download or share."""
    lines = ["LISTING DOCTOR REPORT", "", f"Tone: {tone}", "", "SCORES (out of 10)"]
    for c in score_changes(before, after):
        sign = "+" if c.delta >= 0 else ""
        lines.append(f"  {c.name:<12} {c.before:>4g} -> {c.after:<4g} ({sign}{c.delta:g})")
    lines += ["", "PROBLEMS FOUND IN THE ORIGINAL"] + [f"  - {i}" for i in before.issues or ["none"]]
    lines += ["", "TITLE", f"  Before: {original.title}", f"  After:  {rewrite.title}"]
    new = added_amenities(original, rewrite)
    lines += ["", "AMENITIES ADDED", "  " + (", ".join(new) if new else "none")]
    lines += ["", "WHAT CHANGED"] + [f"  - {c}" for c in rewrite.changes]
    lines += ["", "NEW LISTING", "", rewrite.as_download_text(), ""]
    return "\n".join(lines)
