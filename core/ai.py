"""AI service layer.

Two interchangeable services with the same methods, including:
    diagnose(listing)                -> Diagnosis         (Gemini text + vision, one call)
    rewrite(listing, ...)            -> Rewrite           (Gemini text)
    answer(listing, question)        -> GuestReply        (Gemini, grounded in listing facts)
    answer_many(listing, questions)  -> list[GuestReply]  (one batched call for many questions)

GeminiService calls the real API. DemoService runs offline with rules and canned
results for the bundled sample, so the class demo works with no key or Wi-Fi.
"""
from __future__ import annotations

import hashlib
import os
import random
import re
import time
from dataclasses import dataclass
from enum import Enum

from . import prompts
from .market import competitors_text, keyword_gaps
from .personas import demo_personas
from .reviews import keyword_insights
from .variants import SeasonalSet, demo_seasonal
from .models import (Diagnosis, GuestReply, GuestReplyBatch, Listing, MarketReport, MarketRow, PhotoNote,
                     PersonaPanel, PhotoReview, ReviewInsights, Rewrite, Scores)

# Tried in order after GEMINI_MODEL (if set). Override with GEMINI_FALLBACK_MODELS="a,b,c".
FALLBACK_MODELS = ["gemini-3.6-flash", "gemini-3.5-flash"]
DEFAULT_MODEL = os.getenv("GEMINI_MODEL") or FALLBACK_MODELS[0]
TONES = ["Warm and casual", "Polished and upscale", "Short and punchy"]


# ---------------------------------------------------------------- errors

class AIErrorKind(str, Enum):
    BAD_KEY = "bad_key"
    MODEL_NOT_FOUND = "model_not_found"
    QUOTA = "quota"
    OVERLOADED = "overloaded"
    TIMEOUT = "timeout"
    NETWORK = "network"
    BAD_RESPONSE = "bad_response"
    BAD_REQUEST = "bad_request"
    UNKNOWN = "unknown"


# kind -> (host-facing message, short sidebar status)
ERROR_TEXT = {
    AIErrorKind.BAD_KEY: (
        "Google rejected the Gemini API key (invalid, revoked or not allowed to use Gemini).",
        "Key rejected by Google: update GEMINI_API_KEY in Streamlit secrets"),
    AIErrorKind.MODEL_NOT_FOUND: (
        "None of the configured Gemini models is served to this key any more.",
        "Model not available: set GEMINI_MODEL in Streamlit secrets to a current model"),
    AIErrorKind.QUOTA: (
        "The Gemini quota for this key is used up (free daily limit or per-minute rate). Try again later.",
        "Quota used up: wait, or use a key with more quota"),
    AIErrorKind.OVERLOADED: (
        "Gemini is overloaded or down right now. Try again in a minute.",
        "Gemini is overloaded right now: try again shortly"),
    AIErrorKind.TIMEOUT: (
        "Gemini took too long to answer, so the app stopped waiting.",
        "Gemini timed out: try again shortly"),
    AIErrorKind.NETWORK: (
        "The app couldn't reach Google's servers (network problem).",
        "Can't reach Google: network problem"),
    AIErrorKind.BAD_RESPONSE: (
        "Gemini answered, but not in the format the app expects.",
        "Gemini sent an unexpected answer"),
    AIErrorKind.BAD_REQUEST: (
        "Google refused the request as invalid.",
        "Google refused the request (see details)"),
    AIErrorKind.UNKNOWN: (
        "Something unexpected went wrong calling Gemini.",
        "Unexpected error (see details)"),
}

_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")


def _scrub(text: str, secrets=()) -> str:
    """Remove anything that looks like an API key from text shown to people."""
    for s in secrets:
        if s:
            text = text.replace(s, "[redacted]")
    return _KEY_PATTERN.sub("[redacted]", text)


class AIError(Exception):
    """A classified Gemini failure. Never contains the API key."""

    def __init__(self, kind: AIErrorKind, detail: str = "", model: str | None = None,
                 code: int | None = None):
        self.kind, self.detail, self.model, self.code = kind, detail, model, code
        self.message, self.status_line = ERROR_TEXT[kind]
        super().__init__(f"{self.message} [{self.details}]")

    @property
    def details(self) -> str:
        """Short technical line for an expandable details area."""
        bits = [self.kind.value]
        if self.code:
            bits.append(f"HTTP {self.code}")
        if self.model:
            bits.append(f"model={self.model}")
        if self.detail:
            bits.append(self.detail[:300])
        return " · ".join(bits)


