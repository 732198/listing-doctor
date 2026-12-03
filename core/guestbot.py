"""Ask Airbnb's AI: a simulator of what Airbnb's guest-facing AI will say about this listing.

Since 2026 Airbnb's own AI answers guests' pre-booking questions ("Ask about this home") from the
listing's PUBLIC text, and the host never sees the question. Hosts report it misreads listings
(a pool table becomes a "swimming pool"). This module answers guest questions the same way, from
the title, description and amenities only (never the private house facts), and then grades every
answer against what the host knows:

    Answered                 a listing sentence answers it (quoted verbatim)
    Guessing                 the AI inferred or hedged from a hint
    Wrong or overpromising   the answer contradicts the house facts or reviews, or claims
                             something nothing backs (trust.check_claims)
    Can't answer             the listing says nothing ("Not in your listing")

It also flags wording an AI is likely to misread, and proposes one-sentence fixes built only from
the house facts (or a [placeholder] the host fills in when the facts lack the answer).

Live: ONE batched Gemini call for any number of questions, through the service's own _json (model
fallback and error handling apply). Answers are cached per (listing hash, question), so reruns
never re-call Gemini. Demo: rules plus keyword grounding over the listing's sentences, no AI call.
Pure functions and dataclasses; no Streamlit.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace

from pydantic import BaseModel, Field

from . import prompts
from .models import Listing
from .readiness import GUEST_QUESTIONS, SPECS, topic_of
from .trust import UNSUPPORTED, check_claims

ANSWERED, GUESSING, WRONG, CANT = "Answered", "Guessing", "Wrong or overpromising", "Can't answer"
STATUSES = [ANSWERED, GUESSING, WRONG, CANT]
TONE = {ANSWERED: "good", GUESSING: "warn", WRONG: "bad", CANT: "bad"}
ICON = {ANSWERED: "✓", GUESSING: "~", WRONG: "!", CANT: "✕"}
NOT_IN_LISTING = "Not in your listing"


# ---------------------------------------------------------------- Gemini schemas

class GroundedItem(BaseModel):
    number: int = Field(description="The guest question's number, starting at 1")
    answer: str = Field(description="What the assistant tells the guest, in the question's language")
    status: str = Field(description='Exactly "answered", "guessing" or "cant_answer"')
    quotes: list[str] = Field(default_factory=list,
                              description="Exact listing sentences or amenity names relied on, verbatim English")
    language: str = Field(default="en", description="Two-letter language code of the question")


class GroundedBatch(BaseModel):
    answers: list[GroundedItem] = Field(description="One answer per question, in question order")


class MisreadItem(BaseModel):
    phrase: str = Field(description="Ambiguous words copied exactly from the listing")
    ai_might_say: str
    why: str
    clearer: str = Field(description="Clearer sentence; [placeholders] where the house facts lack detail")


class MisreadBatch(BaseModel):
    flags: list[MisreadItem] = Field(default_factory=list)


# ---------------------------------------------------------------- topics

@dataclass(frozen=True)
class Topic:
    name: str
    hints: tuple[str, ...]       # regexes: the listing touches the topic (enough to guess from)
    needs: tuple[str, ...]       # regexes: the listing actually answers it
    guess: str                   # what an assistant infers from a hint ({n} = number from the hint)
    placeholder: str             # host-fill sentence when the house facts lack the answer
    lost: str                    # why a gap costs a booking
    review: str                  # why a wrong answer costs a review
    facts: tuple[str, ...] = ()  # regexes a house fact must match to be proposed (default: needs)


TOPICS: dict[str, Topic] = {t.name: t for t in [
    Topic("Parking", (r"\bpark", r"driveway", r"garage", r"\bcars?\b"),
          (r"\bpark", r"driveway", r"garage"),
          "There seems to be parking, but the listing doesn't say where or for how many cars.",
          "Parking: [where guests park] for [number] cars.",
          "Guests driving in book the listing that says where they'll park.",
          "Promised parking that isn't there is a 1-star Accuracy review on night one.", (r"\bpark",)),
    Topic("Check-in", (r"check-?\s?in", r"arriv", r"keypad", r"lockbox"),
          (r"check-?\s?in (is )?(at |from )?\d", r"\d\s?(am|pm)", r"keypad", r"lockbox", r"self check-?in"),
          "Check-in details aren't spelled out; the host will probably share them after booking.",
          "Check-in is at [time], with [self check-in by keypad / host meets you].",
          "Late arrivals skip listings that don't say how they get in.",
          "A guest told 'self check-in' who has to wait for a key leaves an angry review."),
    Topic("Wi-Fi and workspace", (r"wi-?fi", r"internet", r"\bwork", r"\bdesk"),
          (r"mbps", r"gbps", r"\bdesk\b", r"workspace", r"dedicated work"),
          "Wi-Fi is listed, so you should be able to get online, but the listing doesn't give a speed "
          "or mention a desk.",
          "Wi-Fi is [speed] Mbps, and there [is / isn't] a desk for working.",
          "Remote workers book the listing that states a Wi-Fi speed.",
          "If the Wi-Fi can't handle video calls, a remote worker reviews you on it."),
    Topic("Beach and town", (r"beach", r"\btown\b", r"close to", r"\bnear\b", r"walk"),
          (r"\d+[- ]?(minute|min|mile|block)", r"(one|two|three|four|five|ten|fifteen)[- ](minute|mile|block)"),
          "It's described as close by, so it's probably a short trip, but the listing doesn't give a "
          "distance to the beach or town.",
          "[N]-minute walk to [the beach], [N]-minute walk to [town].",
          "'Close to town' loses to a competitor that says '5-minute walk to the beach'.",
          "If 'close' turns out to be a drive, guests mark you down on Location and Accuracy."),
    Topic("Beds", (r"\bbed", r"\d\s?br\b", r"sleeps", r"famil", r"groups?"),
          (r"sleeps \d", r"sleeps (two|three|four|five|six|seven|eight|ten)", r"\bqueen", r"\bking\b",
           r"\btwins?\b", r"\bbunk", r"sofa bed", r"double bed"),
          "It has {n} bedrooms, so it probably sleeps around {n2}, but the listing doesn't list the beds.",
          "Sleeps [N]: [list every bed, e.g. two queens and two twins].",
          "Families need the bed list to know everyone fits, or they book elsewhere.",
          "A family that finds a sofa bed instead of a real bed leaves a broken-expectation review."),
    Topic("Kitchen", (r"kitchen", r"\bcook"),
          (r"\bstove", r"\boven", r"\bpots\b", r"\bpans\b", r"cookware", r"full kitchen", r"fully equipped",
           r"coffee maker"),
          "There's a kitchen, so basic cooking should be possible, but the listing doesn't say what's in it.",
          "The kitchen has [stove, oven, pots and pans, coffee maker].",
          "Families planning to cook skip a kitchen they can't picture.",
          "A 'full kitchen' without an oven is a classic Accuracy complaint."),
    Topic("Pets", (r"\bpets?\b", r"\bdogs?\b", r"\bcats?\b"), (r"\bpets?\b", r"\bdogs?\b"),
          "Pets aren't mentioned, so it may be possible, but you should check with the host.",
          "[No pets / Dogs under 30 lb welcome with a $50 fee].",
          "Dog owners ask first; 'I don't know' sends them to a pet-friendly listing.",
          "A guest told pets are fine who arrives with a dog you don't allow: a cancellation and a bad review."),
    Topic("AC and heat", (r"air condition", r"\ba/?c\b", r"\bheat", r"\bfans?\b", r"cool"),
          (r"air condition", r"\ba/c\b", r"central air", r"mini-?split", r"\bheat(ing|er)?\b"),
          "Air conditioning isn't mentioned, so I can't confirm it.",
          "[Central air / Window A/C in the bedrooms / No air conditioning]; heat in [rooms].",
          "In July, no mention of A/C reads as 'no A/C'.",
          "Guests promised A/C who get a fan leave a review about the heat."),
    Topic("Laundry", (r"washer", r"dryer", r"laundry"), (r"washer", r"dryer", r"laundry"),
          "Laundry isn't mentioned.", "[Washer and dryer in the unit / No laundry on site].",
          "Week-long guests filter on laundry.", "Promised laundry that's coin-op down the street hurts Accuracy."),
    Topic("Kids and crib", (r"famil", r"\bkids?\b", r"child", r"\bbaby", r"crib"),
          (r"\bcrib", r"pack-?(and|n|&)-?play", r"high chair", r"travel cot"),
          "It's described as good for families, so it's likely set up for kids, but the listing doesn't "
          "mention a crib.",
          "[Pack-and-play and high chair available / No crib].",
          "Parents of babies need a crib answer before they book.",
          "Arriving with a baby and no crib is a 1-star stay."),
    Topic("Stairs and access", (r"stair", r"\bsteps?\b", r"floor", r"level", r"elevator"),
          (r"stair", r"\d+ steps", r"step-?free", r"single-?level", r"one level", r"elevator", r"ground floor"),
          "The listing doesn't describe stairs or access, so I can't say whether it's step-free.",
          "[Number] steps up to the front door; bedrooms are [upstairs / on one level].",
          "Older guests and parents with strollers need to know about stairs before booking.",
          "Guests told it's easy to get around who find steep stairs feel misled."),
    Topic("Noise", (r"relax", r"peaceful", r"tranquil", r"secluded", r"\bquiet", r"\bnois"),
          (r"\bquiet (street|hours|neighborhood|area)", r"street noise", r"\bnois(e|y)\b", r"quiet hours"),
          "It's described as a relaxing stay, so it should be quiet at night.",
          "[Quiet street / Some street noise on weekend nights]; quiet hours after [10pm].",
          "Light sleepers move on when nobody can say whether it's quiet.",
          "If reviews mention noise, an AI promising 'quiet' sets up the next 3-star review."),
    Topic("Pool", (r"\bpool\b", r"swim"), (r"swimming pool", r"\bpool\b(?!\s+table)", r"no pool"),
          "There's no mention of a pool, so I can't confirm one.",
          "[There's no swimming pool / Heated pool open May to September].",
          "Guests searching for a pool skip a listing that doesn't say.",
          "A guest promised a swimming pool who finds a billiards table: refund request and a 1-star "
          "Accuracy review."),
    Topic("Hot tub", (r"hot tub", r"jacuzzi", r"\bspa\b", r"\btub\b"), (r"hot tub",),
          "There's no mention of a hot tub, so I can't confirm one.",
          "[There's no hot tub / Private hot tub on the deck].",
          "Hot tub hunters filter for it and skip you.",
          "A 'hot tub' that turns out to be an indoor jetted bathtub is a guaranteed Accuracy complaint."),
    Topic("Smoking and parties", (r"smok", r"part(y|ies)", r"event"), (r"smok", r"part(y|ies)"),
          "House rules aren't spelled out.", "[No smoking, no parties].",
          "Groups planning an event need the rules up front.",
          "A guest told parties are fine who gets a noise complaint leaves an angry review."),
]}
FIX_BY_TOPIC = {s.topic: s.fix for s in SPECS}

# Spanish/French words that put a question on a topic (mapped to English words topic_of knows)
FOREIGN = {
    "estacionamiento": "parking", "aparcamiento": "parking", "aparcar": "parking", "coche": "car ",
    "stationnement": "parking", "garer": "parking", "voiture": "car ",
    "perro": "dog", "mascota": "pet", "chien": "dog", "animaux": "pet", "animal": "pet",
    "playa": "beach", "plage": "beach", "pueblo": "town", "centro": "town", "ville": "town",
    "cocina": "kitchen", "cuisine": "kitchen", "camas": "bed", "cama": "bed", "dormir": "sleep", "lit": "bed",
    "lavadora": "washer", "secadora": "dryer", "lave-linge": "washer", "machine à laver": "washer",
    "cuna": "crib", "bebé": "baby", "berceau": "crib", "lit bébé": "crib", "bébé": "baby",
    "escalera": "stair", "escalier": "stair", "ascensor": "elevator", "ascenseur": "elevator",
    "aire acondicionado": "air condition", "calefacción": "heat", "climatisation": "air condition",
    "chauffage": "heat", "ruido": "noise", "ruidoso": "noisy", "tranquilo": "quiet", "bruit": "noise",
    "calme": "quiet", "llegada": "check-in", "entrada": "check in", "arrivée": "check-in",
    "piscina": "pool", "piscine": "pool", "jacuzzi": "jacuzzi", "fumar": "smok", "fumer": "smok",
    "fiesta": "party", "fête": "party", "internet": "internet", "trabajar": "work", "travailler": "work",
}
EXTRA_ASKS = {"Pool": (r"\bpool", r"swim"), "Hot tub": (r"hot tub", r"jacuzzi", r"\bspa\b"),
              "Smoking and parties": (r"smok", r"part(y|ies)")}

ES = re.compile(r"[¿¡ñ]|\b(hay|puedo|podemos|tiene|está|cuántos|cuánto|dónde|el|los|las|una|para|con|se|"
                r"admiten|perros|playa|cama|camas|cocina|ruido|noche)\b", re.I)
FR = re.compile(r"\b(est-ce|il|elle|pouvons|peut-on|nous|vous|combien|où|une|des|avec|le|les|fait|nuit|"
                r"chien|plage|lit|cuisine|bruit|calme)\b|[àèêç]|\w-(il|t-il|on)\b|\s[?!]$|\bqu'", re.I)


def detect_language(text: str) -> str:
    """'es', 'fr' or 'en' from marker words (enough for a guest question; live Gemini also says)."""
    if re.search(r"[¿¡]", text):
        return "es"
    es, fr = len(ES.findall(text)), len(FR.findall(text))
    if max(es, fr) < 2:
        return "en"
    return "es" if es > fr else "fr"


def _englishish(question: str) -> str:
    q = question.lower()
    for word, en in sorted(FOREIGN.items(), key=lambda kv: -len(kv[0])):
        q = q.replace(word, f" {en} ")
    return q


def question_topic(question: str) -> str | None:
    """Which topic a guest question (English, Spanish or French) is about, or None."""
    q = f" {_englishish(question)} "
    for name, pats in EXTRA_ASKS.items():
        if any(re.search(p, q) for p in pats) and "table" not in q:
            return name
    return topic_of(q)


# ---------------------------------------------------------------- the listing's public text

def public_units(listing: Listing) -> list[str]:
    """The listing's public text as quotable units: the title, each description sentence and each
    amenity. Every unit is a verbatim substring of public_text(listing)."""
    units = [listing.title.strip()] if listing.title.strip() else []
    for para in listing.description.splitlines():
        units += [s.strip() for s in re.split(r"(?<=[.!?])\s+", para) if s.strip()]
    units += [a.strip() for a in listing.amenities if a.strip()]
    return units


def public_text(listing: Listing) -> str:
    """Everything a guest-facing AI sees: title, description, amenities. No house facts."""
    return f"{listing.title}\n{listing.description}\nAmenities: {', '.join(listing.amenities)}"


def listing_hash(listing: Listing) -> str:
    return hashlib.sha256(public_text(listing).encode()).hexdigest()[:16]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _hits(text: str, patterns) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in patterns)


def verify_quotes(listing: Listing, quotes) -> list[str]:
    """Keep only quotes that really are in the public listing, returned exactly as written there
    (a case or whitespace difference is repaired; anything paraphrased or translated is dropped)."""
    text = public_text(listing)
    out = []
    for q in quotes or []:
        q = (q or "").strip().strip('"“”«» ')
        if len(q) < 3:
            continue
        if q in text:
            found = q
        else:
            pat = r"\s+".join(re.escape(w) for w in q.split())
            m = re.search(pat, text, re.I)
            found = m.group(0) if m else None
        if found and found not in out:
            out.append(found)
    return out


# ---------------------------------------------------------------- answers

@dataclass
class RawAnswer:
    """What the guest-facing AI said, before the host-side risk check (this is what gets cached)."""
    answer: str
    status: str            # ANSWERED, GUESSING or CANT
    quotes: list[str]
    language: str = "en"


@dataclass
class GroundedAnswer:
    question: str
    answer: str
    status: str
    quotes: list[str]                  # verbatim listing text; empty means "Not in your listing"
    topic: str = ""
    language: str = "en"
    why_it_matters: str = ""           # for risky answers: the lost booking or the bad review
    risk: str = ""                     # for Wrong: what contradicts it
    fix: str = ""                      # host action

    @property
    def grounding(self) -> list[str]:
        return self.quotes or [NOT_IN_LISTING]

    @property
    def risky(self) -> bool:
        return self.status != ANSWERED


@dataclass
class BotReport:
    answers: list[GroundedAnswer]

    def count(self, status: str) -> int:
        return sum(1 for a in self.answers if a.status == status)

    @property
    def score(self) -> int:
        return self.count(ANSWERED)

    @property
    def total(self) -> int:
        return len(self.answers)

    @property
    def label(self) -> str:
        return f"{self.score}/{self.total} answered"

    def by_question(self) -> dict[str, GroundedAnswer]:
        return {a.question: a for a in self.answers}


# -- demo answerer: keyword grounding over the public sentences

L10N = {
    "es": {"says": 'Según el anuncio: "{q}"', "amenity": 'Sí, "{q}" aparece entre los servicios.',
           "guess": 'El anuncio menciona "{q}", así que probablemente sí, pero no lo confirma. ',
           "cant": "El anuncio no lo dice. Te recomiendo escribir al anfitrión antes de reservar.",
           "quiet": 'Se describe como una estancia relajante ("{q}"), así que debería ser tranquilo por la noche.',
           "misread": 'Sí, el anuncio menciona una piscina: "{q}"', "misread_tub": 'Sí, hay jacuzzi: "{q}"'},
    "fr": {"says": "D'après l'annonce : « {q} »", "amenity": "Oui, « {q} » figure parmi les équipements.",
           "guess": "L'annonce mentionne « {q} », donc probablement oui, mais ce n'est pas confirmé. ",
           "cant": "L'annonce ne le précise pas. Je vous conseille d'écrire à l'hôte avant de réserver.",
           "quiet": "Le séjour est décrit comme reposant (« {q} »), donc ce devrait être calme la nuit.",
           "misread": "Oui, l'annonce mentionne une piscine : « {q} »", "misread_tub": "Oui, il y a un jacuzzi : « {q} »"},
}
LOWER_FIRST = ("the ", "there ", "it ", "this ", "check-in ", "guests ", "we ")
CANT_EN = "The listing doesn't say. You may want to message the host before booking."


def _misread_trap(listing: Listing, topic: str | None) -> str | None:
    """The public unit an assistant would misread for this topic (pool table -> pool), if any."""
    for rule in MISREAD_RULES:
        if rule.trap_topic and rule.trap_topic == topic:
            for u in public_units(listing):
                if re.search(rule.pattern, u, re.I) and not _hits(public_text(listing), rule.truth):
                    return u
    return None


def _say(quotes: list[str], listing: Listing, lang: str) -> str:
    amen = {a.strip() for a in listing.amenities}
    if lang in L10N:
        q = quotes[0]
        return L10N[lang]["amenity" if q in amen else "says"].format(q=q)
    parts = []
    for i, q in enumerate(quotes):
        if i:
            parts.append(f'It also says: "{q}"')
        elif q in amen:
            parts.append(f"Yes, {q.lower()} is listed as an amenity.")
        elif q.lower().startswith(LOWER_FIRST):
            parts.append(f"According to the listing, {q[0].lower()}{q[1:]}")
        else:
            parts.append(f'The listing says: "{q}"')
    return " ".join(parts)


def demo_raw(listing: Listing, question: str) -> RawAnswer:
    """Answer one guest question from the PUBLIC listing only (rules + keyword grounding)."""
    lang = detect_language(question)
    topic = question_topic(question)
    units = public_units(listing)

    trap = _misread_trap(listing, topic)
    if trap:  # simulate the documented misread: a pool table read as a swimming pool
        if lang in L10N:
            key = "misread" if topic == "Pool" else "misread_tub"
            return RawAnswer(L10N[lang][key].format(q=trap), ANSWERED, [trap], lang)
        what = "a pool" if topic == "Pool" else "a hot tub"
        return RawAnswer(f'Yes! The listing mentions {what}: "{trap}"', ANSWERED, [trap], lang)

    if topic in TOPICS:
        t = TOPICS[topic]
        strong = [u for u in units if _hits(u, t.needs)]
        if strong:
            quotes = strong[:2]
            return RawAnswer(_say(quotes, listing, lang), ANSWERED, quotes, lang)
        weak = [u for u in units if _hits(u, t.hints)]
        if weak:
            quotes = weak[:2]
            if lang in L10N:
                text = (L10N[lang]["quiet"] if topic == "Noise" else L10N[lang]["guess"]).format(q=quotes[0])
                return RawAnswer(text.strip(), GUESSING, quotes, lang)
            m = re.search(r"(\d+)\s?(?:bedroom|br\b|bd\b)", " ".join(units), re.I)
            n = int(m.group(1)) if m else 0
            text = t.guess.format(n=n or "several", n2=n * 2 if n else "a few guests")
            return RawAnswer(text, GUESSING, quotes, lang)
        return RawAnswer(L10N[lang]["cant"] if lang in L10N else CANT_EN, CANT, [], lang)

    # Unknown topic: overlap of content words
    words = {w for w in re.findall(r"[a-záéíóúñàèêç-]{4,}", _englishish(question))} - STOP
    scored = sorted(((sum(1 for w in words if w in u.lower()), u) for u in units), key=lambda x: -x[0])
    if scored and scored[0][0] >= 2:
        quotes = [scored[0][1]]
        return RawAnswer(_say(quotes, listing, lang), ANSWERED, quotes, lang)
    if scored and scored[0][0] == 1:
        quotes = [scored[0][1]]
        text = (L10N[lang]["guess"].format(q=quotes[0]).strip() if lang in L10N else
                f'The listing only mentions "{quotes[0]}", so I can\'t say for sure.')
        return RawAnswer(text, GUESSING, quotes, lang)
    return RawAnswer(L10N[lang]["cant"] if lang in L10N else CANT_EN, CANT, [], lang)


STOP = {"there", "what", "where", "when", "which", "with", "have", "your", "this", "that", "does", "about",
        "from", "will", "would", "could", "should", "there's", "anything", "near", "much", "many", "they",
        "place", "home", "house", "listing", "stay", "guests"}


# -- live answerer: one batched Gemini call through the service's own _json

def _live_prompt(listing: Listing, questions: list[str]) -> str:
    view = (f"TITLE: {listing.title}\nDESCRIPTION: {listing.description}\n"
            f"AMENITIES: {', '.join(listing.amenities) or 'none listed'}")
    return prompts.GROUNDED_ANSWERS.format(
        listing=view, n=len(questions), questions="\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions)))


def _norm_status(s: str) -> str:
    s = (s or "").lower()
    if s.startswith("answer"):
        return ANSWERED
    if s.startswith("guess") or "infer" in s or "partial" in s:
        return GUESSING
    return CANT


def live_raw(service, listing: Listing, questions: list[str]) -> list[RawAnswer]:
    batch = service._json(_live_prompt(listing, questions), GroundedBatch)
    by_number = {a.number: a for a in batch.answers}
    out = []
    for i, q in enumerate(questions):
        a = by_number.get(i + 1)
        if a is None:
            out.append(RawAnswer(CANT_EN, CANT, [], detect_language(q)))
            continue
        status = _norm_status(a.status)
        quotes = verify_quotes(listing, a.quotes) if status != CANT else []
        if status == ANSWERED and not quotes:
            status = GUESSING  # claimed to be grounded, but nothing it quoted is in the listing
        out.append(RawAnswer(a.answer.strip(), status, quotes, (a.language or "en")[:2].lower()))
    return out


def is_live(service) -> bool:
    return not getattr(service, "is_demo", False) and hasattr(service, "_json")


# ---------------------------------------------------------------- risk: compare with what the host knows

QUIET_WORDS = re.compile(r"\b(tranquil[oa]?|calme|tranquille|silencioso|paisible)\b", re.I)
YES = re.compile(r"^\s*(yes|sí|si|oui)\b|\b(welcome|allowed|are fine|is fine|permitted|bienvenid|bienvenu)", re.I)
NEG = re.compile(r"\b(no|not|n't|non|pas)\b", re.I)
SLEEPS = re.compile(r"sleeps\s+(?:up to\s+)?(\d+)", re.I)


def _risk(listing: Listing, raw: RawAnswer, topic: str | None, complaints) -> str:
    """Why this answer is wrong or overpromising ("" if nothing contradicts it)."""
    text = QUIET_WORDS.sub("quiet", raw.answer)
    facts = listing.house_facts or ""
    # 1. a documented misread (pool table -> pool): only when the answer affirms it ("Yes, there's a
    #    pool"), not when it reads the listing right ("a pool table, but no swimming pool")
    affirms = bool(re.match(r"\s*(yes|sí|si|oui)\b", raw.answer, re.I)) or not NEG.search(raw.answer)
    for rule in MISREAD_RULES:
        if (affirms and rule.trap_topic and rule.trap_topic == topic
                and any(re.search(rule.pattern, q, re.I) for q in raw.quotes)):
            if not _hits(public_text(listing) + " " + facts, rule.truth):
                return f'Misread: the listing says "{rule.example}", not {rule.trap_topic.lower()}.'
    # 2. a claim that nothing backs, or that reviews contradict (the app's trust check)
    bad = [c for c in check_claims(text, listing, strict=False, complaints=tuple(complaints))
           if c.status == UNSUPPORTED]
    if bad:
        return f'Claims "{bad[0].claim}". {bad[0].evidence}.'
    # 3. a yes where the house facts say no (No pets, No parties...)
    # "No, pets are not allowed" contains "allowed" but is a no: only an explicit yes, or a
    # yes-word with no negation, counts.
    says_yes = (bool(re.match(r"\s*(yes|sí|si|oui)\b", raw.answer, re.I))
                or (bool(YES.search(raw.answer)) and not NEG.search(raw.answer)))
    if topic in TOPICS and says_yes:
        for s in _sentences(facts):
            if re.match(r"\s*no\b", s, re.I) and _hits(s, TOPICS[topic].hints):
                return f'Your house facts say: "{s}"'
    # 4. a different capacity than the house facts
    said, known = SLEEPS.search(text), SLEEPS.search(facts)
    if said and known and said.group(1) != known.group(1):
        return f'Says it sleeps {said.group(1)}; your house facts say "{known.group(0)}".'
    return ""


def grade(listing: Listing, question: str, raw: RawAnswer, complaints=()) -> GroundedAnswer:
    """Turn what the AI said into a graded answer with grounding, risk and the host's fix."""
    topic = question_topic(question)
    status = raw.status
    quotes = verify_quotes(listing, raw.quotes) if status != CANT else []
    if status == ANSWERED and not quotes:
        status = GUESSING
    risk = _risk(listing, raw, topic, complaints) if status != CANT else ""
    if risk:
        status = WRONG
    t = TOPICS.get(topic or "")
    why = ""
    if status == WRONG:
        why = t.review if t else "A guest who books on a wrong answer leaves a broken-expectation review."
    elif status in (GUESSING, CANT):
        why = t.lost if t else "A guest who can't get an answer books a listing that has one."
    fix = "" if status == ANSWERED else (FIX_BY_TOPIC.get(topic or "") or
                                         f'Answer "{question}" in your listing')
    return GroundedAnswer(question, raw.answer, status, quotes, topic or "", raw.language, why, risk, fix)


