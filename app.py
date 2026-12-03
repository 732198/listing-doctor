"""Listing Doctor: Streamlit UI.

Run:  streamlit run app.py
Set GEMINI_API_KEY (env var or .streamlit/secrets.toml) for live AI.
Without a key the app runs in demo mode.
"""
import os
from html import escape as esc

import streamlit as st

from core.ai import TONES, get_service, with_fallback
from core.models import Listing, Photo, load_sample
from core.store import get_store
from core.market import load_sample_competitors, parse_competitor
from core.photos import missing_shots, order_strips, retakes, shot_list_text, story_order
from core.trust import CONFIRM, SUPPORTED, apply_safer, check_claims, check_rewrite, clarity_check, guard_reply
from core.variants import ab_result, plan_ab
from core.pdf import text_to_pdf
from core.personas import guest_view, tally
from core.ai import DemoService
from core.publish import house_manual, publish_pack, reply_bank
from core.fixfirst import build_cards, with_fixes
from core.reviews import load_sample_reviews, split_reviews
from core.report import build_report, compare_tones, score_changes, word_diff

st.set_page_config(page_title="Listing Doctor", page_icon="🩺", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 3.5rem; max-width: 1150px;}
      .ld-card {background:#FFFFFF; border:1px solid #E6DED0; border-radius:12px; padding:18px 22px; margin-bottom:12px;}
      .ld-score {font-size:56px; font-weight:700; color:#B5452F; line-height:1;}
      .ld-score.good {color:#2F7A55;}
      .ld-label {font-size:13px; letter-spacing:1.5px; text-transform:uppercase; color:#B5452F; font-weight:600;}
      .ld-issue {background:#FFF8F0; border:1px solid #EBD9C3; border-radius:8px; padding:8px 12px; margin:6px 0;}
      .ld-before {color:#8A8F99; text-decoration:line-through;}
      .ld-after {font-size:22px; font-weight:700; color:#1B2A4A;}
      .ld-removed {color:#B5452F; text-decoration:line-through; background:#FBEAE5;}
      .ld-added {color:#1F5E40; background:#E3F2EA; font-weight:600;}
      .ld-pill {display:inline-block; background:#EFE8DC; border-radius:20px; padding:3px 12px; margin:2px 4px 2px 0; font-size:14px;}
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------- state
ss = st.session_state
for key, default in {
    "listing": None, "diagnosis": None, "extras": [], "rewrite": None,
    "new_diagnosis": None, "chat": [], "error": None, "compare": None, "tone": None, "store": None, "taught": set(), "photo_review": None, "market": None, "insights": None, "confirmed_claims": set(), "personas": None, "personas_after": None, "seasonal": None, "reply_flags": {},
}.items():
    ss.setdefault(key, default)


def reset_results():
    ss.diagnosis = ss.rewrite = ss.new_diagnosis = ss.compare = ss.tone = ss.photo_review = ss.market = ss.insights = ss.personas = ss.personas_after = ss.seasonal = None
    ss.extras, ss.chat, ss.taught = [], [], set()
    ss.confirmed_claims, ss.reply_flags = set(), {}


def secret(name: str) -> str:
    try:
        return os.getenv(name) or st.secrets.get(name, "")
    except Exception:
        return os.getenv(name, "")


if ss.store is None:
    ss.store = get_store(secret("SUPABASE_URL"), secret("SUPABASE_KEY")) or False
store = ss.store or None
signed_in = bool(store and store.user)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 🩺 Listing Doctor")
    st.caption("Diagnose, rewrite and answer guests for your short-term rental.")
    key = secret("GEMINI_API_KEY")
    typed = st.text_input("Gemini API key", type="password", value="", placeholder="optional")
    key = typed or key
    force_demo = st.toggle("Demo mode (offline)", value=not bool(key))
    service = get_service(key, force_demo=force_demo)
    if service.is_demo:
        st.info("**Demo mode.** Rules and saved results stand in for Gemini. Add a key for live AI.")
    else:
        st.success(f"**Live AI:** {service.name} ({service.model})")
    st.divider()
    if store is None:
        st.caption("Accounts are off (no Supabase settings). Nothing is saved.")
    elif signed_in:
        st.markdown(f"Signed in as **{esc(store.email)}**")
        if st.button("Sign out", use_container_width=True):
            store.sign_out()
            st.rerun()
    else:
        with st.expander("Sign in to save your work"):
            with st.form("auth"):
                email = st.text_input("Email")
                pw = st.text_input("Password", type="password")
                c1, c2 = st.columns(2)
                do_in = c1.form_submit_button("Sign in")
                do_up = c2.form_submit_button("Create account")
            if do_in or do_up:
                try:
                    if do_in:
                        store.sign_in(email, pw)
                        st.rerun()
                    else:
                        st.info(store.sign_up(email, pw))
                        if store.user:
                            st.rerun()
                except Exception as e:
                    st.error(f"Couldn't sign in: {e}")
    st.divider()
    if st.button("Start over", use_container_width=True):
        ss.listing = None
        reset_results()
        st.rerun()


def ai(task):
    """Run an AI task; if Gemini is unavailable, fall back to demo mode with a clear message."""
    try:
        result, err = with_fallback(service, task)
    except Exception as e:
        st.error(f"The AI call failed: {e}. Try again.")
        return None
    if err is not None:
        msg = str(err)
        why = "the free daily Gemini quota is used up" if "429" in msg or "RESOURCE_EXHAUSTED" in msg else "Gemini didn't respond"
        st.warning(f"Live AI unavailable ({why}). Showing a demo-mode result instead; it uses rules, not Gemini.")
    return result


def fix_cards():
    """Fix-First cards from everything the host has run so far (rules only, no AI call)."""
    return build_cards(ss.listing, ss.diagnosis, ss.extras, ss.photo_review, ss.market, ss.insights)


def chosen_fixes(cards):
    """Cards the host ticked; the top 3 start ticked."""
    return [c for k, c in enumerate(cards) if ss.get(f"fix_{c.key}", k < 3)]


VERDICT_STYLE = {"Book": "#2F7A55", "Maybe": "#9A6B1F", "Scroll Past": "#B5452F"}


def show_personas(panel):
    t = tally(panel)
    st.markdown(f"**{t['Book']} book · {t['Maybe']} maybe · {t['Scroll Past']} scroll past**")
    cols = st.columns(len(panel.reactions))
    for c, r in zip(cols, panel.reactions):
        c.markdown(
            f'<div class="ld-card"><b>{esc(r.persona)}</b>'
            f'<div style="font-size:22px;font-weight:700;color:{VERDICT_STYLE.get(r.verdict, "#1B2A4A")}">'
            f'{esc(r.verdict)}</div>'
            + (f'<div>Why book: {esc(r.reason_to_book)}</div>' if r.reason_to_book else "")
            + (f'<div>Blocker: {esc(r.blocker)}</div>' if r.blocker else "")
            + f'<div style="margin-top:4px">First question: <i>{esc(r.first_question)}</i></div>'
            f'<div style="margin-top:4px;color:#5A6170">Reacted to: {esc(r.trigger)}</div></div>',
            unsafe_allow_html=True)


IMPACT_STYLE = {"High": "#B5452F", "Medium": "#9A6B1F", "Low": "#5A6170"}


def run(fn, *args, **kwargs):
    """Call the AI layer and show a friendly error instead of a stack trace."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # network, quota, bad key, schema errors
        st.error(f"The AI call failed: {e}. Try again, or switch on demo mode in the sidebar.")
        return None


# ---------------------------------------------------------------- header
st.markdown('<div class="ld-label">Listing Doctor</div>', unsafe_allow_html=True)
st.title("Fix your listing in minutes")

tab_listing, tab_diag, tab_photos, tab_market, tab_reviews, tab_rewrite, tab_guest, tab_publish = st.tabs(
    ["1 · Your listing", "2 · Diagnose", "3 · Photo coach", "4 · Market check", "5 · Reviews",
     "6 · Rewrite", "7 · Guest replies", "8 · Publish pack"]
)

# ---------------------------------------------------------------- 1. listing
with tab_listing:
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.subheader("Load a listing")
        if st.button("Use sample: Maria's Newport home", type="primary", use_container_width=True):
            ss.listing = load_sample()
            reset_results()
            st.rerun()
        if signed_in:
            saved = run(store.my_listings) or []
            if saved:
                pick = st.selectbox("Your saved listings", [x.title for x in saved])
                if st.button("Load saved listing", use_container_width=True):
                    ss.listing = next(x for x in saved if x.title == pick)
                    reset_results()
                    st.rerun()
        with st.expander("Or paste your own listing"):
            with st.form("paste"):
                title = st.text_input("Title")
                location = st.text_input("Location", placeholder="Newport, Rhode Island")
                desc = st.text_area("Description", height=160)
                amen = st.text_input("Amenities (comma separated)", placeholder="Wifi, Kitchen, Free parking")
                facts = st.text_area(
                    "House facts for guest replies", height=100,
                    placeholder="Parking, check-in steps, beds, pets, distances...",
                )
                files = st.file_uploader("Photos", type=["jpg", "jpeg", "png"], accept_multiple_files=True)
                if st.form_submit_button("Save listing"):
                    if not title or not desc:
                        st.warning("Add at least a title and a description.")
                    else:
                        ss.listing = Listing.from_form(
                            title, desc, location, amen, facts,
                            [Photo(f.name, f.getvalue(), f.type or "image/jpeg") for f in files or []],
                        )
                        reset_results()
                        st.rerun()
    with right:
        L = ss.listing
        if L is None:
            st.markdown('<div class="ld-card">No listing loaded yet. Start with the sample to see the full flow.</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(
                f'<div class="ld-card"><div class="ld-label">Loaded</div>'
                f'<div class="ld-after">{esc(L.title)}</div>'
                f'<div>{esc(L.location)}</div>'
                f'<div style="margin-top:8px;color:#5A6170">{len(L.photos)} photos · {len(L.amenities)} amenities · '
                f'{L.word_count}-word description</div></div>',
                unsafe_allow_html=True,
            )
            for issue in L.length_issues():
                st.warning(issue)
            if L.photos:
                cols = st.columns(min(len(L.photos), 4))
                for c, p in zip(cols * 4, L.photos):
                    c.image(p.data, use_container_width=True)
            if signed_in and st.button("Save listing to my account"):
                if run(store.save_listing, L) is None:
                    st.success("Saved. Photos stay on this device only.")
            st.caption("Next: open **2 · Diagnose**.")

# ---------------------------------------------------------------- 2. diagnose
with tab_diag:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    else:
        if st.button("Diagnose my listing", type="primary"):
            with st.spinner("Scoring your listing and scanning photos..."):
                ss.diagnosis = ai(lambda s: s.diagnose(L))
                ss.extras = list(ss.diagnosis.photo_extras) if ss.diagnosis else []
                ss.rewrite = ss.new_diagnosis = ss.compare = None
        D = ss.diagnosis
        if D:
            c1, c2 = st.columns([1, 2], gap="large")
            with c1:
                st.markdown(
                    f'<div class="ld-card"><div class="ld-label">Listing score / 10</div>'
                    f'<div class="ld-score">{D.overall}</div>'
                    f'<div style="margin-top:6px">{esc(L.title)}</div></div>',
                    unsafe_allow_html=True,
                )
                m1, m2, m3 = st.columns(3)
                m1.metric("Title", f"{D.scores.title:g}")
                m2.metric("Description", f"{D.scores.description:g}")
                m3.metric("Amenities", f"{D.scores.amenities:g}")
            with c2:
                st.markdown("**What we found**")
                for issue in D.issues:
                    st.markdown(f'<div class="ld-issue">⚠️ {esc(issue)}</div>', unsafe_allow_html=True)
                if D.photo_extras:
                    st.markdown("**Seen in your photos but not listed.** Confirm what's really there:")
                    ss.extras = [e for e in D.photo_extras if st.checkbox(e, value=e in ss.extras, key=f"x_{e}")]
                elif L.photos and service.is_demo:
                    st.caption("Photo scan of your own photos needs a Gemini key.")
            st.divider()
            st.subheader("Fix first")
            st.caption("You don't need 40 suggestions. These are ranked by impact, and every one cites its evidence. "
                       "Impact and effort are estimates. Run steps 3 to 5 to add photo, competitor and review evidence.")
            cards = fix_cards()
            for k, c in enumerate(cards):
                if k == 5:
                    more = st.expander(f"{len(cards) - 5} more fixes")
                box = st.container() if k < 5 else more
                with box:
                    a, b = st.columns([1, 12])
                    a.checkbox("Apply", value=k < 3, key=f"fix_{c.key}", label_visibility="collapsed")
                    b.markdown(
                        f'<div class="ld-card"><b>{k + 1}. {esc(c.fix)}</b>'
                        f'<div style="margin-top:4px;color:#5A6170">Evidence ({esc(c.source)}): {esc(c.evidence)}</div>'
                        f'<div style="margin-top:4px"><span style="color:{IMPACT_STYLE[c.impact]};font-weight:600">'
                        f'{c.impact} impact</span> · {c.effort} · {esc(c.area)}</div></div>',
                        unsafe_allow_html=True)
            st.caption(f"{len(chosen_fixes(cards))} fixes ticked. Ticked fixes go into the rewrite in step 6.")
            st.divider()
            st.subheader("Why guests scroll past")
            st.caption("Three simulated guests see only what search shows: cover photo, title, first two lines "
                       "and amenities. It's a simulation to spot blockers, not a booking forecast.")
            if st.button("Simulate 3 guests"):
                with st.spinner("Showing your listing to three guests..."):
                    ss.personas = ai(lambda s: s.simulate_personas(
                        guest_view(L, ss.photo_review, ss.insights, ss.market)))
            if ss.personas:
                show_personas(ss.personas)
            st.caption("Next: open **3 · Photo coach**, **4 · Market check** or **5 · Reviews**, or skip to **6 · Rewrite**.")

# ---------------------------------------------------------------- 3. photo coach
with tab_photos:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    elif not L.photos:
        st.info("This listing has no photos. Add some in step 1 to get a cover pick, order and fixes.")
    else:
        if st.button("Review my photos", type="primary"):
            with st.spinner("Looking at every photo..."):
                ss.photo_review = ai(lambda s: s.review_photos(L))
        P = ss.photo_review
        if P:
            names = [p.name for p in L.photos]
            before, after = order_strips(L, P)
            st.markdown("**Your first five photos, before and after.** The new order tells a story; the first is your cover.")
            for label, strip in (("Before", before), ("After", after)):
                st.caption(label)
                cols = st.columns(5)
                for c, cell in zip(cols, strip):
                    n = P.note(cell.photo)
                    c.image(L.photos[cell.photo].data, use_container_width=True)
                    c.caption(f"{cell.position}. {cell.slot}" + (f" · {n.score:g}/10" if n else ""))
                for c in cols[len(strip):]:
                    c.markdown('<div class="ld-issue">Missing shot</div>', unsafe_allow_html=True)
            st.caption("Photo scores are AI estimates, not measurements.")
            r1, r2 = st.columns(2, gap="large")
            with r1:
                st.markdown("**Retake these**")
                rt = retakes(L, P)
                for i, fix, how in rt:
                    st.markdown(f'<div class="ld-issue"><b>{esc(names[i])}</b>: {esc(fix)}'
                                f'<div style="margin-top:4px">How: {esc(how)}</div></div>', unsafe_allow_html=True)
                if not rt:
                    st.markdown("No weak shots.")
            with r2:
                st.markdown("**Add these shots**")
                for shot, how in missing_shots(L, P):
                    st.markdown(f'<div class="ld-card"><b>{esc(shot)}</b>'
                                f'<div style="color:#5A6170;margin-top:4px">{esc(how)}</div></div>',
                                unsafe_allow_html=True)
            st.download_button("Download shot list (.txt)", shot_list_text(L, P), file_name="shot-list.txt")
        st.caption("Next: open **4 · Market check**.")

# ---------------------------------------------------------------- 4. market check
with tab_market:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    else:
        st.caption("Paste up to 3 listings you compete with: the title on the first line, then the description.")
        if st.button("Use sample competitors (fictional)"):
            for i, c in enumerate(load_sample_competitors()):
                ss[f"comp_{i}"] = f"{c.title}\n{c.description}\nAmenities: {', '.join(c.amenities)}"
        cols = st.columns(3)
        texts = [c.text_area(f"Competitor {i + 1}", key=f"comp_{i}", height=180) for i, c in enumerate(cols)]
        comps = [x for x in (parse_competitor(t) for t in texts) if x]
        if st.button("Compare with the market", type="primary", disabled=not comps):
            with st.spinner("Scoring every listing..."):
                ss.market = ai(lambda s: s.compare_market(L, comps))
        M = ss.market
        if M:
            ranked = M.rank()
            place = next(i for i, r in enumerate(ranked) if r.name == "Yours") + 1
            st.markdown(f"**You rank {place} of {len(ranked)}.**")
            st.dataframe(
                [{"Listing": r.name, "Overall": r.overall, "Title": r.scores.title,
                  "Description": r.scores.description, "Amenities": r.scores.amenities} for r in ranked],
                hide_index=True, use_container_width=True,
            )
            g, a = st.columns(2, gap="large")
            with g:
                st.markdown("**What they show that you don't**")
                for x in M.gaps or ["Nothing major."]:
                    st.markdown(f'<div class="ld-issue">{esc(x)}</div>', unsafe_allow_html=True)
            with a:
                st.markdown("**What you have that they don't mention**")
                for x in M.advantages or ["Nothing yet. The rewrite can fix that."]:
                    st.markdown(f"- {x}")
            st.caption("Next: open **5 · Reviews**, or **6 · Rewrite**. The market gaps can go straight into the new draft.")

# ---------------------------------------------------------------- 5. reviews
with tab_reviews:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    else:
        st.caption("Paste your past guest reviews, one per line. Find what to feature and what to fix.")
        if st.button("Use sample reviews (fictional)"):
            ss.reviews_text = load_sample_reviews()
        text = st.text_area("Guest reviews", key="reviews_text", height=180)
        reviews = split_reviews(text)
        if st.button("Find themes", type="primary", disabled=not reviews):
            with st.spinner(f"Reading {len(reviews)} reviews..."):
                ss.insights = ai(lambda s: s.mine_reviews(L, reviews))
        I = ss.insights
        if I:
            p, c = st.columns(2, gap="large")
            with p:
                st.markdown("**What guests love**")
                for t in I.praise:
                    st.markdown(f'<div class="ld-card"><b>{esc(t.theme)}</b> · {t.count} reviews'
                                f'<div style="color:#5A6170;margin-top:4px">"{esc(t.quote)}"</div></div>',
                                unsafe_allow_html=True)
            with c:
                st.markdown("**What to fix**")
                for t in I.complaints or []:
                    st.markdown(f'<div class="ld-issue"><b>{esc(t.theme)}</b> · {t.count} reviews'
                                f'<div style="margin-top:4px">"{esc(t.quote)}"</div>'
                                f'<div style="margin-top:4px">Fix: {esc(t.fix)}</div></div>',
                                unsafe_allow_html=True)
                if not I.complaints:
                    st.markdown("No repeated complaints.")
            if I.listing_lines:
                st.markdown("**Lines you could add to your listing**")
                for x in I.listing_lines:
                    st.markdown(f"- {x}")
            st.caption("Next: open **6 · Rewrite**. What guests praise can go straight into the new draft.")

# ---------------------------------------------------------------- 6. rewrite
with tab_rewrite:
    L, D = ss.listing, ss.diagnosis
    if D is None:
        st.info("Run the diagnosis in step 2 first.")
    else:
        tone = st.radio("Tone", TONES, horizontal=True)
        fixes = chosen_fixes(fix_cards())
        D_rw = with_fixes(D, fixes)
        with st.expander(f"Applying {len(fixes)} fixes from your Fix-first list (change them in step 2)"):
            for c in fixes:
                st.markdown(f"- {c.fix}")
        a1, a2, _ = st.columns([1, 1, 2])
        if a1.button("Write new draft", type="primary"):
            with st.spinner("Writing a new draft..."):
                ss.rewrite = ai(lambda s: s.rewrite(L, D_rw, ss.extras, tone))
                ss.new_diagnosis, ss.tone, ss.personas_after = None, tone, None
        if a2.button("Compare all 3 tones"):
            with st.spinner("Writing and scoring three drafts..."):
                ss.compare = ai(lambda s: compare_tones(s, L, D_rw, ss.extras, TONES))
        if ss.compare:
            st.markdown("**Three drafts, scored.** Pick the one that sounds most like you.")
            cols = st.columns(len(ss.compare))
            for i, (c, res) in enumerate(zip(cols, ss.compare)):
                best = " · best score" if i == 0 else ""
                c.markdown(
                    f'<div class="ld-card"><div class="ld-label">{esc(res.tone)}{best}</div>'
                    f'<div class="ld-score good">{res.diagnosis.overall}</div>'
                    f'<div style="font-weight:600;margin-top:6px">{esc(res.rewrite.title)}</div></div>',
                    unsafe_allow_html=True,
                )
                if c.button("Use this draft", key=f"use_{res.tone}", use_container_width=True):
                    ss.rewrite, ss.new_diagnosis, ss.tone = res.rewrite, res.diagnosis, res.tone
                    ss.compare = None
                    st.rerun()
            st.divider()
        R = ss.rewrite
        if R:
            if ss.new_diagnosis is None:
                ss.new_diagnosis = ai(lambda s: s.diagnose(R.to_listing(L)))
            c1, c2 = st.columns([2, 1], gap="large")
            with c1:
                st.markdown(
                    f'<div class="ld-card"><div class="ld-label">Title · before and after</div>'
                    f'<div class="ld-before">{esc(L.title)}</div><div class="ld-after">{esc(R.title)}</div></div>',
                    unsafe_allow_html=True,
                )
                st.markdown("**New description**")
                st.markdown(f'<div class="ld-card">{esc(R.description).replace(chr(10), "<br>")}</div>',
                            unsafe_allow_html=True)
                st.markdown("**Amenities** " + "".join(f'<span class="ld-pill">{esc(a)}</span>' for a in R.amenities),
                            unsafe_allow_html=True)
            with c2:
                if ss.new_diagnosis:
                    nd = ss.new_diagnosis
                    st.markdown(
                        f'<div class="ld-card"><div class="ld-label">New score / 10</div>'
                        f'<div class="ld-score good">{nd.overall}</div>'
                        f'<div style="color:#5A6170">up from {D.overall}</div></div>',
                        unsafe_allow_html=True,
                    )
                st.markdown("**What changed**")
                for c in R.changes:
                    st.markdown(f"- {c}")
            st.divider()
            st.subheader("Would guests book it now?")
            if st.button("Simulate the same 3 guests on the new draft"):
                with st.spinner("Showing the new draft to three guests..."):
                    ss.personas_after = ai(lambda s: s.simulate_personas(
                        guest_view(R.to_listing(L), ss.photo_review, ss.insights, ss.market)))
            if ss.personas_after:
                if ss.personas:
                    b, a = tally(ss.personas), tally(ss.personas_after)
                    st.caption(f"Before: {b['Book']} book, {b['Scroll Past']} scroll past. "
                               f"Now: {a['Book']} book, {a['Scroll Past']} scroll past. Simulated, not a forecast.")
                show_personas(ss.personas_after)
            st.divider()
            st.subheader("Trust check")
            st.caption("The AI isn't allowed to make your listing sound better by making things up. "
                       "Every claim is checked against your house facts, confirmed photos and guest reviews.")
            complaints = [t.quote for t in ss.insights.complaints] if ss.insights else []
            ss.confirmed_claims = {k[len("confirm_"):] for k in ss if str(k).startswith("confirm_") and ss[k]}
            checks = check_rewrite(R, L, ss.confirmed_claims, ss.extras, complaints)
            icon = {SUPPORTED: "✅", CONFIRM: "🟡", "Unsupported": "⛔"}
            seen_keys = set()
            for c in checks:
                st.markdown(f"{icon[c.status]} **{esc(c.claim)}** · {c.status}<br>"
                            f"<span style='color:#5A6170'>Evidence: {esc(c.evidence)}</span>"
                            + ("" if c.status == SUPPORTED else f"<br>Safer: <i>{esc(c.safer)}</i>"),
                            unsafe_allow_html=True)
                if (c.status == CONFIRM or c.key in ss.confirmed_claims) and c.key not in seen_keys:
                    seen_keys.add(c.key)
                    st.checkbox(f"I confirm \"{c.claim}\" is accurate", key=f"confirm_{c.key}")
            if not checks:
                st.markdown("No risky claims found.")
            with st.expander("Family and accessibility clarity"):
                st.caption("Questions families and guests with limited mobility ask. Answer them in your house facts "
                           "(step 1) so the listing and guest replies can use them.")
                for item in clarity_check(L):
                    mark = "✅" if item.covered else "🟡"
                    st.markdown(f"{mark} **{esc(item.topic)}**: {esc(item.evidence)}")
            open_claims = [c for c in checks if c.status != SUPPORTED]
            if open_claims and st.button(f"Apply safer wording to {len(open_claims)} claim(s)"):
                ss.rewrite, ss.new_diagnosis = apply_safer(R, checks), None
                st.rerun()
            nd = ss.new_diagnosis
            if nd:
                st.divider()
                st.subheader("Before and after")
                cols = st.columns(4)
                for c, ch in zip(cols, score_changes(D, nd)):
                    c.metric(ch.name, f"{ch.after:g}", f"{ch.delta:+g}")
                with st.expander("See every word that changed in the description"):
                    html = " ".join(
                        f'<span class="ld-{op}">{esc(t)}</span>' for op, t in word_diff(L.description, R.description)
                    )
                    st.markdown(f'<div class="ld-card" style="line-height:1.8">{html}</div>',
                                unsafe_allow_html=True)
                report = build_report(L, D, R, nd, ss.tone or tone)
                d1, d2 = st.columns(2)
                d1.download_button("Download before and after report (.txt)", report,
                                   file_name="listing-doctor-report.txt")
                if signed_in and d2.button("Save report to my history"):
                    run(store.save_listing, L)
                    if run(store.save_report, L, D, R, nd, ss.tone or tone, report) is None:
                        st.success("Saved to your history.")
                if signed_in:
                    hist = run(store.history, L.title) or []
                    if hist:
                        st.markdown("**Score history for this listing**")
                        st.line_chart(
                            {"Before": [h["score_before"] for h in hist], "After": [h["score_after"] for h in hist]},
                            height=180,
                        )
            st.divider()
            fix = st.text_input("Need a change? Tell the AI",
                                placeholder="Keep it casual and mention the 5-minute walk to the beach")
            b1, b2 = st.columns([1, 3])
            if b1.button("Refine draft", disabled=not fix):
                with st.spinner("Updating the draft..."):
                    ss.rewrite = ai(lambda s: s.rewrite(L, D_rw, ss.extras, tone, fix)) or R
                    ss.new_diagnosis = None
                    st.rerun()
            b2.download_button("Download listing (.txt)", R.as_download_text(), file_name="listing.txt")
            st.caption("Copy into Airbnb's listing editor. Direct publishing is out of scope for the MVP.")

# ---------------------------------------------------------------- 7. guest replies
with tab_guest:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    else:
        st.caption("Draft replies come only from your listing and house facts. If the answer isn't there, "
                   "the AI says the host will follow up.")
        examples = ["Is there parking?", "How far is the beach?", "Can we bring our dog?", "Is there a hot tub?"]
        cols = st.columns(len(examples))
        asked = None
        for c, q in zip(cols, examples):
            if c.button(q, use_container_width=True):
                asked = q
        with st.form("guest", clear_on_submit=True):
            typed_q = st.text_input("Guest message", placeholder="Type a guest question")
            if st.form_submit_button("Draft reply") and typed_q:
                asked = typed_q
        if asked:
            with st.spinner("Drafting a reply..."):
                r = ai(lambda s: s.answer(L, asked))
            if r:
                r, flags = guard_reply(L, r)
                if flags:
                    ss.reply_flags[len(ss.chat)] = flags
                ss.chat.append((asked, r))
        for i in reversed(range(len(ss.chat))):
            q, r = ss.chat[i]
            with st.chat_message("user", avatar="🧳"):
                st.write(q)
            with st.chat_message("assistant", avatar="🩺"):
                st.write(r.reply)
                if r.answered_from_listing:
                    continue
                if i in ss.taught:
                    st.caption("You answered this. It's now in your house facts.")
                    continue
                for c in ss.reply_flags.get(i, []):
                    st.caption(f"Trust check: the draft promised \"{c.claim}\", which your facts don't back up, "
                               "so a holding reply was used instead.")
                st.caption("Not in your listing facts. Flagged for you to answer.")
                with st.form(f"teach_{i}"):
                    ans = st.text_input("Your answer (added to your house facts for next time)",
                                        placeholder="No hot tub, but there's an outdoor shower.")
                    if st.form_submit_button("Save answer") and ans.strip():
                        ss.listing = L.with_fact(ans)
                        ss.taught.add(i)
                        if signed_in:
                            run(store.add_fact, L.title, q, ans)
                            run(store.save_listing, ss.listing)
                        st.rerun()

# ---------------------------------------------------------------- 8. publish pack
with tab_publish:
    L = ss.listing
    if L is None:
        st.info("Load a listing in step 1 first.")
    else:
        R = ss.rewrite
        st.caption("Everything you need to update your listing and welcome guests, ready to paste and print. "
                   "Built only from what you gave; anything missing is marked for you to add.")
        if R is None:
            st.warning("No new draft yet. The pack uses your original text until you write one in step 6.")
        names = [p.name for p in L.photos]
        order = [names[i] for i in story_order(L, ss.photo_review)] if ss.photo_review else names
        fixes = [c.fix for c in chosen_fixes(fix_cards())] if ss.diagnosis else []
        complaints = [t.quote for t in ss.insights.complaints] if ss.insights else []
        open_claims = ([c.claim for c in check_rewrite(R, L, ss.confirmed_claims, ss.extras, complaints)
                        if c.status != SUPPORTED] if R else [])
        bank = reply_bank(L, ss.chat, DemoService().answer)
        if open_claims:
            st.warning(f"{len(open_claims)} claim(s) still need your confirmation in step 6: " + ", ".join(open_claims))
        st.markdown("**Title**")
        st.code(R.title if R else L.title, language=None)
        st.markdown("**Description**")
        st.code(R.description if R else L.description, language=None, wrap_lines=True)
        st.markdown("**Amenities**")
        st.code(", ".join(R.amenities if R else L.amenities), language=None, wrap_lines=True)
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown("**Photo order** (first is your cover)")
            for k, n in enumerate(order):
                st.checkbox(f"{k + 1}. {n}", key=f"pub_photo_{k}")
            st.markdown("**Top fixes**")
            for k, f in enumerate(fixes[:3]):
                st.checkbox(f, key=f"pub_fix_{k}")
            if not fixes:
                st.caption("Run Diagnose in step 2 to choose fixes.")
        with c2:
            with st.expander(f"Guest reply bank ({len(bank)})", expanded=True):
                for q, a in bank:
                    st.markdown(f"**{esc(q)}**  \n{esc(a)}")
        manual = house_manual(L)
        with st.expander("Printable house manual"):
            st.text(manual)
        pack = publish_pack(L, R, order, fixes, bank, open_claims)
        d1, d2 = st.columns(2)
        d1.download_button("Download publish pack (.txt)", pack, file_name="publish-pack.txt", type="primary")
        d2.download_button("Download house manual (.txt)", manual, file_name="house-manual.txt")
        try:
            p1, p2 = st.columns(2)
            p1.download_button("Download publish pack (.pdf)", text_to_pdf("Listing Doctor publish pack", pack),
                               file_name="publish-pack.pdf", mime="application/pdf")
            p2.download_button("Download house manual (.pdf)", text_to_pdf(f"House manual: {L.title}", manual),
                               file_name="house-manual.pdf", mime="application/pdf")
        except Exception as e:  # PDF is a convenience; the text downloads above always work
            st.caption(f"PDF export isn't available right now ({e}). Use the text downloads.")

        st.divider()
        st.subheader("Keep it fresh")
        st.caption("Seasonal versions of your title and opening line, built only from your facts, and a simple "
                   "A/B test you track by hand in Airbnb's own stats.")
        if st.button("Write seasonal versions"):
            with st.spinner("Writing summer, fall and off-season versions..."):
                ss.seasonal = ai(lambda s: s.seasonal_refresh(L))
        if ss.seasonal:
            cols = st.columns(len(ss.seasonal.variants))
            for c, v in zip(cols, ss.seasonal.variants):
                flags = [x for x in check_claims(f"{v.title}. {v.opening}", L, ss.confirmed_claims, ss.extras)
                         if x.status != SUPPORTED]
                c.markdown(f'<div class="ld-card"><b>{esc(v.season)}</b>'
                           f'<div style="font-weight:600;margin-top:6px">{esc(v.title)}</div>'
                           f'<div style="margin-top:4px">{esc(v.opening)}</div></div>', unsafe_allow_html=True)
                for x in flags:
                    c.caption(f"Trust check: \"{x.claim}\" is {x.status.lower()}.")
        options = {}
        if ss.seasonal:
            for v in ss.seasonal.variants:
                options[f"{v.season} version"] = (v.title, v.opening)
        for res in ss.compare or []:
            options[f"{res.tone} draft"] = (res.rewrite.title, res.rewrite.description.split("\n")[0])
        cur_title = R.title if R else L.title
        cur_open = (R.description if R else L.description).split("\n")[0]
        st.markdown("**A/B test plan**")
        if not options:
            st.caption("Write seasonal versions above, or compare tones in step 6, to get a variant B.")
        else:
            pick = st.selectbox("Variant B", list(options))
            plan = plan_ab(cur_title, cur_open, *options[pick], pick.lower())
            st.text(plan.as_text())
            st.download_button("Download A/B test plan (.txt)", plan.as_text(), file_name="ab-test-plan.txt")
            with st.form("ab_result"):
                st.caption("After both 14-day periods, enter your numbers from Airbnb's stats.")
                a1, a2, b1, b2 = st.columns(4)
                av = a1.number_input("A views", min_value=0, step=1)
                ab = a2.number_input("A bookings", min_value=0, step=1)
                bv = b1.number_input("B views", min_value=0, step=1)
                bb = b2.number_input("B bookings", min_value=0, step=1)
                if st.form_submit_button("Compare A and B"):
                    st.info(ab_result(int(av), int(ab), int(bv), int(bb)))
