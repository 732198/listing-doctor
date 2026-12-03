"""Ask Airbnb's AI (core/guestbot.py): grounding, privacy, risk labels, misreads, one-click fixes,
before/after and caching. No network: DemoService and a fake live service."""
import pytest

from core import guestbot as gb
from core.ai import DemoService, sample_rewrite
from core.models import Listing, Rewrite, load_sample
from core.readiness import GUEST_QUESTIONS

svc = DemoService()
SAMPLE = load_sample()
COMPLAINTS = ["Street noise on Saturday night, but otherwise quiet.", "The Wifi dropped a few times."]
SECRET = "Lockbox behind the blue shed; the zebra-striped kayak is ours"


def with_secret_facts(L: Listing) -> Listing:
    return Listing(L.title, L.description, L.amenities, L.location, f"{L.house_facts} {SECRET}.")


class FakeLive:
    """Stands in for GeminiService: records each _json call and returns canned grounded answers."""
    is_demo = False

    def __init__(self, items_for):
        self.items_for = items_for   # questions -> list[GroundedItem]
        self.calls, self.prompts = 0, []

    def _json(self, prompt, schema):
        self.calls += 1
        self.prompts.append(prompt)
        qs = [line.split(". ", 1)[1] for line in prompt.split("GUEST QUESTIONS\n", 1)[1].splitlines() if ". " in line]
        return schema(answers=self.items_for(qs))


def echo_items(qs):
    return [gb.GroundedItem(number=i + 1, answer="According to the listing, check-in is at 4pm.",
                            status="answered", quotes=["check-in is at 4pm"], language="en")
            for i in range(len(qs))]


# ---------------------------------------------------------------- grounding

def test_demo_quotes_are_verbatim_substrings_of_the_public_listing():
    text = gb.public_text(SAMPLE)
    report = gb.readiness(svc, SAMPLE)
    assert report.total == 12
    quoted = [q for a in report.answers for q in a.quotes]
    assert quoted, "the sample should ground at least some answers"
    for q in quoted:
        assert q in text
    for q in gb.SUGGESTED:
        for quote in gb.ask_listing(svc, SAMPLE, [q])[0].quotes:
            assert quote in text


def test_live_quotes_are_verified_and_repaired_or_dropped():
    def items(qs):
        return [gb.GroundedItem(number=1, answer="Yes", status="answered",
                                quotes=["CHECK-IN IS AT 4PM", "Hot tub on the deck"]),   # case fixed / invented
                gb.GroundedItem(number=2, answer="Sí", status="answered",
                                quotes=["Estacionamiento gratis"], language="es")]       # translated: dropped
    fake = FakeLive(items)
    a, b = gb.ask_listing(fake, SAMPLE, ["When is check-in?", "¿Hay estacionamiento?"])
    assert a.quotes == ["Check-in is at 4pm"] and a.status == gb.ANSWERED
    assert all(q in gb.public_text(SAMPLE) for q in a.quotes)
    assert b.quotes == [] and b.status == gb.GUESSING   # "answered" with nothing verifiable is a guess
    assert b.language == "es"


def test_cant_answer_shows_not_in_your_listing():
    a = gb.ask_listing(svc, SAMPLE, ["Can we bring our dog?"])[0]
    assert a.status == gb.CANT
    assert a.grounding == [gb.NOT_IN_LISTING]
    assert a.why_it_matters and a.fix


# ---------------------------------------------------------------- privacy

def test_private_facts_never_leak_into_demo_answers():
    L = with_secret_facts(SAMPLE)
    qs = GUEST_QUESTIONS + gb.SUGGESTED + ["Where is the lockbox?", "Do you have a kayak?", "Is there a shed?"]
    for a in gb.ask_listing(svc, L, qs):
        for word in ("zebra", "kayak is ours", "blue shed", "Pack-and-play", "Easton", "keypad"):
            assert word.lower() not in a.answer.lower(), (a.question, a.answer)
        assert all(q in gb.public_text(L) for q in a.quotes)


def test_live_prompt_contains_no_house_facts():
    L = with_secret_facts(SAMPLE)
    fake = FakeLive(echo_items)
    gb.ask_listing(fake, L, ["Where is the lockbox?", "Can we bring our dog?"])
    prompt = fake.prompts[0]
    assert SAMPLE.title in prompt
    assert "zebra" not in prompt and "No pets" not in prompt and "keypad" not in prompt


def test_public_only_cannot_be_turned_off():
    with pytest.raises(ValueError):
        gb.ask_listing(svc, SAMPLE, ["Is there parking?"], public_only=False)


# ---------------------------------------------------------------- risk labels