def _type_names(exc) -> set[str]:
    return {c.__name__ for c in type(exc).__mro__}


def classify(exc: BaseException, model: str | None = None, secrets=()) -> AIError:
    """Map any exception from the AI layer to an AIError with a plain-English message."""
    if isinstance(exc, AIError):
        return exc
    names = _type_names(exc)
    text = _scrub(str(exc), secrets)
    code = getattr(exc, "code", None)
    code = code if isinstance(code, int) else None
    status = str(getattr(exc, "status", "") or "").upper()
    upper = text.upper()

    def make(kind):
        return AIError(kind, detail=f"{type(exc).__name__}: {text}"[:300], model=model, code=code)

    if code is not None or "APIError" in names:
        if ("API_KEY_INVALID" in upper or "API KEY" in upper or code in (401, 403)
                or status in ("UNAUTHENTICATED", "PERMISSION_DENIED")):
            return make(AIErrorKind.BAD_KEY)
        if code == 404 or status == "NOT_FOUND":
            return make(AIErrorKind.MODEL_NOT_FOUND)
        if code == 429 or status == "RESOURCE_EXHAUSTED":
            return make(AIErrorKind.QUOTA)
        if code == 504 or status == "DEADLINE_EXCEEDED":
            return make(AIErrorKind.TIMEOUT)
        if (code and code >= 500) or status in ("UNAVAILABLE", "INTERNAL"):
            return make(AIErrorKind.OVERLOADED)
        return make(AIErrorKind.BAD_REQUEST)
    if any("Timeout" in n for n in names) or isinstance(exc, TimeoutError):
        return make(AIErrorKind.TIMEOUT)
    if names & {"ConnectError", "NetworkError", "TransportError", "ProtocolError", "ConnectionError",
                "gaierror", "RemoteProtocolError"}:
        return make(AIErrorKind.NETWORK)
    if names & {"ValidationError", "JSONDecodeError", "EmptyResponse"}:
        return make(AIErrorKind.BAD_RESPONSE)
    # Plain exceptions that carry an HTTP-style message
    if "API_KEY_INVALID" in upper:
        return make(AIErrorKind.BAD_KEY)
    if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
        return make(AIErrorKind.QUOTA)
    if "503" in upper or "UNAVAILABLE" in upper:
        return make(AIErrorKind.OVERLOADED)
    return make(AIErrorKind.UNKNOWN)


class EmptyResponse(Exception):
    """Gemini returned no text (blocked or cut off)."""


# Kinds that mean "this model can't serve us; try the next one". Everything else stops,
# because another model won't fix a bad key, a used-up quota or a network outage.
# A timeout usually means that model is slow right now (high demand), so try the next one.
NEXT_MODEL_ON = {AIErrorKind.MODEL_NOT_FOUND, AIErrorKind.OVERLOADED, AIErrorKind.TIMEOUT}
RETRY_ON = {AIErrorKind.OVERLOADED}


def model_candidates(preferred: str | None = None) -> list[str]:
    """Ordered, de-duplicated models to try: GEMINI_MODEL (or `preferred`), then
    GEMINI_FALLBACK_MODELS (comma-separated) or the built-in fallbacks."""
    env_list = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()]
    order = [preferred or os.getenv("GEMINI_MODEL", "")] + (env_list or FALLBACK_MODELS)
    out = []
    for m in order:
        if m and m not in out:
            out.append(m)
    return out


# key fingerprint -> model that last worked (per server process; the key itself is never stored)
_WORKING_MODEL: dict[str, str] = {}


def key_fingerprint(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:16]


@dataclass
class Health:
    ok: bool
    model: str | None = None
    error: AIError | None = None

    @property
    def status_line(self) -> str:
        return f"Live AI: connected ({self.model})" if self.ok else self.error.status_line


# ---------------------------------------------------------------- Gemini

