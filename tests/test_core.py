"""Run: python -m pytest -q"""
from streamlit.testing.v1 import AppTest

from core.ai import TONES, DemoService
from core.models import Listing, load_sample
from core.report import build_report, compare_tones, score_changes, word_diff

svc = DemoService()


def test_sample_loads_with_photos():
    L = load_sample()
    assert L.title and len(L.photos) == 4 and "parking" in L.house_facts.lower()


def test_diagnosis_flags_known_problems():
    d = svc.diagnose(load_sample())
    assert d.overall < 6
    assert set(d.photo_extras) == {"Beach chairs", "Two bikes"}
    assert any("location" in i for i in d.issues)


def test_rewrite_raises_score_and_keeps_extras():
    L = load_sample()
    d = svc.diagnose(L)
    for tone in TONES:
        r = svc.rewrite(L, d, d.photo_extras, tone)
        assert len(r.title) <= 50
        assert all(e in r.amenities for e in d.photo_extras)
        new = svc.diagnose(Listing(r.title, r.description, r.amenities, L.location, L.house_facts, L.photos))
        assert new.overall > d.overall + 3


def test_guest_answers_only_from_facts():
    L = load_sample()
    assert "driveway" in svc.answer(L, "Is there parking?").reply
    assert "4pm" in svc.answer(L, "What time is check-in?").reply
    hot_tub = svc.answer(L, "Is there a hot tub?")
    assert hot_tub.answered_from_listing is False


def test_listing_from_form_and_rewrite_helpers():
    L = Listing.from_form(" Title ", "Desc", "Newport, RI", "Wifi, , Kitchen ", "Parking in driveway.")
    assert L.title == "Title" and L.amenities == ["Wifi", "Kitchen"] and L.photos == []
    sample = load_sample()
    d = svc.diagnose(sample)
    r = svc.rewrite(sample, d, d.photo_extras, TONES[0])
    new = r.to_listing(sample)
    assert new.title == r.title and new.house_facts == sample.house_facts and new.photos == sample.photos
    assert r.as_download_text().startswith(r.title) and "Amenities:" in r.as_download_text()


def test_unticked_extra_stays_out_of_rewrite():
    L = load_sample()
    d = svc.diagnose(L)
    kept = [e for e in d.photo_extras if e != "Two bikes"]
    for tone in TONES:
        r = svc.rewrite(L, d, kept, tone)
        assert "bike" not in r.description.lower()
        assert "Two bikes" not in r.amenities


def test_compare_tones_scores_all_and_sorts_best_first():
    L = load_sample()
    d = svc.diagnose(L)
    results = compare_tones(svc, L, d, d.photo_extras, TONES)
    assert {r.tone for r in results} == set(TONES)
    scores = [r.diagnosis.overall for r in results]
    assert scores == sorted(scores, reverse=True) and scores[-1] > d.overall


def test_score_changes_diff_and_report():
    L = load_sample()
    d = svc.diagnose(L)
    r = svc.rewrite(L, d, d.photo_extras, TONES[0])
    nd = svc.diagnose(r.to_listing(L))
    changes = score_changes(d, nd)
    assert changes[0].name == "Overall" and changes[0].delta == round(nd.overall - d.overall, 1) > 0
    ops = {op for op, _ in word_diff(L.description, r.description)}
    assert {"added", "removed"} <= ops
    assert word_diff("a b c", "a b c") == [("same", "a b c")]
    report = build_report(L, d, r, nd, TONES[0])
    assert r.title in report and "Two bikes" in report and "->" in report


def test_taught_answer_is_used_next_time():
    L = load_sample()
    assert svc.answer(L, "Is there a hot tub?").answered_from_listing is False
    L2 = L.with_fact("There is no hot tub, but the outdoor shower has hot water")
    r = svc.answer(L2, "Is there a hot tub?")
    assert r.answered_from_listing and "hot tub" in r.reply and L.house_facts in L2.house_facts


class FakeQuery:
    def __init__(self, log, table): self.log, self.table = log, table
    def __getattr__(self, name):
        def call(*a, **k):
            self.log.append((self.table, name, a)); return self
        return call
    @property
    def data(self): return []


class FakeClient:
    def __init__(self): self.log = []
    def table(self, name): return FakeQuery(self.log, name)