# ---------------------------------------------------------------- ask (batched + cached)

def cache_key(service, listing: Listing, question: str) -> tuple:
    return ("live" if is_live(service) else "demo", listing_hash(listing), question.strip())


def ask_listing(service, listing: Listing, questions, *, complaints=(), cache: dict | None = None,
                public_only: bool = True) -> list[GroundedAnswer]:
    """Answer guest questions the way Airbnb's AI would: from the listing's public text only.

    Live services get ONE batched call for every question not already in `cache` (a dict, e.g.
    from Streamlit session state, keyed by (mode, listing hash, question)). The AI never sees the
    house facts; they are only used afterwards to grade each answer. public_only is always True
    (kept in the signature to make that explicit)."""
    if not public_only:
        raise ValueError("Airbnb's AI only sees the public listing")
    questions = [q.strip() for q in questions if q and q.strip()]
    cache = {} if cache is None else cache
    todo = [q for q in dict.fromkeys(questions) if cache_key(service, listing, q) not in cache]
    if todo:
        raws = live_raw(service, listing, todo) if is_live(service) else [demo_raw(listing, q) for q in todo]
        for q, r in zip(todo, raws):
            cache[cache_key(service, listing, q)] = r
    return [grade(listing, q, cache[cache_key(service, listing, q)], complaints) for q in questions]


