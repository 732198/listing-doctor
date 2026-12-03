"""Paste your whole listing page: turn a select-all copy of the host's own listing page into a
clean draft listing that pre-fills the "Use my own listing" form.

Nothing is fetched or scraped: the host pastes text they copied themselves.

    extract_listing(service, raw_text)  -> ImportedListing   (one Gemini call live; rules in demo)
    extract_listing_rules(raw_text)     -> ImportedListing   (offline, also the live fallback)

Pure functions, no Streamlit.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from . import prompts

MAX_AI_CHARS = 20_000  # pasted pages run 15-40k characters; the listing itself is near the top and bottom


class ImportedListing(BaseModel):
    title: str = Field(default="", description="The listing's own title, copied exactly")
    description: str = Field(default="", description="The host's own description, copied word for word")
    location: str = Field(default="", description="Town and region, e.g. 'Camden, Maine'")
    amenities: list[str] = Field(default_factory=list, description="Items from the page's amenity list only")
    house_facts: str = Field(default="", description="House rules and practical facts, one short sentence per line")
    notes: list[str] = Field(default_factory=list, description="What could not be found on the page")

    @property
    def fact_lines(self) -> list[str]:
        return [f for f in self.house_facts.splitlines() if f.strip()]

    @property
    def word_count(self) -> int:
        return len(self.description.split())

    @property
    def is_empty(self) -> bool:
        return not (self.title or self.description or self.location or self.amenities or self.house_facts)

    def amenities_csv(self) -> str:
        """Amenities for the form's comma-separated field (commas inside a name would split it)."""
        return ", ".join(a.replace(",", " /") for a in self.amenities)

    def summary(self) -> str:
        """'Found: title ✓, description ✓ (152 words), 18 amenities, 6 house facts'."""
        def n(k, one, many):
            return f"{k} {one if k == 1 else many}"
        title = "title ✓" if self.title else "title ✗"
        desc = f"description ✓ ({self.word_count} words)" if self.description else "description ✗"
        loc = "location ✓" if self.location else "location ✗"
        return (f"Found: {title}, {desc}, {loc}, {n(len(self.amenities), 'amenity', 'amenities')}, "
                f"{n(len(self.fact_lines), 'house fact', 'house facts')}")


# ---------------------------------------------------------------- text helpers

def _norm(line: str) -> str:
    line = line.replace("’", "'").replace("‘", "'").replace(" ", " ").replace("​", "")
    return re.sub(r"[ \t]+", " ", line).strip()


def _key(line: str) -> str:
    return _norm(line).lower().rstrip(":").strip()


# Section headings (lowercased, no trailing colon)
ABOUT = {"about this space", "about this place", "about this home", "about this property", "about the property",
         "about this listing", "about this rental", "property description", "description", "overview",
         "about this house", "about this cottage", "about this apartment"}
SPACE = {"the space", "the property", "the home", "the house", "the cottage", "the apartment", "the unit"}
FACT_SECTIONS = {"guest access", "other things to note", "house rules", "things to know", "where you'll sleep",
                 "sleeping arrangements", "bedrooms", "rules", "policies", "check-in and checkout", "check in/out",
                 "bedrooms & beds", "bed sizes"}
AMENITY_SECTIONS = {"what this place offers", "amenities", "popular amenities", "what this home offers",
                    "property amenities", "amenities and features"}
LOCATION_SECTIONS = {"where you'll be", "location", "the neighborhood", "neighborhood", "getting around"}
STOP_SECTIONS = {"meet your host", "about the host", "about your host", "hosted by", "safety & property",
                 "safety and property", "cancellation policy", "reviews", "guest reviews", "availability",
                 "select check-in date", "select dates", "explore other options", "report this listing",
                 "you won't be charged yet", "reserve", "check availability", "co-hosts", "host details",
                 "during your stay", "similar listings", "more places to stay",
                 "things to do", "support", "hosting", "airbnb", "inspiration for future getaways",
                 "add dates for prices", "price details", "your trip", "show all photos"}
HEADINGS = ABOUT | SPACE | FACT_SECTIONS | AMENITY_SECTIONS | LOCATION_SECTIONS | STOP_SECTIONS

