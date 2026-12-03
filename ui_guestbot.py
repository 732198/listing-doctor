"""Ask Airbnb's AI: the Streamlit UI for core/guestbot.py.

One entry point for app.py:

    from ui_guestbot import render_ask_airbnb_ai
    render_ask_airbnb_ai(L, service, ai, rewrite_listing=new_L_or_None)

ai_runner is app.py's ai(task) helper: task is a callable taking a service and returning a result;
ai() returns None on failure (it already shows the error and falls back to sample mode). Every AI
call here goes through it, and answers are cached in session state per (listing hash, question),
so Streamlit reruns never re-call Gemini.

Returns the listing with every sentence the host added here (the original listing if none), so the
caller can keep it, e.g. `ss.listing = render_ask_airbnb_ai(...)` once the host is happy.
Uses app.py's design tokens and classes (ld-card, ld-pill, ld-eyebrow, ld-h2, ld-small, ld-callout).
"""
from __future__ import annotations

from html import escape as esc

import streamlit as st

from core import guestbot as gb
from core.models import Listing

LANG = {"es": "Español", "fr": "Français", "de": "Deutsch", "it": "Italiano", "pt": "Português"}

CSS = """
<style>
.aab-bubble{background:var(--ld-bg-2,#EFE8DC); border-radius:12px 12px 12px 4px; padding:10px 14px; margin:8px 0;
  color:var(--ld-ink,#1B2A4A); line-height:1.45;}
.aab-bubble .who{font-size:12px; font-weight:700; letter-spacing:1px; text-transform:uppercase;
  color:var(--ld-muted,#5A6170); margin-bottom:2px;}
.aab-q{font-weight:700; color:var(--ld-ink,#1B2A4A); font-size:17px;}
.aab-quote{border-left:3px solid var(--ld-good,#2F7A55); padding:2px 10px; margin:4px 0; font-style:italic;
  color:var(--ld-ink,#1B2A4A);}
.aab-quote.none{border-color:var(--ld-bad,#B5452F); font-style:normal; font-weight:600; color:var(--ld-bad,#B5452F);}
.aab-why{font-size:14px; color:var(--ld-ink,#1B2A4A); margin-top:6px;}
.aab-risk{font-size:14px; color:var(--ld-bad,#B5452F); margin-top:4px;}
.aab-big{font-size:40px; font-weight:700; color:var(--ld-ink,#1B2A4A); line-height:1;}
.aab-seen{background:var(--ld-surface,#fff); border:1px dashed var(--ld-line,#E6DED0); border-radius:12px;
  padding:12px 16px; font-size:14px; color:var(--ld-muted,#5A6170); line-height:1.6;}
.aab-seen mark{background:var(--ld-good-tint,#E3F2EA); color:var(--ld-ink,#1B2A4A); padding:0 2px;}
.aab-seen mark.warn{background:var(--ld-warn-tint,#FFF4E0);}
.aab-seen mark.bad{background:var(--ld-bad-tint,#FBEAE5);}
</style>
"""


# ---------------------------------------------------------------- small helpers

def _small(text: str):
    st.markdown(f'<div class="ld-small">{esc(text)}</div>', unsafe_allow_html=True)


def _callout(kind: str, title: str, body: str = ""):
    st.markdown(f'<div class="ld-callout {kind}"><b>{esc(title)}</b>'
                + (f'<div style="margin-top:2px">{esc(body)}</div>' if body else "") + "</div>",
                unsafe_allow_html=True)


def _pill(status: str, extra: str = "") -> str:
    return (f'<span class="ld-pill {gb.TONE[status]}">{gb.ICON[status]} {esc(status)}</span>'
            + (f'<span class="ld-pill">{esc(extra)}</span>' if extra else ""))


def _counts_html(report: gb.BotReport) -> str:
    return "".join(f'<span class="ld-pill {gb.TONE[s]}">{gb.ICON[s]} {report.count(s)} {esc(s.lower())}</span>'
                   for s in gb.STATUSES if report.count(s))