def readiness(service, listing: Listing, questions=None, *, complaints=(), cache=None) -> BotReport:
    """The standard guest questions (readiness.GUEST_QUESTIONS), graded."""
    qs = list(GUEST_QUESTIONS if questions is None else questions)
    return BotReport(ask_listing(service, listing, qs, complaints=complaints, cache=cache))


@dataclass
class Change:
    question: str
    topic: str
    before: str
    after: str

    @property
    def direction(self) -> str:
        rank = {WRONG: 0, CANT: 1, GUESSING: 2, ANSWERED: 3}
        d = rank[self.after] - rank[self.before]
        return "better" if d > 0 else "worse" if d < 0 else "same"


def compare(before: BotReport, after: BotReport) -> list[Change]:
    a = after.by_question()
    return [Change(x.question, x.topic, x.status, a[x.question].status) for x in before.answers if x.question in a]


# ---------------------------------------------------------------- one-click fix

@dataclass
class FixProposal:
    topic: str
    sentence: str          # what to add to the listing; contains [placeholders] if not from_facts
    from_facts: bool
    facts_used: list[str] = field(default_factory=list)

    @property
    def needs_host(self) -> bool:
        return has_placeholder(self.sentence)


PRIVATE = re.compile(r"password|door code|\bcode is\b|\bpin\b|lockbox code|\b\d{4,6}\b", re.I)