def test_store_writes_expected_rows():
    from core.store import Store, get_store
    assert get_store("", "") is None
    c = FakeClient()
    s = Store("u", "k", client=c)
    L = load_sample()
    d = svc.diagnose(L)
    r = svc.rewrite(L, d, d.photo_extras, TONES[0])
    s.save_listing(L)
    s.save_report(L, d, r, svc.diagnose(r.to_listing(L)), TONES[0], "text")
    s.add_fact(L.title, "Hot tub?", "No")
    tables = [t for t, op, _ in c.log if op in ("upsert", "insert")]
    assert tables == ["listings", "reports", "learned_facts"]
    row = [a[0] for t, op, a in c.log if op == "insert" and t == "reports"][0]
    assert row["score_after"] > row["score_before"] and "user_id" not in row


def test_photo_review_demo_and_clean_order():
    from core.models import PhotoReview
    L = load_sample()
    P = svc.review_photos(L)
    order = P.clean_order(len(L.photos))
    assert sorted(order) == list(range(4)) and L.photos[order[0]].name == "03_backyard"
    assert P.note(order[-1]).fix and P.missing
    bad = PhotoReview(cover=2, order=[2, 2, 9, 0], photos=[])  # model output with a repeat and a bad index
    assert bad.clean_order(4) == [2, 0, 1, 3]


def test_market_check_demo():
    from core.market import keyword_gaps, load_sample_competitors, parse_competitor, with_market_gaps
    L, comps = load_sample(), load_sample_competitors()
    M = svc.compare_market(L, comps)
    assert [r.name for r in M.rows] == ["Yours", "Competitor 1", "Competitor 2"]
    assert M.yours().overall == svc.diagnose(L).overall  # same score as the Diagnose step
    assert "walking distance in the title" in M.gaps and "bikes" in M.gaps
    assert not any("pet" in g for g in M.gaps)  # house facts say no pets
    assert parse_competitor("  \n ") is None and parse_competitor("T\nD").title == "T"
    d = with_market_gaps(svc.diagnose(L), ["bikes"])
    assert d.issues[-1].endswith("bikes") and len(svc.diagnose(L).issues) == len(d.issues) - 1


def test_review_mining_demo():
    from core.reviews import load_sample_reviews, split_reviews, with_review_praise
    reviews = split_reviews(load_sample_reviews())
    assert len(reviews) == 5  # the "Fictional sample" note line is skipped
    I = svc.mine_reviews(load_sample(), reviews)
    assert I.praise[0].theme.startswith("Walk") and I.praise[0].count == 3
    assert I.complaints[0].theme.startswith("Slow") and I.complaints[0].fix
    assert all(t.quote in " ".join(reviews) for t in I.praise + I.complaints)  # quotes are real
    d = with_review_praise(svc.diagnose(load_sample()), I)
    assert sum("Guests praise" in i for i in d.issues) == 3


class QuotaExhausted:
    """Stands in for GeminiService when the free daily quota is used up."""
    name, model, is_demo = "Gemini", "gemini-test", False

    def __getattr__(self, method):
        def fail(*a, **k):
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
        return fail


def test_with_fallback_uses_demo_when_gemini_fails():
    from core.ai import with_fallback
    L = load_sample()
    result, err = with_fallback(QuotaExhausted(), lambda s: s.diagnose(L))
    assert err is not None and result.overall == svc.diagnose(L).overall
    result, err = with_fallback(svc, lambda s: s.diagnose(L))
    assert err is None


def test_photo_storyboard():
    from core.models import Photo, PhotoNote, PhotoReview
    from core.photos import missing_shots, order_strips, retakes, shot_list_text, story_order
    L = load_sample()
    P = svc.review_photos(L)
    order = story_order(L, P)
    assert sorted(order) == list(range(4)) and L.photos[order[0]].name == "03_backyard"
    before, after = order_strips(L, P)
    assert after[0].slot == "cover" and [c.slot for c in after[1:3]] == ["living space", "sleep"]
    shots = [s for s, _ in missing_shots(L, P)]
    assert "Arrival" in shots and "Kitchen" in shots and any("Workspace" in s for s in shots)
    assert {L.photos[i].name for i, _, _ in retakes(L, P)} == {"01_living", "04_porch"}
    assert "RETAKE" in shot_list_text(L, P)
    # a bad model answer (repeat, out of range, missing photo) still yields every photo once
    bad = PhotoReview(cover=1, order=[1, 1, 7], photos=[PhotoNote(index=0, score=5, caption="x")])
    L2 = Listing("t", "d", [], photos=[Photo(f"p{i}", b"") for i in range(3)])
    assert sorted(story_order(L2, bad)) == [0, 1, 2] and story_order(L2, bad)[0] == 1


