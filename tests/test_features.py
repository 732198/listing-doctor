"""Milestone III backend features: AI answer readiness, search card and title rules, booking impact,
trust-first makeover, new fix cards, pre-arrival message and the robust demo rewrite.
No network: DemoService and a fake Gemini client."""
from itertools import combinations

import pytest

import core.ai as ai
from core.ai import TONES, DemoService, GeminiService
from core.fixfirst import build_cards
from core.impact import booking_impact
from core.models import GuestReply, GuestReplyBatch, Listing, NumberedReply, Rewrite, load_sample
from core.publish import pre_arrival_message, publish_pack
from core.readiness import (GUEST_QUESTIONS, ReadinessItem, ReadinessReport, answer_readiness,
                            repeated_topics, topic_of)
from core.reviews import load_sample_reviews, split_reviews
from core.searchcard import SearchCard, TitleIssue, search_card, title_issues
from core.trust import SUPPORTED, check_rewrite, trusted_rewrite

svc = DemoService()
SAMPLE_EXTRAS = ["Outdoor shower", "Beach chairs", "Two bikes"]
COMPLAINTS = ["Wifi was slow in the back bedroom, but the kitchen had everything we needed.",
              "Street noise on Saturday night, but otherwise quiet.", "The Wifi dropped a few times."]
MORE_FACTS = ("Wi-Fi is 300 Mbps, with a desk in the second bedroom. Central air conditioning and heat in "
              "every room. Three steps up to the front door; the bedrooms are upstairs. Quiet street, with "
              "quiet hours after 10pm.")


# ---------------------------------------------------------------- 1. readiness

def test_guest_questions_cover_the_research_topics():
    assert len(GUEST_QUESTIONS) == 12 and len(set(GUEST_QUESTIONS)) == 12
    text = " ".join(GUEST_QUESTIONS).lower()
    for word in ("parking", "check-in", "wi-fi", "beach", "beds", "kitchen", "dog", "air conditioning",
                 "washer", "crib", "stairs", "quiet"):
        assert word in text, word


def test_sample_scores_below_12_and_gains_after_adding_facts():
    L = load_sample()
    report = answer_readiness(svc, L)
    assert isinstance(report, ReadinessReport) and all(isinstance(i, ReadinessItem) for i in report.items)
    assert report.total == 12 and report.score < 12
    assert report.score + len(report.gaps) == report.total
    gaps = {g.question for g in report.gaps}
    wifi_q = next(q for q in GUEST_QUESTIONS if "Wi-Fi" in q)
    assert wifi_q in gaps                        # knowing the password isn't knowing the speed
    wifi = next(g for g in report.gaps if g.question == wifi_q)
    assert "Mbps" in wifi.fix
    assert all(g.fix for g in report.gaps) and all(not i.fix for i in report.items if i.answered)
    after = answer_readiness(svc, L.with_fact(MORE_FACTS))
    assert after.score > report.score and after.score == 12


def test_reply_promising_unbacked_claim_counts_as_not_answered():
    class Overpromiser:
        is_demo = False

        def answer_many(self, listing, questions):
            return [GuestReply(reply="Yes, it's a 2-minute walk to the beach and totally quiet.",
                               answered_from_listing=True) for _ in questions]

    report = answer_readiness(Overpromiser(), load_sample())
    assert report.score == 0
    assert all(i.flags for i in report.items)
    assert all("2-minute" not in i.reply for i in report.items)


def test_demo_answer_many_matches_answer_and_reads_the_description():
    L = load_sample()
    replies = svc.answer_many(L, ["Is there parking?", "Is there a washer and dryer we can use?"])
    assert replies[0] == svc.answer(L, "Is there parking?")
    assert replies[1].answered_from_listing and "washer" in replies[1].reply   # from the description


class FakeModels:
    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config.response_schema))
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


class Resp:
    def __init__(self, parsed=None, text=None):
        self.parsed, self.text = parsed, text