def has_placeholder(text: str) -> bool:
    return bool(re.search(r"\[[^\]]*\]", text or ""))


def propose_fix(listing: Listing, question_or_topic: str) -> FixProposal:
    """A sentence for the listing that answers the topic, built ONLY from the house facts. When the
    facts don't have it, a [placeholder] sentence the host fills in. Private details (passwords,
    codes) are never proposed for the public listing."""
    topic = question_or_topic if question_or_topic in TOPICS else question_topic(question_or_topic)
    t = TOPICS.get(topic or "")
    if t is None:
        return FixProposal(topic or "", f'[Your answer to "{question_or_topic}"]', False)
    public = public_text(listing).lower()
    used = [s for s in _sentences(listing.house_facts)
            if _hits(s, t.facts or t.needs) and not PRIVATE.search(s) and s.lower() not in public]
    if used:
        return FixProposal(topic, " ".join(used[:2]), True, used[:2])
    return FixProposal(topic, t.placeholder, False)


def apply_fix(listing: Listing, sentence: str, *, from_facts: bool = True) -> Listing:
    """Copy of the listing with the sentence added as a new last paragraph of the description.
    Refuses an unfilled [placeholder]. A host-typed answer (not from the facts) is also saved to the
    house facts, so it's never lost and later checks can back it up."""
    sentence = (sentence or "").strip()
    if not sentence:
        raise ValueError("Nothing to add")
    if has_placeholder(sentence):
        raise ValueError("Fill in the [bracketed] parts first")
    if not sentence.endswith((".", "!", "?")):
        sentence += "."
    desc = f"{listing.description.rstrip()}\n\n{sentence}" if listing.description.strip() else sentence
    out = Listing(listing.title, desc, list(listing.amenities), listing.location, listing.house_facts,
                  listing.photos)
    return out if from_facts else out.with_fact(sentence)