def test_trust_guardrail_claims():
    from core.models import GuestReply, Rewrite
    from core.trust import CONFIRM, SUPPORTED, UNSUPPORTED, apply_safer, check_rewrite, guard_reply
    L = load_sample()
    d = svc.diagnose(L)
    r = Rewrite(title="Luxury 3BR · 5 Min Walk to Beach",
                description="Easton's Beach is a 5-minute walk. Fast Wi-Fi and free parking. Quiet street.",
                amenities=L.amenities + ["Outdoor shower", "Hot tub"], changes=[])
    by = {c.claim.lower(): c for c in check_rewrite(r, L, extras=["Outdoor shower"], complaints=["Wifi was slow"])}
    assert by["5-minute walk"].status == CONFIRM          # in the facts, but a distance needs the host's OK
    assert by["luxury"].status == UNSUPPORTED and by["quiet"].status == UNSUPPORTED
    assert by["fast wi-fi"].status == UNSUPPORTED and "review" in by["fast wi-fi"].evidence.lower()
    assert by["free parking"].status == SUPPORTED
    assert by["hot tub"].status == UNSUPPORTED and "outdoor shower" not in by
    confirmed = check_rewrite(r, L, confirmed={"distance:5 min"}, extras=["Outdoor shower"])
    assert all(c.status == SUPPORTED for c in confirmed if c.kind == "distance")
    safe = apply_safer(r, check_rewrite(r, L, extras=["Outdoor shower"]))
    assert "5-minute" not in safe.description and "Hot tub" not in safe.amenities and "Luxury" not in safe.title
    bad, flags = guard_reply(L, GuestReply(reply="The beach is a 2-minute walk.", answered_from_listing=True))
    assert flags and bad.answered_from_listing is False
    ok, flags = guard_reply(L, svc.answer(L, "How far is the beach?"))
    assert not flags and ok.answered_from_listing


def test_fix_first_ranking():
    from core.fixfirst import build_cards, with_fixes
    from core.market import load_sample_competitors
    from core.reviews import load_sample_reviews, split_reviews
    L = load_sample()
    D = svc.diagnose(L)
    cards = build_cards(L, D, ["Outdoor shower"], svc.review_photos(L),
                        svc.compare_market(L, load_sample_competitors()),
                        svc.mine_reviews(L, split_reviews(load_sample_reviews())))
    pos = {c.key: k for k, c in enumerate(cards)}
    find = lambda text: next(k for k, c in enumerate(cards) if text in c.fix)
    assert cards[0].area == "Title" and cards[0].impact == "High"
    wifi, bikes, polish = find("Wi-Fi"), find("Confirm whether guests can use the two bikes"), find("vague adjectives")
    assert wifi < polish and bikes < polish             # repeated complaint, unconfirmed photo extra > wording polish
    assert find("cover photo") < find("House rules")    # cover before ordinary description cleanup
    assert all(c.evidence and c.source in {"Listing text", "Photo", "Competitor gap", "Guest review"} for c in cards)
    assert len(pos) == len(cards)                       # no duplicate cards
    d = with_fixes(D, cards[:3])
    assert d.issues[0].startswith(cards[0].fix) and "evidence" in d.issues[0]


def test_personas_demo_cite_only_what_guests_see():
    from core.personas import PERSONAS, VERDICTS, guest_view, tally
    from core.reviews import load_sample_reviews, split_reviews
    L = load_sample()
    D = svc.diagnose(L)
    I = svc.mine_reviews(L, split_reviews(load_sample_reviews()))
    P = svc.review_photos(L)
    v = guest_view(L, P, I)
    before = svc.simulate_personas(v)
    assert [r.persona for r in before.reactions] == PERSONAS
    assert all(r.verdict in VERDICTS and v.shows(r.trigger) for r in before.reactions)
    family = before.reactions[0]
    assert family.verdict == "Scroll Past" and "beach" in family.blocker
    assert "slow" in before.reactions[1].blocker  # remote worker reacts to the review complaint, not an invention
    after = svc.simulate_personas(guest_view(svc.rewrite(L, D, D.photo_extras, TONES[0]).to_listing(L), P, I))
    assert tally(after)["Book"] > tally(before)["Book"]