def _answer_html(a: gb.GroundedAnswer, note: str = "") -> str:
    lang = LANG.get(a.language, "") if a.language and a.language != "en" else ""
    if a.quotes:
        grounding = "".join(f'<div class="aab-quote">“{esc(q)}”</div>' for q in a.quotes)
    else:
        grounding = f'<div class="aab-quote none">{gb.NOT_IN_LISTING}</div>'
    why = f'<div class="aab-why"><b>Why it matters:</b> {esc(a.why_it_matters)}</div>' if a.why_it_matters else ""
    risk = f'<div class="aab-risk"><b>What contradicts it:</b> {esc(a.risk)}</div>' if a.risk else ""
    note = f'<div class="ld-small" style="margin-top:6px">{esc(note)}</div>' if note else ""
    return (f'<div class="ld-card"><div class="ld-small">🧳 A guest asks</div><div class="aab-q">{esc(a.question)}</div>'
            f'<div class="aab-bubble"><div class="who">Airbnb\'s AI (simulated)</div>{esc(a.answer)}</div>'
            f'<div>{_pill(a.status, lang)}</div>'
            f'<div class="ld-eyebrow" style="margin-top:10px">What it relied on</div>{grounding}{why}{risk}{note}</div>')


def _seen_html(listing: Listing, answers: list[gb.GroundedAnswer]) -> str:
    """The public listing exactly as the AI sees it, with every quoted sentence highlighted."""
    marks: dict[str, str] = {}
    for a in answers:
        for q in a.quotes:
            marks.setdefault(q, "" if a.status == gb.ANSWERED else "warn" if a.status == gb.GUESSING else "bad")

    def mark(text: str) -> str:
        out = esc(text)
        for q, tone in sorted(marks.items(), key=lambda kv: -len(kv[0])):
            eq = esc(q)
            if eq in out:
                out = out.replace(eq, f'<mark class="{tone}">{eq}</mark>', 1)
        return out

    desc = "<br>".join(mark(p) for p in listing.description.splitlines())
    amen = ", ".join(mark(x) for x in listing.amenities) or "none listed"
    return (f'<div class="aab-seen"><b>{mark(listing.title)}</b><br>{desc}<br><br><b>Amenities:</b> {amen}'
            f'<div style="margin-top:8px"><i>Not visible to the AI: your house facts.</i></div></div>')


# ---------------------------------------------------------------- the component