JUNK = {"share", "save", "saved", "show more", "show less", "read more", "more", "less", "show all photos",
        "view all photos", "reserve", "check availability", "translate", "translated", "show original",
        "skip to content", "airbnb", "vrbo", "anywhere", "any week", "add guests", "become a host",
        "airbnb your home", "log in", "sign up", "help center", "guest favorite", "superhost", "report this listing",
        "you won't be charged yet", "contact host", "message host", "message the host", "search", "menu",
        "wishlists", "trips", "messages", "profile", "account", "list your property", "trip boards",
        "book now", "request to book", "close", "back", "next", "previous", "map", "keyboard shortcuts",
        "map data", "terms", "privacy", "sitemap", "your privacy choices", "english (us)", "$ usd", "usd",
        "show price breakdown", "check-in", "checkout", "check out", "guests", "1 guest", "add date", "add dates",
        "clear dates", "total before taxes", "total", "cleaning fee", "airbnb service fee", "service fee",
        "taxes", "rare find!", "this is a rare find", "new", "·", "|", "•", "-", "—", "loading", "learn more",
        "show all amenities", "show all reviews", "get directions", "exact location provided after booking"}

_PRICE = re.compile(r"\$\s?\d[\d,]*(\.\d+)?|\b\d[\d,]*\s?(usd|eur|gbp)\b|€\s?\d|£\s?\d", re.I)
_RATING = re.compile(r"^(★\s*)?\d(\.\d+)?\s*(·|out of 5|stars?|\(\d)|^rated \d|^\d+ reviews?$|^\d(\.\d+)?$|"
                     r"^(cleanliness|accuracy|check-in|communication|location|value)\s*\d(\.\d)?$", re.I)
_SHOW_ALL = re.compile(r"^show all(\s+\d+)?\s+(amenities|reviews|photos)", re.I)
_REVIEW_START = re.compile(r"\b\d(\.\d+)? out of 5|^(★\s*)?\d\.\d+\s*·\s*\d+\s+reviews?$|^\d+\s+reviews?$|"
                           r"^guest favorite$|^show all \d+ reviews", re.I)
# Where the review block itself starts (the "4.9 · 87 reviews" line near the top is only a badge).
_REVIEWS_BLOCK = re.compile(r"\b\d(\.\d+)? out of 5|^show all \d+ reviews|^(guest )?reviews$", re.I)
_DATE_LINE = re.compile(r"^(\d+ (days?|weeks?|months?|years?) ago|(january|february|march|april|may|june|july|"
                        r"august|september|october|november|december) \d{4}|stayed (a few nights|about a week|"
                        r"one night|with (kids|a pet)))$", re.I)
_TIME = r"(\d{1,2}(:\d{2})?\s*(am|pm|a\.m\.|p\.m\.)|noon|midnight|\d{1,2}:\d{2})"
_CHECK = re.compile(rf"\b(check[- ]?in|checkout|check[- ]?out)\b.*{_TIME}|\bself check-?in\b|\bkeypad\b|\blockbox\b|"
                    r"\bsmart lock\b", re.I)
_RULE = re.compile(r"\b(\d+ guests? (maximum|max)|max(imum)? (of )?\d+ guests?|no pets|pets (allowed|welcome|not)|"
                   r"service animals|no smoking|smoking (allowed|not)|no parties|no events|parties|quiet hours|"
                   r"commercial photography|no (parties|events)|children|infants|suitable for)\b", re.I)
_FOOTER = re.compile(r"^(explore other options|inspiration for future getaways|support$|© ?\d{4}|"
                     r"similar (listings|homes)|more (places|homes) to stay|other homes|nearby stays)", re.I)
_PROPERTY_LINE = re.compile(r"^(entire|private|shared|room in|hotel room|tiny home|camper)\b.*\bin\s+(.+)$", re.I)
_GUEST_LINE = re.compile(r"\b\d+\s+guests?\b.*\b\d+\s+(bedrooms?|beds?|baths?|studio)\b", re.I)


