# Listing Doctor: UX audit and Milestone III redesign spec

Date: Dec 2, 2026 (demo is Dec 3). Branch `m3-upgrade`. Scope: `app.py` (670 lines), `.streamlit/config.toml`, the 9 screenshots in `docs/screenshots/`, the sample photos in `data/photos/`. Streamlit installed: 1.68.0 (every API used below exists in 1.68; `requirements.txt` says `>=1.40`, so pin `streamlit>=1.45` if you use anything newer than `st.segmented_control`).

## Why it feels badly built (the short version)

The features are good. The packaging makes them look like a test harness:

1. **It's a control panel, not a product.** Eight peer tabs, each with its own primary button, all visible from the first second. Nothing tells the host where they are, what's done, or what's next except grey "Next: open **3 · Photo coach**" captions. `st.tabs` can't be switched from code, so the app literally asks the user to navigate it by hand.
2. **The payoff is buried.** The best moment in the product (5.2 → 9.2, guests flip from "scroll past" to "book") lives in tab 6, below the fold, after 5 clicks, under a trust check, inside a section called "Before and after" rendered as four default `st.metric` widgets.
3. **It contradicts itself.** The rewrite headline says "5 Min Walk" and the description says "fast Wi-Fi" while, further down the same page, the trust check says both are unconfirmed or contradicted. The publish pack then exports "fast Wi-Fi" anyway with a yellow warning on top. A product whose pitch is "the AI isn't allowed to make things up" visibly makes things up.
4. **The photos are clip art with captions burned in**, and the live model says so. Every photo screen, the persona cards and the publish pack point at them.
5. **Developer furniture is the first thing you see**: "Gemini API key", "Demo mode (offline)", a blue info box about "rules and saved results", "Accounts are off (no Supabase settings)", raw exception strings.
6. **Off-brand stock components** (blue `st.info`, yellow `st.warning`, green `st.success`, monospace `st.code` for a listing description, emoji avatars) break the warm palette on every screen.

---

## 1. Heuristic audit (ranked by severity)

Severity: **S1** blocks the demo / breaks trust, **S2** major friction, **S3** polish. Line numbers are `app.py`.

### S1-1 · Information architecture: 8 equal tabs with hidden dependencies
`app.py:180-183`, empty-state guards at `:251-252, 316-319, 360-361, 397-398, 435-436, 575-576, 627-628`

- All 8 tabs render as peers; steps 3, 4, 5 and 7 are optional, 2 and 6 are required, 8 is the goal. Nothing in the UI shows that difference.
- **Open tab 6 first:** a blue `st.info("Run the diagnosis in step 2 first.")` (`:436`) and nothing else: no button, no explanation of what Rewrite will do, no way to get there except finding tab 2 yourself.
- **Open tab 8 first (with a listing loaded):** it renders a full "publish pack" of the *original, unimproved* text in code blocks with one warning line (`:633-634`) and an enabled primary "Download publish pack" button (`:669`). A host can export the bad listing and believe they're done.
- **Open tab 3/4/5 after tab 6:** the new evidence changes Fix-first cards (`:137`) but the existing draft isn't invalidated or marked stale. Compare `2-diagnose` (3 extra fixes) vs `2b` (14 more fixes): the ranked list silently reshuffles, and the ticked set changes, with no notice.
- Because `st.tabs` executes every tab on every rerun, tab 6 fires a hidden AI re-score (`:470-471`) and tab 8 builds a reply bank (`:641`) even when the host is on tab 1: latency and quota burn on every click, and any fallback warning from `:471` renders in a tab the host isn't looking at.
- Navigation is by instruction text: `:246, 311, 355, 392, 430`. `:355` says "Next: open 4 · Market check" even when the screen is empty.

### S1-2 · The "aha" moment is 5+ clicks deep and visually flat
`:190, 254, 445, 498, 531-537`

Path to the payoff today: Use sample → read caption → click tab 2 → Diagnose → (Simulate 3 guests, a secondary button below the fold at `:305`) → click tab 6 → Write new draft → scroll past description → Simulate again (`:498`) → scroll past the trust check → "Before and after" (`:534`) as four `st.metric`s. In `6-rewrite-personas-trust.png` the before/after block is at y≈2100 of 2576.
- The score card (`:263-268`) shows "5.2" in brand red with no verdict ("Needs work"), no benchmark, and three plain metrics beneath that look like a different component.
- "Why guests scroll past" (the most persuasive part) is a secondary button the host must find; it is not run with Diagnose.
- The new score card says "up from 5.2" in grey 14px (`:490`); the delta is the story and it's the smallest text on the card.

### S1-3 · The trust story contradicts itself on screen
`:468-483, 509-530, 639-647`; `core/trust.py`

- The draft (title "Newport 3BR Home · 5 Min Walk to the Beach", body "fast Wi-Fi") is shown first as finished copy; the check that says "⛔ fast Wi-Fi · Unsupported: guest review says Wi-Fi was slow" is ~1000px lower. The demo script's best line ("fast Wi-Fi is blocked outright") is undercut by the app showing it unblocked.
- Duplicate claims: "5 Min Walk" and "5-minute walk" are two rows, but the second has no confirm checkbox (`:522` dedupes on `c.key`), so the host can't tell whether ticking the first covers both.
- Truncated claim labels: "Parking for · Supported", "self check-in · Supported" read as broken.
- The 9.2 score is computed on the draft *including* the unsupported claims; applying safer wording (`:528-530`) resets `new_diagnosis` and can drop the score. The hero number isn't stable.
- Publish pack prints the unsafe text in code blocks (`:645-649`) under a yellow "4 claim(s) still need your confirmation in step 6" (`:643`) and still offers download.

### S1-4 · Sample photos are illustrations (demo credibility)
`data/photos/01_living.jpg … 04_garage.jpg` (640×480, flat vector art with burned-in captions)

