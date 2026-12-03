"""Trust and accuracy guardrail: check listing and reply claims against the host's own facts.

Rules only (no AI call). A claim is:
- Supported: the house facts, listed amenities or confirmed photo extras back it up
  (risky claims such as distances also need the host to tick "confirm").
- Needs host confirmation: the facts mention it, but it's a claim guests hold hosts to.
- Unsupported: nothing the host gave backs it up, or guest reviews contradict it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import GuestReply, Listing, Rewrite

SUPPORTED, CONFIRM, UNSUPPORTED = "Supported", "Needs host confirmation", "Unsupported"

NUM = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty)"
WORD_NUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
            "eight": "8", "nine": "9", "ten": "10", "fifteen": "15", "twenty": "20"}
DISTANCE = re.compile(NUM + r"[- ](minute|min|mile|block)s?(?:[- ](?:walk|drive|stroll))?", re.I)

# label: (phrases in the text, words that count as evidence in the facts, risky, safer wording)
KEYWORD_CLAIMS = {
    "quiet": (["quiet"], ["quiet"], True, "Say what guests can expect instead, for example quiet hours"),
    "luxury": (["luxury", "luxurious"], ["luxury"], True, "Describe the actual finishes instead"),
    "beachfront": (["beachfront", "waterfront", "oceanfront", "on the beach"],
                   ["beachfront", "waterfront", "oceanfront"], True, "near the beach (host to confirm the distance)"),
    "fast Wi-Fi": (["fast wi-fi", "fast wifi", "high-speed", "high speed internet"],
                   ["fast", "mbps", "high-speed"], False, "Wi-Fi (add the measured speed)"),
    "kid-safe": (["kid-safe", "kid safe", "childproof", "child-proof", "baby-proof"],
                 ["childproof", "kid-safe", "baby-proof"], True, "list the specific items, like a pack-and-play"),
    "accessible": (["accessible", "wheelchair", "step-free", "no stairs"],
                   ["accessible", "wheelchair", "step-free", "no stairs"], True, "describe the entry steps and stairs exactly"),
    "free parking": (["free parking", "parking for"], ["parking"], False, "parking (host to confirm the details)"),
    "self check-in": (["self check-in", "keypad", "keyless"], ["self check-in", "keypad", "keyless"], False,
                      "check-in details sent before arrival"),
    "early check-in or late checkout": (["early check-in", "late check-out", "late checkout"],
                                        ["early check-in", "late check-out", "late checkout"], False,
                                        "remove unless the host offers it"),
    "family-friendly": (["family-friendly", "family friendly", "great for kids", "kid-friendly"],
                        ["pack-and-play", "crib", "high chair", "kids"], True,
                        "list what's there for kids, like a pack-and-play"),
    "remote work": (["perfect for remote work", "work from home", "remote-work ready"], ["desk", "workspace"], False,
                    "mention the desk and the measured Wi-Fi speed"),
    "easy access": (["easy access", "easy to access", "easy entry"], ["step-free", "no stairs", "ground floor",
                                                                       "elevator"], True,
                    "describe the entry steps exactly"),
}
# Review complaints that contradict a claim
CONTRADICTED_BY = {"fast Wi-Fi": ["wifi", "wi-fi"], "quiet": ["noise", "noisy", "loud"]}


@dataclass
class ClaimCheck:
    claim: str      # the exact phrase found in the text
    kind: str
    status: str
    evidence: str
    safer: str
    ident: str = ""  # what the host confirms; every wording of the same claim shares it

    @property
    def key(self) -> str:
        return self.ident or self.claim.lower()


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _norm_num(n: str) -> str:
    return WORD_NUM.get(n.lower(), n)


def _find_phrase(text: str, phrase: str) -> str | None:
    m = re.search(re.escape(phrase), text, re.I)
    return text[m.start():m.end()] if m else None


def check_claims(text: str, listing: Listing, confirmed: set[str] = frozenset(), extras=(),
                 complaints=(), strict: bool = True) -> list[ClaimCheck]:
    """Check every risky claim in text. strict=False (guest replies) treats facts as enough."""
    facts = listing.house_facts
    known = " ".join([facts, " ".join(listing.amenities), " ".join(extras)]).lower()
    out: list[ClaimCheck] = []

    for m in DISTANCE.finditer(text):
        num, unit = _norm_num(m.group(1)), m.group(2).lower()
        backing = next((s for s in _sentences(facts)
                        if any(_norm_num(x.group(1)) == num and x.group(2).lower().startswith(unit[:3])
                               for x in DISTANCE.finditer(s))), "")
        ident = f"distance:{num} {unit[:3]}"
        if backing and (not strict or ident in confirmed):
            status = SUPPORTED
        elif backing:
            status = CONFIRM
        else:
            status = UNSUPPORTED
        out.append(ClaimCheck(m.group(0), "distance", status,
                              f"House facts: {backing}" if backing else "Not in your house facts",
                              "short walk (host to confirm the time)", ident))

    for label, (phrases, evidence_words, risky, safer) in KEYWORD_CLAIMS.items():
        found = next((p for p in (_find_phrase(text, ph) for ph in phrases) if p), None)
        if not found:
            continue
        backing = next((s for s in _sentences(facts) if any(w in s.lower() for w in evidence_words)), "")
        if not backing and any(w in known for w in evidence_words):
            backing = "Listed amenity or confirmed photo extra"
        against = next((q for q in complaints if any(w in q.lower() for w in CONTRADICTED_BY.get(label, []))), "")
        if against:
            status, evidence = UNSUPPORTED, f'Guest review: "{against}"'
        elif backing and (not strict or not risky or label in confirmed):
            status, evidence = SUPPORTED, backing
        elif backing:
            status, evidence = CONFIRM, backing
        else:
            status, evidence = UNSUPPORTED, "Not in your house facts, amenities or confirmed photos"
        out.append(ClaimCheck(found, label, status, evidence, safer, label))
    return out


def check_amenities(rewrite: Rewrite, original: Listing, extras=()) -> list[ClaimCheck]:
    """Amenities the rewrite added that the host never gave or confirmed."""
    have = {a.lower() for a in list(original.amenities) + list(extras)}
    facts = original.house_facts.lower()
    out = []
    for a in rewrite.amenities:
        root = a.lower().replace("two ", "").rstrip("s")
        if a.lower() not in have and root not in facts:
            out.append(ClaimCheck(a, "amenity", UNSUPPORTED, "Not in your amenities, facts or confirmed photos",
                                  "remove it, or add it to your house facts if it's real"))
    return out


def check_rewrite(rewrite: Rewrite, original: Listing, confirmed=frozenset(), extras=(), complaints=()):
    text = f"{rewrite.title}\n{rewrite.description}"
    return check_claims(text, original, confirmed, extras, complaints) + check_amenities(rewrite, original, extras)


def apply_safer(rewrite: Rewrite, checks: list[ClaimCheck]) -> Rewrite:
    """Swap every claim that isn't Supported for its safer wording; drop unsupported amenities."""
    title, desc = rewrite.title, rewrite.description
    flagged = [c for c in checks if c.status != SUPPORTED]
    for c in flagged:
        if c.kind == "amenity":
            continue
        pattern = re.compile(re.escape(c.claim), re.I)
        title = pattern.sub(TITLE_SAFE.get(c.kind, c.safer.split(" (")[0]), title)
        desc = pattern.sub(c.safer, desc)
    drop = {c.claim for c in flagged if c.kind == "amenity"}
    changes = list(rewrite.changes)
    if flagged:
        changes.append(f"Softened {len(flagged)} claim(s) your facts don't back up yet")
    return Rewrite(title=title, description=desc, amenities=[a for a in rewrite.amenities if a not in drop],
                   changes=changes)