def gemini(outcome):
    ai._WORKING_MODEL.clear()
    client = type("C", (), {})()
    client.models = FakeModels(outcome)
    return GeminiService("test-key", models=["m1", "m2"], client=client, sleep=lambda s: None), client.models


def test_gemini_answer_many_is_one_batched_call_mapped_by_number():
    batch = GuestReplyBatch(replies=[
        NumberedReply(number=2, reply="Check-in is 4pm with a keypad.", answered_from_listing=True),
        NumberedReply(number=1, reply="Yes, the driveway fits two cars.", answered_from_listing=True),
    ])
    service, models = gemini(Resp(parsed=batch))
    L = load_sample()
    out = service.answer_many(L, GUEST_QUESTIONS[:3])
    assert len(models.calls) == 1 and models.calls[0][2] is GuestReplyBatch
    prompt = models.calls[0][1]
    assert "1. " + GUEST_QUESTIONS[0] in prompt and L.house_facts in prompt and L.description in prompt
    assert out[0].reply.startswith("Yes, the driveway") and out[1].reply.startswith("Check-in")
    assert out[2].answered_from_listing is False          # missing number -> holding reply
    assert service.answer_many(L, []) == [] and len(models.calls) == 1

    report = answer_readiness(service, L)
    assert report.total == 12 and len(models.calls) == 2  # all 12 questions in ONE call


