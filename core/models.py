"""Data models shared by the UI and the AI layer.

The Pydantic models double as response schemas for Gemini's JSON mode, so the
model is forced to return exactly these fields.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Below these sizes a listing is too thin to score or rewrite well.
MIN_TITLE_WORDS = 3
MIN_DESCRIPTION_WORDS = 40


@dataclass
class Photo:
    name: str
    data: bytes
    mime_type: str = "image/jpeg"


@dataclass
class Listing:
    title: str
    description: str
    amenities: list[str]
    location: str = ""
    house_facts: str = ""  # host-provided facts used to answer guest questions
    photos: list[Photo] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return len(self.description.split())

    @classmethod
    def from_form(cls, title, description, location="", amenities_csv="", house_facts="", photos=None):
        """Build a listing from the paste form; amenities arrive comma separated."""
        return cls(
            title=title.strip(), description=description.strip(), location=location.strip(),
            house_facts=house_facts.strip(),
            amenities=[a.strip() for a in amenities_csv.split(",") if a.strip()],
            photos=list(photos or []),
        )

    def length_issues(self) -> list[str]:
        """Plain-code check for a listing too short to diagnose well (no AI call)."""
        issues = []
        if len(self.title.split()) < MIN_TITLE_WORDS:
            issues.append(f"The title is under {MIN_TITLE_WORDS} words. Guests decide from the title, so say what makes the place special.")
        if self.word_count < MIN_DESCRIPTION_WORDS:
            issues.append(
                f"The description is {self.word_count} words. Under {MIN_DESCRIPTION_WORDS}, the score will be low "
                "and the rewrite has little to work with. Add the beds, the space, the location and what's nearby."
            )
        if not self.amenities:
            issues.append("No amenities are listed. Add them, comma separated, so guests' filters can find you.")
        return issues

    def with_fact(self, answer: str) -> "Listing":
        """Copy of the listing with one more house fact (a host answer to a flagged question)."""
        answer = answer.strip()
        if answer and not answer.endswith((".", "!", "?")):
            answer += "."
        facts = f"{self.house_facts} {answer}".strip() if answer else self.house_facts
        return Listing(self.title, self.description, self.amenities, self.location, facts, self.photos)

    def as_text(self) -> str:
        """Plain-text view of the listing that goes into prompts."""
        return (
            f"TITLE: {self.title}\n"
            f"LOCATION: {self.location or 'not given'}\n"
            f"AMENITIES: {', '.join(self.amenities) or 'none listed'}\n"
            f"DESCRIPTION: {self.description}"
        )


def load_sample() -> Listing:
    """Load the bundled Newport sample listing and its photos."""
    raw = json.loads((DATA_DIR / "sample_listing.json").read_text())
    photos = [
        Photo(name=p.stem, data=p.read_bytes())
        for p in sorted((DATA_DIR / "photos").glob("*.jpg"))
    ]
    return Listing(photos=photos, **raw)


# ---------- AI response schemas ----------

class Scores(BaseModel):
    title: float = Field(ge=0, le=10)
    description: float = Field(ge=0, le=10)
    amenities: float = Field(ge=0, le=10)


class Diagnosis(BaseModel):
    scores: Scores
    issues: list[str] = Field(description="Specific problems, most important first")
    strengths: list[str] = Field(default_factory=list)
    photo_extras: list[str] = Field(
        default_factory=list,
        description="Guest-facing amenities visible in the photos that are not in the amenities or description. "
                    "Each is a short amenity name of 2 to 4 words, like 'Outdoor shower' or 'Beach chairs'; "
                    "skip storage, furniture and decor",
    )

    @property
    def overall(self) -> float:
        s = self.scores
        return round((s.title + s.description + s.amenities) / 3, 1)


class Rewrite(BaseModel):
    title: str
    description: str
    amenities: list[str]
    changes: list[str] = Field(description="Short list of what changed and why")

    def to_listing(self, original: "Listing") -> "Listing":
        """The rewritten listing, keeping the original location, facts and photos."""
        return Listing(self.title, self.description, self.amenities,
                       original.location, original.house_facts, original.photos)

    def as_download_text(self) -> str:
        return f"{self.title}\n\n{self.description}\n\nAmenities: {', '.join(self.amenities)}"


class GuestReply(BaseModel):
    reply: str
    answered_from_listing: bool = Field(
        description="False if the facts did not contain the answer and the host must follow up"
    )


class NumberedReply(BaseModel):
    number: int = Field(description="The guest question's number, starting at 1")
    reply: str
    answered_from_listing: bool = Field(
        description="True only if the listing or house facts fully answer the question"
    )


class GuestReplyBatch(BaseModel):
    replies: list[NumberedReply] = Field(description="One reply per question, in question order")


class PhotoNote(BaseModel):
    index: int = Field(description="Photo number, starting at 0")
    score: float = Field(ge=0, le=10)
    caption: str
    fix: str = Field(default="", description="Specific improvement, empty if none")


class PhotoReview(BaseModel):
    cover: int = Field(description="Photo number to use as the cover")
    order: list[int] = Field(description="Every photo number once, cover first")
    photos: list[PhotoNote]
    missing: list[str] = Field(default_factory=list, description="Shots the listing should add")

    def clean_order(self, n: int) -> list[int]:
        """Valid order for n photos: cover first, no repeats, any skipped photos appended."""
        seen, out = set(), []
        for i in [self.cover] + list(self.order) + list(range(n)):
            if 0 <= i < n and i not in seen:
                seen.add(i)
                out.append(i)
        return out

    def note(self, i: int) -> PhotoNote | None:
        return next((p for p in self.photos if p.index == i), None)


class MarketRow(BaseModel):
    name: str = Field(description='"Yours" or "Competitor 1", "Competitor 2", ...')
    scores: Scores

    @property
    def overall(self) -> float:
        s = self.scores
        return round((s.title + s.description + s.amenities) / 3, 1)


class MarketReport(BaseModel):
    rows: list[MarketRow]
    gaps: list[str] = Field(description="What competitors show that the host's listing leaves out")
    advantages: list[str] = Field(default_factory=list)

    def rank(self) -> list[MarketRow]:
        return sorted(self.rows, key=lambda r: -r.overall)

    def yours(self) -> MarketRow | None:
        return next((r for r in self.rows if r.name.lower() == "yours"), None)


class ReviewTheme(BaseModel):
    theme: str
    count: int = Field(ge=0, description="How many reviews mention it")
    quote: str = Field(description="Short quote copied exactly from a review")
    fix: str = Field(default="", description="For complaints: a practical fix")


class ReviewInsights(BaseModel):
    praise: list[ReviewTheme]
    complaints: list[ReviewTheme]
    listing_lines: list[str] = Field(default_factory=list)


class PersonaReaction(BaseModel):
    persona: str = Field(description="Family Weekend, Remote Worker or Couple Getaway")
    verdict: str = Field(description="Book, Maybe or Scroll Past")
    reason_to_book: str = Field(description="Top reason to book, from the shown listing only; empty if none")
    blocker: str = Field(description="Top blocker; empty if none")
    first_question: str
    trigger: str = Field(description="The exact title, opening line or photo that caused the reaction")


class PersonaPanel(BaseModel):
    reactions: list[PersonaReaction]