def render_ask_airbnb_ai(listing: Listing, service, ai_runner, rewrite_listing: Listing | None = None,
                         key_prefix: str = "aab", complaints=None) -> Listing:
    """Render the Ask Airbnb's AI simulator. Returns the listing plus any sentences the host added."""
    ss = st.session_state
    kp = key_prefix
    K = lambda name: f"{kp}_{name}"  # noqa: E731

    # Reset the working copy when the caller's listing changes
    base_sig = (gb.listing_hash(listing), listing.house_facts)
    if ss.get(K("base")) != base_sig:
        ss[K("base")] = base_sig
        ss[K("work")] = listing
        ss[K("added")] = []
        ss[K("trap")] = ""
        ss[K("chat")] = []
        ss[K("report")] = None
        ss[K("compare")] = None
        ss[K("ai_misreads")] = None
        ss[K("flash")] = None
        ss[K("nonce")] = 0
    ss.setdefault(K("cache"), {})
    cache = ss[K("cache")]

    if complaints is None:
        ins = ss.get("insights")
        complaints = [t.quote for t in getattr(ins, "complaints", [])] if ins else []
    complaints = list(complaints)

    def view() -> Listing:
        """What Airbnb's AI sees: the working copy, plus the demo trap sentence if planted."""
        work = ss[K("work")]
        return gb.apply_fix(work, ss[K("trap")]) if ss[K("trap")] else work

    def ask(questions, listing_=None) -> list[gb.GroundedAnswer] | None:
        L = listing_ or view()
        return ai_runner(lambda s: gb.ask_listing(s, L, questions, complaints=complaints, cache=cache))

    live = gb.is_live(service) and not ss.get("fell_back")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="ld-eyebrow">Ask Airbnb\'s AI</div>'
                '<div class="ld-h2" style="margin-top:2px">What Airbnb\'s AI will tell your guests</div>',
                unsafe_allow_html=True)
    mode = ('<span class="ld-pill good"><span class="dot"></span>Live Gemini</span>' if live else
            '<span class="ld-pill warn"><span class="dot"></span>Sample mode: rules + keyword grounding</span>')
    st.markdown(mode, unsafe_allow_html=True)
    _small("Since 2026 Airbnb's AI answers guests' questions from your title, description and amenities, and you "
           "never see the question. It can't read your house facts. Ask it anything as a guest and see what it "
           "says, what it relied on, and where it guesses, gets it wrong or can't answer.")

    flash = ss[K("flash")]
    if flash:
        _callout("good" if flash[0] == "good" else "warn", flash[1], flash[2])
        ss[K("flash")] = None

    # ------------------------------------------------------------ fix widget (shared)
    def fix_ui(a: gb.GroundedAnswer, slot: str):
        """'Add to my listing' for one risky answer. Returns the new answer once applied."""
        fix = gb.propose_fix(view(), a.question)
        nonce = ss[K("nonce")]
        with st.container(border=True):
            if fix.from_facts:
                st.markdown(f'<div class="ld-small"><b>Add to your listing</b> (from your house facts, nothing '
                            f'invented):</div><div class="aab-quote">{esc(fix.sentence)}</div>',
                            unsafe_allow_html=True)
                text = fix.sentence
            else:
                _small("Your house facts don't answer this, so fill in the [brackets]. Nothing is made up for you.")
                text = st.text_input("Sentence to add", value=fix.sentence, key=K(f"fixtxt_{slot}_{nonce}"),
                                     label_visibility="collapsed")
            blocked = gb.has_placeholder(text) or not text.strip()
            if st.button("Add to my listing and re-ask", key=K(f"fixbtn_{slot}_{nonce}"), type="primary",
                         disabled=blocked, help="Fill in the [brackets] first" if blocked else None):
                try:
                    new_work = gb.apply_fix(ss[K("work")], text, from_facts=fix.from_facts)
                except ValueError as e:
                    st.warning(str(e))
                    return None
                ss[K("work")] = new_work
                ss[K("added")].append(text.strip())
                ss[K("nonce")] += 1
                with st.spinner("Re-asking Airbnb's AI..."):
                    again = ask([a.question])
                if again:
                    b = again[0]
                    tone = "good" if b.status == gb.ANSWERED else "warn"
                    ss[K("flash")] = (tone, f"{a.status} → {b.status}", f"“{a.question}” after adding: {text.strip()}")
                    return b
                st.rerun()
        return None

    tabs = ["Ask as a guest", "12 common questions", "Misread check"] + (["Before vs after"] if rewrite_listing else [])
    t_chat, t_ready, t_mis, *t_cmp = st.tabs(tabs)

    # ------------------------------------------------------------ 1. chat
    with t_chat:
        asked = None
        row = st.container(horizontal=True)
        for i, q in enumerate(gb.SUGGESTED):
            if row.button(q, key=K(f"sugg_{i}")):
                asked = q
        with st.form(K("ask_form"), clear_on_submit=True):
            typed = st.text_input("Ask as a guest (any language)",
                                  placeholder="Is there a pool?  ·  ¿Hay estacionamiento?  ·  Y a-t-il la clim ?")
            if st.form_submit_button("Ask Airbnb's AI", type="primary") and typed.strip():
                asked = typed.strip()
        if asked:
            with st.spinner("Asking Airbnb's AI (simulated)..."):
                got = ask([asked])
            if got:
                ss[K("chat")].append({"a": got[0], "after": None})
        chat = ss[K("chat")]
        if not chat:
            _small("Try “Is there a pool?” or “Is it quiet at night?”. In Spanish or French, the answer comes back "
                   "in that language" + (" (live)." if live else " (sample mode uses short stock phrases)."))
        for i in reversed(range(len(chat))):
            item = chat[i]
            a, after = item["a"], item["after"]
            if after is not None:
                st.markdown(_answer_html(after, f"After your fix. Before: {a.status}."), unsafe_allow_html=True)
                continue
            st.markdown(_answer_html(a), unsafe_allow_html=True)
            if a.risky:
                new = fix_ui(a, f"chat{i}")
                if new is not None:
                    item["after"] = new
                    st.rerun()
        with st.expander("The only text Airbnb's AI can see (quoted sentences highlighted)"):
            shown = [c["after"] or c["a"] for c in chat]
            st.markdown(_seen_html(view(), shown), unsafe_allow_html=True)

    # ------------------------------------------------------------ 2. the 12 standard questions
    with t_ready:
        report: gb.BotReport | None = ss[K("report")]
        if report is None:
            _small("The 12 questions guests ask most before booking, answered the way Airbnb's AI would"
                   + (" (one batched Gemini call)." if live else "."))
            if not live or st.button("Ask all 12 questions", key=K("run12"), type="primary"):
                with st.spinner("Asking 12 guest questions..."):
                    got = ai_runner(lambda s: gb.readiness(s, view(), complaints=complaints, cache=cache))
                if got:
                    ss[K("report")] = report = got
        if report is not None:
            # Regrade from the cached raw answers on every render (no AI call), so a host edit or a
            # grading fix never leaves stale labels on screen.
            v = view()
            report = gb.BotReport([
                gb.grade(v, a.question, raw, complaints) if (raw := cache.get(gb.cache_key(service, v, a.question)))
                else a for a in report.answers])
            st.markdown(f'<div class="ld-scorerow"><div class="aab-big">{report.score}/{report.total}</div>'
                        f'<div><b>questions answered from your listing</b><div>{_counts_html(report)}</div></div></div>',
                        unsafe_allow_html=True)
            order = {gb.WRONG: 0, gb.CANT: 1, gb.GUESSING: 2, gb.ANSWERED: 3}
            ranked = sorted(range(len(report.answers)), key=lambda j: order[report.answers[j].status])
            risky = [j for j in ranked if report.answers[j].risky]
            if risky:
                _small("Riskiest first. Each fix adds one sentence to your listing and asks again.")
            for j in risky:
                a = report.answers[j]
                st.markdown(_answer_html(a), unsafe_allow_html=True)
                new = fix_ui(a, f"r{j}")
                if new is not None:
                    report.answers[j] = new
                    st.rerun()
            done = [report.answers[j] for j in ranked if not report.answers[j].risky]
            if done:
                with st.expander(f"{len(done)} answered from your listing"):
                    for a in done:
                        st.markdown(_answer_html(a), unsafe_allow_html=True)

    # ------------------------------------------------------------ 3. misreads
    with t_mis:
        L = view()
        flags = gb.find_misreads(L)
        ai_flags = ss[K("ai_misreads")]
        if ai_flags and ai_flags[0] == gb.listing_hash(L):
            seen = {m.phrase.lower() for m in flags}
            flags += [m for m in ai_flags[1] if m.source == "gemini" and m.phrase.lower() not in seen]
        _small("Wording an AI is likely to misread, the way hosts report a pool table turning into a "
               "“swimming pool”. Each one has a clearer rewrite.")
        c1, c2 = st.columns(2)
        if live and c1.button("Deeper check with Gemini (1 call)", key=K("ai_mis")):
            with st.spinner("Looking for misreadable wording..."):
                got = ai_runner(lambda s: gb.find_misreads_ai(s, L))
            if got is not None:
                ss[K("ai_misreads")] = (gb.listing_hash(L), got)
                st.rerun()
        if not ss[K("trap")]:
            if c2.button("Demo: plant a pool-table trap", key=K("plant"),
                         help="Adds a demo sentence to the copy the AI sees, so you can ask 'Is there a pool?'"):
                ss[K("trap")] = gb.PLANT_TRAP
                st.rerun()
        elif c2.button("Remove the demo trap sentence", key=K("unplant")):
            ss[K("trap")] = ""
            st.rerun()
        if not flags:
            _callout("good", "Nothing here an AI is likely to misread.")
        for n, m in enumerate(flags):
            unit = esc(m.unit).replace(esc(m.phrase), f"<mark class='bad'>{esc(m.phrase)}</mark>", 1)
            src = ' <span class="ld-pill">Gemini</span>' if m.source == "gemini" else ""
            st.markdown(f'<div class="ld-card"><span class="ld-pill bad">! “{esc(m.phrase)}”</span>{src}'
                        f'<div class="aab-seen" style="margin:8px 0">{unit}</div>'
                        f'<div class="aab-bubble"><div class="who">An AI might say</div>{esc(m.ai_might_say)}</div>'
                        f'<div class="aab-why"><b>Why it matters:</b> {esc(m.why)}</div></div>',
                        unsafe_allow_html=True)
            nonce = ss[K("nonce")]
            with st.container(border=True):
                verb = "Reword it to" if m.kind == "replace" else "Add to your listing"
                if not m.needs_host:
                    st.markdown(f'<div class="ld-small"><b>{verb}</b>'
                                f'{" (from your house facts)" if m.from_facts and m.kind == "add" else ""}:</div>'
                                f'<div class="aab-quote">{esc(m.clearer)}</div>', unsafe_allow_html=True)
                    text = m.clearer
                else:
                    _small(f"{verb}: fill in the [brackets] (your house facts don't say).")
                    text = st.text_input("Clearer wording", value=m.clearer, key=K(f"mistxt_{n}_{nonce}"),
                                         label_visibility="collapsed")
                blocked = gb.has_placeholder(text) or not text.strip()
                if st.button("Use clearer wording", key=K(f"misbtn_{n}_{nonce}"), disabled=blocked):
                    if ss[K("trap")] and m.unit in ss[K("trap")]:
                        ss[K("trap")] = ss[K("trap")].replace(m.unit, text.strip())
                    else:
                        ss[K("work")] = gb.apply_misread(ss[K("work")], m, text)
                        ss[K("added")].append(text.strip())
                    ss[K("nonce")] += 1
                    ss[K("flash")] = ("good", f"Reworded “{m.phrase}”", text.strip())
                    st.rerun()

    # ------------------------------------------------------------ 4. before vs after
    if t_cmp:
        with t_cmp[0]:
            cmp_ = ss[K("compare")]
            sig = (gb.listing_hash(listing), gb.listing_hash(rewrite_listing))
            if cmp_ is None or cmp_[0] != sig:
                _small("The same 12 questions against your original listing and the rewrite"
                       + (" (two batched Gemini calls, cached)." if live else "."))
                if not live or st.button("Compare original vs rewrite", key=K("cmp"), type="primary"):
                    with st.spinner("Asking both versions..."):
                        got = ai_runner(lambda s: (gb.readiness(s, listing, complaints=complaints, cache=cache),
                                                   gb.readiness(s, rewrite_listing, complaints=complaints, cache=cache)))
                    if got:
                        ss[K("compare")] = cmp_ = (sig, got)
            if cmp_ is not None and cmp_[0] == sig:
                before, after = cmp_[1]
                a, b = st.columns(2)
                for col, name, rep in ((a, "Your listing today", before), (b, "The rewrite", after)):
                    col.markdown(f'<div class="ld-card"><div class="ld-eyebrow">{name}</div>'
                                 f'<div class="aab-big">{rep.score}/{rep.total}</div><div class="ld-small">answered'
                                 f'</div><div style="margin-top:6px">{_counts_html(rep)}</div></div>',
                                 unsafe_allow_html=True)
                changes = gb.compare(before, after)
                better = sum(1 for c in changes if c.direction == "better")
                worse = sum(1 for c in changes if c.direction == "worse")
                _small(f"{before.score}/{before.total} → {after.score}/{after.total}: {better} question(s) improved"
                       + (f", {worse} got worse" if worse else "") + ".")
                rows = "".join(
                    f'<tr><td style="padding:6px 8px">{esc(c.question)}</td>'
                    f'<td style="padding:6px 8px">{_pill(c.before)}</td>'
                    f'<td style="padding:6px 8px">{"→" if c.direction == "same" else "⬆" if c.direction == "better" else "⬇"}</td>'
                    f'<td style="padding:6px 8px">{_pill(c.after)}</td></tr>' for c in changes)
                st.markdown(f'<div class="ld-card" style="overflow-x:auto"><table style="width:100%;border-collapse:collapse">'
                            f'<tr><th align="left">Guest question</th><th align="left">Today</th><th></th>'
                            f'<th align="left">Rewrite</th></tr>{rows}</table></div>', unsafe_allow_html=True)

    # ------------------------------------------------------------ additions
    added = ss[K("added")]
    if added or ss[K("trap")]:
        with st.expander(f"Sentences you added here ({len(added)})", expanded=bool(added)):
            if added:
                st.code("\n".join(added), language=None)
                _small("Paste these into your Airbnb listing so Airbnb's AI can answer guests correctly.")
            if ss[K("trap")]:
                _small(f"Demo trap sentence (not part of your listing): {ss[K('trap')]}")
            if st.button("Undo all additions", key=K("reset")):
                ss[K("base")] = None
                st.rerun()
    return ss[K("work")]