def test_publish_pack_and_house_manual():
    from core.publish import house_manual, publish_pack, reply_bank
    L = load_sample()
    D = svc.diagnose(L)
    R = svc.rewrite(L, D, D.photo_extras, TONES[0])
    bank = reply_bank(L, [], svc.answer)
    assert ("Is there parking?", "Yes! Free parking for two cars in the driveway.") in bank
    pack = publish_pack(L, R, ["03_backyard", "01_living"], ["Fix the title", "Fix the cover", "List extras", "x"],
                        bank, ["5-minute walk"])
    for part in ("TITLE", R.title, "DESCRIPTION", "AMENITIES", "Outdoor shower", "PHOTO ORDER", "1. 03_backyard",
                 "TOP FIXES", "GUEST REPLY BANK", "HOUSE MANUAL", "CHECK BEFORE PUBLISHING"):
        assert part in pack, part
    assert "[ ] x" not in pack  # only the top 3 fixes
    manual = house_manual(L)
    assert "Free parking for two cars" in manual and "keypad" in manual
    assert "[Host to add: your phone number" in manual  # emergency contact is never invented
    bare = house_manual(Listing("Tiny Studio", "A studio.", [], house_facts="No smoking."))
    assert "No smoking." in bare and bare.count("[Host to add:") >= 5  # check-in, parking, wifi, checkout, local, emergency


def test_short_listing_gets_length_warnings():
    short = Listing.from_form("Beach house", "Nice place near the water.", "Newport, RI")
    issues = short.length_issues()
    assert len(issues) == 3
    assert any("title" in i for i in issues)
    assert any("5 words" in i for i in issues)
    assert any("amenities" in i.lower() for i in issues)
    assert load_sample().length_issues() == []


# ---------------------------------------------------------------- AppTest click-throughs (guided flow)
# Start -> Checkup -> (Evidence) -> Makeover -> Publish, all in sample mode (no key).

def demo_app(timeout=60):
    at = AppTest.from_file("../app.py", default_timeout=timeout).run()
    at.toggle[0].set_value(True).run()  # Settings > Sample mode, even if a local Gemini key exists
    return at


def click(at, label):
    [b for b in at.button if b.label.startswith(label)][0].click().run()
    return at


def to_checkup(at):
    click(at, "See Maria's makeover")
    assert at.session_state.step == 1
    return at


def to_makeover(at):
    click(to_checkup(at), "Write my new listing")
    assert at.session_state.step == 3
    return at


def test_app_full_flow_in_demo_mode():
    at = to_checkup(demo_app())
    ss = at.session_state
    assert ss.diagnosis.overall < 6 and ss.personas is not None and ss.readiness is not None
    assert any("questions answered" in m.value for m in at.markdown)       # AI Answer Readiness
    assert any("How guests see it in search" in m.value for m in at.markdown)
    assert len([c for c in at.checkbox if c.value]) == 3                    # top 3 fixes ticked
    click(at, "Write my new listing")
    assert ss.step == 3 and ss.rewrite is not None
    assert ss.new_diagnosis.overall > 9
    assert any("What we softened" in m.value for m in at.markdown)
    assert any("Estimate" in m.value for m in at.markdown)                  # booking impact card
    click(at, "Approve and build my pack")
    assert ss.step == 4
    labels = [b.label for b in at.get("download_button")]
    assert "Download my publish pack" in labels and "House manual (printable)" in labels
    assert any("Pre-arrival message" in m.value for m in at.markdown)
    assert not any("fast wi-fi" in c.value.lower() for c in at.code)       # only the clean rewrite is published
    assert not at.exception


def test_landing_has_one_primary_action_and_value_prop():
    at = demo_app()
    assert at.session_state.step == 0
    assert any("three fixes that win bookings" in m.value for m in at.markdown)
    assert [b.label for b in at.button if b.proto.type == "primary"] == ["See Maria's makeover →"]
    click(at, "Use my own listing")
    assert any(b.label == "Check this listing" for b in at.button)          # paste form opened
    assert not at.exception


def test_steps_cannot_be_skipped():
    at = demo_app()
    at.session_state["listing"] = load_sample()
    at.session_state["step"] = 4  # jump straight to Publish with no draft
    at.run()
    assert not at.get("download_button")
    assert any("builds from your new listing" in m.value for m in at.markdown)
    at.session_state["step"] = 3
    at.run()
    assert at.session_state.rewrite is None and any(b.label == "Write my new listing →" for b in at.button)
    assert not at.exception