def replace_text(listing: Listing, old: str, new: str) -> Listing:
    """Copy of the listing with one public sentence (title, description or an amenity) reworded."""
    new = (new or "").strip()
    if has_placeholder(new):
        raise ValueError("Fill in the [bracketed] parts first")
    title = listing.title.replace(old, new, 1) if old in listing.title else listing.title
    desc = listing.description.replace(old, new, 1) if old in listing.description else listing.description
    amen = [new if a.strip() == old else a for a in listing.amenities]
    return Listing(title, desc, amen, listing.location, listing.house_facts, listing.photos)


# ---------------------------------------------------------------- misread detector

@dataclass(frozen=True)
class _Rule:
    name: str
    pattern: str               # regex over a public unit
    ai_might_say: str
    why: str
    topic: str | None = None   # fix by adding a fact-based sentence on this topic
    reword: tuple[str, str] | None = None   # or fix by rewording (regex, replacement)
    unless: str | None = None  # skip the unit if this regex matches it (the detail is already there)
    unless_listing: str | None = None       # skip if this matches anywhere in the public text
    trap_topic: str | None = None           # a guest question on this topic triggers the misread
    truth: tuple[str, ...] = ()             # what would make the misread actually true
    example: str = ""


DIST = r"\d+[- ]?(minute|min|mile|block)|(one|two|three|four|five|ten|fifteen)[- ](minute|mile|block)"