def _is_junk(line: str) -> bool:
    k = _key(line)
    if not k or k in JUNK:
        return True
    if _SHOW_ALL.match(k) or _RATING.search(k) or _DATE_LINE.match(k):
        return True
    if _PRICE.search(k) and len(k.split()) <= 8:  # "$212 night", "$1,060", "$212 x 5 nights"
        return True
    if re.fullmatch(r"[\W\d_]+", k):  # bullets, numbers, separators
        return True
    return False


def _heading(line: str) -> str | None:
    k = _key(line)
    if k in HEADINGS:
        return k
    if k.startswith(("hosted by ", "meet your host", "explore other options", "things to do in",
                     "more places to stay", "where you'll be")):
        return "hosted by" if k.startswith("hosted by") else k if k.startswith("where you'll be") else "meet your host"
    return None


def _lines(raw: str) -> list[str]:
    return [_norm(x) for x in (raw or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]


def _sections(lines: list[str]) -> dict[str, list[list[str]]]:
    """Heading -> list of section bodies (a body is its lines up to the next heading)."""
    out: dict[str, list[list[str]]] = {}
    current: list[str] | None = None
    for line in lines:
        h = _heading(line)
        if h is not None:
            current = []
            out.setdefault("where you'll be" if h.startswith("where you'll be") else h, []).append(current)
            continue
        if current is not None:
            current.append(line)
    return out


def _paragraphs(body: list[str]) -> list[str]:
    """Body lines to paragraphs: drop junk, cut at review markers, merge lines split by blank lines."""
    paras, buf = [], []
    for line in body:
        if _REVIEW_START.search(line) or _FOOTER.match(line):
            break
        if not line:
            if buf:
                paras.append(" ".join(buf))
                buf = []
            continue
        if _is_junk(line):
            if buf:
                paras.append(" ".join(buf))
                buf = []
            continue
        buf.append(line)
    if buf:
        paras.append(" ".join(buf))
    return paras


def _dedupe_paragraphs(paras: list[str]) -> list[str]:
    """Airbnb shows a truncated preview and then the full text; keep each paragraph once."""
    out: list[str] = []
    for p in paras:
        stem = p.rstrip(". …").rstrip("...").strip()
        if any(stem and stem in q for q in out):
            continue
        out = [q for q in out if q.rstrip(". …").rstrip("...").strip() not in p]
        out.append(p)
    return out


def _fact(line: str) -> str:
    line = line.strip(" •·-–—").strip()
    return line if line.endswith((".", "!", "?")) else line + "."


def _first(seq):
    return next(iter(seq), None)


# ---------------------------------------------------------------- rules extractor

def extract_listing_rules(raw_text: str) -> ImportedListing:
    """Offline extractor for a select-all copy of a listing page. Never raises on odd input."""
    lines = _lines(raw_text)
    content = [x for x in lines if x]
    if not content:
        return ImportedListing(notes=["The paste was empty. Copy your whole listing page and paste it here."])
    # Everything from the footer / "other listings" area on is not the host's listing.
    cut = _first(i for i, x in enumerate(lines) if _FOOTER.match(x))
    if cut is not None:
        lines = lines[:cut]
    sec = _sections(lines)

    # Title: the line before "Share"/"Save" (Airbnb), else the first meaningful line.
    title = ""
    for i, x in enumerate(lines):
        if _key(x) in ("share", "save") and i > 0:
            prev = [y for y in lines[:i] if y and not _is_junk(y) and _heading(y) is None]
            if prev and 2 <= len(prev[-1].split()) <= 20:
                title = prev[-1]
                break
    if not title:
        for x in lines:
            if x and not _is_junk(x) and _heading(x) is None and 2 <= len(x.split()) <= 20 and len(x) <= 120 \
                    and not _PROPERTY_LINE.match(x) and not _GUEST_LINE.search(x) and not x.endswith(":"):
                title = x
                break

    # Description: "About this space" + "The space".
    paras = []
    for name in sorted(ABOUT) + sorted(SPACE):
        for body in sec.get(name, []):
            paras += _paragraphs(body)
    paras = _dedupe_paragraphs([p for p in paras if p != title])
    if not paras:  # no headed section: the longest prose block before any review marker
        stop = _first(i for i, x in enumerate(lines) if _REVIEWS_BLOCK.search(x)) or len(lines)
        cands = [p for p in _paragraphs(lines[:stop]) if len(p.split()) >= 25 and _heading(p) is None]
        paras = sorted(cands, key=lambda p: -len(p.split()))[:1]
    description = "\n\n".join(paras)

    # Amenities: "What this place offers" until "Show all N amenities".
    amenities: list[str] = []
    for name in AMENITY_SECTIONS:
        for body in sec.get(name, []):
            for x in body:
                k = _key(x)
                if _SHOW_ALL.match(k) or _REVIEW_START.search(x) or _FOOTER.match(x):
                    break
                if not x or _is_junk(x) or k.startswith(("unavailable", "not included")) \
                        or len(x) > 60 or len(x.split()) > 8 or x.endswith("."):
                    continue
                if k in _CATEGORY_HEADINGS:  # group headings inside the "Show all amenities" view
                    continue
                name_ = x.strip(" •·-–—")
                if name_.lower() not in (a.lower() for a in amenities):
                    amenities.append(name_)

    # House facts: rules + practical facts from the fact sections and anywhere they appear.
    facts: list[str] = []

    def add(x):
        f = _fact(x)
        if len(f) > 3 and f.lower() not in (y.lower() for y in facts):
            facts.append(f)

    guest_line = _first(x for x in lines if _GUEST_LINE.search(x) and len(x) < 80)
    if guest_line:
        add(re.sub(r"\s*[·•|]\s*", ", ", guest_line))
    for name in ("where you'll sleep", "sleeping arrangements", "bedrooms", "bedrooms & beds", "bed sizes"):
        for body in sec.get(name, []):
            items = [x for x in body if x and not _is_junk(x)]
            for i in range(0, len(items) - 1, 2):
                if re.search(r"\b(bed|sofa|crib|futon|bunk)", items[i + 1], re.I) and len(items[i]) < 40:
                    add(f"{items[i]}: {items[i + 1]}")
    for name in ("house rules", "things to know", "rules", "policies", "check-in and checkout", "check in/out",
                 "guest access", "other things to note"):
        for body in sec.get(name, []):
            for x in body:  # one rule or fact per line on a copied page
                if _REVIEW_START.search(x) or _FOOTER.match(x):
                    break
                if x and not _is_junk(x):
                    add(x if len(x) <= 300 else x[:297].rsplit(" ", 1)[0] + "...")
    # Check-in/out and rule lines in the highlights near the top (before any review text).
    in_desc = description.lower()
    first_review = _first(i for i, x in enumerate(lines) if _REVIEWS_BLOCK.search(x)) or len(lines)
    for x in lines[:first_review]:
        if not x or len(x) > 120 or x.lower() in in_desc or _key(x) in JUNK:
            continue
        if _CHECK.search(x) or (_RULE.search(x) and len(x) < 60):
            add(x)
    for a in amenities:
        if re.search(r"\bmbps\b", a, re.I):
            add(a)
    house_facts = "\n".join(facts)

    # Location: "Where you'll be", else "Entire home in X".
    location = ""
    for body in sec.get("where you'll be", []) + sec.get("location", []):
        for x in body:
            if x and not _is_junk(x) and len(x) <= 80 and "," in x and not x.endswith("."):
                location = x
                break
        if location:
            break
    if not location:
        m = _first(_PROPERTY_LINE.match(x) for x in lines if x and _PROPERTY_LINE.match(x))
        if m:
            location = m.group(2).strip(" .")
    location = re.sub(r",\s*(united states|usa|us)$", "", location, flags=re.I)

    return _with_notes(ImportedListing(title=title, description=description, location=location,
                                       amenities=amenities, house_facts=house_facts))


_CATEGORY_HEADINGS = {"bathroom", "bedroom and laundry", "kitchen and dining", "entertainment", "family",
                      "heating and cooling", "home safety", "internet and office", "location features", "outdoor",
                      "parking and facilities", "services", "scenic views", "not included"}


def _with_notes(r: ImportedListing) -> ImportedListing:
    notes = [n for n in r.notes if n.strip()]
    missing = [("title", not r.title, "Couldn't find the title. Type it in below."),
               ("description", not r.description,
                "Couldn't find the description (the \"About this space\" text). Paste it in below."),
               ("location", not r.location, "Couldn't find the town. Add it below."),
               ("amenities", not r.amenities,
                "Couldn't find the amenity list. Open \"Show all amenities\" before copying, or type them in."),
               ("facts", not r.house_facts,
                "Couldn't find house rules or check-in times. Add them so guest answers are right.")]
    for _, gone, text in missing:
        if gone and text not in notes:
            notes.append(text)
    return r.model_copy(update={"notes": notes})


# ---------------------------------------------------------------- live (Gemini) extractor

def trim_for_ai(raw_text: str, limit: int = MAX_AI_CHARS) -> str:
    """Drop obvious junk lines and the footer, then keep the head and tail if still too long.
    The listing's title, description and amenities sit near the top; rules and location near the end."""
    lines = _lines(raw_text)
    cut = _first(i for i, x in enumerate(lines) if _FOOTER.match(x))
    if cut is not None and cut > len(lines) // 3:
        lines = lines[:cut]
    kept, prev = [], None
    for x in lines:
        if x and _key(x) in JUNK:
            continue
        if x == prev:
            continue
        kept.append(x)
        prev = x
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    if len(text) <= limit:
        return text
    head = int(limit * 0.7)
    tail = limit - head - 20
    return text[:head].rsplit("\n", 1)[0] + "\n[...]\n" + text[-tail:].split("\n", 1)[-1]


def _squash(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def _clean_live(r: ImportedListing, raw_text: str) -> ImportedListing:
    """Tidy a live result, fill blanks from the rules extractor, and flag wording that isn't on the page."""
    amenities = []
    for a in r.amenities:
        a = a.strip(" •·-–—")
        if a and len(a) <= 60 and a.lower() not in (x.lower() for x in amenities):
            amenities.append(a)
    facts = "\n".join(_fact(f) for f in r.house_facts.splitlines() if f.strip(" •·-–—"))
    out = ImportedListing(title=r.title.strip(), description=r.description.strip(), location=r.location.strip(),
                          amenities=amenities, house_facts=facts, notes=[n.strip() for n in r.notes if n.strip()])
    page = _squash(raw_text)
    if out.description and _squash(out.description)[:80] not in page:
        out.notes.append("The description may have been reworded on the way in. Check it against your page.")
    if out.title and _squash(out.title) not in page:
        out.notes.append("The title isn't word for word what's on your page. Check it.")
    rules = None
    for field in ("title", "description", "location", "amenities", "house_facts"):
        if not getattr(out, field):
            rules = rules or extract_listing_rules(raw_text)
            if getattr(rules, field):
                setattr(out, field, getattr(rules, field))
    # Notes about fields that are now filled are stale.
    out.notes = [n for n in out.notes if not _stale(n, out)]
    return _with_notes(out)


def _stale(note: str, r: ImportedListing) -> bool:
    n = note.lower()
    if "find" not in n and "no " not in n and "missing" not in n and "not found" not in n:
        return False
    return any(word in n and bool(val) for word, val in (
        ("title", r.title), ("description", r.description), ("location", r.location), ("town", r.location),
        ("amenit", r.amenities), ("rule", r.house_facts), ("check-in", r.house_facts)))


def extract_listing(service, raw_text: str) -> ImportedListing:
    """Pasted listing page -> clean draft listing. Live: one Gemini call through service._json
    (model fallback and error classification included). Sample mode: the rules extractor.
    Live errors propagate so the app's ai() helper can fall back and say why."""
    raw_text = raw_text or ""
    if not raw_text.strip():
        return extract_listing_rules(raw_text)
    if getattr(service, "is_demo", False):
        return extract_listing_rules(raw_text)
    result = service._json(prompts.IMPORT.format(page=trim_for_ai(raw_text)), ImportedListing)
    if isinstance(result, dict):
        result = ImportedListing.model_validate(result)
    return _clean_live(result, raw_text)