def test_tone_switch_writes_and_caches_a_draft():
    at = to_makeover(demo_app())
    first = at.session_state.rewrite.title
    tone = [g for g in at.get("button_group") if g.options == TONES][0]
    tone.set_value(TONES[2]).run()
    ss = at.session_state
    assert ss.tone == TONES[2] and ss.rewrite.title != first and set(ss.drafts) == {TONES[0], TONES[2]}
    assert "fast wi-fi" not in ss.rewrite.description.lower()               # softened before it is shown
    assert not at.exception


def test_pasted_html_is_shown_as_text():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    at.session_state["listing"] = Listing.from_form("<b>Bold</b> stay", "A description.", "Newport, RI")
    at.session_state["step"] = 1
    at.run()
    shown = " ".join(m.value for m in at.markdown)
    assert "&lt;b&gt;Bold&lt;/b&gt;" in shown and "<b>Bold</b>" not in shown


def test_teach_flow_in_app():
    at = to_makeover(demo_app())
    click(at, "Approve and build my pack")
    click(at, "Is there a hot tub?")
    box = [t for t in at.text_input if t.label.startswith("Your answer")][0]
    box.set_value("No hot tub, sorry")
    [b for b in at.button if b.label == "Save answer"][0].click()
    at.run()
    assert "No hot tub, sorry." in at.session_state.listing.house_facts
    assert 0 in at.session_state.taught and not at.exception


def test_photo_coach_in_app():
    at = to_checkup(demo_app())
    click(at, "Add photos, reviews or competitors first")
    assert at.session_state.step == 2
    click(at, "Review my photos")
    assert at.session_state.photo_review is not None and not at.exception
    assert any(b.label.startswith("Download shot list") for b in at.get("download_button"))


def test_market_check_in_app():
    at = to_checkup(demo_app())
    click(at, "Add photos, reviews or competitors first")
    click(at, "Use sample competitors")
    click(at, "Compare with the market")
    assert at.session_state.market is not None and not at.exception
    assert any("You rank 3 of 3" in m.value for m in at.markdown)
    click(at, "Continue to makeover")
    assert at.session_state.step == 3 and at.session_state.rewrite is not None and not at.exception


def test_reviews_in_app():
    at = to_checkup(demo_app())
    click(at, "Add photos, reviews or competitors first")
    click(at, "Use Maria's reviews")
    click(at, "Find themes")
    assert at.session_state.insights is not None and not at.exception
    click(at, "← Back to checkup")
    assert any("Guest review" in m.value for m in at.markdown)  # review evidence reaches the Fix-first list


def test_evidence_after_draft_marks_it_stale():
    at = to_makeover(demo_app())
    click(at, "← Back to checkup")
    click(at, "Add photos, reviews or competitors first")
    click(at, "Use Maria's reviews")
    click(at, "Find themes")
    at.session_state["step"] = 3
    at.session_state["nav_nonce"] += 1  # what go() does, so the step pills follow
    at.run()
    assert any("changed since this draft" in m.value for m in at.markdown)
    click(at, "Update my draft")
    assert not any("changed since this draft" in m.value for m in at.markdown) and not at.exception


def test_trust_check_in_app():
    at = to_makeover(demo_app())
    before = at.session_state.new_diagnosis.overall
    confirm = [b for b in at.button if b.label.startswith("Yes, ")]
    assert confirm, "a distance claim should ask for the host's OK"
    confirm[0].click().run()
    ss = at.session_state
    assert "distance:5 min" in ss.confirmed_claims
    assert ss.new_diagnosis.overall >= before                               # confirming can only help
    assert any("Confirmed by you" in m.value for m in at.markdown)
    assert not at.exception


def test_personas_in_app():
    from core.personas import tally
    at = to_makeover(demo_app())
    ss = at.session_state
    assert ss.personas is not None and ss.personas_after is not None
    assert tally(ss.personas_after)["Book"] > tally(ss.personas)["Book"]
    assert any("✓ Book" in m.value for m in at.markdown)                    # verdicts as words, not just color
    assert not at.exception


def test_app_falls_back_when_quota_is_used_up(monkeypatch):
    import core.ai
    monkeypatch.setattr(core.ai, "get_service", lambda key, force_demo=False: QuotaExhausted())
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    click(at, "See Maria's makeover")
    ss = at.session_state
    assert ss.diagnosis is not None and ss.fell_back and not at.exception
    assert any("fell back to sample" in m.value for m in at.markdown)       # header badge
    assert any("quota" in m.value.lower() for m in at.markdown)             # the real reason is shown