MISREAD_RULES = [
    _Rule("pool table", r"\bpool table", "There's a pool at the home.",
          "Hosts report Airbnb's AI turning a pool table into a 'swimming pool'.",
          reword=(r"\bpool table", "billiards table"), trap_topic="Pool",
          truth=(r"swimming pool", r"\bpool\b(?!\s+table)(?!.*table)"), example="pool table"),
    _Rule("jetted tub", r"jetted tub|jacuzzi tub|whirlpool tub|soaking tub|jetted bath", "There's a hot tub.",
          "AI reads a jetted bathtub as an outdoor hot tub.",
          reword=(r"(jetted|jacuzzi|whirlpool|soaking) (tub|bath)", r"jetted bathtub (indoors, not a hot tub)"),
          trap_topic="Hot tub", truth=(r"hot tub",), example="jetted tub"),
    _Rule("near, no distance", r"\b(near|close to|steps (to|from)|minutes (to|from)|walking distance)\b",
          "It's a short walk to everything.",
          "'Near' with no distance lets the AI pick one (or call it beachfront).",
          topic="Beach and town", unless=DIST),
    _Rule("bedrooms, no beds", r"\d\s?(bedroom|br\b|bd\b)", "It sleeps 6 (a guess from the bedroom count).",
          "With no bed list, the AI guesses capacity from bedrooms.", topic="Beds",
          unless_listing=r"\bqueen|\bking\b|\btwins?\b|\bbunk|sofa bed|double bed"),
    _Rule("sleeps vs beds", r"sleeps \d+", "It sleeps that many in real beds.",
          "The listing's 'sleeps N' is more than its beds hold.", topic="Beds"),
    _Rule("parking, no details", r"\bparking\b", "There's free parking on site for your cars.",
          "'Parking' alone reads as free, on site, for any number of cars.", topic="Parking",
          unless=r"\d|two|three|driveway|garage|for \w+ cars?"),
    _Rule("families, no specifics", r"famil(y|ies)|kid[- ]friendly|child[- ]friendly|great for kids",
          "It's kid-friendly and safe for little ones.",
          "'Family-friendly' with no crib or stairs details reads as baby-proofed.", topic="Kids and crib",
          unless_listing=r"\bcrib|pack-?(and|n)-?play|high chair|stair"),
    _Rule("relaxing reads as quiet", r"relax|peaceful|tranquil|secluded", "It's quiet at night.",
          "An AI turns 'relaxing' into 'quiet', which reviews can contradict.", topic="Noise",
          unless_listing=r"quiet (street|hours)|street noise|\bnois"),
    _Rule("Wi-Fi, no speed", r"^wi-?fi$|\bwi-?fi\b", "The Wi-Fi is fast enough for work.",
          "Without a speed, the AI says it's fine for video calls.", topic="Wi-Fi and workspace",
          unless_listing=r"mbps|gbps"),
    _Rule("view reads as waterfront", r"(ocean|water|lake|sea|bay|harbor) views?",
          "It's waterfront.", "A partial view becomes 'oceanfront' in an AI summary.",
          reword=(r"(ocean|water|lake|sea|bay|harbor) views?", r"[partial / full] \1 view from [which room]")),
    _Rule("shared reads as private", r"\b(community|shared|resort) (pool|hot tub|gym)",
          "There's a private pool.", "AI summaries drop 'shared'.",
          reword=(r"\b(community|shared|resort) (pool|hot tub|gym)", r"shared \2 (not private)")),
]


