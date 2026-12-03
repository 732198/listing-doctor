"""AI Answer Readiness: "What Airbnb's AI will tell your guests."

Airbnb's "Ask about this home" answers guests' pre-booking questions from the listing, and the
host never sees the question. This runs the 12 questions guests ask most through the same
answerer the app uses for guest replies, then through the trust guard, and counts how many get a
real answer. Every gap comes with the host action that closes it.

Live: ONE batched Gemini call (service.answer_many). Demo: keyword answers, no AI call.
Sources for the question list: BiggerPockets host thread (Nov 2026) and Guesty's common-inquiries
list, via docs/research/customer-research.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import GuestReply, Listing
from .trust import guard_reply


@dataclass(frozen=True)
class _Spec:
    topic: str
    question: str
    fix: str
    area: str                  # Fix-first area for the gap card: "The stay" or "Description"
    needs: tuple[str, ...]     # a real answer mentions at least one of these (keyword answerer only)
    asks: tuple[str, ...]      # words that put a guest's own question on this topic


SPECS = [
    _Spec("Parking", "Is there parking, and how many cars fit?",
          "Add where guests park and how many cars fit (e.g. driveway for 2 cars) to your house facts",
          "Description", ("park", "driveway", "garage", "street"), ("park", "car ", "cars", "driveway")),
    _Spec("Check-in", "What time is check-in, and can we check in ourselves?",
          "Add your check-in time and how guests get in (e.g. keypad self check-in) to your house facts",
          "Description", ("check-in", "check in", "keypad", "lockbox", "4pm", "3pm", "pm"),
          ("check-in", "check in", "arrive", "arrival", "key", "door code", "lockbox")),
    _Spec("Wi-Fi and workspace", "How fast is the Wi-Fi, and is there somewhere to work?",
          "Add your Wi-Fi speed (e.g. 300 Mbps) and whether there's a desk to the description",
          "The stay", ("mbps", "desk", "workspace", "gbps"), ("wifi", "wi-fi", "internet", "desk", "work")),
    _Spec("Beach and town", "How far is it to the beach and into town?",
          "Add walking times to the beach and town (e.g. 5-minute walk to Easton's Beach) to your house facts",
          "Description", ("minute", "mile", "block", "walk"), ("beach", "town", "far", "walk", "distance")),
    _Spec("Beds", "What are the beds, and how many people does it sleep?",
          "List every bed and how many it sleeps (e.g. sleeps 6: two queens, two twins)",
          "Description", ("queen", "king", "twin", "sleeps", "bunk", "double", "sofa bed"),
          ("bed", "sleep")),
    _Spec("Kitchen", "Is the kitchen fully equipped for cooking?",
          "Say what the kitchen has (stove, oven, cookware, coffee maker)",
          "The stay", ("stove", "oven", "pots", "pans", "cookware", "full kitchen", "fully equipped"),
          ("kitchen", "cook")),
    _Spec("Pets", "Can we bring our dog?",
          "Add your pet policy (e.g. no pets, or dogs under 30 lb with a fee) to your house facts",
          "The stay", ("pet", "dog"), ("dog", "pet", "cat")),
    _Spec("AC and heat", "Is there air conditioning and heat?",
          "Add whether there's air conditioning and heat, and which rooms have it",
          "The stay", ("air condition", "a/c", "central air", "mini-split", "heat"),
          ("air condition", " ac", "a/c", "heat", "hot in", "cold")),
    _Spec("Laundry", "Is there a washer and dryer we can use?",
          "Add whether guests can use a washer and dryer (and if detergent is provided)",
          "The stay", ("washer", "dryer", "laundry"), ("washer", "dryer", "laundry")),
    _Spec("Kids and crib", "Do you have a crib or anything for a baby?",
          "Add what you have for kids (pack-and-play, high chair) or say you don't",
          "The stay", ("crib", "pack-and-play", "pack and play", "high chair"),
          ("crib", "baby", "toddler", "kid", "high chair")),
    _Spec("Stairs and access", "Are there stairs, or is it step-free?",
          "Describe the stairs exactly (e.g. 3 steps to the front door, bedrooms upstairs)",
          "The stay", ("stair", "steps", "step-free", "floor", "elevator", "single-level", "one level"),
          ("stair", "step", "wheelchair", "elevator", "accessible")),
    _Spec("Noise", "Is it quiet at night?",
          "Be upfront about noise (e.g. quiet street, some weekend street noise, quiet hours after 10pm)",
          "The stay", ("quiet", "noise", "noisy"), ("quiet", "noise", "noisy", "loud")),
]

GUEST_QUESTIONS: list[str] = [s.question for s in SPECS]
_BY_QUESTION = {s.question: s for s in SPECS}


@dataclass
class ReadinessItem:
    question: str
    reply: str          # what the AI would tell the guest (after the trust guard)
    answered: bool
    fix: str            # host action when not answered ("" when answered)
    topic: str = ""
    area: str = "The stay"
    flags: list[str] = field(default_factory=list)  # claims the trust guard blocked, if any


@dataclass
class ReadinessReport:
    items: list[ReadinessItem]

    @property
    def score(self) -> int:
        return sum(1 for i in self.items if i.answered)

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def gaps(self) -> list[ReadinessItem]:
        return [i for i in self.items if not i.answered]

    @property
    def label(self) -> str:
        return f"{self.score}/{self.total} answerable"


def _really_answers(spec: _Spec | None, reply: GuestReply) -> bool:
    """The keyword answerer can match the topic without answering (a Wi-Fi speed question answered
    with the Wi-Fi password). Require one of the topic's answer words."""
    if spec is None:
        return True
    text = reply.reply.lower()
    return any(w in text for w in spec.needs)