- Gemini scores every photo 3–4/10 "because they are illustrations" (`docs/milestone-3-draft.md`, live checks). The photo coach, persona "Reacted to: cover photo", and the cover-photo fix all lean on images nobody believes.
- 640×480 is too small for a hero; `st.image(use_container_width=True)` upscales and blurs them.
- **Constraint for replacements:** `DemoService._photo_extras` (`core/ai.py:227-235`) keys `SAMPLE_PHOTO_FINDINGS` on photo name, and `load_sample` globs `data/photos/*.jpg`. Keep the exact filenames `01_living.jpg`, `02_bedroom.jpg`, `03_backyard.jpg`, `04_garage.jpg` or demo mode loses the outdoor shower / chairs / bikes findings.

### S1-5 · Demo fragility the presenter can trigger by accident
`core/ai.py:240-247`, `app.py:279, 564-566`

- Demo rewrite only uses the polished canned text if **all three** photo extras stay ticked (`all_sample_extras <= set(extras)`). Untick "Two bikes" live and the title becomes "Newport Stay · Outdoor shower" and the description is the original plus "Also included: …". Nothing warns about this.
- Demo-mode "Refine draft" (`:564`) does nothing except append "Demo mode: free-text changes are applied when a Gemini key is set" to the changes list. Typing a change on stage and getting the same draft back reads as a bug.

### S2-1 · First-run experience: no value proposition, sidebar leads with an API key
`:75-86, 177-178, 186-227`

- First screen (`1-your-listing.png`): an eyebrow "LISTING DOCTOR", the H1 "Fix your listing in minutes", 8 tabs, one red button and an expander. There is no statement of what the host gets (score, what to fix, rewrite, publish pack), no example result, no sense of time ("about 10 minutes" is in the doc, not the UI).
- The empty right column says "No listing loaded yet. Start with the sample to see the full flow." (`:226`): an empty state that describes the app's internals instead of the host's outcome.
- The first input in the sidebar is "Gemini API key" (`:79`) with placeholder "optional". A host doesn't know what Gemini is, and "optional" next to a password field signals "you're getting the lesser version".
- "Use sample: Maria's Newport home" (`:190`) loads data and then stops; the host must find tab 2. One click should get to a result.
- The H1 + eyebrow (`:177-178`) repeat on every tab and cost ~170px of vertical space each time.

### S2-2 · Walls of repeated text, weak hierarchy
`:274-276` vs `:283-299`; `:294-299`; `:518-521`; `:153-161`

- Diagnose shows the same six issues twice: "What we found" (`:275-276`) and then as Fix-first cards 1–5 with identical titles. Half the screen is duplicate.
- Each Fix-first card has three lines of equal weight; "Evidence (Listing text): Opening lines: "Welcome to our cozy home! This 3 bedroom…"" repeats verbatim on cards 3 and 4 (`2-diagnose…png`).
- Checkboxes sit in a separate 1/13 column (`:292-293`) floating outside the card, top-aligned, so the card isn't the click target and on narrow screens the box stacks above the card.
- Persona cards (`:153-161`): five labeled lines per card ("Why book:", "Blocker:", "First question:", "Reacted to:") all at body size. The verdict is the only thing that matters at a glance.
- Trust rows (`:518-521`): three lines each × 6 rows, emoji + bold + status + "Evidence:" + "Safer:" with no grouping by status.
- Tab 6 stacks tone radio, fixes expander, two buttons, draft, score, personas, trust check, before/after, word diff, report download, refine, download: 12 sections, 3 primary-looking actions, one page.

### S2-3 · Progress and state feedback
`:255, 306, 322, 371, 406, 446, 450, 471`

- Only `st.spinner` text; no step progress, no "done" state on steps, no persistent score. After leaving tab 2 the host can't see their score anywhere.
- "Compare all 3 tones" (`:449-451`) makes 6 AI calls (3 rewrites + 3 scores) behind one spinner, ~20–40 s live.
- The auto re-score at `:470-471` has no spinner at all; the UI just hangs.
- Ticking fixes in step 2 doesn't mark the existing draft stale in step 6.
- "Save listing" in the paste form (`:213`) means "use this listing", not "save to account" (`:243`); same verb, two meanings.

### S2-4 · Error and fallback messaging
`:121-132, 167-173, 84-86, 89, 113, 126, 172`

- Fallback (`:131`): "Live AI unavailable (…). Showing a demo-mode result instead; it uses rules, not Gemini." It appears once, inline, in whichever tab ran the call; the sidebar still shows green "**Live AI:** Gemini (gemini-3.5-flash)" (`:86`). Every later result is also demo but nothing persists that fact. For a pasted (non-sample) listing, the demo result is a generic template that looks like a weak AI answer.
- Raw exceptions shown to hosts: `f"Couldn't sign in: {e}"` (`:113`), `f"The AI call failed: {e}. Try again."` (`:126, 172`). Supabase / google-genai errors are JSON-ish and long.
- Two near-identical error helpers (`ai()` at `:121` and `run()` at `:167`) with different copy.
- "Accounts are off (no Supabase settings). Nothing is saved." (`:89`) is a config message shown to end users.
- "Start over" (`:115`) wipes everything with no confirmation.

### S2-5 · Technical sidebar
`:75-118`

Order today: logo, tagline, **Gemini API key**, **Demo mode (offline)** toggle, blue info box, divider, sign-in expander, divider, Start over. For a host, the useful items are "Sign in to save" and "Start over"; the key and mode switch are presenter/developer settings. The toggle label "(offline)" is wrong when the host has Wi-Fi; it means "no AI".

### S2-6 · Empty states
`:226, 252, 254 (pre-click), 317-319, 363-370, 400-405, 436, 578-589, 633-634`

