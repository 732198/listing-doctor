"""Listing Doctor: Streamlit UI.

Run:  streamlit run app.py
Set GEMINI_API_KEY (env var or .streamlit/secrets.toml) for live AI.
Without a key the app runs in sample mode (rules and saved results, no AI).

Flow: Start -> Checkup -> Evidence (optional) -> Makeover -> Publish.
Only the current step's code runs, and AI calls happen only when the host clicks.
"""
import os
import re
from html import escape as esc
from pathlib import Path

import streamlit as st

from core.ai import SAMPLE_PHOTO_NOTES, TONES, AIErrorKind, DemoService, classify, get_service, key_fingerprint, \
    with_fallback
from core.fixfirst import build_cards, with_fixes
from core.impact import booking_impact
from core.importer import extract_listing
from core.market import load_sample_competitors, parse_competitor
from core.models import Listing, Photo, load_sample
from core.personas import guest_view, tally
from core.photos import missing_shots, retakes, shot_list_text, story_order
from core.publish import house_manual, pre_arrival_message, publish_pack, reply_bank
from core.readiness import answer_readiness
from ui_guestbot import render_ask_airbnb_ai
from core.report import build_report, score_changes, word_diff
from core.reviews import load_sample_reviews, split_reviews
from core.searchcard import search_card, title_issues
from core.store import get_store
from core.pdf import text_to_pdf
from core.trust import CONFIRM, SUPPORTED, check_claims, clarity_check, guard_reply, trusted_rewrite
from core.variants import ab_result, plan_ab

ASSETS = Path(__file__).resolve().parent / "assets"
VALUE_PROP = ("Find the three fixes that win bookings, and keep every word true before guests, "
              "or Airbnb's AI, read it.")
STEPS = ["Checkup", "Evidence", "Makeover", "Publish"]  # step numbers 1..4; 0 is the landing page

st.set_page_config(page_title="Listing Doctor", page_icon="🩺", layout="wide")