def test_gemini_answer_many_uses_error_classification():
    from core.ai import AIError, AIErrorKind
    service, _ = gemini(RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"))
    with pytest.raises(AIError) as info:
        service.answer_many(load_sample(), GUEST_QUESTIONS)
    assert info.value.kind is AIErrorKind.QUOTA
    result, err = ai.with_fallback(service, lambda s: answer_readiness(s, load_sample()))
    assert err.kind is AIErrorKind.QUOTA and result.total == 12


def test_repeated_questions_group_by_topic():
    assert topic_of("Where do we park the car?") == "Parking"
    assert topic_of("what's the wifi password") == "Wi-Fi and workspace"
    reps = repeated_topics(["Where do we park?", "Is there parking for 2 cars?", "Can we park on the street?",
                            "What's the wifi password?"])
    assert [(r.topic, r.count) for r in reps] == [("Parking", 3)]


# ---------------------------------------------------------------- 2. search card and title rules

def test_sample_title_breaks_two_or_more_rules():
    issues = title_issues(load_sample())
    assert all(isinstance(i, TitleIssue) and i.severity in ("High", "Medium", "Low") for i in issues)
    rules = {i.rule for i in issues}
    assert len(rules) >= 2 and {"repeats_city", "repeats_beds"} <= rules


@pytest.mark.parametrize("title, rule", [
    ("Walk to Easton's Beach and Bellevue Avenue from a Sunny Home with Bikes", "length"),
    ("BEACH HOUSE WITH OUTDOOR SHOWER", "all_caps"),
    ("Walk to the BEACH · Outdoor Shower", "all_caps"),
    ("Walk to the Beach 🌊🌊 Outdoor Shower", "emoji"),
    ("★★ Walk to the Beach ★★", "emoji"),
    ("Lovely Comfortable Home", "generic"),
])
def test_title_rules(title, rule):
    assert rule in {i.rule for i in title_issues(Listing(title, "", [], "Newport, RI"))}


def test_clean_titles_and_the_demo_titles_pass():
    L = load_sample()
    for tone in TONES:
        r = svc.rewrite(L, svc.diagnose(L), SAMPLE_EXTRAS, tone)
        assert [i for i in title_issues(r.to_listing(L)) if i.severity != "Low"] == [], r.title
    assert title_issues(Listing("Walk to the Beach · BBQ & 3 Bikes", "", [], "Newport, RI")) == []


def test_search_card():
    L = load_sample()
    card = search_card(L)
    assert isinstance(card, SearchCard)
    assert card.title == L.title and card.display_title == L.title      # 31 chars fits
    assert card.subtitle == "Home in Newport · 3 bedrooms"
    assert card.first_lines.startswith("Welcome to our cozy home!") and card.cover_index == 0
    assert search_card(L, [2, 0, 1, 3]).cover_index == 2
    assert search_card(L, [99]).cover_index == 0
    long = Listing("x" * 70, "Studio apartment.", [], "Boston, MA")
    c = search_card(long)
    assert c.display_title.endswith("…") and len(c.display_title) == 50 and c.cover_index is None
    assert c.subtitle == "Studio in Boston"


# ---------------------------------------------------------------- 3. booking impact

def test_booking_impact_math():
    i = booking_impact()
    assert (i.nightly_rate, i.occupancy, i.extra_nights, i.fee_rate) == (497.0, 0.57, 3, 0.155)
    assert i.extra_revenue == pytest.approx(1491.0)
    assert i.extra_payout == pytest.approx(1491 * 0.845, abs=0.01)
    assert i.rate_to_keep_payout == pytest.approx(497 * 0.97 / 0.845, abs=0.01)   # ~ $570.52
    assert i.rate_increase_pct == pytest.approx(14.8, abs=0.05)                     # matches the research
    assert i.booked_nights == 208
    assert any("570.52" in a for a in i.assumptions)                              # the math is shown
    assert all(a for a in i.assumptions) and sum("estimate" in a for a in i.assumptions) >= 4
    # with no old fee, the rate just grosses up by the new fee
    assert booking_impact(100, 0.5, 2, 0.2, old_fee_rate=0).rate_to_keep_payout == pytest.approx(125.0)


@pytest.mark.parametrize("kwargs", [
    {"nightly_rate": 0}, {"nightly_rate": -5}, {"nightly_rate": "abc"}, {"occupancy": 57},
    {"occupancy": -0.1}, {"extra_nights": -1}, {"extra_nights": 2.5}, {"fee_rate": 1},
    {"fee_rate": -0.1}, {"occupancy": 1.0, "extra_nights": 1}, {"nightly_rate": float("nan")},
])
def test_booking_impact_rejects_bad_input(kwargs):
    with pytest.raises(ValueError):
        booking_impact(**kwargs)


# ---------------------------------------------------------------- 4. trust-first makeover

RISKY = Rewrite(title="Luxury 3BR · 5 Min Walk to Beach",
                description="Easton's Beach is a 5-minute walk. Fast Wi-Fi and free parking. Quiet street. "
                            "Beachfront deck. Childproof rooms with no stairs. Early check-in any day.",
                amenities=["Wifi", "Kitchen", "Washer and dryer", "Free parking", "Outdoor shower", "Hot tub"],
                changes=["Rewrote"])


def flagged(r, L, **kw):
    return [c for c in check_rewrite(r, L, **kw) if c.status != SUPPORTED]


def test_trusted_rewrite_leaves_no_unsupported_claim():
    L = load_sample()
    kw = dict(extras=["Outdoor shower"], complaints=COMPLAINTS)
    safe, checks = trusted_rewrite(RISKY, L, **kw)
    assert flagged(safe, L, **kw) == []
    assert {c.claim.lower() for c in checks if c.status != SUPPORTED} >= {
        "5 min walk", "5-minute walk", "luxury", "fast wi-fi", "quiet", "beachfront", "hot tub"}
    text = f"{safe.title} {safe.description}".lower()
    for gone in ("luxury", "fast wi-fi", "5-minute", "beachfront", "childproof", "early check-in", "quiet"):
        assert gone not in text, gone
    assert "Hot tub" not in safe.amenities and "Outdoor shower" in safe.amenities
    assert "short walk" in text and "(host to confirm" not in text   # guest-facing wording only
    assert any("Softened" in c for c in safe.changes)
    assert flagged(RISKY, L, **kw)                                    # input untouched


def test_confirming_a_distance_keeps_the_original_wording():
    L = load_sample()
    safe, _ = trusted_rewrite(RISKY, L, confirmed={"distance:5 min"}, extras=["Outdoor shower"])
    assert "5 Min Walk" in safe.title and "5-minute walk" in safe.description
    assert flagged(safe, L, confirmed={"distance:5 min"}, extras=["Outdoor shower"]) == []


def test_trusted_rewrite_of_every_demo_draft_is_clean():
    L = load_sample()
    D = svc.diagnose(L)
    for tone in TONES:
        r = svc.rewrite(L, D, SAMPLE_EXTRAS, tone)
        safe, checks = trusted_rewrite(r, L, extras=SAMPLE_EXTRAS, complaints=COMPLAINTS)
        assert not [c for c in checks if c.status == "Unsupported"], tone   # nothing blocked, e.g. fast Wi-Fi
        assert flagged(safe, L, extras=SAMPLE_EXTRAS, complaints=COMPLAINTS) == []
        both = {"distance:5 min", "distance:10 min"}
        kept, _ = trusted_rewrite(r, L, confirmed=both, extras=SAMPLE_EXTRAS, complaints=COMPLAINTS)
        assert kept.title == r.title and kept.description == r.description


# ---------------------------------------------------------------- 5. fix cards

def test_build_cards_old_signature_still_works():
    L = load_sample()
    D = svc.diagnose(L)
    old = build_cards(L, D, ["Outdoor shower"], svc.review_photos(L))
    assert old and old[0].area == "Title"
    assert old == build_cards(L, D, ["Outdoor shower"], svc.review_photos(L), None, None,
                              readiness=None, title_problems=None)


def test_build_cards_adds_readiness_and_title_cards_without_duplicates():
    L = load_sample()
    D = svc.diagnose(L)
    report = answer_readiness(svc, L)
    cards = build_cards(L, D, readiness=report, title_problems=title_issues(L))
    keys = [c.key for c in cards]
    assert len(keys) == len(set(keys))
    title_cards = [c for c in cards if c.area == "Title"]
    assert any("Newport" in c.fix for c in title_cards) and any("3BR" in c.fix for c in title_cards)
    assert not any(c.fix.startswith("Title: ") and "could describe any listing" in c.fix for c in cards)  # diagnosis covers it
    gap_cards = [c for c in cards if "Airbnb's AI can't answer" in c.evidence]
    assert len(gap_cards) == len(report.gaps)
    assert all(c.area in ("The stay", "Description") for c in gap_cards)
    assert all(any(g.question in c.evidence for g in report.gaps) for c in gap_cards)
    # a review complaint about Wi-Fi already covers the Wi-Fi gap
    reviews = svc.mine_reviews(L, split_reviews(load_sample_reviews()))
    with_reviews = build_cards(L, D, reviews=reviews, readiness=report)
    assert sum("wi-fi" in c.fix.lower() for c in with_reviews) == 1


def test_repeat_guest_questions_become_a_card():
    L = load_sample()
    cards = build_cards(L, svc.diagnose(L), asked_questions=["Where do we park?", "Is there parking?"])
    card = next(c for c in cards if c.fix.startswith("Parking asked 2x"))
    assert card.impact == "High" and "Where do we park?" in card.evidence


# ---------------------------------------------------------------- 6. pre-arrival message

def test_pre_arrival_message_uses_only_facts():
    L = load_sample()
    msg = pre_arrival_message(L)
    assert "Self check-in with a keypad" in msg and "Free parking for two cars" in msg
    assert "Check-out 10am" in msg and "No pets." in msg
    assert "[Host to add: guest first name]" in msg and "[Host to add: your name]" in msg
    assert "garage" not in msg.split("Parking:")[1].split("\n")[0]
    bare = pre_arrival_message(Listing("Tiny Studio", "A studio.", [], house_facts="No smoking."))
    assert bare.count("[Host to add:") >= 6 and "No smoking." in bare
    assert "4pm" not in bare and "code" not in bare.split("Getting in:")[1].split("(")[0]


def test_publish_pack_includes_pre_arrival_from_trusted_draft():
    L = load_sample()
    D = svc.diagnose(L)
    safe, checks = trusted_rewrite(svc.rewrite(L, D, SAMPLE_EXTRAS, TONES[1]), L, extras=SAMPLE_EXTRAS,
                                   complaints=COMPLAINTS)
    open_claims = [c.claim for c in checks if c.status != SUPPORTED]
    pack = publish_pack(L, safe, ["03_backyard"], ["Fix the title"], [], open_claims)
    assert "PRE-ARRIVAL MESSAGE" in pack and pre_arrival_message(L) in pack
    assert "5-minute walk" in pack.split("TITLE")[0]          # listed as a checklist item, not as copy
    assert "5-minute" not in pack.split("DESCRIPTION")[1].split("AMENITIES")[0]
    assert "PRE-ARRIVAL" not in publish_pack(L, safe, [], [], [], include_pre_arrival=False)


# ---------------------------------------------------------------- 7. robust demo rewrite

EXTRA_WORDS = {"Outdoor shower": "shower", "Beach chairs": "chair", "Two bikes": "bike"}


@pytest.mark.parametrize("tone", TONES)
def test_demo_rewrite_any_subset_of_extras_mentions_only_confirmed_extras(tone):
    L = load_sample()
    D = svc.diagnose(L)
    full_title, _ = ai.SAMPLE_REWRITES[tone]
    for n in range(len(SAMPLE_EXTRAS) + 1):
        for ticked in combinations(SAMPLE_EXTRAS, n):
            r = svc.rewrite(L, D, list(ticked), tone)
            text = f"{r.title}\n{r.description}".lower()
            for extra, word in EXTRA_WORDS.items():
                assert (word in text) == (extra in ticked), (ticked, extra)
                assert (extra in r.amenities) == (extra in ticked)
            assert "also included" not in text and "stay ·" not in r.title.lower()   # never the template
            assert len(r.title) <= 50 and "Newport" in r.description and "fast wi-fi" not in text
            assert "  " not in r.description and ". ." not in r.description
            new = svc.diagnose(r.to_listing(L))
            assert new.overall > D.overall + 2   # unticked photo extras still cost amenity points
            safe, _ = trusted_rewrite(r, L, extras=list(ticked), complaints=COMPLAINTS)
            assert flagged(safe, L, extras=list(ticked), complaints=COMPLAINTS) == []


def test_demo_rewrite_keeps_non_sample_extras():
    L = load_sample()
    r = svc.rewrite(L, svc.diagnose(L), ["Outdoor shower", "Fire pit"], TONES[0])
    assert "Also included: fire pit." in r.description and "Fire pit" in r.amenities
    assert "bike" not in r.description.lower()


def test_unsupported_amenity_is_removed_from_title_and_description_too():
    # Live regression (Dec 2): "Ocean views" was dropped from amenities but stayed in the text.
    from core.models import Rewrite, load_sample
    from core.trust import check_rewrite, trusted_rewrite, SUPPORTED
    L = load_sample()
    R = Rewrite(title="Newport 3BR Home with Ocean Views & Bikes",
                description="Experience Newport from our 3-bedroom retreat featuring stunning ocean views. "
                            "Bikes are in the porch.",
                amenities=list(L.amenities) + ["Ocean views", "Bikes"], changes=[])
    clean, _ = trusted_rewrite(R, L, extras=["Bikes"])
    text = (clean.title + " " + clean.description).lower()
    assert "ocean view" not in text, clean
    assert clean.title == "Newport 3BR Home with Bikes"
    assert "retreat." in clean.description
    assert all(c.status == SUPPORTED for c in check_rewrite(clean, L, extras=["Bikes"]))