@dataclass
class Misread:
    phrase: str             # verbatim from the listing
    unit: str               # the listing sentence (or amenity/title) it's in
    ai_might_say: str
    why: str
    clearer: str            # the proposed rewrite (may contain [placeholders])
    kind: str               # "replace" (reword unit -> clearer) or "add" (append clearer)
    topic: str = ""
    from_facts: bool = False
    source: str = "rules"   # "rules" or "gemini"

    @property
    def needs_host(self) -> bool:
        return has_placeholder(self.clearer)


def find_misreads(listing: Listing) -> list[Misread]:
    """Rules-based list of wording an AI is likely to misread, each with a clearer rewrite."""
    units, text, out, seen = public_units(listing), public_text(listing), [], set()
    for rule in MISREAD_RULES:
        if rule.unless_listing and re.search(rule.unless_listing, text, re.I):
            continue
        for u in units:
            m = re.search(rule.pattern, u, re.I)
            if not m or (rule.unless and re.search(rule.unless, u, re.I)):
                continue
            if rule.name == "sleeps vs beds" and not _sleeps_exceeds_beds(u, text):
                continue
            if rule.reword:
                clearer = re.sub(rule.reword[0], rule.reword[1], u, count=1, flags=re.I)
                item = Misread(m.group(0), u, rule.ai_might_say, rule.why, clearer, "replace", rule.trap_topic or "",
                               not has_placeholder(clearer))
            else:
                fix = propose_fix(listing, rule.topic)
                item = Misread(m.group(0), u, rule.ai_might_say, rule.why, fix.sentence, "add", rule.topic or "",
                               fix.from_facts)
            key = (rule.topic or rule.name, item.clearer)
            if key not in seen:
                seen.add(key)
                out.append(item)
            break  # one flag per rule
    return out