def test_sample_spread_of_statuses():
    report = gb.readiness(svc, SAMPLE, complaints=COMPLAINTS)
    st = {a.topic: a.status for a in report.answers}
    assert st["Kitchen"] == st["Laundry"] == st["Check-in"] == gb.ANSWERED
    assert st["Pets"] == st["AC and heat"] == st["Stairs and access"] == gb.CANT
    assert st["Wi-Fi and workspace"] == st["Beds"] == gb.GUESSING
    assert st["Noise"] == gb.WRONG               # "relaxing stay" -> "quiet", but reviews say street noise
    noise = report.by_question()["Is it quiet at night?"]
    assert "Street noise" in noise.risk and noise.why_it_matters
    assert report.score == 4 and report.label == "4/12 answered"


def test_wrong_when_answer_contradicts_house_facts():
    raw = gb.RawAnswer("Yes, dogs are welcome!", gb.ANSWERED, ["Wifi"])
    a = gb.grade(SAMPLE, "Can we bring our dog?", raw)
    assert a.status == gb.WRONG and "No pets" in a.risk


def test_wrong_when_answer_claims_unsupported_thing():
    raw = gb.RawAnswer("Yes, it's beachfront.", gb.GUESSING, ["It is close to town and close to many things to do."])
    a = gb.grade(SAMPLE, "How far is it to the beach and into town?", raw)
    assert a.status == gb.WRONG and "beachfront" in a.risk


def test_pool_table_misread_is_simulated_and_flagged_wrong():
    L = gb.apply_fix(SAMPLE, gb.PLANT_TRAP)
    for q in ("Is there a pool?", "¿Hay piscina?", "Is there a hot tub?"):
        a = gb.ask_listing(svc, L, [q])[0]
        assert a.status == gb.WRONG and "Misread" in a.risk, q
    a = gb.ask_listing(svc, SAMPLE, ["Is there a pool?"])[0]
    assert a.status == gb.CANT                    # no pool table, no misread
    # An AI that reads it right (seen live from Gemini) is not flagged
    honest = gb.RawAnswer("There is a pool table in the game room, but the listing does not mention a "
                          "swimming pool.", gb.GUESSING, [gb.PLANT_TRAP])
    assert gb.grade(L, "Is there a pool?", honest).status == gb.GUESSING


# ---------------------------------------------------------------- language

def test_spanish_and_french_questions_get_answers_in_that_language():
    es = gb.ask_listing(svc, SAMPLE, ["¿Hay estacionamiento para dos coches?"])[0]
    assert es.language == "es" and es.status == gb.ANSWERED and es.answer.startswith("Sí")
    assert es.quotes == ["Free parking"]
    fr = gb.ask_listing(svc, SAMPLE, ["Est-ce qu'on peut amener notre chien ?"])[0]
    assert fr.language == "fr" and fr.status == gb.CANT and "annonce" in fr.answer
    assert gb.detect_language("Is it quiet at night?") == "en"


# ---------------------------------------------------------------- misreads

def test_misread_rules_fire_on_the_sample():
    flags = gb.find_misreads(SAMPLE)
    topics = {m.topic for m in flags}
    assert {"Beach and town", "Beds", "Parking", "Kids and crib", "Noise", "Wi-Fi and workspace"} <= topics
    text = gb.public_text(SAMPLE)
    for m in flags:
        assert m.phrase in text and m.unit in text and m.clearer
    beds = next(m for m in flags if m.topic == "Beds")
    assert beds.from_facts and beds.clearer == "Sleeps 6: one queen, one queen, two twins."
    wifi = next(m for m in flags if m.topic == "Wi-Fi and workspace")
    assert wifi.needs_host and "password" not in wifi.clearer.lower()


def test_pool_table_and_sleeps_rules():
    L = Listing("Lake house", "The den has a pool table. Sleeps 8. One queen bed and two twins.", ["Wifi"])
    flags = {m.phrase.lower(): m for m in gb.find_misreads(L)}
    assert "pool table" in flags and "billiards table" in flags["pool table"].clearer
    assert "sleeps 8" in flags                     # beds hold 4
    fixed = gb.apply_misread(L, flags["pool table"])
    assert "billiards table" in fixed.description and "pool table" not in fixed.description


def test_gemini_misread_pass_keeps_only_verbatim_phrases():
    class FakeMis:
        is_demo = False
        calls = 0

        def _json(self, prompt, schema):
            FakeMis.calls += 1
            assert "HOUSE FACTS" in prompt
            return schema(flags=[
                gb.MisreadItem(phrase="nice backyard", ai_might_say="Private garden", why="x",
                               clearer="[Describe the backyard]"),
                gb.MisreadItem(phrase="infinity pool", ai_might_say="pool", why="x", clearer="y")])
    out = gb.find_misreads_ai(FakeMis(), SAMPLE)
    gem = [m for m in out if m.source == "gemini"]
    assert [m.phrase for m in gem] == ["nice backyard"] and FakeMis.calls == 1
    assert gb.find_misreads_ai(svc, SAMPLE) == gb.find_misreads(SAMPLE)   # demo: rules only, no call


# ---------------------------------------------------------------- one-click fix