def answer_readiness(service, listing: Listing, questions: list[str] | None = None) -> ReadinessReport:
    """Ask every question in one batch and score what the AI could actually answer.

    A reply counts as answered only if the service says so, the trust guard lets it through (no
    promise the facts don't back), and, for the keyword (demo) answerer, it contains a real answer
    word for the topic. Questions outside GUEST_QUESTIONS get a generic fix.
    """
    questions = list(GUEST_QUESTIONS if questions is None else questions)
    replies = service.answer_many(listing, questions)
    strict_words = getattr(service, "is_demo", False)
    items = []
    for q, raw in zip(questions, replies):
        spec = _BY_QUESTION.get(q)
        reply, flags = guard_reply(listing, raw)
        answered = reply.answered_from_listing and (not strict_words or _really_answers(spec, reply))
        fix = "" if answered else (spec.fix if spec else f'Add the answer to "{q}" to your house facts')
        items.append(ReadinessItem(q, reply.reply, answered, fix, spec.topic if spec else q,
                                   spec.area if spec else "Description", [c.claim for c in flags]))
    return ReadinessReport(items)


# ---------------------------------------------------------------- learn loop

def topic_of(question: str) -> str | None:
    """Which common topic a guest's own question is about (None if it fits none)."""
    q = f" {question.lower()}"
    best, hits = None, 0
    for s in SPECS:
        n = sum(1 for w in s.asks if w in q)
        if n > hits:
            best, hits = s.topic, n
    return best


@dataclass
class RepeatQuestion:
    topic: str
    count: int
    examples: list[str]
    fix: str


def repeated_topics(questions, min_count: int = 2) -> list[RepeatQuestion]:
    """Group the questions guests actually asked (flagged or taught in the app) by topic. A topic
    asked min_count+ times means the listing or arrival message should answer it up front."""
    groups: dict[str, list[str]] = {}
    for q in questions:
        q = q.strip()
        t = topic_of(q) or re.sub(r"\s+", " ", q.lower()).strip("?!. ")
        if q:
            groups.setdefault(t, []).append(q)
    specs = {s.topic: s for s in SPECS}
    out = [RepeatQuestion(t, len(qs), qs[:3],
                          specs[t].fix if t in specs else f'Answer "{qs[0]}" in your listing and arrival message')
           for t, qs in groups.items() if len(qs) >= min_count]
    return sorted(out, key=lambda r: -r.count)