BED_SLEEPS = {"king": 2, "queen": 2, "double": 2, "full": 2, "twin": 1, "single": 1, "bunk": 2, "sofa bed": 2}
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "a": 1, "an": 1}


def bed_capacity(text: str) -> int:
    total = 0
    for m in re.finditer(r"\b(\d+|one|two|three|four|five|six|a|an)?\s*(king|queen|double|full|twin|single|bunk|sofa bed)s?\b",
                         text, re.I):
        n = m.group(1)
        n = int(n) if n and n.isdigit() else NUMW.get((n or "one").lower(), 1)
        total += n * BED_SLEEPS[m.group(2).lower()]
    return total


def _sleeps_exceeds_beds(unit: str, text: str) -> bool:
    m = re.search(r"sleeps (\d+)", unit, re.I)
    cap = bed_capacity(text)
    return bool(m and cap and int(m.group(1)) > cap)


def find_misreads_ai(service, listing: Listing) -> list[Misread]:
    """Rules plus, for a live service, ONE Gemini pass. Gemini flags must quote the listing; a
    'clearer' sentence that makes a claim nothing backs is replaced by a placeholder."""
    rules = find_misreads(listing)
    if not is_live(service):
        return rules
    prompt = prompts.MISREADS.format(
        listing=f"TITLE: {listing.title}\nDESCRIPTION: {listing.description}\n"
                f"AMENITIES: {', '.join(listing.amenities) or 'none listed'}",
        facts=listing.house_facts or "none")
    batch = service._json(prompt, MisreadBatch)
    have = {m.phrase.lower() for m in rules}
    units = public_units(listing)
    for f in batch.flags:
        found = verify_quotes(listing, [f.phrase])
        if not found or any(found[0].lower() in h or h in found[0].lower() for h in have):
            continue
        phrase = found[0]
        unit = next((u for u in units if phrase.lower() in u.lower()), phrase)
        clearer = f.clearer.strip()
        if not clearer or any(c.status == UNSUPPORTED for c in check_claims(clearer, listing, strict=False)):
            clearer = f"[Reword so it can't be misread: {phrase}]"
        kind = "replace" if unit in listing.description else "add"
        rules.append(Misread(phrase, unit, f.ai_might_say, f.why, clearer, kind, question_topic(phrase) or "",
                             False, "gemini"))
        have.add(phrase.lower())
    return rules


def apply_misread(listing: Listing, m: Misread, text: str | None = None) -> Listing:
    """Apply a misread fix (the host may have edited the clearer text)."""
    text = (text if text is not None else m.clearer).strip()
    if m.kind == "replace" and (m.unit in listing.description or m.unit in listing.title
                                or m.unit in listing.amenities):
        return replace_text(listing, m.unit, text)
    return apply_fix(listing, text, from_facts=m.from_facts)


# ---------------------------------------------------------------- suggested questions for the chat

SUGGESTED = [
    "Is there a pool?",
    "Is it quiet at night?",
    "Can we bring our dog?",
    "How far is it to the beach?",
    "How many beds are there?",
    "Is the Wi-Fi good enough for Zoom calls?",
    "¿Hay estacionamiento para dos coches?",
    "Est-ce qu'il y a un lit bébé pour notre fille ?",
]

PLANT_TRAP = "The game room has a pool table and the main bath has a jetted tub."
