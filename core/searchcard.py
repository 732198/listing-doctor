"""Search-card preview and Airbnb title rules.

Rules only (no AI call). The rules follow Airbnb's title guidance (Feb 2026, via
docs/research/customer-research.md): keep titles under 50 characters because small screens cut
them off, no all caps or emojis, and don't repeat what the search card already shows (the city
and the bedroom count, which appear as "Home in Newport · 3 bedrooms").
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .ai import FEATURES, GENERIC

TITLE_MAX = 50              # Airbnb: keep titles under 50 characters
FIRST_LINES_MAX = 160       # the AI summary / first lines guests see under the title

GENERIC_WORDS = GENERIC | {"beautiful", "amazing", "spacious", "stunning", "cute", "gorgeous", "awesome",
                           "home sweet home", "getaway", "oasis", "gem", "hideaway"}
FEATURE_WORDS = FEATURES | {"shower", "bike", "fireplace", "deck", "patio", "garden", "yard", "grill",
                            "king", "workspace", "desk", "porch", "sauna", "mansion", "lake", "dock",
                            "rooftop", "balcony", "easton", "bellevue", "park", "trail", "ski", "vineyard"}
# Short all-caps tokens that are normal in titles, not shouting
OK_CAPS = {"BR", "BA", "BD", "AC", "TV", "BBQ", "EV", "USA", "NYC", "DC", "LA", "UK", "II", "III", "XL"}
SEPARATORS = set("·•|-–—&+/,.:'’()\"")
WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
             "nine": 9, "ten": 10}
BEDROOMS = re.compile(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)[- ]?"
                      r"(bedrooms?|br|bd|bdrm|bdr|bed)\b", re.I)
KINDS = [("studio", "Studio"), ("apartment", "Apartment"), ("apt", "Apartment"), ("condo", "Condo"),
         ("cottage", "Cottage"), ("cabin", "Cabin"), ("townhouse", "Townhouse"), ("villa", "Villa"),
         ("bungalow", "Bungalow"), ("loft", "Loft"), ("house", "Home"), ("home", "Home")]


@dataclass
class TitleIssue:
    rule: str       # length, all_caps, emoji, repeats_city, repeats_beds, generic, generic_word
    message: str
    severity: str   # "High" | "Medium" | "Low"


def _city(listing) -> str:
    return listing.location.split(",")[0].strip()


def _is_symbol(ch: str) -> bool:
    if ch.isalnum() or ch.isspace() or ch in SEPARATORS:
        return False
    cat = unicodedata.category(ch)
    return cat.startswith("S") or cat in ("Po", "Pd") or ord(ch) >= 0x2190 or cat == "Cf"


def title_issues(listing) -> list[TitleIssue]:
    """Airbnb-style title rules, most important first."""
    title = listing.title.strip()
    low = title.lower()
    out: list[TitleIssue] = []

    if len(title) > TITLE_MAX:
        out.append(TitleIssue("length", f"Title is {len(title)} characters. Airbnb says keep it under "
                                        f"{TITLE_MAX}; longer titles get cut off on phones.", "High"))

    has_feature = any(w in low for w in FEATURE_WORDS)
    generic = sorted({w for w in GENERIC_WORDS if re.search(rf"\b{re.escape(w)}\b", low)})
    if generic and not has_feature:
        out.append(TitleIssue("generic", f'"{generic[0].title()}" could describe any listing, and the title '
                                         "names no standout feature (the beach, a view, an outdoor shower).",
                               "High"))
    elif not has_feature and len(title.split()) >= 2:
        out.append(TitleIssue("generic", "The title names no standout feature guests can't get elsewhere "
                                         "(the beach, a view, an outdoor shower).", "High"))

    city = _city(listing)
    if city and re.search(rf"\b{re.escape(city.lower())}\b", low):
        out.append(TitleIssue("repeats_city", f'"{city}" is already on the search card ("Home in {city}"), '
                                              "so it wastes title space.", "Medium"))

    beds = BEDROOMS.search(title)
    if beds:
        out.append(TitleIssue("repeats_beds", f'"{beds.group(0)}" repeats the bedroom count the search card '
                                              "already shows.", "Medium"))

    shouting = [w for w in re.findall(r"[A-Za-z]+", title) if len(w) >= 3 and w.isupper() and w not in OK_CAPS]
    if (len(title) >= 8 and title.upper() == title and any(c.isalpha() for c in title)) or shouting \
            or "!!" in title:
        out.append(TitleIssue("all_caps", "Airbnb asks for no all caps or shouting"
                              + (f' ("{shouting[0]}")' if shouting else "") + ".", "Medium"))

    symbols = [c for c in title if _is_symbol(c)]
    if symbols or re.search(r"([*~!#=_])\1", title):
        out.append(TitleIssue("emoji", "Airbnb asks for no emojis or decorative symbols"
                              + (f' ("{"".join(symbols[:3])}")' if symbols else "") + ".", "Medium"))

    if generic and has_feature:
        out.append(TitleIssue("generic_word", f'"{generic[0].title()}" adds nothing; spend the space on '
                                              "another feature.", "Low"))
    return out


@dataclass
class SearchCard:
    title: str
    display_title: str   # truncated with "…" at the width search shows
    subtitle: str        # e.g. "Home in Newport · 3 bedrooms"
    first_lines: str
    cover_index: int | None


def truncate(text: str, width: int) -> str:
    text = text.strip()
    if len(text) <= width:
        return text
    return text[:width - 1].rstrip(" ·,-–—|") + "…"


def bedroom_count(listing) -> int | None:
    for text in (listing.title, listing.description, listing.house_facts):
        m = BEDROOMS.search(text or "")
        if m:
            n = m.group(1).lower()
            return int(n) if n.isdigit() else WORD_NUMS[n]
    return None


def property_kind(listing) -> str:
    text = f"{listing.title} {listing.description}".lower()
    hits = [(m.start(), name) for word, name in KINDS for m in [re.search(rf"\b{word}\b", text)] if m]
    return min(hits)[1] if hits else "Home"


def subtitle(listing) -> str:
    kind, city, beds = property_kind(listing), _city(listing), bedroom_count(listing)
    head = f"{kind} in {city}" if city else kind
    if beds and kind != "Studio":
        head += f" · {beds} bedroom{'s' if beds != 1 else ''}"
    return head


def _first_lines(text: str, n: int = 2) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(p for p in parts[:n] if p)


def search_card(listing, photo_order: list[int] | None = None, width: int = TITLE_MAX) -> SearchCard:
    """What a guest sees in search: the title cut off at `width`, "Home in City · N bedrooms",
    the first lines and the cover (first photo of photo_order, else photo 0)."""
    n = len(listing.photos)
    valid = [i for i in (photo_order or []) if 0 <= i < n]
    cover = valid[0] if valid else (0 if n else None)
    return SearchCard(listing.title, truncate(listing.title, width), subtitle(listing),
                      truncate(_first_lines(listing.description), FIRST_LINES_MAX), cover)