def test_all_new_features_work_when_quota_is_used_up(monkeypatch):
    import core.ai
    monkeypatch.setattr(core.ai, "get_service", lambda key, force_demo=False: QuotaExhausted())
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    for label in ("See Maria's makeover", "Add photos, reviews or competitors first", "Review my photos",
                  "Continue to makeover"):
        click(at, label)
        assert not at.exception, label
    ss = at.session_state
    assert ss.diagnosis and ss.photo_review and ss.personas and ss.rewrite and ss.personas_after
    assert any("fell back to sample" in m.value for m in at.markdown)       # badge survives every step
    click(at, "Approve and build my pack")
    assert "Download my publish pack" in [b.label for b in at.get("download_button")]
    assert not at.exception


def test_seasonal_refresh_uses_only_host_facts():
    from core.trust import UNSUPPORTED, check_claims
    L = load_sample()
    S = svc.seasonal_refresh(L)
    assert [v.season for v in S.variants] == ["Summer", "Fall", "Off-season"]
    for v in S.variants:
        assert len(v.title) <= 50
        assert not [c for c in check_claims(f"{v.title}. {v.opening}", L) if c.status == UNSUPPORTED]
    bare = svc.seasonal_refresh(Listing("Studio", "A studio.", ["Wifi"], "Boston, MA", "No smoking."))
    assert all("beach" not in (v.title + v.opening).lower() for v in bare.variants)  # nothing invented


def test_ab_plan_and_result():
    from core.variants import ab_result, plan_ab
    plan = plan_ab("Title A", "Opening A", "Title B", "Opening B", "summer version")
    text = plan.as_text()
    assert "Title A" in text and "Title B" in text and "14" in text and "summer version" in text
    assert ab_result(50, 2, 60, 5).startswith("Too early")
    assert ab_result(400, 4, 400, 12).startswith("B did better")
    assert ab_result(400, 8, 400, 8).startswith("No clear winner")


def test_family_and_accessibility_clarity():
    from core.models import Rewrite
    from core.trust import UNSUPPORTED, check_rewrite, clarity_check
    L = load_sample()
    covered = {c.topic: c.covered for c in clarity_check(L)}
    assert covered == {"Stairs and entry steps": False, "Workspace": False, "Crib or high chair": True,
                       "Parking": True, "Quiet hours": False}
    r = Rewrite(title="Family-friendly Newport home", description="Easy access and perfect for remote work.",
                amenities=L.amenities, changes=[])
    by = {c.kind: c.status for c in check_rewrite(r, L)}
    assert by["easy access"] == UNSUPPORTED and by["remote work"] == UNSUPPORTED
    assert by["family-friendly"] != "Supported"  # pack-and-play is in the facts, but it's a claim to confirm


def test_clarity_check_in_checkup():
    at = to_checkup(demo_app())
    assert any("Families and guests with limited mobility" in m.value for m in at.markdown)
    assert any("2/5 covered" in m.value for m in at.markdown) and not at.exception


def test_keep_it_fresh_in_app():
    at = to_makeover(demo_app())
    assert at.selectbox.len == 0                       # no variant B until there is one
    click(at, "Write seasonal versions")
    assert at.session_state.seasonal is not None and at.session_state.seasonal_src[0] == at.session_state.rewrite.title
    assert at.selectbox[0].label == "Variant B" and not at.exception
    assert "Download A/B test plan (.txt)" in [b.label for b in at.get("download_button")]
    nums = {n.label: n for n in at.number_input}
    for label, v in (("A views", 400), ("A bookings", 4), ("B views", 400), ("B bookings", 12)):
        nums[label].set_value(v)
    [b for b in at.button if b.label == "Compare A and B"][0].click().run()
    assert at.session_state.ab_verdict.startswith("B did better") and not at.exception


def test_publish_pack_pdf():
    from core.pdf import latin1, text_to_pdf
    from core.publish import house_manual
    pdf = text_to_pdf("House manual", house_manual(load_sample()) + "\n“quotes” — \U0001F3D6")
    assert pdf.startswith(b"%PDF-") and len(pdf) > 1000
    assert latin1("“a” — b") == '"a" - b'


def test_pdf_downloads_in_app():
    at = click(to_makeover(demo_app()), "Approve and build my pack")
    assert at.session_state.step == 4 and not at.exception
    labels = [b.label for b in at.get("download_button")]
    assert "Download publish pack (.pdf)" in labels and "Download house manual (.pdf)" in labels