@pytest.mark.parametrize("question", ["Can we bring our dog?", "Do you have a crib or anything for a baby?",
                                      "How far is it to the beach and into town?",
                                      "What are the beds, and how many people does it sleep?"])
def test_one_click_fix_flips_to_answered(question):
    before = gb.ask_listing(svc, SAMPLE, [question])[0]
    assert before.status in (gb.CANT, gb.GUESSING)
    fix = gb.propose_fix(SAMPLE, question)
    assert fix.from_facts and not fix.needs_host
    for s in fix.facts_used:
        assert s in SAMPLE.house_facts               # built only from the facts
    after = gb.ask_listing(svc, gb.apply_fix(SAMPLE, fix.sentence), [question])[0]
    assert after.status == gb.ANSWERED
    assert any(q in fix.sentence or fix.sentence in q for q in after.quotes)


def test_nothing_invented_when_facts_lack_the_answer():
    for q in ("Is there air conditioning and heat?", "Are there stairs, or is it step-free?",
              "How fast is the Wi-Fi, and is there somewhere to work?", "Is it quiet at night?"):
        fix = gb.propose_fix(SAMPLE, q)
        assert not fix.from_facts and fix.needs_host and fix.facts_used == []
        with pytest.raises(ValueError):
            gb.apply_fix(SAMPLE, fix.sentence)
    assert "password" not in gb.propose_fix(SAMPLE, "Wi-Fi and workspace").sentence.lower()
    filled = gb.apply_fix(SAMPLE, "Wi-Fi is 300 Mbps, and there is a desk for working", from_facts=False)
    assert "300 Mbps" in filled.house_facts           # a host-typed answer is kept as a fact too
    a = gb.ask_listing(svc, filled, ["How fast is the Wi-Fi, and is there somewhere to work?"])[0]
    assert a.status == gb.ANSWERED


# ---------------------------------------------------------------- before vs after

def test_before_vs_after_rewrite():
    title, desc = sample_rewrite("Warm and casual", ["Outdoor shower", "Beach chairs", "Two bikes"])
    new_L = Rewrite(title=title, description=desc, amenities=SAMPLE.amenities, changes=[]).to_listing(SAMPLE)
    before, after = gb.readiness(svc, SAMPLE), gb.readiness(svc, new_L)
    assert after.score > before.score
    changes = gb.compare(before, after)
    assert len(changes) == 12
    beds = next(c for c in changes if c.topic == "Beds")
    assert (beds.before, beds.after, beds.direction) == (gb.GUESSING, gb.ANSWERED, "better")


# ---------------------------------------------------------------- caching

def test_cache_avoids_repeat_calls_and_batches_new_questions():
    fake, cache = FakeLive(echo_items), {}
    gb.readiness(fake, SAMPLE, cache=cache)
    assert fake.calls == 1                             # all 12 in one batched call
    gb.readiness(fake, SAMPLE, cache=cache)
    gb.ask_listing(fake, SAMPLE, [GUEST_QUESTIONS[0]], cache=cache)
    assert fake.calls == 1                             # reruns hit the cache
    gb.ask_listing(fake, SAMPLE, [GUEST_QUESTIONS[0], "Is there a pool?", "Is there a pool?"], cache=cache)
    assert fake.calls == 2 and fake.prompts[-1].count("Is there a pool?") == 1   # only the new one, once
    changed = gb.apply_fix(SAMPLE, "No pets.")
    gb.ask_listing(fake, changed, ["Is there a pool?"], cache=cache)
    assert fake.calls == 3                             # a new listing text is a new cache key
    # house facts aren't part of the key: the AI never sees them
    gb.ask_listing(fake, SAMPLE.with_fact("Central air."), ["Is there a pool?"], cache=cache)
    assert fake.calls == 3


def test_missing_live_answer_becomes_cant_answer():
    fake = FakeLive(lambda qs: [])
    a = gb.ask_listing(fake, SAMPLE, ["Is there parking?"])[0]
    assert a.status == gb.CANT and a.quotes == []


def test_negated_answer_matching_a_no_fact_is_answered_not_wrong():
    # Live regression: "No, pets are not allowed" contains "allowed" but agrees with "No pets."
    L = gb.apply_fix(load_sample(), "No pets.")
    raw = gb.RawAnswer("No, pets are not allowed at this home.", gb.ANSWERED, ["No pets."])
    graded = gb.grade(L, "Can we bring our dog?", raw)
    assert graded.status == gb.ANSWERED, graded.risk


def test_yes_against_a_no_fact_is_still_wrong():
    L = gb.apply_fix(load_sample(), "No pets.")
    L.house_facts = (L.house_facts + " No pets.").strip()
    raw = gb.RawAnswer("Yes, dogs are welcome!", gb.ANSWERED, ["No pets."])
    assert gb.grade(L, "Can we bring our dog?", raw).status == gb.WRONG
