"""Publish pack and house manual: the copy-ready deliverable at the end of the flow.

Templates only (no AI call). Built strictly from what the host gave: house facts, the chosen
draft, the photo order, the chosen fixes and replies drafted from the facts. Anything missing
becomes a clearly marked placeholder; codes, passwords, addresses and distances are never invented.
"""
from __future__ import annotations

import re

from .models import Listing, Rewrite

MANUAL_SECTIONS = [
    ("Check-in", ["check-in", "keypad", "arrival", "key "],
     "your check-in time and how guests get in (never put the door code in a shared file)"),
    ("Parking", ["parking", "driveway", "garage"], "where guests park and how many cars fit"),
    ("Wi-Fi", ["wifi", "wi-fi", "internet"], "the network name and where the password is kept"),
    ("House rules", ["no smoking", "no parties", "no pets", "pets", "quiet hours", "smoking", "parties"],
     "your house rules"),
    ("Checkout", ["check-out", "checkout"], "your check-out time and steps (trash, dishes, keys)"),
    ("Local favorites", ["walk to", "beach", "avenue", "restaurant", "cafe", "park "],
     "your favorite nearby places (only ones you've been to)"),
]
EMERGENCY = ("[Host to add: your phone number, the nearest urgent care, and where the fire extinguisher "
             "and first-aid kit are]")
COMMON_QUESTIONS = ["Is there parking?", "What time is check-in?", "What time is check-out?",
                    "Is there Wi-Fi?", "Can we bring our dog?", "How far is the beach?"]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def placeholder(what: str) -> str:
    return f"[Host to add: {what}]"


def house_manual(L: Listing) -> str:
    facts = _sentences(L.house_facts)
    used = set()
    lines = ["HOUSE MANUAL", "", "WELCOME",
             f"Welcome to {L.title}{', ' + L.location if L.location else ''}! Everything you need for your stay is below."]
    for name, words, missing in MANUAL_SECTIONS:
        hits = [f for f in facts if any(w in f.lower() for w in words)]
        used.update(hits)
        lines += ["", name.upper()] + ([f"- {h}" for h in hits] if hits else [placeholder(missing)])
    rest = [f for f in facts if f not in used]
    if rest:
        lines += ["", "GOOD TO KNOW"] + [f"- {f}" for f in rest]
    lines += ["", "EMERGENCY AND CONTACT", EMERGENCY, ""]
    return "\n".join(lines)


# Pre-arrival message sections: (label, words in a house fact, placeholder when missing)
ARRIVAL_SECTIONS = [
    ("Getting in", ["check-in", "keypad", "lockbox", "arrival", "key "],
     "your check-in time and how guests get in (send the door code separately, never in a shared file)"),
    ("Parking", ["parking", "driveway", "park "], "where to park and how many cars fit"),
    ("Wi-Fi", ["wifi", "wi-fi", "internet"], "the Wi-Fi network name and where the password is"),
    ("Checkout", ["check-out", "checkout"], "your check-out time and anything guests should do before leaving"),
    ("House rules", ["no smoking", "no parties", "no pets", "quiet hours", "smoking", "parties", "pets"],
     "the two or three house rules that matter most"),
]


def pre_arrival_message(L: Listing) -> str:
    """Warm message to send the morning of check-in, built ONLY from the house facts.

    Anything the facts don't cover becomes a [Host to add: ...] placeholder (same style as the
    house manual), so no time, code, address or distance is ever invented. A fact used in one
    section is not repeated in a later one."""
    facts = _sentences(L.house_facts)
    used: set[str] = set()
    place = f" in {L.location.split(',')[0].strip()}" if L.location.strip() else ""
    lines = [f"Hi {placeholder('guest first name')},", "",
             f"We're looking forward to hosting you{place} today! Here's everything you need for arrival.", ""]
    for label, words, missing in ARRIVAL_SECTIONS:
        hits = [f for f in facts if f not in used and any(w in f.lower() for w in words)]
        if not hits and label == "Checkout":  # "Check-in 4pm, check-out 10am." was used above
            m = next((re.search(r"check-?out[^.,;]*", f, re.I) for f in facts
                      if re.search(r"check-?out", f, re.I)), None)
            hits = [m.group(0)[:1].upper() + m.group(0)[1:].strip() + "."] if m else []
        used.update(hits)
        lines.append(f"{label}: " + (" ".join(hits) if hits else placeholder(missing)))
    lines += ["", "If anything is unclear, just reply to this message. Have a wonderful stay!", "",
              placeholder("your name")]
    return "\n".join(lines)


def reply_bank(L: Listing, chat=(), answer=None) -> list[tuple[str, str]]:
    """Saved answers: replies the host already drafted, plus common questions answered from the facts.
    `answer` is a rules-based answerer (DemoService.answer), so no AI calls are made here."""
    bank, asked = [], set()
    for q, r in chat:
        if r.answered_from_listing:
            bank.append((q, r.reply))
            asked.add(q.lower())
    for q in COMMON_QUESTIONS:
        if answer and q.lower() not in asked:
            r = answer(L, q)
            if r.answered_from_listing:
                bank.append((q, r.reply))
    return bank


def publish_pack(L: Listing, R: Rewrite | None, photo_order: list[str], fixes: list[str],
                 bank: list[tuple[str, str]], open_claims: list[str] = (), *,
                 include_pre_arrival: bool = True) -> str:
    """The copy-ready publish pack.

    R MUST be the trusted draft: the Rewrite returned by trust.trusted_rewrite(...)[0], never the
    raw AI draft. trusted_rewrite has already swapped every claim the host's facts don't back for
    safer wording, so nothing printed here can promise guests something unconfirmed. Claims still
    waiting for the host's tick go in open_claims and are listed as a checklist at the top.
    include_pre_arrival adds the pre-arrival message (built from house facts only)."""
    title, desc, amenities = (R.title, R.description, R.amenities) if R else (L.title, L.description, L.amenities)
    lines = ["LISTING DOCTOR PUBLISH PACK", ""]
    if not R:
        lines += ["Note: this is your original text. Write a new draft in step 6 first.", ""]
    if open_claims:
        lines += ["CHECK BEFORE PUBLISHING: these claims still need your confirmation:"]
        lines += [f"  [ ] {c}" for c in open_claims] + [""]
    lines += ["TITLE", title, "", "DESCRIPTION", desc, "", "AMENITIES"] + [f"- {a}" for a in amenities]
    lines += ["", "PHOTO ORDER (first is your cover)"]
    lines += [f"  [ ] {k + 1}. {n}" for k, n in enumerate(photo_order)] or ["  (no photos yet)"]
    lines += ["", "TOP FIXES"] + ([f"  [ ] {f}" for f in fixes[:3]] or ["  (none chosen)"])
    lines += ["", "GUEST REPLY BANK"] + ([f"Q: {q}\nA: {a}\n" for q, a in bank] or ["(no saved replies yet)"])
    if include_pre_arrival:
        lines += ["", "PRE-ARRIVAL MESSAGE (send the morning of check-in)", pre_arrival_message(L)]
    lines += ["", house_manual(L)]
    return "\n".join(lines)