Every empty state is a single `st.info` line or a lone button. Tab 2 before clicking: just "Diagnose my listing" with no preview of what you'll get. Market check: three empty text areas labeled "Competitor 1/2/3". Reviews: one empty text area. Guest replies: four example buttons with no explanation that these are *guest* questions the *host* receives. None uses art, a sample preview, or a one-line benefit.

### S2-7 · Mobile / narrow width (≤ 640px)
`:30, 180-183, 292, 331, 367, 535, 581`

- 8 tabs overflow horizontally; on a phone you see ~3 tab labels and no hint the rest exist.
- Sidebar collapses, hiding the demo/live state entirely.
- Fix-first `[1, 12]` columns stack: a lone checkbox, then the card.
- Photo strips (`st.columns(5)`, `:331`) stack into 10 full-width images (before + after) plus "Missing shot" boxes: ~4,000px of scroll.
- Before/after `st.columns(4)` metrics and the 3 persona cards stack without the "before vs after" pairing that makes them meaningful.
- `max-width:1150px; padding-top:3.5rem` (`:30`) wastes the first 56px on mobile.

### S2-8 · Accessibility
`:32-40, 145, 155, 164, 515, 336-337`

Measured contrast (WCAG 2.1, 4.5:1 needed for body text):

| Pair | Ratio | Result |
|---|---|---|
| `st.caption` (≈ `#737A8B`) on `#F7F3EC`: used for all "Next:", explanations, persona tally, photo labels | ≈3.9:1 | **Fails** |
| `.ld-before` `#8A8F99` on `#FFFFFF` (old title strikethrough) | 3.25:1 | **Fails** |
| `#B5452F` on `#F7F3EC` (labels, links) | 4.92:1 | Pass (barely) |
| `#9A6B1F` "Maybe" / Medium on `#FFFFFF` | 4.67:1 | Pass (barely) |
| `#5A6170` secondary on `#FFFFFF` | 6.22:1 | Pass |
| `#1B2A4A` on `#F7F3EC` | 12.9:1 | Pass |

Color-only or color-first signals:
- Score is red when low, green when high (`:32-33`) with no word ("Needs work" / "Strong"). Red/green is the worst pair for deuteranopia.
- Word diff: added words are only green + bold (`:39`); removed words have strikethrough (OK).
- Trust status relies on emoji glyphs (✅ 🟡 ⛔, `:515`); 🟡 is a yellow circle that screen readers announce as "yellow circle".
- Fix-first checkboxes are `label_visibility="collapsed"` with label "Apply" (`:293`): every checkbox is announced as "Apply" with no card context.
- Photos have no alt text (`st.image` without caption on `:242`); persona and score cards are raw HTML `div`s with no headings.

### S3-1 · Copy and tone
- Pluralization bugs: "1 reviews" (`:414, 420`), "claim(s)" (`:528, 643`), "4 more fixes" when it's 14 (fine) but "Apply safer wording to 4 claim(s)".
- Filenames shown as content: "Make 03_backyard your cover photo", "1. 03_backyard" in photo order (`:654`), "02_bedroom:" in retakes (`:344`).
- Defensive disclaimers stacked on every screen: "Impact and effort are estimates", "It's a simulation to spot blockers, not a booking forecast", "Photo scores are AI estimates, not measurements", "Simulated, not a forecast", "Direct publishing is out of scope for the MVP" (`:285, 304, 338, 506, 570`). One honest footnote is enough; "out of scope for the MVP" is internal language in front of a host.
- "Fix first" subcopy opens with "You don't need 40 suggestions", a line from the pitch deck that reads oddly in the UI.
- "What you have that they don't mention: Nothing yet. The rewrite can fix that." (`:390`) on the market screen, right after the reviews prove the host has an outdoor shower and bikes. Reads as the app not knowing her house.
- Market table uses "Competitor 1/2" instead of the competitors' titles; numbers right-aligned in a generic `st.dataframe`.
- Publish pack shows the description in monospace `st.code` (`:645-649`): it looks like source code, not a listing.

---

## 2. Redesign spec (buildable in Streamlit 1.68 today)

### 2.1 New flow: a 5-step guided stepper

Replace `st.tabs` with a session-state stepper. Only the current step's code runs (fixes the hidden re-score and the per-rerun cost).

| # | Step (label in header) | Required? | One primary action | Done when |
|---|---|---|---|---|
| 0 | **Start** (landing, no header) | – | "See Maria's makeover" (loads sample **and** runs Diagnose + guests) / secondary "Check my own listing" | `ss.listing` set |
| 1 | **Checkup** (was Diagnose + guests) | yes | "Fix these 3 things →" | `ss.diagnosis` set |
| 2 | **Evidence** (was Photo coach, Market, Reviews as 3 optional cards on one screen) | optional, skippable | "Continue to makeover →" (each card has its own small "Add" button) | always passable |
| 3 | **Makeover** (was Rewrite + trust + before/after) | yes | "Approve and build my pack →" (disabled until no ⛔ claims remain) | `ss.rewrite` approved |
| 4 | **Publish** (was Publish pack; Guest replies is a section at the bottom: "Answer guests from your facts") | – | "Download my publish pack" | – |

Rules:
- `ss.step` (int) + `ss.max_step` (furthest unlocked). Header pills for steps ≤ `max_step` are clickable; later ones are greyed with a tooltip "Finish Checkup first". No more "Run the diagnosis in step 2 first" dead ends.
- Each step ends with a sticky-ish footer row: `[← Back]` (secondary, left) and one primary `[Next action →]` (right). Exactly **one** `type="primary"` button per screen.
- Changing evidence or ticked fixes after a draft exists sets `ss.draft_stale = True`; Makeover shows a banner "Your fixes changed. [Update draft]".
- Implementation sketch:

```python
STEPS = ["Checkup", "Evidence", "Makeover", "Publish"]
ss.setdefault("step", 0); ss.setdefault("max_step", 0)

def go(n):
    ss.step = n; ss.max_step = max(ss.max_step, n); st.rerun()

if ss.step == 0: render_landing()
else:
    render_header()                 # 2.3 below
    [None, render_checkup, render_evidence, render_makeover, render_publish][ss.step]()
```

Header step pills: `st.segmented_control(" ", STEPS, selection_mode="single", default=STEPS[ss.step-1], label_visibility="collapsed")` with disabled-looking CSS for locked steps (reject clicks beyond `max_step` with `st.toast("Finish Checkup first")`), or plain HTML pills + `st.columns` of small buttons. Segmented control is the quickest.

### 2.2 Sidebar: move developer settings out of the host's way

```
🩺 Listing Doctor
For independent hosts

[ Sign in to save ]        (expander, as today)
[ Start over ]             (opens st.dialog: "Start over? Your current checkup and draft will be cleared." [Cancel] [Start over])

────────────
▸ Presenter settings       (collapsed expander, bottom)
    AI: ● Live (Gemini 3.5 Flash)  /  ● Sample mode
    Gemini API key [······]
    [x] Use sample mode
```
- Rename "Demo mode (offline)" → "Sample mode (no AI)". Hide the Supabase "Accounts are off" caption entirely when `store is None` (just don't render the sign-in expander).
- AI status chip moves into the main header (2.3) so it survives on mobile.

### 2.3 Persistent header (every step after landing)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ 🩺 Listing Doctor   Cozy 3BR Newport Home Near Town       [5.2] → [9.2]  │
│ ● Checkup ─── ○ Evidence ─── ○ Makeover ─── ○ Publish     ◦ Sample mode  │
└──────────────────────────────────────────────────────────────────────────┘
```
- Left: listing title (truncate 40 chars). Right: score chip(s): before chip always once diagnosed; after chip appears once a draft is scored, with an arrow.
- Mode chip: "Live AI" (green dot) or "Sample mode" (amber dot). When a call falls back, set `ss.fell_back = True` and the chip becomes "Sample results (AI unavailable)" in amber **for the rest of the session**, with a tooltip of the reason. Fixes the silent fallback.
- Replaces the H1 + eyebrow on inner steps (saves ~170px).

### 2.4 Design tokens

Keep the palette; it's warm and distinctive. Add semantic tokens and fix the two failing greys. Put this in the single `<style>` block (`app.py:27-44`) and **stop using `st.info/st.warning/st.success/st.error`** (they inject blue/yellow/green); use `callout()` below.

```css
:root{
  /* brand (unchanged) */
  --ld-brand:#B5452F;        /* terracotta: primary buttons, active step, "Before" score */
  --ld-brand-hover:#9A3A27;
  --ld-brand-tint:#FBEAE5;   /* removed-word bg, danger callout bg */
  --ld-ink:#1B2A4A;          /* body text, headings (12.9:1 on bg) */
  --ld-bg:#F7F3EC;           /* page */
  --ld-bg-2:#EFE8DC;         /* sidebar, pills, header band */
  --ld-surface:#FFFFFF;      /* cards */
  --ld-line:#E6DED0;         /* card borders, dividers */

  /* text greys: replace #8A8F99 and st.caption */
  --ld-muted:#5A6170;        /* 5.6:1 on bg, 6.2:1 on white: all secondary text */
  --ld-faint:#6B7180;        /* minimum grey for anything readable (≥4.5:1 on bg) */

  /* semantic */
  --ld-good:#2F7A55;   --ld-good-tint:#E3F2EA;   /* Book, Supported, After score */
  --ld-warn:#8A5A12;   --ld-warn-tint:#FFF4E0;   /* Maybe, Needs confirmation (7:1 on tint) */
  --ld-bad:#B5452F;    --ld-bad-tint:#FBEAE5;    /* Scroll past, Unsupported */

  /* type */
  --ld-font:"Source Sans 3", system-ui, sans-serif;  /* Streamlit default sans */
  --ld-display:56px; --ld-h1:32px; --ld-h2:22px; --ld-body:16px; --ld-small:14px; --ld-eyebrow:12px;
  --ld-eyebrow-track:1.5px;

  /* shape */
  --ld-radius:12px; --ld-radius-sm:8px; --ld-radius-pill:999px;
  --ld-shadow:0 1px 2px rgba(27,42,74,.06), 0 4px 12px rgba(27,42,74,.06);
  --ld-gap:16px; --ld-pad:20px;
}
.block-container{padding-top:1.5rem; max-width:1100px;}
@media (max-width:640px){ .block-container{padding:1rem .75rem;} :root{--ld-display:44px;} }
```
Also set `config.toml` `[theme]` to add `borderColor = "#E6DED0"` and `linkColor = "#B5452F"` (supported in 1.4x+), so native widgets match.

Fixes for the audit: `.ld-before` → `color:var(--ld-muted)`; every `st.caption` that carries meaning (Next hints, tallies, photo labels) → `st.markdown` with `.ld-small{color:var(--ld-muted);font-size:14px}`.

### 2.5 Component list

| Component | Build with | Spec |
|---|---|---|
| `header()` | `st.html` + `st.segmented_control` | 2.3. Band `background:var(--ld-bg-2); border-radius:var(--ld-radius); padding:12px 20px`. |
| `score_ring(value, label, tone)` | `st.html` (inline SVG) | 120px circle, stroke 10px, track `--ld-line`, arc `--ld-bad` (<6), `--ld-warn` (6–7.9), `--ld-good` (≥8). Number 40px/700 center, **word under it** ("Needs work" / "Getting there" / "Strong"). Never color alone. |
| `score_chip(before, after)` | HTML | pill, 14px/600: `5.2` on `--ld-bad-tint` → `9.2` on `--ld-good-tint`, arrow `→` in `--ld-muted`. |
| `fix_card(n, fix, why, impact, effort, area, key)` | `st.container(border=True)` + `st.checkbox(label=fix)` | Checkbox **label is the fix title** (fixes a11y and alignment). Under it one line: "**Why:** {short evidence}" truncated to 120 chars, then tags: `High impact` (bad-tint pill), `Quick` (bg-2 pill), `Title` (bg-2 pill). Full evidence in `st.popover("See evidence")`. Show top 3 only; "Show 11 more" expander. |
| `guest_card(persona, verdict, line, question)` | HTML card | Icon + persona (14px muted), verdict as a **pill with icon + word** (`✓ Book` good-tint, `~ Maybe` warn-tint, `✕ Scroll past` bad-tint), one sentence (blocker *or* reason), first question in italics. Drop "Reacted to:" into a hover `title=` attribute. |
| `guest_compare(before, after)` | `st.columns(3)` of mini-cards | Each persona: `✕ Scroll past → ✓ Book` with the one-line reason that changed. |
| `trust_row(claim, status, evidence, safer)` | `st.container(border=True)` | Group by status: **Blocked** (⛔ bad), **Confirm** (amber), **Checked** (collapsed, count only: "6 claims checked against your facts ✓"). Each row: claim as quoted chip, one evidence line, actions inline: `[Use "short walk"]` `[It's accurate]`. Dedupe claims by normalized text ("5 Min Walk" == "5-minute walk"). |
| `callout(kind, title, body)` | HTML | Replaces st.info/warning/success/error. `border-left:4px solid var(--ld-{kind}); background:var(--ld-{kind}-tint); padding:12px 16px; border-radius:var(--ld-radius-sm)`. Kinds: good, warn, bad, neutral (`--ld-bg-2`/`--ld-ink`). |
| `empty_state(img, title, body, action)` | `st.columns([1,2])`: `st.image` + text + button | Art 160px wide (assets 6–7), H2 title, one-sentence benefit, one button. |
| `copy_block(label, text)` | `st.text_area(disabled=False, height=auto)` + `st.code` hidden copy | For the publish pack use **proportional** text in a white card with a "Copy" button (`st.code(text, language=None)` only as the copy affordance, collapsed under "Copy text"). Description must not render in monospace. |
| `photo_tile(photo, label, score)` | `st.image(caption=...)` | Human labels ("Backyard with outdoor shower"), never filenames. Cover gets a `COVER` eyebrow badge. |
| `step_footer(back, primary_label, on_primary)` | `st.columns([1,1])` | Back = secondary left, primary right aligned (`st.columns(..., vertical_alignment="center")`). |

### 2.6 Screen specs

#### Screen 0: Landing (first run)

```
┌───────────────────────────────────────────────────────────────────────────┐
│ LISTING DOCTOR                                                            │
│                                                                           │
│ Get more bookings from the                ┌─────────────────────────────┐ │
│ listing you already have.                 │  [hero-before-after.png]    │ │
│                                           │  BEFORE           AFTER     │ │
│ In about 10 minutes: your score, the      │  "Cozy 3BR…"     "Newport…  │ │
│ 3 fixes that matter, a rewrite that only  │   5.2 ◔           9.2 ◕     │ │
│ says what's true, and a pack to paste     │  ✕✕~ guests      ✓✓✕ guests │ │
│ into Airbnb.                              └─────────────────────────────┘ │
│                                                                           │
│ [  See Maria's makeover  →  ]   (primary, runs load + checkup)            │
│  Check my own listing           (secondary text button → paste form)      │
│                                                                           │
│ ① Checkup   ② Evidence   ③ Makeover   ④ Publish                          │
│ Score and    Photos,       New title &   Copy-ready                       │
│ top fixes    reviews,      description,  pack + guest                     │
│              competitors   fact-checked  replies                          │
│                                                                           │
│ Nothing is published for you. Sign-in is optional.                        │
└───────────────────────────────────────────────────────────────────────────┘
```
- "See Maria's makeover" = `ss.listing = load_sample(); ss.diagnosis = ai(diagnose); ss.personas = ai(simulate); go(1)` inside one `st.status("Checking Maria's listing…", expanded=False)` that updates: "Scoring title and description ✓ / Scanning 4 photos ✓ / Showing it to 3 guests ✓". **One click to the aha.**
- "Check my own listing" opens the paste form full-width (no expander). Rename its button "Check this listing", not "Save listing". Photos uploader gets the hint "4–10 photos. Your best one first."

#### Screen 1: Checkup (Diagnose result)

```
┌───────────────────────────────────────────────────────────────────────────┐
│ [header: Cozy 3BR Newport Home Near Town · 5.2 · ●Checkup ○ ○ ○ · Sample] │
├───────────────────────────────────────────────────────────────────────────┤
│  ┌────────┐  Your listing scores 5.2 / 10: Needs work                     │
│  │  5.2   │  Title 4 · Description 5.5 · Amenities 6                      │
│  │Needs   │  Listings that book well in Newport score 8+.                 │
│  │ work   │                                                               │
│  └────────┘                                                               │
│                                                                           │
│  WHY GUESTS SCROLL PAST                    (3 simulated guests)           │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                       │
│  │Family weekend│ │Remote worker │ │Couple getaway│                       │
│  │✕ Scroll past │ │~ Maybe       │ │✕ Scroll past │                       │
│  │Can't tell how│ │No desk       │ │Title sounds  │                       │
│  │far the beach │ │mentioned     │ │like every    │                       │
│  │is            │ │              │ │other listing │                       │
│  └──────────────┘ └──────────────┘ └──────────────┘                       │
│                                                                           │
│  FIX THESE 3 FIRST                                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │ ☑ Put the beach in your title                                       │  │
│  │   Why: "Cozy 3BR Newport Home Near Town" doesn't say what's special │  │
│  │   (High impact) (2 min) (Title)                    See evidence ▸   │  │
│  ├─────────────────────────────────────────────────────────────────────┤  │
│  │ ☑ Open with the 5-minute walk to Easton's Beach                     │  │
│  ├─────────────────────────────────────────────────────────────────────┤  │
│  │ ☑ List what your photos show: outdoor shower, beach chairs, 2 bikes │  │
│  │   [✓ Outdoor shower] [✓ Beach chairs] [✓ Two bikes]  ← pills        │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│  ▸ 6 more fixes                                                           │
│                                                                           │
│  [← Back]                       [ Write my new listing → ]  (primary)     │
│                         or  Add photo, review & competitor evidence first │
└───────────────────────────────────────────────────────────────────────────┘
```
- Delete "What we found" (`:274-276`); the cards are the issues.
- Photo extras become `st.pills(..., selection_mode="multi", default=all)` inside fix card 3, with the caption "Untick anything that isn't really there." (Also fix the demo trap: if the presenter unticks one, fall back to the canned text minus that sentence, or at minimum show a `callout("warn")` "Sample mode writes the best draft with all three ticked.")
- Primary goes straight to Makeover (step 3); Evidence is the secondary link. This makes the demo path 2 clicks from landing to the rewrite.
- Rewrite fix titles as actions ("Put the beach in your title") rather than diagnoses ("Title doesn't name a standout feature") so every card reads as a to-do.

#### Screen 2: Evidence (optional)

Three equal cards in `st.columns(3)` (stack on mobile), each an empty state until used:

| Card | Empty state | After |
|---|---|---|
| **Photos** | thumbnail strip + "Find your best cover photo and what to reshoot." `[Review my photos]` | Cover pick with `COVER` badge, before/after order as **one row each, 4 tiles max**, retakes list. "Download shot list". |
| **Reviews** | art `empty-reviews.png` + "Paste past reviews. We'll find what guests love and the complaint to fix." `[Paste reviews]` `Use Maria's reviews` | 3 praise chips, top complaint with fix. |
| **Competitors** | art `empty-market.png` + "Paste up to 3 nearby listings to see where you rank." `[Add competitors]` `Use sample competitors` | "You rank **3rd of 3**" + mini bar per listing using competitor titles, gaps as pills. |

Each card shows a ✓ and "Added 2 new fixes to your list" toast (`st.toast`) when it changes Fix-first. Footer: `[← Back to checkup]` `[Continue to makeover →]`.

#### Screen 3: Makeover (Before/After reveal)

Order is the fix for S1-2 and S1-3: **trust check runs before the reveal**, and the reveal is the first thing on screen.

```
┌───────────────────────────────────────────────────────────────────────────┐
│ [header: … 5.2 → 9.0 · ✓Checkup ✓Evidence ●Makeover ○Publish]            │
├───────────────────────────────────────────────────────────────────────────┤
│  Tone: ( Warm & casual | Polished | Short & punchy )   ← segmented        │
│                                                                           │
│  ┌───────────── BEFORE ─────────────┐  ┌───────────── AFTER ─────────────┐│
│  │ [01_living cover, desaturated]   │  │ [03_backyard cover, full color] ││
│  │ Cozy 3BR Newport Home Near Town  │  │ Newport 3BR · Short Walk to     ││
│  │ Welcome to our cozy home! This 3 │  │ Easton's Beach                  ││
│  │ bedroom, 2 bath house is a great │  │ A bright three-bedroom home a   ││
│  │ place for families and groups…   │  │ short walk from Easton's Beach… ││
│  │ Wifi · Kitchen · Washer · Parking│  │ + Outdoor shower + Beach chairs ││
│  │                                  │  │ + Two bikes                     ││
│  │        ◔ 5.2  Needs work         │  │        ◕ 9.0  Strong   (+3.8)   ││
│  │  ✕ Family  ~ Remote  ✕ Couple    │  │  ✓ Family  ✕ Remote  ✓ Couple   ││
│  └──────────────────────────────────┘  └─────────────────────────────────┘│
│   Title +5 · Description +4 · Amenities +3        ▸ See every word changed│
│                                                                           │
│  FACT CHECK  ✓ 6 claims match your facts                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │ ⛔ Removed "fast Wi-Fi": 2 reviews say the Wi-Fi was slow.          │  │
│  │    We wrote "Wi-Fi" instead. Add your measured speed to say more.   │  │
│  ├─────────────────────────────────────────────────────────────────────┤  │
│  │ ? "5-minute walk to Easton's Beach": is that accurate?              │  │
│  │    [ Yes, it's 5 minutes ]   [ Keep "short walk" ]                  │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  Want a change?  [ Mention the outdoor shower first          ] [Update]  │
│                                                                           │
│  [← Back]                          [ Approve and build my pack → ]        │
└───────────────────────────────────────────────────────────────────────────┘
```
Behavior:
- On entering Makeover (or tone change), run in one `st.status`: write draft → `check_rewrite` → **auto-apply safer wording for Unsupported claims** and for Confirm claims that aren't confirmed yet → score that safe draft → simulate guests. The draft shown is always the trustworthy one; confirming "Yes, it's 5 minutes" swaps the exact phrase back in and re-scores. The score can only go *up* when the host confirms facts, which is the right emotional direction.
- The guest simulation on the new draft runs automatically (it's 1 call); "Simulate the same 3 guests" button is removed.
- "Compare all 3 tones" becomes the tone segmented control; each tone is generated lazily on first selection and cached in `ss.drafts[tone]`.
- Demo-mode refine: disable the input with placeholder "Live AI needed to edit by instruction" instead of a no-op.
- Score history chart, report download and "Save report" move to Publish.
- Mobile: the two columns stack; put a 40px "BEFORE / AFTER" sticky eyebrow on each so the pairing survives.

#### Screen 4: Publish

- Top: `callout("good", "Your listing is ready", "Copy each part into Airbnb's listing editor, top to bottom.")`. If any claim is still unconfirmed, it was already softened, so no blocking warning is needed.
- Numbered sections, each a white card with a **Copy** button: 1 Title, 2 Description (proportional font), 3 Amenities (pills + copy), 4 Photo order (thumbnails with human labels, COVER badge, no checkboxes), 5 Checklist (top 3 fixes as `st.checkbox` the host ticks as they go).
- Primary: "Download my publish pack". Secondary: "House manual (printable)", "Before/after report".
- Section "**Answer guest questions from your facts**" (was tab 7) below, with the four example chips as `st.pills` and the chat. Flagged questions use `callout("warn", "Not in your facts yet", …)` with the inline teach form.
- If the host somehow lands here without a draft (only possible via saved session), show the empty state: "Your pack builds from your new listing. [Go to makeover]" and **no** download button.

### 2.7 Copy rewrites (key strings)

| Where | Now | New |
|---|---|---|
| `:178` H1 | Fix your listing in minutes | Get more bookings from the listing you already have. |
| `:190` | Use sample: Maria's Newport home | See Maria's makeover → |
| `:202` | Or paste your own listing | Check my own listing |
| `:213` | Save listing | Check this listing |
| `:226` | No listing loaded yet. Start with the sample to see the full flow. | (landing replaces this) |
| `:79-81` | Gemini API key / optional / Demo mode (offline) | (inside "Presenter settings") Gemini API key / Sample mode (no AI) |
| `:84` | **Demo mode.** Rules and saved results stand in for Gemini. Add a key for live AI. | Header chip: "Sample mode": tooltip "Results come from built-in rules, not live AI." |
| `:131` | Live AI unavailable (…). Showing a demo-mode result instead; it uses rules, not Gemini. | Toast + persistent chip: "AI is busy right now, so you're seeing sample results. Your work is kept." |
| `:126, :172` | The AI call failed: {e}. Try again. | "That didn't work. Try again in a minute." (log `e`, show it only under Presenter settings) |
| `:113` | Couldn't sign in: {e} | "That email and password didn't match. Try again or create an account." |
| `:252` etc. | Load a listing in step 1 first. | (unreachable with gating) |
| `:264` | LISTING SCORE / 10 | Your listing scores 5.2 / 10: Needs work |
| `:283-285` | Fix first / You don't need 40 suggestions… | Fix these 3 first / "Ranked by how much each one should help. Tick the ones you want in your new listing." |
| `:302-304` | Why guests scroll past / Three simulated guests… | Why guests scroll past / "Three typical guests see only what search shows: your cover photo, title and first two lines." |
| `:300` | 3 fixes ticked. Ticked fixes go into the rewrite in step 6. | (drop; primary button reads "Write my new listing with 3 fixes →") |
| `:497` | Would guests book it now? | (merged into reveal: "Now 2 of 3 guests would book") |
| `:509-511` | Trust check / The AI isn't allowed… | Fact check / "✓ 6 claims match your facts" + rows only for what changed |
| `:528` | Apply safer wording to 4 claim(s) | (automatic) |
| `:390` | Nothing yet. The rewrite can fix that. | "Your outdoor shower and bikes: they don't mention theirs." (feed confirmed extras + review praise into advantages) or hide the column when empty |
| `:414, 420` | · 1 reviews | · 1 review (`f"{n} review{'s' if n != 1 else ''}"`) |
| `:570` | Copy into Airbnb's listing editor. Direct publishing is out of scope for the MVP. | Paste each part into Airbnb's listing editor. |
| `:612` | Not in your listing facts. Flagged for you to answer. | "Your facts don't cover this yet. Answer once and we'll reuse it." |
| Photo labels | 03_backyard | Backyard with outdoor shower (map in `core/photos.py` or a `label` field in the sample JSON) |

### 2.8 Build order for today (≈ 5–6 hours)

1. Tokens + `callout()` replacing `st.info/warning/success/error` (30 min).
2. Stepper skeleton: `ss.step`, header, footer, render functions wrapping the existing tab bodies; delete `st.tabs` (90 min). Most existing code moves unchanged into functions.
3. Landing with one-click "See Maria's makeover" via `st.status` (45 min).
4. Makeover reveal: two-column before/after + auto safer wording + auto guest re-run (90 min).
5. Checkup: delete duplicate issues list, fix-card component, extras as pills (45 min).
6. Swap in generated photos (same filenames), copy fixes, pluralization (30 min).
7. Re-run `python run.py test`: `tests/test_core.py` has an `AppTest` click-through that addresses tabs/buttons by label; it will need updating to the new labels and `ss.step` navigation.

Cut if short on time: Evidence screen redesign (keep the three old tab bodies stacked under three `st.expander`s), score ring SVG (use the existing `.ld-score` plus a word label), mobile sticky eyebrows.

---

## 3. Image assets to generate

General rules for all photos: photorealistic, shot like a professional real-estate photographer on a full-frame camera with a 16–24mm lens at chest height, natural daylight, straight verticals, no people, no text, no watermarks, no logos, New England coastal style (white shiplap or painted walls, light oak floors, navy and sand accents), consistent house across shots. Export at 1600×1200 (4:3) and keep **the existing filenames** so `DemoService` findings and `load_sample()` keep working. Keep the old illustrations in `data/photos/_illustrations/` for the tests if any assert on them.

| # | Filename | Aspect | Prompt |
|---|---|---|---|
| 1 | `data/photos/01_living.jpg` | 4:3 (1600×1200) | Photorealistic real-estate interior photo of the living room of a 3-bedroom vacation rental house in Newport, Rhode Island. Bright late-morning daylight through two large double-hung windows with white trim. Light oak floors, white painted shiplap walls, a slipcovered linen sofa in off-white with navy and sand throw pillows, a woven jute rug, a round reclaimed-wood coffee table with a small stack of coastal books and a ceramic bowl of sea glass, a navy armchair, a framed black-and-white print of a sailboat. Doorway on the right hints at a kitchen. Shot from a corner at chest height with a 20mm lens, straight verticals, tidy and inviting but lived-in, no people, no text, no logos. |
| 2 | `data/photos/02_bedroom.jpg` | 4:3 (1600×1200) | Photorealistic real-estate photo of the primary bedroom of a Newport, Rhode Island beach-town house. Queen bed with crisp white linens, a pale blue knit throw folded at the foot, two linen pillows and one striped navy pillow, a white-painted wooden headboard, matching nightstands with ceramic lamps, a window with sheer white curtains showing soft daylight and a glimpse of green trees, light oak floor, a small woven bench at the end of the bed. Shot from the doorway at chest height so the whole room fits, 18mm lens, straight verticals, calm and airy, no people, no text. |
| 3 | `data/photos/03_backyard.jpg` (this becomes the cover) | 4:3 (1600×1200) | Photorealistic real-estate photo of a private fenced backyard of a gray cedar-shingled Cape Cod style house in Newport, Rhode Island, golden late-afternoon light. In the foreground on green lawn, four striped beach chairs (navy and white) folded open in a row with two rolled beach towels. On the right, a cedar-wood enclosed outdoor shower attached to the house with a visible chrome rain showerhead and a slatted teak floor, a hook with a white towel. White hydrangeas along the fence, a small bluestone patio. Clear blue sky with a few clouds suggesting the ocean is nearby. Shot at chest height with a 20mm lens, straight verticals, inviting summer mood, no people, no text, no logos. |
| 4 | `data/photos/04_garage.jpg` | 4:3 (1600×1200) | Photorealistic photo of a clean, organized detached garage of a Newport, Rhode Island beach house, wide door open to late-afternoon daylight. Two adult cruiser bicycles (one sage green, one cream) with front baskets and helmets hanging on the handlebars, parked side by side on a kickstand. On a wall rack: four folded beach chairs, a beach umbrella, a sand toy bucket. Painted white walls, sealed concrete floor, pegboard with a bike pump. Neat and ready for guests, shot at chest height with a 20mm lens, straight verticals, no people, no text, no brand logos on bikes. |
| 5 | `assets/before/01_living_before.jpg` (optional "before" cover for the reveal) | 4:3 (1600×1200) | The same Newport vacation-rental living room as a typical mediocre host phone photo: taken vertically-tilted from a low angle in the middle of the room, dim overcast light with the overhead light on making a yellow cast, windows blown out white, slightly crooked horizon, sofa cushions slumped, a laundry basket and a TV remote visible, cluttered coffee table, no styling. Realistic smartphone image quality, slightly soft, no people, no text. Must clearly be the same room, sofa and rug as the professional version. (Use `flashedit` with `01_living.jpg` as reference for consistency.) |
| 6 | `assets/hero-before-after.png` | 16:10 (1600×1000) | Clean editorial illustration for a web app hero, flat-but-dimensional style with soft paper texture, warm palette: terracotta #B5452F, cream #F7F3EC, sand #EFE8DC, deep navy #1B2A4A, sage green #2F7A55. Two smartphone screens side by side showing a vacation-rental listing card. Left phone: a dull, gray-toned listing card with a dim living-room thumbnail and a small terracotta gauge reading low. Right phone: a bright listing card with a sunny backyard thumbnail showing beach chairs and an outdoor shower, a green gauge reading high, and three small guest avatar circles with check marks. A gentle curved arrow from left to right. Subtle coastal hints in the background: dune grass, a distant lighthouse. No readable text, no logos, generous empty space on the left for headline overlay. |
| 7 | `assets/empty-reviews.png` | 1:1 (800×800) | Small spot illustration for an empty state, same style and palette as the hero (terracotta #B5452F, cream #F7F3EC, navy #1B2A4A, sage #2F7A55), transparent or cream background. Three overlapping speech-bubble cards, each with a row of small stars, one with a tiny heart and one with a small Wi-Fi symbol, floating above a beach chair. Simple shapes, no readable text, centered with padding. |
| 8 | `assets/empty-market.png` | 1:1 (800×800) | Small spot illustration for an empty state, same style and palette as the hero. Three small listing cards arranged like a podium on a cream background; the middle one highlighted with a terracotta outline and a small magnifying glass hovering over it; tiny house icons on each card, one with a beach umbrella. Simple shapes, no readable text, centered with padding. |

vuegen tips: generate 1–4 in one session with the first image as a reference for the rest (same house, same palette), then use `flashedit` for asset 5 from asset 1. After swapping, re-run the photo coach live once: the cover should still be `03_backyard` and the extras should still be outdoor shower, beach chairs, bikes.

---

## Appendix: evidence index

- Screenshots reviewed: `1-your-listing`, `2-diagnose-fix-first-personas`, `2b-fix-first-with-all-evidence`, `3-photo-coach`, `4-market-check`, `5-reviews`, `6-rewrite-personas-trust`, `7-guest-replies`, `8-publish-pack`.
- Contrast ratios computed with the WCAG 2.1 relative-luminance formula; the `st.caption` colour is approximated as the theme text colour at 60% over the background.
- Demo-mode behaviors cited from `core/ai.py:188-260` (`DemoService.diagnose`, `_photo_extras`, `rewrite`).