TITLE_SAFE = {"distance": "Short Walk", "beachfront": "Near the Beach"}

HOLDING = "Thanks for asking! I'll confirm that with the host and get back to you shortly."


def guard_reply(listing: Listing, reply: GuestReply) -> tuple[GuestReply, list[ClaimCheck]]:
    """If a drafted guest reply promises something the house facts don't back, swap in a holding
    reply and flag it for the host."""
    checks = [c for c in check_claims(reply.reply, listing, strict=False) if c.status == UNSUPPORTED]
    if not checks:
        return reply, []
    return GuestReply(reply=HOLDING, answered_from_listing=False), checks


# Family and accessibility clarity: things guests ask about that vague listings skip
CLARITY = [
    ("Stairs and entry steps", ["stairs", "steps up", "entry step", "ground floor", "elevator", "step-free"],
     "Say how many stairs or entry steps there are. It matters for older guests and strollers."),
    ("Workspace", ["desk", "workspace", "work table"], "Say whether there's a desk or table to work at."),
    ("Crib or high chair", ["crib", "pack-and-play", "high chair"], "Say whether there's a crib, pack-and-play or high chair."),
    ("Parking", ["parking", "driveway", "garage"], "Say where guests park and how many cars fit."),
    ("Quiet hours", ["quiet hours", "quiet after", "noise"], "Say if there are quiet hours, so guests know what to expect."),
]


@dataclass
class ClarityItem:
    topic: str
    covered: bool
    evidence: str   # the house fact that covers it, or the prompt for the host
    prompt: str


def clarity_check(listing: Listing) -> list[ClarityItem]:
    """Which family and accessibility questions the host's facts already answer. No AI call."""
    facts = _sentences(listing.house_facts)
    out = []
    for topic, words, prompt in CLARITY:
        hit = next((f for f in facts if any(w in f.lower() for w in words)), "")
        out.append(ClarityItem(topic, bool(hit), hit or prompt, prompt))
    return out