# ---------------------------------------------------------------- design tokens
st.markdown(
    """
    <style>
    :root{
      --ld-brand:#B5452F; --ld-brand-hover:#9A3A27; --ld-brand-tint:#FBEAE5;
      --ld-ink:#1B2A4A; --ld-bg:#F7F3EC; --ld-bg-2:#EFE8DC; --ld-surface:#FFFFFF; --ld-line:#E6DED0;
      --ld-muted:#5A6170; --ld-faint:#6B7180;
      --ld-good:#2F7A55; --ld-good-tint:#E3F2EA;
      --ld-warn:#8A5A12; --ld-warn-tint:#FFF4E0;
      --ld-bad:#B5452F;  --ld-bad-tint:#FBEAE5;
      --ld-display:48px; --ld-h2:22px; --ld-small:14px;
      --ld-radius:12px; --ld-radius-sm:8px; --ld-radius-pill:999px;
      --ld-shadow:0 1px 2px rgba(27,42,74,.06), 0 4px 12px rgba(27,42,74,.06);
    }
    .block-container{padding-top:1.5rem; max-width:1100px;}
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p{color:var(--ld-muted) !important;}
    [data-testid="stCode"] pre, [data-testid="stCode"] code{
      font-family:"Source Sans 3","Source Sans Pro",system-ui,sans-serif !important; font-size:15px; line-height:1.55;}
    .ld-eyebrow{font-size:12px; letter-spacing:1.5px; text-transform:uppercase; color:var(--ld-brand); font-weight:700;}
    .ld-display{font-size:var(--ld-display); line-height:1.08; font-weight:700; color:var(--ld-ink); margin:6px 0 12px;}
    .ld-lead{font-size:19px; color:var(--ld-ink); line-height:1.5;}
    .ld-small{font-size:var(--ld-small); color:var(--ld-muted);}
    .ld-h2{font-size:var(--ld-h2); font-weight:700; color:var(--ld-ink); margin:18px 0 4px;}
    .ld-card{background:var(--ld-surface); border:1px solid var(--ld-line); border-radius:var(--ld-radius);
      padding:16px 20px; margin-bottom:12px; box-shadow:var(--ld-shadow); color:var(--ld-ink);}
    .ld-band{background:var(--ld-bg-2); border-radius:var(--ld-radius); padding:10px 16px; display:flex;
      flex-wrap:wrap; gap:8px 16px; align-items:center; justify-content:space-between;}
    .ld-band .ld-name{font-weight:700; color:var(--ld-ink); min-width:0; overflow:hidden; text-overflow:ellipsis;}
    .ld-band .ld-right{display:flex; gap:8px; align-items:center; flex-wrap:wrap;}
    .ld-pill{display:inline-block; max-width:100%; white-space:normal; overflow-wrap:anywhere; border-radius:var(--ld-radius-pill); padding:3px 12px; margin:2px 6px 2px 0;
      font-size:14px; font-weight:600; background:var(--ld-bg-2); color:var(--ld-ink); white-space:nowrap;}
    .ld-pill.good{background:var(--ld-good-tint); color:var(--ld-good);}
    .ld-pill.warn{background:var(--ld-warn-tint); color:var(--ld-warn);}
    .ld-pill.bad{background:var(--ld-bad-tint); color:var(--ld-bad);}
    .ld-pill.wrap{white-space:normal; display:inline-block; margin:4px 6px 4px 0; line-height:1.35;}
    .ld-pill .dot{display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; background:currentColor;}
    .ld-callout{border-left:4px solid var(--ld-ink); background:var(--ld-bg-2); color:var(--ld-ink);
      padding:12px 16px; border-radius:var(--ld-radius-sm); margin:8px 0 12px;}
    .ld-callout.good{border-color:var(--ld-good); background:var(--ld-good-tint);}
    .ld-callout.warn{border-color:var(--ld-warn); background:var(--ld-warn-tint);}
    .ld-callout.bad{border-color:var(--ld-bad); background:var(--ld-bad-tint);}
    .ld-ring{width:112px; height:112px; border-radius:50%; display:grid; place-items:center; flex:none;}
    .ld-ring-in{width:92px; height:92px; border-radius:50%; background:var(--ld-surface); display:flex;
      flex-direction:column; align-items:center; justify-content:center; line-height:1.1;}
    .ld-ring-in b{font-size:34px; color:var(--ld-ink);}
    .ld-ring-in span{font-size:12px; font-weight:700; color:var(--ld-muted); text-align:center;}
    .ld-scorerow{display:flex; gap:18px; align-items:center; flex-wrap:wrap;}
    .ld-before{color:var(--ld-muted); text-decoration:line-through;}
    .ld-removed{color:var(--ld-bad); text-decoration:line-through; background:var(--ld-bad-tint);}
    .ld-added{color:#1F5E40; background:var(--ld-good-tint); font-weight:600; text-decoration:underline;}
    .ld-search{background:var(--ld-surface); border:1px solid var(--ld-line); border-radius:var(--ld-radius);
      overflow:hidden; max-width:360px; box-shadow:var(--ld-shadow);}
    .ld-search .t{font-weight:700; color:var(--ld-ink); font-size:16px;}
    .ld-search .s{color:var(--ld-muted); font-size:14px;}
    .ld-guest{background:var(--ld-surface); border:1px solid var(--ld-line); border-radius:var(--ld-radius);
      padding:12px 14px; margin-bottom:10px; height:100%;}
    .ld-guest .who{font-size:14px; color:var(--ld-muted); font-weight:600;}
    .ld-step{background:var(--ld-surface); border:1px solid var(--ld-line); border-radius:var(--ld-radius);
      padding:12px 14px; height:100%;}
    .ld-step b{color:var(--ld-brand);}
    .ld-side{font-size:14px; color:var(--ld-muted); margin-top:-8px;}
    @media (max-width:640px){
      .block-container{padding:1rem .75rem;}
      :root{--ld-display:34px;}
      .ld-lead{font-size:17px;}
      .ld-search{max-width:none;}
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------- state
ss = st.session_state
RESULT_DEFAULTS = {
    "listing": None, "diagnosis": None, "extras": [], "readiness": None, "title_problems": [],
    "personas": None, "photo_review": None, "market": None, "insights": None,
    "drafts": {}, "tone": None, "raw_rewrite": None, "rewrite": None, "checks": [], "new_diagnosis": None,
    "personas_after": None, "draft_sig": None, "confirmed_claims": set(), "confirmed_labels": {},
    "chat": [], "taught": set(), "reply_flags": {}, "seasonal": None, "seasonal_src": None,
}
for k, v in {**RESULT_DEFAULTS, "step": 0, "nav_nonce": 0, "show_form": False, "store": None,
             "fell_back": False, "fallback": None, "saved_listings": None}.items():
    ss.setdefault(k, v)


def reset_results():
    for k, v in RESULT_DEFAULTS.items():
        if k != "listing":
            ss[k] = type(v)() if isinstance(v, (list, dict, set)) else v
    for k in [k for k in ss if str(k).startswith(("fix_", "extras_pills", "comp_", "reviews_text"))]:
        del ss[k]


def start_over():
    ss.listing = None
    reset_results()
    ss.step, ss.show_form = 0, False
    for k in [k for k in ss if str(k).startswith(("own_", "import_"))]:
        del ss[k]


def secret(name: str) -> str:
    try:
        return os.getenv(name) or st.secrets.get(name, "")
    except Exception:
        return os.getenv(name, "")


if ss.store is None:
    ss.store = get_store(secret("SUPABASE_URL"), secret("SUPABASE_KEY")) or False
store = ss.store or None
signed_in = bool(store and store.user)


def callout(kind, title, body=""):
    st.markdown(f'<div class="ld-callout {kind}"><b>{esc(title)}</b>'
                + (f'<div style="margin-top:2px">{esc(body)}</div>' if body else "") + "</div>",
                unsafe_allow_html=True)


def small(text):
    st.markdown(f'<div class="ld-small">{esc(text)}</div>', unsafe_allow_html=True)


def plural(n, word, many=None):
    return f"{n} {word if n == 1 else (many or word + 's')}"


@st.dialog("Start over?")
def confirm_start_over():
    st.write("Your current checkup and draft will be cleared.")
    a, b = st.columns(2)
    if a.button("Cancel", width="stretch"):
        st.rerun()
    if b.button("Start over", type="primary", width="stretch", key="confirm_start_over"):
        start_over()
        st.rerun()


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 🩺 Listing Doctor")
    st.markdown('<div class="ld-side">For independent hosts</div>', unsafe_allow_html=True)
    st.write("")
    if store is not None:
        if signed_in:
            st.markdown(f"Signed in as **{esc(store.email)}**")
            if st.button("Sign out", width="stretch"):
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
                            st.write(store.sign_up(email, pw))
                            if store.user:
                                st.rerun()
                    except Exception as e:
                        st.markdown("That email and password didn't match. Try again or create an account.")
                        st.caption(f"Details: {classify(e).details}")
    if ss.listing is not None and st.button("Start over", width="stretch"):
        confirm_start_over()

    st.divider()
    key = secret("GEMINI_API_KEY")
    with st.expander("Settings", expanded=False):
        typed = st.text_input("Gemini API key", type="password", value="", placeholder="Uses the saved key if empty")
        key = typed or key
        force_demo = st.toggle("Sample mode (no AI)", value=not bool(key),
                               help="Results come from built-in rules and saved sample results, not live AI.")
        service = get_service(key, force_demo=force_demo)
        if service.is_demo:
            st.markdown("**AI:** Sample mode. Results come from built-in rules, not live AI.")
        else:
            # The connection check is on demand: an automatic check on every page load blocked the
            # first render while Gemini was slow (up to the 90 s deadline) and spent one of the free
            # tier's 20 daily requests per visitor. Real failures still show through the fallback.
            health_id = key_fingerprint(key)
            if ss.get("ai_health_id") != health_id:
                ss.ai_health, ss.ai_health_error = None, None
            if st.button("Check connection", width="stretch"):
                with st.spinner("Checking Gemini..."):
                    try:
                        ss.ai_health = service.ping()
                    except Exception as e:  # services without ping(), or anything unexpected
                        ss.ai_health = None
                        ss.ai_health_error = classify(e, secrets=(key,))
                ss.ai_health_id = health_id
            health = ss.get("ai_health")
            err = health.error if health is not None and not health.ok else ss.get("ai_health_error")
            if health is not None and health.ok:
                st.success(f"**Live AI: connected** ({health.model})")
            elif err is not None:
                st.error(f"**Live AI problem.** {err.status_line}. Results will come from sample mode.")
                st.caption(f"Details: {err.details}")
            else:
                st.markdown("**AI:** Live AI key found. Not checked yet; uses one AI request.")
        if ss.fallback:
            st.markdown(f"**Last fallback:** {esc(ss.fallback['message'])}")
            st.caption(f"Details: {ss.fallback['details']}")


def live_problem() -> bool:
    if service.is_demo:
        return False
    h = ss.get("ai_health")
    if h is not None:
        return not h.ok
    return ss.get("ai_health_error") is not None  # unchecked counts as fine until a real call fails


def ai_mode():
    """(label, tone, tooltip) for the header badge. A fallback sticks for the rest of the session."""
    if service.is_demo:
        return "Sample mode", "warn", "Results come from built-in rules, not live AI."
    if ss.fell_back or live_problem():
        why = (ss.fallback or {}).get("message") or "Live AI isn't connected. See Settings in the sidebar."
        return "Live AI, fell back to sample", "bad", why
    return "Live AI", "good", f"Gemini ({getattr(service, 'model', '')})"


# ---------------------------------------------------------------- AI helpers
def ai(task):
    """Run an AI task; if Gemini is unavailable, fall back to sample mode and remember that for the session."""
    try:
        result, err = with_fallback(service, task)
    except Exception as e:
        info = classify(e, secrets=(key,))
        callout("bad", "That didn't work. Try again in a minute.", info.message)
        st.caption(f"Details: {info.details}")
        return None
    if err is not None:
        info = classify(err, secrets=(key,))
        ss.fell_back = True
        ss.fallback = {"message": info.message, "details": info.details}
        st.toast(f"Live AI unavailable: {info.message} Showing sample results; your work is kept.")
        if info.kind in (AIErrorKind.BAD_KEY, AIErrorKind.MODEL_NOT_FOUND):
            ss.ai_health, ss.ai_health_error = None, classify(err, secrets=(key,))  # show it in Settings
    return result


def run(fn, *args, **kwargs):
    """Call a backend helper (AI or saved-work storage) and show a friendly error instead of a stack trace."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # network, quota, bad key, schema errors
        info = classify(e, secrets=(key,))
        msg = "That didn't work." if info.kind is AIErrorKind.UNKNOWN else info.message
        callout("bad", msg, "Try again, or switch on Sample mode in Settings.")
        st.caption(f"Details: {info.details}")
        return None


def go(n: int):
    ss.step = n
    ss.nav_nonce += 1
    ss.scroll_top = True
    st.rerun()


def scroll_to_top():
    if ss.pop("scroll_top", False):
        st.html("<script>(document.querySelector('[data-testid=\"stMain\"]')||document.scrollingElement)"
                ".scrollTo({top:0});window.scrollTo(0,0);</script>", unsafe_allow_javascript=True)


# ---------------------------------------------------------------- derived (rules only, no AI)
def fix_cards():
    if ss.diagnosis is None:
        return []
    return build_cards(ss.listing, ss.diagnosis, ss.extras, ss.photo_review, ss.market, ss.insights,
                       readiness=ss.readiness, title_problems=ss.title_problems,
                       asked_questions=[q for q, r in ss.chat if not r.answered_from_listing])


def chosen_fixes(cards):
    """Cards the host ticked; the top 3 start ticked."""
    return [c for k, c in enumerate(cards) if ss.get(f"fix_{c.key}", k < 3)]


def complaints():
    return [t.quote for t in ss.insights.complaints] if ss.insights else []


def draft_sig(cards):
    return (tuple(c.key for c in chosen_fixes(cards)), tuple(ss.extras),
            ss.photo_review is not None, ss.market is not None, ss.insights is not None)


def photo_order():
    L = ss.listing
    return story_order(L, ss.photo_review) if (ss.photo_review and L.photos) else None


def photo_label(i: int) -> str:
    """Human label for a photo, never a file name."""
    p = ss.listing.photos[i]
    n = ss.photo_review.note(i) if ss.photo_review else None
    if n and n.caption:
        return n.caption
    if p.name in SAMPLE_PHOTO_NOTES:
        return SAMPLE_PHOTO_NOTES[p.name][1]
    words = re.sub(r"^\d+[_\- ]*", "", Path(p.name).stem).replace("_", " ").replace("-", " ").strip()
    return words.capitalize() or f"Photo {i + 1}"


def score_word(x: float) -> tuple[str, str]:
    if x >= 8:
        return "Strong", "good"
    if x >= 6:
        return "Getting there", "warn"
    return "Needs work", "bad"


def ring(value: float) -> str:
    word, tone = score_word(value)
    return (f'<div class="ld-ring" role="img" aria-label="Score {value} out of 10: {word}" '
            f'style="background:conic-gradient(var(--ld-{tone}) {value * 10:.0f}%, var(--ld-line) 0)">'
            f'<div class="ld-ring-in"><b>{value:g}</b><span>{word}</span></div></div>')


VERDICT = {"Book": ("✓ Book", "good"), "Maybe": ("~ Maybe", "warn"), "Scroll Past": ("✕ Scroll past", "bad")}


def verdict_pill(v: str) -> str:
    text, tone = VERDICT.get(v, (v, ""))
    return f'<span class="ld-pill {tone}">{esc(text)}</span>'


def safe_words(c) -> str:
    """The guest-facing wording a softened claim became (without the note to the host)."""
    return c.safer.split(" (")[0]


def severity_tone(sev: str) -> str:
    s = str(sev).lower()
    if s in ("high", "error", "bad", "block", "blocker", "critical"):
        return "bad"
    if s in ("medium", "warn", "warning", "moderate"):
        return "warn"
    return ""


# ---------------------------------------------------------------- actions (the only places AI runs)
def run_checkup(L: Listing, status):
    ss.listing = L
    reset_results()
    status.update(label="Scoring your title and description...")
    D = ai(lambda s: s.diagnose(L))
    if D is None:
        return False
    ss.diagnosis, ss.extras = D, list(D.photo_extras)
    ss.title_problems = title_issues(L)
    status.update(label="Asking what Airbnb's AI could tell guests...")
    ss.readiness = ai(lambda s: answer_readiness(s, L))
    status.update(label="Showing your listing to 3 guests...")
    ss.personas = ai(lambda s: s.simulate_personas(guest_view(L, ss.photo_review, ss.insights, ss.market)))
    status.update(label="Checkup ready", state="complete")
    return True


def finish_draft(tone: str, raw):
    """Fact-check the raw draft, score the clean version and show it to the same guests."""
    L = ss.listing
    clean, checks = trusted_rewrite(raw, L, frozenset(ss.confirmed_claims), tuple(ss.extras), tuple(complaints()))
    new_L = clean.to_listing(L)
    nd = ai(lambda s: s.diagnose(new_L))
    after = ai(lambda s: s.simulate_personas(guest_view(new_L, ss.photo_review, ss.insights, ss.market)))
    ss.drafts[tone] = {"raw": raw, "confirmed": frozenset(ss.confirmed_claims), "clean": clean,
                       "checks": checks, "nd": nd, "after": after}
    use_draft(tone)


def use_draft(tone: str):
    d = ss.drafts[tone]
    ss.tone, ss.raw_rewrite, ss.rewrite, ss.checks = tone, d["raw"], d["clean"], d["checks"]
    ss.new_diagnosis, ss.personas_after = d["nd"], d["after"]


def make_draft(tone: str, instruction: str = "", fresh: bool = False):
    L, cards = ss.listing, fix_cards()
    cached = ss.drafts.get(tone)
    if cached and not fresh and not instruction:
        if cached["confirmed"] == frozenset(ss.confirmed_claims):
            use_draft(tone)
        else:
            finish_draft(tone, cached["raw"])
        return
    D_rw = with_fixes(ss.diagnosis, chosen_fixes(cards))
    raw = ai(lambda s: s.rewrite(L, D_rw, ss.extras, tone, instruction) if instruction
             else s.rewrite(L, D_rw, ss.extras, tone))
    if raw is None:
        return
    finish_draft(tone, raw)
    ss.draft_sig = draft_sig(cards)


def run_makeover(fresh=False):
    with st.status("Writing your new listing...", expanded=False) as status:
        if fresh:
            ss.drafts = {}
        status.update(label="Writing, fact-checking and re-scoring your listing...")
        make_draft(ss.tone or TONES[0], fresh=fresh)
        status.update(label="New listing ready", state="complete")
    return ss.rewrite is not None


# ---------------------------------------------------------------- header + footer
def render_header():
    L, D = ss.listing, ss.diagnosis
    name = L.title if len(L.title) <= 40 else L.title[:39] + "…"
    chips = ""
    if D:
        w, tone = score_word(D.overall)
        chips += f'<span class="ld-pill {tone}" title="Before: {w}">{D.overall:g}</span>'
    if ss.new_diagnosis:
        w, tone = score_word(ss.new_diagnosis.overall)
        chips += f'<span class="ld-small" aria-hidden="true">→</span>' \
                 f'<span class="ld-pill {tone}" title="After: {w}">{ss.new_diagnosis.overall:g}</span>'
    label, tone, tip = ai_mode()
    chips += f'<span class="ld-pill {tone}" title="{esc(tip)}"><span class="dot"></span>{esc(label)}</span>'
    st.markdown(f'<div class="ld-band"><span class="ld-name">🩺 Listing Doctor · {esc(name)}</span>'
                f'<span class="ld-right">{chips}</span></div>', unsafe_allow_html=True)

    unlocked = {1: True, 2: D is not None, 3: D is not None, 4: ss.rewrite is not None}
    done = {1: D is not None, 2: any((ss.photo_review, ss.market, ss.insights)), 3: ss.rewrite is not None,
            4: False}

    def fmt(s):
        n = STEPS.index(s) + 1
        return f"✓ {s}" if done[n] and n != ss.step else s if unlocked[n] else f"🔒 {s}"

    picked = st.segmented_control("Step", STEPS, default=STEPS[ss.step - 1], format_func=fmt, required=True,
                                  key=f"nav_{ss.nav_nonce}", label_visibility="collapsed")
    if picked and picked != STEPS[ss.step - 1]:
        n = STEPS.index(picked) + 1
        if unlocked[n]:
            go(n)
        st.toast("Write your new listing first." if n == 4 else "Finish your checkup first.")
        ss.nav_nonce += 1
        st.rerun()

    if ss.fell_back and ss.fallback and not service.is_demo:
        st.markdown(f'<div class="ld-callout bad"><b>Live AI unavailable.</b> {esc(ss.fallback["message"])} '
                    f"You're seeing sample results; your work is kept.</div>", unsafe_allow_html=True)
        with st.expander("Details"):
            st.code(ss.fallback["details"], language=None)


def footer(back_to=None, back_label="← Back"):
    """Back on the left, the screen's one primary action on the right. Returns the right column."""
    st.write("")
    a, b = st.columns([1, 1], vertical_alignment="center")
    if back_to is not None and a.button(back_label, key=f"back_{ss.step}"):
        if back_to == 0:
            ss.show_form = False
        go(back_to)
    return b


# ---------------------------------------------------------------- 0. landing
OWN_FIELDS = ("own_title", "own_location", "own_desc", "own_amen", "own_facts")


def render_page_import():
    """'Paste your whole listing page': extract a draft that pre-fills the form below (runs on click only)."""
    with st.container(border=True):
        st.markdown("**Fastest: paste your whole listing page**")
        small("Open your listing on Airbnb, Vrbo or your own site. Press Cmd+A, then Cmd+C (Ctrl on Windows), "
              "and paste it here. We pick out your title, description, amenities and house rules, and skip "
              "reviews, prices and menus. Nothing is fetched from the web.")
        raw = st.text_area("Your whole listing page", key="import_raw", height=180,
                           placeholder="Paste everything you copied from your listing page...",
                           label_visibility="collapsed")
        if st.button("Extract my listing", type="primary", key="import_go"):
            if not raw.strip():
                callout("warn", "Paste your listing page first.")
            else:
                with st.spinner("Reading your listing page..."):
                    got = ai(lambda s: extract_listing(s, raw))
                if got is not None:
                    ss.import_result = got
                    values = (got.title, got.location, got.description, got.amenities_csv(), got.house_facts)
                    for k, v in zip(OWN_FIELDS, values):
                        if v:  # never wipe what the host already typed with an empty value
                            ss[k] = v
        got = ss.get("import_result")
        if got is not None:
            if got.is_empty:
                callout("warn", "We couldn't find a listing in that paste.",
                        "Copy the whole page from your listing (not the search results) and try again, "
                        "or fill in the form below.")
            else:
                callout("good" if not got.notes else "warn", got.summary(),
                        "Check the form below, fix anything that's off, then press Check this listing.")
                for note in got.notes:
                    small(f"• {note}")
        small("Photos don't come across in a paste. Upload them in the form below.")


def render_landing():
    hero = ASSETS / "hero-before-after.png"
    left, right = (st.columns([6, 5], gap="large", vertical_alignment="center") if hero.exists()
                   else (st.container(), None))
    with left:
        st.markdown('<div class="ld-eyebrow">Listing Doctor · for independent hosts</div>'
                    '<div class="ld-display">Get more bookings from the listing you already have.</div>'
                    f'<div class="ld-lead">{esc(VALUE_PROP)}</div>', unsafe_allow_html=True)
        small("In about 10 minutes: your score, the 3 fixes that matter, a rewrite that only says what's true, "
              "and a pack to paste into Airbnb.")
        st.write("")
        if st.button("See Maria's makeover →", type="primary", width="stretch"):
            with st.status("Checking Maria's Newport listing...", expanded=False) as status:
                ok = run_checkup(load_sample(), status)
            if ok:
                go(1)
        if st.button("Use my own listing", width="stretch"):
            ss.show_form = True
            st.rerun()
    if right is not None:
        right.image(str(hero), width="stretch",
                    alt="Before and after: a dull listing card becomes a bright one guests book")

    if signed_in:
        if ss.saved_listings is None:
            ss.saved_listings = run(store.my_listings) or []
        if ss.saved_listings:
            st.markdown('<div class="ld-h2">Your saved listings</div>', unsafe_allow_html=True)
            pick = st.selectbox("Saved listing", [x.title for x in ss.saved_listings])
            if st.button("Check this saved listing"):
                with st.status("Checking your listing...", expanded=False) as status:
                    ok = run_checkup(next(x for x in ss.saved_listings if x.title == pick), status)
                if ok:
                    go(1)

    if ss.show_form:
        st.markdown('<div class="ld-h2">Check my own listing</div>', unsafe_allow_html=True)
        render_page_import()
        st.markdown('<div class="ld-h2">Your listing</div>', unsafe_allow_html=True)
        small("Check and edit before you continue. Or fill it in yourself from your Airbnb listing editor. "
              "Nothing is published for you.")
        with st.form("paste"):
            title = st.text_input("Title", key="own_title")
            location = st.text_input("Location", placeholder="Newport, Rhode Island", key="own_location")
            desc = st.text_area("Description", height=160, key="own_desc")
            amen = st.text_input("Amenities (comma separated)", placeholder="Wifi, Kitchen, Free parking",
                                 key="own_amen")
            facts = st.text_area("House facts (used to check claims and answer guests)", height=100,
                                 placeholder="Parking, check-in steps, beds, pets, distances...", key="own_facts")
            files = st.file_uploader("Photos (4–10 photos, your best one first)", type=["jpg", "jpeg", "png"],
                                     accept_multiple_files=True)
            submitted = st.form_submit_button("Check this listing", type="primary")
        if submitted:
            if not title or not desc:
                callout("warn", "Add at least a title and a description.")
            else:
                L = Listing.from_form(title, desc, location, amen, facts,
                                      [Photo(f.name, f.getvalue(), f.type or "image/jpeg") for f in files or []])
                for issue in L.length_issues():
                    callout("warn", "Heads up", issue)
                with st.status("Checking your listing...", expanded=False) as status:
                    ok = run_checkup(L, status)
                if ok:
                    go(1)

    st.write("")
    cols = st.columns(4)
    for c, (n, name, what) in zip(cols, [
        (1, "Checkup", "Your score, the 3 fixes that matter, and what guests and Airbnb's AI see."),
        (2, "Evidence", "Optional: photos, past reviews and nearby listings sharpen the fixes."),
        (3, "Makeover", "A new title and description, fact-checked against your house facts."),
        (4, "Publish", "Copy-ready text, photo order, a pre-arrival message and a house manual."),
    ]):
        c.markdown(f'<div class="ld-step"><b>{n} · {name}</b><div class="ld-small">{what}</div></div>',
                   unsafe_allow_html=True)
    st.write("")
    small("Nothing is published for you. Sign-in is optional.")


# ---------------------------------------------------------------- 1. checkup
def render_search_card(L: Listing, card, caption="How guests see it in search"):
    st.markdown(f'<div class="ld-eyebrow">{esc(caption)}</div>', unsafe_allow_html=True)
    with st.container():
        if L.photos:
            i = card.cover_index if 0 <= (card.cover_index or 0) < len(L.photos) else 0
            st.image(L.photos[i].data, width=360, caption=photo_label(i))
        st.markdown(f'<div class="ld-search"><div style="padding:10px 14px">'
                    f'<div class="t">{esc(card.display_title)}</div>'
                    f'<div class="s">{esc(card.subtitle)}</div>'
                    f'<div style="margin-top:6px;color:var(--ld-ink);font-size:14px">{esc(card.first_lines)}</div>'
                    f'</div></div>', unsafe_allow_html=True)


def render_guests(panel, title=None):
    if title:
        st.markdown(f'<div class="ld-h2">{esc(title)}</div>', unsafe_allow_html=True)
    cols = st.columns(len(panel.reactions))
    for c, r in zip(cols, panel.reactions):
        line = r.blocker or r.reason_to_book
        c.markdown(f'<div class="ld-guest" title="Reacted to: {esc(r.trigger)}"><div class="who">{esc(r.persona)}</div>'
                   f'{verdict_pill(r.verdict)}<div style="margin-top:6px">{esc(line)}</div>'
                   f'<div class="ld-small" style="margin-top:6px"><i>“{esc(r.first_question)}”</i></div></div>',
                   unsafe_allow_html=True)


def render_clarity(L: Listing):
    """Family and accessibility questions the host's facts already answer (rules only, no AI)."""
    items = clarity_check(L)
    gaps = [x for x in items if not x.covered]
    st.markdown(f'<div class="ld-h2">Families and guests with limited mobility</div>'
                f'<div><span class="ld-pill {"good" if not gaps else "warn"}">'
                f'{len(items) - len(gaps)}/{len(items)} covered in your house facts</span></div>',
                unsafe_allow_html=True)
    for x in gaps:
        st.markdown(f'<div class="ld-card" style="padding:10px 14px"><b>? {esc(x.topic)}</b>'
                    f'<div class="ld-small">{esc(x.prompt)}</div></div>', unsafe_allow_html=True)
    covered = [x for x in items if x.covered]
    if covered:
        with st.expander(f"{plural(len(covered), 'topic')} your facts already cover"):
            for x in covered:
                st.markdown(f"**✓ {esc(x.topic)}**  \n{esc(x.evidence)}")
    if gaps:
        small("Add the answers to your house facts so the listing and guest replies can use them.")


def render_checkup():
    L, D = ss.listing, ss.diagnosis
    if D is None:
        callout("neutral", "Your checkup hasn't run yet", "It scores your listing and shows what guests see.")
        if st.button("Run my checkup", type="primary"):
            with st.status("Checking your listing...", expanded=False) as status:
                run_checkup(L, status)
            st.rerun()
        return

    word, _ = score_word(D.overall)
    left, right = st.columns([7, 5], gap="large")
    with left:
        st.markdown(f'<div class="ld-card"><div class="ld-scorerow">{ring(D.overall)}<div>'
                    f'<div class="ld-h2" style="margin-top:0">Your listing scores {D.overall:g} / 10: {word}</div>'
                    f'<div>Title {D.scores.title:g} · Description {D.scores.description:g} · '
                    f'Amenities {D.scores.amenities:g}</div>'
                    f'<div class="ld-small">Listings that book well score 8 or more.</div></div></div></div>',
                    unsafe_allow_html=True)
        render_clarity(L)
    with right:
        render_search_card(L, search_card(L))
        problems = ss.title_problems or []
        if problems:
            st.markdown("".join(f'<span class="ld-pill wrap {severity_tone(p.severity)}">'
                                f'{"✕" if severity_tone(p.severity) == "bad" else "!"} {esc(p.message)}</span>'
                                for p in problems), unsafe_allow_html=True)
        else:
            st.markdown('<span class="ld-pill good">✓ Title follows Airbnb\'s title rules</span>',
                        unsafe_allow_html=True)

    render_ask_airbnb_ai(L, service, ai, rewrite_listing=ss.rewrite.to_listing(L) if ss.rewrite else None)

    if ss.personas:
        render_guests(ss.personas, "Why guests scroll past")
        t = tally(ss.personas)
        small(f"Three typical guests see only what search shows: your cover photo, title and first two lines. "
              f"{t['Book']} of {len(ss.personas.reactions)} would book today.")

    st.markdown('<div class="ld-h2">Fix these 3 first</div>', unsafe_allow_html=True)
    small("Ranked by how much each one should help. Tick the ones you want in your new listing.")
    if D.photo_extras:
        picked = st.pills("Seen in your photos but not listed. Untick anything that isn't really there.",
                          D.photo_extras, selection_mode="multi", default=list(ss.extras), key="extras_pills",
                          persist_state="session")
        ss.extras = [e for e in D.photo_extras if e in (picked or [])]
    cards = fix_cards()
    for k, c in enumerate(cards):
        if k == 3:
            more = st.expander(f"{plural(len(cards) - 3, 'more fix', 'more fixes')}")
        box = st.container(border=True) if k < 3 else more.container(border=True)
        with box:
            st.checkbox(c.fix, value=k < 3, key=f"fix_{c.key}", persist_state="session")
            ev = c.evidence if len(c.evidence) <= 120 else c.evidence[:117] + "…"
            tone = {"High": "bad", "Medium": "warn"}.get(c.impact, "")
            st.markdown(f'<div class="ld-small">Why: {esc(ev)}</div>'
                        f'<span class="ld-pill {tone}">{esc(c.impact)} impact</span>'
                        f'<span class="ld-pill">{esc(c.effort)}</span><span class="ld-pill">{esc(c.area)}</span>',
                        unsafe_allow_html=True)
    n = len(chosen_fixes(cards))
    right = footer(0, "← Start")
    if right.button(f"Write my new listing with {plural(n, 'fix', 'fixes')} →", type="primary", width="stretch"):
        if run_makeover(fresh=True):
            go(3)
    if right.button("Add photos, reviews or competitors first", type="tertiary", width="stretch"):
        go(2)


# ---------------------------------------------------------------- 2. evidence
def render_evidence():
    L = ss.listing
    st.markdown('<div class="ld-h2">Add evidence (optional)</div>', unsafe_allow_html=True)
    small("Each one sharpens your fix list. Skip straight to the makeover if you like.")

    with st.expander("Photos: find your best cover and what to reshoot", expanded=ss.photo_review is not None):
        if not L.photos:
            st.markdown("This listing has no photos. Start over with photos to get a cover pick and order.")
        else:
            if st.button("Review my photos"):
                with st.spinner("Looking at every photo..."):
                    ss.photo_review = ai(lambda s: s.review_photos(L))
                st.toast("Photo evidence added to your fix list.")
            P = ss.photo_review
            if P:
                order = story_order(L, P)
                st.markdown("**Suggested order.** The first photo is your cover.")
                cols = st.columns(4)
                for k, i in enumerate(order[:4]):
                    n = P.note(i)
                    cols[k].image(L.photos[i].data, width="stretch",
                                  caption=("COVER · " if k == 0 else f"{k + 1}. ") + photo_label(i)
                                  + (f" · {n.score:g}/10" if n else ""))
                a, b = st.columns(2, gap="large")
                with a:
                    st.markdown("**Retake these**")
                    rt = retakes(L, P)
                    for i, fix, how in rt:
                        st.markdown(f"- **{esc(photo_label(i))}:** {esc(fix)}. {esc(how)}")
                    if not rt:
                        st.markdown("No weak shots.")
                with b:
                    st.markdown("**Add these shots**")
                    for shot, how in missing_shots(L, P):
                        st.markdown(f"- **{esc(shot)}:** {esc(how)}")
                st.download_button("Download shot list (.txt)", shot_list_text(L, P), file_name="shot-list.txt")
                small("Photo scores are AI estimates.")

    with st.expander("Reviews: what guests love and the complaint to fix", expanded=ss.insights is not None):
        if st.button("Use Maria's reviews (fictional)"):
            ss.reviews_text = load_sample_reviews()
        text = st.text_area("Past guest reviews, one per line", key="reviews_text", height=150,
                            persist_state="session")
        reviews = split_reviews(text or "")
        if st.button(f"Find themes in {plural(len(reviews), 'review')}", disabled=not reviews):
            with st.spinner("Reading reviews..."):
                ss.insights = ai(lambda s: s.mine_reviews(L, reviews))
            st.toast("Review evidence added to your fix list.")
        I = ss.insights
        if I:
            a, b = st.columns(2, gap="large")
            with a:
                st.markdown("**What guests love**")
                for t in I.praise:
                    st.markdown(f"- **{esc(t.theme)}** ({plural(t.count, 'review')}): “{esc(t.quote)}”")
            with b:
                st.markdown("**What to fix**")
                for t in I.complaints or []:
                    st.markdown(f"- **{esc(t.theme)}** ({plural(t.count, 'review')}): “{esc(t.quote)}”. "
                                f"Fix: {esc(t.fix)}")
                if not I.complaints:
                    st.markdown("No repeated complaints.")

    with st.expander("Competitors: see where you rank nearby", expanded=ss.market is not None):
        if st.button("Use sample competitors (fictional)"):
            for i, c in enumerate(load_sample_competitors()):
                ss[f"comp_{i}"] = f"{c.title}\n{c.description}\nAmenities: {', '.join(c.amenities)}"
        small("Paste up to 3 nearby listings: the title on the first line, then the description.")
        cols = st.columns(3)
        texts = [c.text_area(f"Nearby listing {i + 1}", key=f"comp_{i}", height=160, persist_state="session")
                 for i, c in enumerate(cols)]
        comps = [x for x in (parse_competitor(t or "") for t in texts) if x]
        if st.button("Compare with the market", disabled=not comps):
            with st.spinner("Scoring every listing..."):
                ss.market = ai(lambda s: s.compare_market(L, comps))
            st.toast("Competitor evidence added to your fix list.")
        M = ss.market
        if M:
            names = {f"Competitor {i + 1}": c.title for i, c in enumerate(comps)}
            ranked = M.rank()
            place = next((i for i, r in enumerate(ranked) if r.name == "Yours"), 0) + 1
            st.markdown(f"**You rank {place} of {len(ranked)}.**")
            for r in ranked:
                label = "Your listing" if r.name == "Yours" else names.get(r.name, r.name)
                st.markdown(f"- {esc(label)}: **{r.overall:g}**")
            if M.gaps:
                st.markdown("**What they show that you don't:** " + "".join(
                    f'<span class="ld-pill warn">{esc(g)}</span>' for g in M.gaps), unsafe_allow_html=True)
            adv = M.advantages or ss.extras
            if adv:
                st.markdown("**What you have that they don't mention:** " + "".join(
                    f'<span class="ld-pill good">{esc(a)}</span>' for a in adv), unsafe_allow_html=True)

    right = footer(1, "← Back to checkup")
    stale = ss.rewrite is None or ss.draft_sig != draft_sig(fix_cards())
    if right.button("Continue to makeover →", type="primary", width="stretch"):
        if not stale or run_makeover(fresh=True):
            go(3)


# ---------------------------------------------------------------- 3. makeover
def render_makeover():
    L, D = ss.listing, ss.diagnosis
    if ss.rewrite is None:
        callout("neutral", "Your new listing builds from your checkup",
                "We'll write it with the fixes you ticked and check every claim against your facts.")
        right = footer(1, "← Back to checkup")
        if right.button("Write my new listing →", type="primary", width="stretch"):
            run_makeover(fresh=True)
            st.rerun()
        return

    cards = fix_cards()
    if ss.draft_sig is not None and ss.draft_sig != draft_sig(cards):
        callout("warn", "Your fixes or evidence changed since this draft.")
        if st.button("Update my draft"):
            run_makeover(fresh=True)
            st.rerun()

    picked = st.segmented_control("Tone", TONES, default=ss.tone, required=True, key=f"tone_{ss.tone}")
    if picked and picked != ss.tone:
        with st.status(f"Writing the {picked.lower()} version...", expanded=False):
            make_draft(picked)
        st.rerun()

    R, nd = ss.rewrite, ss.new_diagnosis
    new_L = R.to_listing(L)
    order = photo_order()
    if not ss.photo_review and L.photos:
        # No photo coach run yet: use the free rules-based pick so the After cover is the strongest photo.
        order = DemoService().review_photos(L).clean_order(len(L.photos))
    after_card = search_card(new_L, order)
    before_card = search_card(L)

    if nd:
        delta = round(nd.overall - D.overall, 1)
        tb, ta = tally(ss.personas) if ss.personas else None, tally(ss.personas_after) if ss.personas_after else None
        guests = (f" Now {ta['Book']} of {len(ss.personas_after.reactions)} guests would book "
                  f"(was {tb['Book']}).") if ta and tb else ""
        st.markdown(f'<div class="ld-h2">Your listing: {D.overall:g} → {nd.overall:g} '
                    f'<span class="ld-pill good">+{delta:g}</span></div>', unsafe_allow_html=True)
        small(f"Score is out of 10.{guests} Simulated guests, not a booking forecast.")

    b, a = st.columns(2, gap="large")
    for col, label, Lx, card, diag, panel in ((b, "Before", L, before_card, D, ss.personas),
                                               (a, "After", new_L, after_card, nd, ss.personas_after)):
        with col:
            with st.container(border=True):
                st.markdown(f'<div class="ld-eyebrow">{label}</div>', unsafe_allow_html=True)
                if Lx.photos:
                    i = card.cover_index if 0 <= (card.cover_index or 0) < len(Lx.photos) else 0
                    st.image(Lx.photos[i].data, width="stretch", caption=f"Cover: {photo_label(i)}")
                st.markdown(f'<div style="font-size:20px;font-weight:700">{esc(Lx.title)}</div>'
                            f'<div style="margin-top:6px">{esc(card.first_lines)}</div>', unsafe_allow_html=True)
                added = [x for x in Lx.amenities if x not in L.amenities] if label == "After" else []
                st.markdown("".join(f'<span class="ld-pill {"good" if x in added else ""}">'
                                    f'{"+ " if x in added else ""}{esc(x)}</span>' for x in Lx.amenities),
                            unsafe_allow_html=True)
                if diag:
                    st.markdown(f'<div class="ld-scorerow" style="margin-top:10px">{ring(diag.overall)}</div>',
                                unsafe_allow_html=True)
                if panel:
                    st.markdown(" ".join(f'<span title="{esc(r.persona)}">{esc(r.persona)}: '
                                         f'{verdict_pill(r.verdict)}</span><br>' for r in panel.reactions),
                                unsafe_allow_html=True)
    if nd:
        small(" · ".join(f"{c.name} {c.delta:+g}" for c in score_changes(D, nd)[1:]))

    with st.expander("Read the full new description"):
        st.markdown(f'<div class="ld-card">{esc(R.description).replace(chr(10), "<br>")}</div>',
                    unsafe_allow_html=True)
    with st.expander("See every word that changed"):
        html = " ".join(f'<span class="ld-{op}">{esc(t)}</span>' for op, t in word_diff(L.description, R.description))
        st.markdown(f'<div class="ld-card" style="line-height:1.8">{html}</div>', unsafe_allow_html=True)
        small("Underlined green words are new; struck-through red words were removed.")

    # ---- fact check
    checks = ss.checks or []
    seen, softened, ok = set(), [], set()
    for c in checks:
        if c.status == SUPPORTED:
            ok.add(c.key)
        elif c.key not in seen:
            seen.add(c.key)
            softened.append(c)
    st.markdown('<div class="ld-h2">What we softened to keep it true</div>', unsafe_allow_html=True)
    if softened:
        small(f"✓ {plural(len(ok), 'claim')} matched your facts. We softened {plural(len(softened), 'claim')} below, "
              "so your new listing never says anything your facts don't back up.")
    else:
        small("✓ Nothing needed softening: every claim in your new listing is backed by your facts.")
    for c in softened:
        with st.container(border=True):
            if c.kind == "amenity":
                st.markdown(f'<span class="ld-pill bad">✕ Removed</span> **“{esc(c.claim)}”** from amenities. '
                            f'{esc(c.evidence)}.', unsafe_allow_html=True)
            elif c.status == CONFIRM:
                st.markdown(f'<span class="ld-pill warn">? Needs your OK</span> **“{esc(c.claim)}”** became '
                            f'“{esc(safe_words(c))}”.  \n{esc(c.evidence)}', unsafe_allow_html=True)
                if st.button(f"Yes, “{c.claim}” is accurate", key=f"confirm_{c.key}"):
                    ss.confirmed_claims = set(ss.confirmed_claims) | {c.key}
                    ss.confirmed_labels = {**ss.confirmed_labels, c.key: c.claim}
                    with st.spinner("Putting your wording back and re-scoring..."):
                        finish_draft(ss.tone, ss.raw_rewrite)
                    st.rerun()
            else:
                st.markdown(f'<span class="ld-pill bad">✕ Softened</span> **“{esc(c.claim)}”** became '
                            f'“{esc(safe_words(c))}”.  \n{esc(c.evidence)}', unsafe_allow_html=True)
    for k in sorted(ss.confirmed_claims):
        st.markdown(f'<span class="ld-pill good">✓ Confirmed by you</span> “{esc(ss.confirmed_labels.get(k, k))}” '
                    "stays in your listing", unsafe_allow_html=True)

    # ---- booking impact
    st.markdown('<div class="ld-h2">What it could be worth <span class="ld-pill warn">Estimate</span></div>',
                unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    rate = c1.number_input("Nightly rate ($)", min_value=0.0, value=497.0, step=10.0, key="imp_rate",
                           persist_state="session")
    occ = c2.number_input("Occupancy today (%)", min_value=0, max_value=100, value=57, step=1, key="imp_occ",
                          persist_state="session")
    extra = c3.number_input("Extra booked nights a year", min_value=0, max_value=365, value=3, step=1,
                            key="imp_nights", persist_state="session")
    try:
        imp = booking_impact(nightly_rate=float(rate), occupancy=occ / 100, extra_nights=int(extra))
    except ValueError as e:
        callout("warn", "Check the numbers", str(e).replace("_", " "))
        imp = booking_impact()
    st.markdown(
        f'<div class="ld-card"><div class="ld-scorerow"><div><div class="ld-eyebrow">Extra bookings a year (estimate)</div>'
        f'<div style="font-size:32px;font-weight:700">${imp.extra_revenue:,.0f}</div></div>'
        f'<div><div class="ld-eyebrow">Rate to keep your payout</div>'
        f'<div style="font-size:32px;font-weight:700">${imp.rate_to_keep_payout:,.0f}</div>'
        f'<div class="ld-small">after the {imp.fee_rate:.1%} host-only fee</div></div></div></div>',
        unsafe_allow_html=True)
    with st.expander("How we estimated this"):
        for x in imp.assumptions:
            st.markdown(f"- {esc(x)}")

    # ---- refine
    st.markdown('<div class="ld-h2">Want a change?</div>', unsafe_allow_html=True)
    live = not service.is_demo and not live_problem()
    fix = st.text_input("Tell the AI what to change", disabled=not live,
                        placeholder=("Mention the outdoor shower first" if live
                                     else "Live AI needed to edit by instruction"))
    if live and st.button("Update draft", disabled=not fix):
        with st.status("Updating the draft...", expanded=False):
            make_draft(ss.tone, instruction=fix)
        st.rerun()

    render_keep_fresh(L, R)

    right = footer(1, "← Back to checkup")
    if right.button("Approve and build my pack →", type="primary", width="stretch"):
        go(4)


def first_line(text: str) -> str:
    return next((x.strip() for x in text.split("\n") if x.strip()), "")


def render_keep_fresh(L: Listing, R):
    """Seasonal versions and a manual A/B test, both built on the fact-checked draft."""
    st.markdown('<div class="ld-h2">Keep it fresh <span class="ld-pill">Optional</span></div>', unsafe_allow_html=True)
    small("Seasonal versions of your new title and opening, and a simple A/B test you track in Airbnb's own stats.")
    src = (R.title, R.description)
    seasonal = ss.seasonal if ss.seasonal_src == src else None
    t_season, t_ab = st.tabs(["Seasonal versions", "A/B test plan"])
    with t_season:
        small("Built only from your new listing and house facts. Every line is fact-checked like the draft.")
        if st.button("Write seasonal versions" if seasonal is None else "Rewrite seasonal versions"):
            with st.spinner("Writing summer, fall and off-season versions..."):
                S = ai(lambda s: s.seasonal_refresh(R.to_listing(L)))
            if S is not None:
                ss.seasonal, ss.seasonal_src = S, src
                st.rerun()
        if seasonal:
            cols = st.columns(len(seasonal.variants))
            for c, v in zip(cols, seasonal.variants):
                flags = [x for x in check_claims(f"{v.title}. {v.opening}", L, ss.confirmed_claims, ss.extras)
                         if x.status != SUPPORTED]
                c.markdown(f'<div class="ld-card"><div class="ld-eyebrow">{esc(v.season)}</div>'
                           f'<div style="font-weight:700;margin-top:6px">{esc(v.title)}</div>'
                           f'<div style="margin-top:4px">{esc(v.opening)}</div>'
                           + ("".join(f'<span class="ld-pill warn wrap">? “{esc(x.claim)}”: {esc(x.status.lower())}</span>'
                                      for x in flags)
                              or '<span class="ld-pill good" style="margin-top:8px">✓ Backed by your facts</span>')
                           + '</div>', unsafe_allow_html=True)
    with t_ab:
        options = {}
        if seasonal:
            for v in seasonal.variants:
                options[f"{v.season} version"] = (v.title, v.opening, v.season.lower())
        for tone, d in ss.drafts.items():
            if tone != ss.tone:
                options[f"{tone} draft"] = (d["clean"].title, first_line(d["clean"].description), f"{tone.lower()} tone")
        if not options:
            small("Write seasonal versions, or try another tone above, to get a variant B. "
                  "Variant A is your new draft.")
            return
        pick = st.selectbox("Variant B", list(options), key="ab_pick")
        plan = plan_ab(R.title, first_line(R.description), *options[pick])
        st.code(plan.as_text(), language=None, wrap_lines=True)
        st.download_button("Download A/B test plan (.txt)", plan.as_text(), file_name="ab-test-plan.txt")
        with st.form("ab_result"):
            small("After both 14-day periods, enter your numbers from Airbnb's stats.")
            a1, a2, b1, b2 = st.columns(4)
            av = a1.number_input("A views", min_value=0, step=1)
            ab = a2.number_input("A bookings", min_value=0, step=1)
            bv = b1.number_input("B views", min_value=0, step=1)
            bb = b2.number_input("B bookings", min_value=0, step=1)
            if st.form_submit_button("Compare A and B"):
                ss.ab_verdict = ab_result(int(av), int(ab), int(bv), int(bb))
        if ss.get("ab_verdict"):
            callout("neutral", ss.ab_verdict)


# ---------------------------------------------------------------- 4. publish
def copy_section(n, title, text, help_text=""):
    st.markdown(f'<div class="ld-h2">{n} · {esc(title)}</div>', unsafe_allow_html=True)
    if help_text:
        small(help_text)
    st.code(text, language=None, wrap_lines=True)


@st.cache_data(show_spinner=False, max_entries=8)
def pdf_bytes(title: str, body: str) -> bytes:
    return text_to_pdf(title, body)


def render_publish():
    L, D, R, nd = ss.listing, ss.diagnosis, ss.rewrite, ss.new_diagnosis
    if R is None:
        callout("neutral", "Your pack builds from your new listing.")
        right = footer(1, "← Back to checkup")
        if right.button("Go to makeover →", type="primary", width="stretch"):
            go(3)
        return

    callout("good", "Your listing is ready",
            "Copy each part into Airbnb's listing editor, top to bottom. Hover a box to see its Copy button.")
    copy_section(1, "Title", R.title)
    copy_section(2, "Description", R.description)
    copy_section(3, "Amenities", ", ".join(R.amenities))

    # Same free rules-based pick as the makeover's After card, so the cover matches what the host just approved
    order = photo_order() or (DemoService().review_photos(L).clean_order(len(L.photos)) if L.photos else [])
    labels = [photo_label(i) for i in order]
    if L.photos:
        st.markdown('<div class="ld-h2">4 · Photo order</div>', unsafe_allow_html=True)
        small("Upload them in this order. The first one is your cover.")
        cols = st.columns(4)
        for k, i in enumerate(order):
            cols[k % 4].image(L.photos[i].data, width="stretch",
                              caption=("COVER · " if k == 0 else f"{k + 1}. ") + labels[k])
    copy_section(5, "Pre-arrival message", pre_arrival_message(L),
                 "Send this to guests a few days before check-in.")

    cards = fix_cards()
    fixes = [c.fix for c in chosen_fixes(cards)]
    st.markdown('<div class="ld-h2">6 · Checklist</div>', unsafe_allow_html=True)
    for k, f in enumerate(fixes[:3]):
        st.checkbox(f, key=f"pub_fix_{k}")

    bank = reply_bank(L, ss.chat, DemoService().answer)
    manual = house_manual(L)
    pack = publish_pack(L, R, labels, fixes, bank)
    st.write("")
    d1, d2, d3 = st.columns(3)
    d1.download_button("Download my publish pack", pack, file_name="publish-pack.txt", type="primary",
                       width="stretch")
    d2.download_button("House manual (printable)", manual, file_name="house-manual.txt", width="stretch")
    if nd:
        report = build_report(L, D, R, nd, ss.tone or TONES[0])
        d3.download_button("Before/after report", report, file_name="listing-doctor-report.txt", width="stretch")
        if signed_in:
            if st.button("Save this report to my history"):
                run(store.save_listing, L)
                if run(store.save_report, L, D, R, nd, ss.tone or TONES[0], report) is None:
                    callout("good", "Saved to your history.")
            hist = run(store.history, L.title) or []
            if hist:
                st.markdown("**Score history for this listing**")
                st.line_chart({"Before": [h["score_before"] for h in hist],
                               "After": [h["score_after"] for h in hist]}, height=180)
    try:
        p1, p2, _ = st.columns(3)
        p1.download_button("Download publish pack (.pdf)", pdf_bytes("Listing Doctor publish pack", pack),
                           file_name="publish-pack.pdf", mime="application/pdf", width="stretch")
        p2.download_button("Download house manual (.pdf)", pdf_bytes(f"House manual: {R.title}", manual),
                           file_name="house-manual.pdf", mime="application/pdf", width="stretch")
    except Exception as e:  # PDF is a convenience; the text downloads above always work
        small(f"PDF export isn't available right now ({e}). Use the text downloads.")
    with st.expander("Preview the house manual"):
        st.text(manual)
    with st.expander(f"Saved guest replies ({len(bank)})"):
        for q, a in bank:
            st.markdown(f"**{esc(q)}**  \n{esc(a)}")

    render_guest_replies(L)
    footer(3, "← Back to makeover")


def render_guest_replies(L):
    st.markdown('<div class="ld-h2">Answer guest questions from your facts</div>', unsafe_allow_html=True)
    small("Drafts come only from your listing and house facts. If the answer isn't there, you'll be asked once.")
    examples = ["Is there parking?", "How far is the beach?", "Can we bring our dog?", "Is there a hot tub?"]
    asked = None
    row = st.container(horizontal=True)
    for q in examples:
        if row.button(q, key=f"ex_{q}"):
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
                small("You answered this. It's now in your house facts.")
                continue
            for c in ss.reply_flags.get(i, []):
                small(f"Fact check: the draft promised “{c.claim}”, which your facts don't back up, "
                      "so a holding reply was used instead.")
            callout("warn", "Your facts don't cover this yet.", "Answer once and we'll reuse it.")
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


# ---------------------------------------------------------------- router
if ss.listing is None or ss.step == 0:
    if ss.listing is not None and ss.step == 0 and ss.diagnosis is not None:
        callout("neutral", f"You're working on “{ss.listing.title}”.",
                "Pick it back up from the checkup, or start a new one below.")
        if st.button("Back to my checkup"):
            go(1)
    render_landing()
else:
    scroll_to_top()
    render_header()
    [None, render_checkup, render_evidence, render_makeover, render_publish][ss.step]()