class GeminiService:
    name = "Gemini"
    is_demo = False

    def __init__(self, api_key: str, model: str | None = None, *, models: list[str] | None = None,
                 client=None, timeout_s: float | None = None, retries: int = 2,
                 backoff_s: float = 0.6, deadline_s: float = float(os.getenv("GEMINI_DEADLINE", "60")), sleep=time.sleep):
        self._secrets = (api_key,)
        self._fp = key_fingerprint(api_key or "")
        self.models = models or model_candidates(model)
        self.timeout_s = timeout_s or float(os.getenv("GEMINI_TIMEOUT", "30"))
        self.retries, self.backoff_s, self.deadline_s, self._sleep = retries, backoff_s, deadline_s, sleep
        if client is None:
            from google import genai  # imported here so demo mode needs no SDK
            from google.genai import types

            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
                timeout=int(self.timeout_s * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),  # retries are ours, and bounded
            ))
        self.client = client

    @property
    def model(self) -> str:
        """The model that last worked for this key, else the first candidate."""
        known = _WORKING_MODEL.get(self._fp)
        return known if known in self.models else self.models[0]

    def _ordered_models(self) -> list[str]:
        first = self.model
        return [first] + [m for m in self.models if m != first]

    def _with_models(self, call):
        """Run call(model) across the fallback models with bounded retries. Raises AIError."""
        start, last = time.monotonic(), None
        for model in self._ordered_models():
            for attempt in range(self.retries + 1):
                if last is not None and time.monotonic() - start > self.deadline_s:
                    raise last
                try:
                    out = call(model)
                    _WORKING_MODEL[self._fp] = model
                    return out
                except Exception as e:
                    last = classify(e, model=model, secrets=self._secrets)
                if last.kind not in RETRY_ON or attempt == self.retries:
                    break
                self._sleep(self.backoff_s * (2 ** attempt) + random.uniform(0, 0.25))
            if last.kind not in NEXT_MODEL_ON:
                raise last
        if last.kind == AIErrorKind.MODEL_NOT_FOUND:
            last.detail = f"tried {', '.join(self.models)}; " + last.detail
        raise last

    def _json(self, contents, schema):
        from google.genai import types

        def call(model):
            resp = self.client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.4,
                ),
            )
            if getattr(resp, "parsed", None) is not None:
                return resp.parsed
            if not getattr(resp, "text", None):
                raise EmptyResponse("empty response (blocked or cut off)")
            return schema.model_validate_json(resp.text)

        return self._with_models(call)

    def ping(self) -> Health:
        """One tiny live request to check key + model end to end. Never raises."""
        from google.genai import types

        def call(model):
            self.client.models.generate_content(
                model=model, contents="Reply with OK.",
                config=types.GenerateContentConfig(max_output_tokens=8, temperature=0))
            return model

        try:
            return Health(ok=True, model=self._with_models(call))
        except AIError as e:
            return Health(ok=False, model=e.model, error=e)

    def diagnose(self, listing: Listing) -> Diagnosis:
        from google.genai import types

        prompt = prompts.DIAGNOSE.format(rubric=prompts.RUBRIC, listing=listing.as_text())
        parts = [prompt] + [
            types.Part.from_bytes(data=p.data, mime_type=p.mime_type) for p in listing.photos
        ]
        return self._json(parts, Diagnosis)

    def rewrite(self, listing, diagnosis, extras, tone, instruction="") -> Rewrite:
        prompt = prompts.REWRITE.format(
            extras=", ".join(extras) or "none",
            issues="; ".join(diagnosis.issues) or "none",
            tone=tone,
            instruction=prompts.REFINE_LINE.format(text=instruction) if instruction else "",
            listing=listing.as_text(),
        )
        return self._json(prompt, Rewrite)

    def review_photos(self, listing: Listing) -> PhotoReview:
        from google.genai import types

        prompt = prompts.PHOTOS.format(listing=listing.as_text(),
                                       numbers=", ".join(str(i) for i in range(len(listing.photos))))
        parts = [prompt] + [
            types.Part.from_bytes(data=p.data, mime_type=p.mime_type) for p in listing.photos
        ]
        return self._json(parts, PhotoReview)

    def compare_market(self, listing: Listing, competitors: list[Listing]) -> MarketReport:
        prompt = prompts.MARKET.format(rubric=prompts.RUBRIC, yours=listing.as_text(),
                                       facts=listing.house_facts or "none",
                                       competitors=competitors_text(competitors))
        return self._json(prompt, MarketReport)

    def mine_reviews(self, listing: Listing, reviews: list[str]) -> ReviewInsights:
        prompt = prompts.REVIEWS.format(listing=listing.as_text(), reviews="\n".join(reviews))
        return self._json(prompt, ReviewInsights)

    def simulate_personas(self, view) -> PersonaPanel:
        from google.genai import types

        prompt = prompts.PERSONAS.format(
            title=view.title, opening=view.opening, amenities=", ".join(view.amenities) or "none",
            cover=view.cover_caption or (view.cover.name if view.cover else "no photo"),
            praise="; ".join(view.praise) or "no reviews given",
            complaints="; ".join(view.complaints) or "no reviews given",
            gaps="; ".join(view.gaps) or "not checked")
        parts = [prompt]
        if view.cover:
            parts.append(types.Part.from_bytes(data=view.cover.data, mime_type=view.cover.mime_type))
        return self._json(parts, PersonaPanel)

    def seasonal_refresh(self, listing: Listing) -> SeasonalSet:
        prompt = prompts.SEASONAL.format(listing=listing.as_text(), facts=listing.house_facts or "none")
        return self._json(prompt, SeasonalSet)

    def answer(self, listing: Listing, question: str) -> GuestReply:
        prompt = prompts.GUEST.format(
            listing=listing.as_text(), facts=listing.house_facts or "none", question=question
        )
        return self._json(prompt, GuestReply)

    def answer_many(self, listing: Listing, questions: list[str]) -> list[GuestReply]:
        """Answer many guest questions in ONE call (saves the free daily quota). Replies come
        back numbered; a missing number becomes an unanswered holding reply."""
        questions = list(questions)
        if not questions:
            return []
        prompt = prompts.GUEST_BATCH.format(
            listing=listing.as_text(), facts=listing.house_facts or "none", n=len(questions),
            questions="\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions)))
        batch = self._json(prompt, GuestReplyBatch)
        by_number = {r.number: r for r in batch.replies}
        out = []
        for i in range(len(questions)):
            r = by_number.get(i + 1)
            out.append(GuestReply(reply=r.reply, answered_from_listing=r.answered_from_listing) if r
                       else GuestReply(reply=NO_REPLY, answered_from_listing=False))
        return out


NO_REPLY = "Thanks for asking! I'll check with the host and get back to you shortly."


# ---------------------------------------------------------------- Demo

GENERIC = {"cozy", "nice", "great", "lovely", "charming", "comfortable", "relaxing", "perfect"}
FEATURES = {"beach", "walk", "view", "pool", "hot tub", "waterfront", "ocean", "harbor", "steps"}
RULE_WORDS = ("no smoking", "no parties", "check-in", "check-out", "leave it the way")

# What the bundled sample photos show (stands in for the vision model offline)
SAMPLE_PHOTO_FINDINGS = {
    "03_backyard": ["Beach chairs"],
    "04_porch": ["Two bikes"],
}

# Stand-in photo notes for the bundled sample (offline demo of the photo coach)
SAMPLE_PHOTO_NOTES = {
    "01_living": (4.5, "Living room with a striped sofa and the open kitchen behind",
                  "Clear the laptop, cables and remotes off the tables, then shoot level from the corner"),
    "02_bedroom": (7.0, "Double bed with a big picture window", ""),
    "03_backyard": (8.5, "Adirondack chair on the lawn above the beach", ""),
    "04_porch": (5.5, "Two bikes on the covered porch with rocking chairs",
                 "Stand back so the bikes and both rocking chairs fit; shoot in softer light"),
}
SAMPLE_MISSING_SHOTS = [
    "The outdoor shower your house facts mention (guests can't see it yet)",
    "The walk to Easton's Beach, the listing's biggest selling point",
    "The kitchen, since the description promises a full one",
    "The front of the house so guests can spot it on arrival",
]

SAMPLE_TITLE = "Cozy 3BR Newport Home Near Town"
# Extras the canned sample copy knows how to mention, in order (the sample photos show the chairs and bikes)
SAMPLE_EXTRAS = ["Outdoor shower", "Beach chairs", "Two bikes"]
SAMPLE_TONES = ["Warm and casual", "Polished and upscale", "Short and punchy"]
CHECK_TIMES = "Check-in 4pm · Check-out 10am"


def _join(items: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def sample_rewrite(tone: str, ticked) -> tuple[str, str]:
    """Polished demo copy for the bundled sample that mentions ONLY the extras the host ticked.

    Built from parts, so any combination of ticks keeps the polished text (UX S1-5). No claim in
    it is contradicted by the sample reviews (no "fast Wi-Fi"), and every distance is in the
    house facts, so trusted_rewrite only asks the host to confirm the two walking times."""
    ticked = set(ticked)
    shower, chairs, bikes = ("Outdoor shower" in ticked, "Beach chairs" in ticked, "Two bikes" in ticked)

    if tone == "Warm and casual":
        tail = ("Outdoor Shower" if shower else "Bikes Included" if bikes else "Beach Chairs" if chairs
                else "Near Bellevue Ave")
        title = f"Sunny Walk-to-Beach Home · {tail}"
        gear = _join([g for g, on in (("the two bikes", bikes), ("the beach chairs", chairs)) if on])
        if gear and shower:
            day = (f"Grab {gear} from the garage, spend the day by the water, then rinse off in the "
                   "outdoor shower before dinner.")
        elif gear:
            day = f"Grab {gear} from the garage and spend the day by the water."
        elif shower:
            day = "Spend the day by the water, then rinse off in the outdoor shower before dinner."
        else:
            day = "Spend the day by the water, then stroll back for dinner in town."
        desc = "\n\n".join([
            "Leave the car in the driveway: from this three-bedroom Newport home, Easton's Beach is a "
            "5-minute walk and Bellevue Avenue is a 10-minute walk.",
            day,
            "Inside, three bedrooms sleep six: two queens and two twins. The full kitchen has everything "
            "for family meals, and the washer and dryer make longer stays easy.",
            "Free parking for two cars and self check-in with a keypad.",
            CHECK_TIMES,
        ])
        return title, desc

    if tone == "Polished and upscale":
        tail = "Private Outdoor Shower" if shower else "Bikes for Town" if bikes else "Near Bellevue Avenue"
        title = f"Walk to Easton's Beach · {tail}"
        items = [g for g, on in (("beach chairs", chairs), ("two bikes", bikes),
                                 ("a private outdoor shower", shower)) if on]
        verb = "is" if items == ["a private outdoor shower"] else "are"
        summer = f"{_cap(_join(items))} {verb} ready for summer days. " if items else ""
        desc = "\n\n".join([
            "A bright three-bedroom Newport home a 5-minute walk from Easton's Beach and a 10-minute walk "
            "from Bellevue Avenue's mansions and dining.",
            "Two queen bedrooms and a twin room sleep six. A full kitchen, in-unit laundry and Wi-Fi make "
            "it easy to settle in for a week.",
            summer + "Parking for two cars and keypad self check-in.",
            CHECK_TIMES,
        ])
        return title, desc

    # Short and punchy
    gear = [g for g, on in (("Bikes", bikes), ("Outdoor Shower", shower)) if on]
    title = "Walk to the Beach · " + (" & ".join(gear) or ("Beach Chairs" if chairs else "Near Town"))
    items = [g for g, on in (("bikes", bikes), ("beach chairs", chairs), ("an outdoor shower", shower)) if on]
    included = f"{_cap(_join(items))} included. " if items else ""
    desc = "\n\n".join([
        "Newport, on foot: a 5-minute walk to the beach, a 10-minute walk to Bellevue Ave.",
        "Sleeps 6. Full kitchen. Washer and dryer. Wi-Fi.",
        included + "Parking for two cars. Keypad self check-in.",
        CHECK_TIMES,
    ])
    return title, desc


# The full-extras version of each tone (kept for anything that reads the canned copy directly)
SAMPLE_REWRITES = {tone: sample_rewrite(tone, SAMPLE_EXTRAS) for tone in SAMPLE_TONES}

SYNONYMS = {
    "park": ["parking", "driveway", "car"],
    "car": ["parking", "driveway"],
    "wifi": ["wifi"], "internet": ["wifi"],
    "pet": ["pets"], "dog": ["pets"], "cat": ["pets"],
    "beach": ["beach"], "bike": ["bikes"], "shower": ["shower"],
    "check": ["check-in", "check-out", "keypad"], "arrive": ["check-in", "keypad"],
    "key": ["keypad", "code"], "sleep": ["sleeps", "queen"], "bed": ["queen", "twins"],
    "tub": ["tub"], "crib": ["pack-and-play"], "baby": ["pack-and-play"], "coffee": ["coffee"],
    "smok": ["smoking"], "party": ["parties"], "time": ["4pm", "10am"],
    # pre-booking questions (AI answer readiness)
    "wi-fi": ["wifi", "wi-fi", "mbps"], "speed": ["mbps"], "desk": ["desk", "workspace"],
    "work": ["desk", "workspace"], "town": ["walk", "avenue"], "far": ["walk", "minute", "mile"],
    "kitchen": ["kitchen", "stove", "oven", "cookware", "pots"], "cook": ["kitchen", "stove", "pots"],
    "washer": ["washer", "laundry"], "laundry": ["washer", "laundry"],
    "air cond": ["air condition", "a/c", "central air"], "a/c": ["air condition", "a/c"], "heat": ["heat"],
    "stair": ["stairs", "steps", "step-free", "floor"], "step": ["stairs", "steps", "step-free"],
    "quiet": ["quiet", "noise"], "noise": ["noise", "quiet"],
}


class DemoService:
    name = "Demo mode"
    is_demo = True

    # -- diagnose: rule-based rubric that mirrors prompts.RUBRIC
    def diagnose(self, listing: Listing) -> Diagnosis:
        issues, strengths = [], []
        title_l, desc_l = listing.title.lower(), listing.description.lower()
        town = listing.location.split(",")[0].strip().lower()

        t = 9.0
        if any(w in title_l for w in GENERIC):
            t -= 3; issues.append("Title is generic and easy to scroll past")
        if not any(w in title_l for w in FEATURES):
            t -= 2; issues.append("Title doesn't name a standout feature like the beach")
        if len(listing.title) > 50:
            t -= 1; issues.append("Title is longer than 50 characters")

        d = 9.5
        if town and town not in desc_l:
            d -= 1.5; issues.append("Description never mentions the location")
        if not re.search(r"\bminute|\bmile|\bwalk", desc_l):
            d -= 1.5; issues.append("No walking distances to the beach or town")
        if sum(desc_l.count(w) for w in GENERIC) >= 3:
            d -= 0.5; issues.append("Leans on vague adjectives instead of details")
        if any(w in desc_l for w in RULE_WORDS[:2] + RULE_WORDS[4:]):
            d -= 0.5; issues.append("House rules take up space in the pitch")
        if listing.word_count > 200:
            d -= 1; issues.append("Description is long; guests skim")

        extras = self._photo_extras(listing)
        a = 9.0 - 1.0 * len(extras)
        if len(listing.amenities) < 4:
            a -= 1; issues.append("Very few amenities listed")

        if t >= 8: strengths.append("Title is specific")
        if d >= 8: strengths.append("Description gives concrete details")
        if "free parking" in " ".join(listing.amenities).lower(): strengths.append("Free parking is listed")

        return Diagnosis(
            scores=Scores(title=max(t, 0), description=max(d, 0), amenities=max(a, 0)),
            issues=issues, strengths=strengths, photo_extras=extras,
        )

    def _photo_extras(self, listing: Listing) -> list[str]:
        listed = (" ".join(listing.amenities) + " " + listing.description).lower()
        found = []
        for p in listing.photos:
            for item in SAMPLE_PHOTO_FINDINGS.get(p.name, []):
                key = item.lower().replace("two ", "").rstrip("s")
                if key not in listed and item not in found:
                    found.append(item)
        return found

    # -- rewrite: polished copy for the sample (any combination of extras), template otherwise
    def rewrite(self, listing, diagnosis, extras, tone, instruction="") -> Rewrite:
        extras = list(extras)
        amenities = listing.amenities + [e for e in extras if e not in listing.amenities]
        if listing.title == SAMPLE_TITLE and tone in SAMPLE_TONES:
            title, desc = sample_rewrite(tone, [e for e in extras if e in SAMPLE_EXTRAS])
            others = [e for e in extras if e not in SAMPLE_EXTRAS]
            if others:
                desc += "\n\nAlso included: " + ", ".join(e.lower() for e in others) + "."
        else:
            town = listing.location.split(",")[0] or "Your"
            title = f"{town} Stay · {extras[0] if extras else listing.amenities[0] if listing.amenities else 'Great Location'}"[:50]
            desc = listing.description
            if extras:
                desc += "\n\nAlso included: " + ", ".join(e.lower() for e in extras) + "."
        changes = [
            "Title now leads with a standout feature instead of the city and bed count search already shows",
            "Opening line sells the location with walking distances",
            f"Added extras from your photos: {', '.join(extras).lower() or 'none'}",
            "Moved house rules out of the pitch",
        ]
        if instruction:
            changes.append("Demo mode: free-text changes are applied when a Gemini key is set")
        return Rewrite(title=title, description=desc, amenities=amenities, changes=changes)

    # -- photos: canned notes for the sample photos, neutral notes otherwise
    def review_photos(self, listing: Listing) -> PhotoReview:
        notes = []
        for i, p in enumerate(listing.photos):
            score, caption, fix = SAMPLE_PHOTO_NOTES.get(
                p.name, (6.0, "Photo of the home", "Photo coaching for your own photos needs a Gemini key"))
            notes.append(PhotoNote(index=i, score=score, caption=caption, fix=fix))
        order = sorted(range(len(notes)), key=lambda i: -notes[i].score)
        missing = SAMPLE_MISSING_SHOTS if listing.photos and listing.photos[0].name in SAMPLE_PHOTO_NOTES else []
        return PhotoReview(cover=order[0] if order else 0, order=order, photos=notes, missing=missing)

    # -- market: rubric scores for every listing plus keyword gaps
    def compare_market(self, listing: Listing, competitors: list[Listing]) -> MarketReport:
        rows = [MarketRow(name="Yours", scores=self.diagnose(listing).scores)]  # same score as step 2
        for i, c in enumerate(competitors):
            c = Listing(c.title, c.description, c.amenities, c.location or listing.location)
            rows.append(MarketRow(name=f"Competitor {i + 1}", scores=self.diagnose(c).scores))
        gaps, advantages = keyword_gaps(listing, competitors)
        return MarketReport(rows=rows, gaps=gaps, advantages=advantages)

    # -- reviews: keyword themes
    def mine_reviews(self, listing: Listing, reviews: list[str]) -> ReviewInsights:
        return keyword_insights(reviews)

    # -- personas: rules over exactly what a guest sees
    def simulate_personas(self, view) -> PersonaPanel:
        return demo_personas(view)

    # -- seasonal: templates from the host's facts
    def seasonal_refresh(self, listing: Listing) -> SeasonalSet:
        return demo_seasonal(listing)

    # -- answer: keyword retrieval over house facts
    def answer(self, listing: Listing, question: str) -> GuestReply:
        facts = [s.strip() for s in re.split(r"(?<=\.)\s+", listing.house_facts) if s.strip()]
        q = question.lower()
        terms = set()
        for k, v in SYNONYMS.items():
            if k in q:
                terms.update(v)
        best, best_score = None, 0
        for f in facts:
            score = sum(1 for t in terms if t in f.lower())
            if score > best_score:
                best, best_score = f, score
        if not best:
            return GuestReply(reply=NO_REPLY, answered_from_listing=False)
        opener = "Yes! " if q.startswith(("is there", "do you", "are there", "can i", "is it")) and not best.lower().startswith("no ") else ""
        return GuestReply(reply=f"{opener}{best}", answered_from_listing=True)

    def answer_many(self, listing: Listing, questions: list[str]) -> list[GuestReply]:
        """Answer several guest questions from the listing text plus house facts (like Airbnb's
        AI would), by looping the keyword answer(). Facts come first, so they win ties."""
        view = Listing(listing.title, listing.description, listing.amenities, listing.location,
                       f"{listing.house_facts} {listing.description}".strip(), listing.photos)
        return [self.answer(view, q) for q in questions]


def get_service(api_key: str | None, force_demo: bool = False):
    if api_key and not force_demo:
        return GeminiService(api_key)
    return DemoService()


def with_fallback(service, task):
    """Run task(service). If a live Gemini call fails (quota, network, bad key), rerun the
    same task in demo mode so the host still gets a result. Returns (result, AIError_or_None)."""
    try:
        return task(service), None
    except Exception as e:
        if service.is_demo:
            raise
        return task(DemoService()), classify(e, model=getattr(service, "model", None))
