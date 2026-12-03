"""Paste your whole listing page: rules extractor, live path through _json, and the app flow."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import prompts
from core.ai import AIError, AIErrorKind, DemoService
from core.importer import MAX_AI_CHARS, ImportedListing, extract_listing, extract_listing_rules, trim_for_ai
from core.models import Listing

PAGE = (Path(__file__).parent / "fixtures" / "airbnb_paste.txt").read_text()
TITLE = "Harborlight Loft · Walk to Camden Harbor · Fast Wi-Fi"


# ---------------------------------------------------------------- rules extractor

def test_rules_extract_a_pasted_airbnb_page():
    r = extract_listing_rules(PAGE)
    assert r.title == TITLE
    assert r.location == "Camden, Maine"
    assert r.description.startswith("Our sunlit second-floor loft sits above a quiet bookbinding studio")
    assert "reading nook with a view of Mount Battie." in r.description
    assert r.amenities == ["Harbor view", "Kitchen", "Fast wifi – 410 Mbps", "Dedicated workspace",
                           "Free parking on premises", "Washer", "Dryer", "Coffee maker", "Hair dryer"]
    facts = r.house_facts
    assert "Check-in after 4:00 PM." in facts and "Checkout before 10:00 AM." in facts
    assert "4 guests maximum." in facts and "No pets." in facts
    assert "Bedroom 1: 1 queen bed." in facts
    assert r.notes == []


def test_rules_keep_junk_and_reviews_out():
    r = extract_listing_rules(PAGE)
    everything = " ".join([r.title, r.description, r.location, " ".join(r.amenities), r.house_facts])
    for junk in ("blueberry jam", "spotless", "heavy suitcases", "Marisol", "Show more", "Share", "Reserve",
                 "$214", "Cleaning fee", "restore old books", "Carbon monoxide", "Help Center", "Rockport"):
        assert junk not in everything, junk


def test_junk_only_paste_gives_empty_fields_and_notes():
    for raw in ("Share\nSave\nShow more\n$120 night\nReserve\n4.8 · 10 reviews\nHelp Center", "", "   \n\n"):
        r = extract_listing_rules(raw)
        assert r.is_empty and r.notes


def test_plain_paste_without_headings_still_finds_title_and_description():
    r = extract_listing_rules("Lakeside Cabin with Dock and Sauna\n\nWake up to loons on the lake. Our cedar cabin "
                              "sits on two quiet acres with a private dock, a wood-fired sauna and a screened porch "
                              "for rainy days, ten minutes from town.\n\nCheck-in 3pm, checkout 11am.")
    assert r.title == "Lakeside Cabin with Dock and Sauna"
    assert r.description.startswith("Wake up to loons")
    assert "Check-in 3pm" in r.house_facts


def test_import_prefills_a_listing_the_app_accepts():
    r = extract_listing_rules(PAGE)
    L = Listing.from_form(r.title, r.description, r.location, r.amenities_csv(), r.house_facts)
    assert L.amenities == r.amenities and L.length_issues() == []
    assert r.summary() == ("Found: title ✓, description ✓ (96 words), location ✓, 9 amenities, "
                           f"{len(r.fact_lines)} house facts")


def test_demo_service_uses_rules():
    assert extract_listing(DemoService(), PAGE) == extract_listing_rules(PAGE)


def test_trim_for_ai_caps_length_and_keeps_both_ends():
    big = PAGE.replace("Explore other options in and around Camden", "") * 40
    out = trim_for_ai(big)
    assert len(out) <= MAX_AI_CHARS
    assert TITLE in out and "Checkout before 10:00 AM" in out
    assert "\nShare\n" not in out


# ---------------------------------------------------------------- live path (fake service through _json)

class FakeGemini:
    is_demo, name, model = False, "Gemini", "fake"

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def _json(self, contents, schema):
        self.calls.append((contents, schema))
        if self.error:
            raise self.error
        return self.result


def test_live_path_is_one_json_call_with_the_strict_prompt():
    good = ImportedListing(title=TITLE, description="Our sunlit second-floor loft sits above a quiet bookbinding "
                           "studio on Elm Street, a 4-minute walk from Camden Harbor and the town landing.",
                           location="Camden, Maine", amenities=["Kitchen", "Kitchen", " Washer "],
                           house_facts="Check-in after 4:00 PM\nCheckout before 10:00 AM", notes=[])
    fake = FakeGemini(good)
    r = extract_listing(fake, PAGE)
    assert len(fake.calls) == 1
    prompt, schema = fake.calls[0]
    assert schema is ImportedListing and prompt.startswith(prompts.IMPORT.split("{page}")[0])
    assert "Harborlight Loft" in prompt and "never invent" in prompt.lower()
    assert r.title == TITLE and r.amenities == ["Kitchen", "Washer"]
    assert r.house_facts == "Check-in after 4:00 PM.\nCheckout before 10:00 AM."
    assert r.notes == []


def test_live_path_flags_reworded_text_and_fills_blanks_from_rules():
    fake = FakeGemini({"title": "Stunning Harbor Loft!", "description": "A beautiful loft you'll love.",
                       "location": "", "amenities": [], "house_facts": "", "notes": ["No amenity list found"]})
    r = extract_listing(fake, PAGE)
    assert r.location == "Camden, Maine" and "Kitchen" in r.amenities  # filled from the rules extractor
    assert any("reworded" in n for n in r.notes) and any("title" in n.lower() for n in r.notes)
    assert "No amenity list found" not in r.notes  # stale once filled


def test_live_failure_propagates_for_the_app_fallback():
    from core.ai import with_fallback
    fake = FakeGemini(error=AIError(AIErrorKind.QUOTA))
    with pytest.raises(AIError):
        extract_listing(fake, PAGE)
    result, err = with_fallback(fake, lambda s: extract_listing(s, PAGE))
    assert result.title == TITLE and err.kind is AIErrorKind.QUOTA


# ---------------------------------------------------------------- app flow

def test_app_paste_extract_prefills_the_form_and_checks_it():
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    at.toggle[0].set_value(True).run()  # Sample mode, even if a local Gemini key exists
    [b for b in at.button if b.label == "Use my own listing"][0].click().run()
    at.text_area(key="import_raw").set_value(PAGE).run()
    at.button(key="import_go").click().run()
    assert not at.exception
    assert at.text_input(key="own_title").value == TITLE
    assert at.text_input(key="own_location").value == "Camden, Maine"
    assert at.text_area(key="own_desc").value.startswith("Our sunlit second-floor loft")
    assert "Free parking on premises" in at.text_input(key="own_amen").value
    assert "Check-in after 4:00 PM." in at.text_area(key="own_facts").value
    assert any("Found: title ✓" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Check this listing"][0].click().run()
    assert not at.exception
    assert at.session_state.step == 1 and at.session_state.listing.title == TITLE
    assert at.session_state.diagnosis is not None
