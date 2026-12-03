# Listing Doctor: Milestone III working draft

Status: draft sections for the Milestone III PDF. Scores below come from demo mode unless marked live. Targets in the metrics section are hypotheses, not results.

## Positioning

Listing Doctor is a listing operating system for independent hosts. It isn't a generic rewrite button: listing facts, photo evidence, competitor gaps and word-for-word guest review quotes drive every recommendation.

North star: a host gets a bookable listing in about 10 minutes and knows exactly what to fix first.

Workflow: **prove** what is weak, **fix** the highest-impact issues first, **publish** a copy-ready makeover pack, and **learn** from guest questions and reviews after each stay.

Persona: Maria, an independent host self-managing 1 to 3 rentals in a competitive vacation market like Newport, RI. She wants more bookings without paying a consultant and without sounding like every other listing.

## Storyboard (8 steps)

1. **Your listing.** Maria signs in (optional) and loads a saved listing, pastes her title, description, amenities, house facts and photos, or loads the sample.
2. **Diagnose.** The app scores the listing out of 10 on title, description and amenities, shows extras seen in her photos, and builds the **Fix-first board**: ranked fix cards, each with its evidence, impact, effort and the part of the listing it affects. The top 3 start ticked. **Why guests scroll past** shows three simulated guests (Family Weekend, Remote Worker, Couple Getaway) reacting only to what search shows.
3. **Photo coach.** A before and after strip of her first five photos as a story (cover, living space, sleep, kitchen, outdoor), retakes with phone instructions, missing shots, and a downloadable shot list.
4. **Market check.** Up to three competing listings are scored with the same rubric; Maria sees her rank and what competitors show that she doesn't.
5. **Reviews.** Her past reviews are grouped into praise and complaints, with counts, exact quotes and a fix for each complaint.
6. **Rewrite.** The draft works on her ticked fixes. She compares tones, sees the score change and every word that changed, re-runs the three guests on the new draft, and passes the **trust check**: every claim is checked against her facts, photos and reviews, distances wait for her confirmation, and one click applies safer wording.
7. **Guest replies.** Replies come only from her house facts, in the guest's language. A reply that would promise something the facts don't back becomes a holding reply. A question her facts don't cover is flagged; she answers it once and the answer is reused.
8. **Publish pack.** Copy-ready title, description and amenities, the photo order and top-fix checklists, a guest reply bank, and a printable house manual with placeholders for anything she hasn't given. Downloaded as text or PDF. **Keep it fresh** adds summer, fall and off-season versions of the title and opening (built only from her facts and trust-checked) and a 14-day A/B test plan she tracks by hand in Airbnb's own stats.

Changed from Milestone I: no Airbnb link import (step 1 is paste), no publish to Airbnb (step 8 is a download), and guests do not message the app directly (Maria pastes their questions).

## Demo script

Maria loads her Newport listing. Diagnose scores it low (3.3 / 10 in Charles's live run on the deployed app; 5.2 in demo mode). Fix-first says: change the title and the cover photo first, list the beach chairs and bikes her photos show, photograph the outdoor shower her facts mention but no photo shows, and fix the Wi-Fi complaint repeated in her reviews. The guest simulator shows the family guest scrolling past because the beach distance is unclear. The rewrite adds the walk to the beach, and the trust check holds "5-minute walk" until Maria confirms it, while "fast Wi-Fi" is blocked outright because two reviews say the Wi-Fi was slow. Re-running the guests, the family and the couple now book; the remote worker still scrolls past until the Wi-Fi is fixed. The publish pack exports the new listing, photo order, reply bank and house manual.

Presentation lines:
- "Hosts don't need 40 AI suggestions. They need the first 3 fixes that matter."
- "Before Maria rewrites anything, she sees why three different guests would book or scroll past."
- "The AI isn't allowed to make the listing sound better by making things up."

## UML diagrams

Sources in `docs/uml/*.puml` (PlantUML), rendered to PNG.

- `use-case-listing.png` (1 of 2, listing improvement): Host is the primary actor; Gemini AI service is a secondary system actor. Diagnose listing includes Scan photos; Rewrite listing includes Check claim trust and is extended by Compare tones and Refine draft; Export publish pack includes Generate house manual. View fix priorities, Simulate guest personas, Review photos and shot list, Compare with market, and Analyze guest reviews are separate use cases.
- `use-case-guest.png` (2 of 2, accounts and guest communication): Gemini and Supabase are secondary system actors. Draft guest reply includes Check reply claims and is extended by Flag question for host, which is extended by Teach answer. Save work and view history includes Sign in. Use saved reply bank is a separate use case.
- `activity.png`: prove, fix, publish flow with optional persona, photo, market and review steps (decisions with `[skip]` guards and merges), a tone branch, the review loop (confirm claims, apply safer wording or refine; `[needs change]` / `[approved]`), the publish pack, and a save step guarded by `[signed in]`.
- `activity-guest.png`: replies from facts pass a claim check (`[reply promises something facts don't back]` becomes a holding reply); unanswered questions are flagged and, if the host answers, saved as house facts.
- `component.png`: the Streamlit UI uses the AI service interface (GeminiService or DemoService), the persona simulator, the account store, and a group of rules engines with no AI calls (fix-first, trust guardrail, photo storyboard, publish pack, report, market check, review mining). GeminiService calls the Gemini API; the store calls Supabase.

Open question for the team: Milestone I showed Guest as an actor. In the current scope guests never use the app, so both use case diagrams show only the host and a note. Confirm this before submitting.

## Anticipated user needs

Evidence is the automated test suite (38 tests, `python run.py test`) unless noted.

| User need | How the app meets it | Status |
|---|---|---|
| "Tell me what to fix first" | Fix-first board ranks findings by impact, then what guests see first, then effort; every card cites evidence | Tested: a repeated review complaint and an unconfirmed photo extra rank above wording polish; no card lacks evidence |
| "Show me why guests scroll past" | Three simulated guests react only to cover, title, first lines and amenities | Tested in demo mode: every reaction cites something the guest was shown; the family persona scrolls past on the original and the booking count rises after the rewrite. Live version not yet run |
| "Stop me from overclaiming" | Trust check on the rewrite and on guest replies | Tested: unsupported distances, amenities, "luxury", "quiet" and review-contradicted "fast Wi-Fi" are flagged; supported claims pass; confirmed distances pass; unbacked replies become holding replies |
| "Give me a finished pack I can paste and print" | Publish pack and house manual | Tested: the export contains title, description, amenities, photo order, top 3 fixes, reply bank, house manual, and placeholders for missing facts; emergency contact is never invented |
| "Tell me exactly which photos to retake" | Photo storyboard and shot list | Tested: no duplicate or dropped photos even with a bad AI answer; retakes and missing shots (exterior, kitchen, workspace) appear |
| Choosing a voice | Three tones compared side by side with scores | Tested |
| Extras the host forgot | Photo scan; only ticked extras reach the rewrite | Tested |
| Knowing how they compare | Market check ranks against pasted competitors; won't suggest what facts rule out | Tested |
| Knowing what guests value | Review mining with counts and exact quotes | Tested: every quote is copied from a review |
| Proving the change helped | Score changes, word diff, report, score history | Tested (history tested live against Supabase with two accounts) |
| Questions the listing can't answer | Flag, teach once, reuse | Tested |
| International guests | Replies in the guest's language | Not tested: prompt rule only, live check pending |
| Coming back later | Email sign-in, row level security | Partially tested: live test of save, load and isolation on Dec 1; no automated test against the real database |
| AI outages or quota | Any failed live call reruns in demo mode with a clear message | Tested: full flow with the quota exhausted |
| No key or no Wi-Fi | Demo mode | Tested |
| "Keep my listing fresh without making things up" | Seasonal versions from the host's facts, trust-checked | Tested in demo mode: no unsupported claims; a listing with no beach facts gets no beach wording. Live version not yet run |
| "Did my change actually work?" | A/B plan and a verdict from the host's own numbers | Tested: too early under 100 views per variant, clear winner, no clear winner |
| Families and guests with limited mobility | Clarity check (stairs, workspace, crib, parking, quiet hours) and flags on vague "family-friendly", "easy access", "remote work" | Tested |
| "I need to print it" | PDF export of the pack and manual | Tested: valid PDF, odd characters don't crash it |
| Too-short listings | Warnings when the title, description or amenities are too thin (added by Declan) | Tested |

Not handled yet: notifications for flagged questions, saving photos to the account, very short listings (not checked), importing from or publishing to Airbnb.

## Product metrics (targets are hypotheses, not results)

| Metric | Definition | Hypothesis to test |
|---|---|---|
| Activation | Host completes Diagnose | Most hosts who load a listing run Diagnose |
| Fix adoption | Host keeps or ticks at least 3 Fix-first cards | Ranked cards with evidence get acted on more than a flat list |
| Publish intent | Host downloads or copies the publish pack | Hosts who see the persona before and after are more likely to export |
| Quality lift | Score change from original to rewrite | Rewrites built from ticked fixes score higher than untargeted rewrites |
| Learning loop | Host teaches a guest answer or adds reviews after a stay | Taught answers reduce repeat flagged questions |
| Retention | Host returns after a stay to mine reviews and refresh | Signed-in hosts return more than anonymous ones |

## Business model (estimates for the classroom model; prices not agreed)

- **Free:** diagnosis, score, top fixes, demo rewrite. Builds trust.
- **Makeover Pack (one-time, paid):** full rewrite, photo storyboard, market gaps, review mining, publish pack and house manual. The publish pack is the deliverable that feels worth paying for.
- **Host Pro (subscription):** score history, review mining after each stay, saved reply bank, and later seasonal refresh.

Price points are still to be set by the team; any number shown in the presentation is an estimate with its assumptions stated.

## Live AI cost of the new features

Fix-first, trust check, photo storyboard, publish pack, A/B planner and PDF export use rules only (0 Gemini calls). Seasonal refresh uses 1 call. The persona simulator uses 1 call per run: 1 in Diagnose and 1 optional on the new draft. The photo storyboard reuses the existing photo coach call.

Nothing from the P1 list was cut: seasonal refresh, the A/B planner, the family and accessibility clarity check and PDF export were built on Dec 2.

## Sample photos

The sample listing (Maria's Newport home) is fictional. Its four photos are real, freely licensed photos from Wikimedia Commons (CC BY 2.0, CC0, CC BY-SA 4.0), credited in `data/photos/CREDITS.md`: a real vacation-rental living room, a double bedroom, an Adirondack chair above a New England beach, and two bikes on a cabin porch. They replace the earlier drawn illustrations. Airbnb listing photos were not used: they belong to the hosts.

## Live Gemini run (Dec 1, 2026, sample Newport listing, gemini-3.5-flash)

`gemini-2.5-flash` is closed to new API users, and `gemini-3.8-flash` / `gemini-3.7-flash` returned 503 (high demand), so the app now defaults to `gemini-3.5-flash`.

- Diagnose: 4.0 / 10 (title 5, description 3, amenities 4), about 7 seconds. Photo scan found: outdoor shower, bicycles, outdoor seating / lawn chairs.
- Rewrite, re-scored by Gemini: Warm and casual 7.7, Polished and upscale 7.0, Short and punchy 8.0.
- Guest replies: parking, beach distance and pets answered from the house facts; "Is there a hot tub?" and "What is the door code?" flagged for the host.
- Live scores vary between runs, because Gemini judges against the rubric each time. These replace the demo-mode 5.2 to 9.2.

### Later live checks (Dec 1, 2026)

- Photo coach, about 16 seconds: cover = backyard; order backyard, living room, bedroom, garage; missing shots: kitchen, front of the house with parking, the other bedrooms and bathrooms. Every photo scored 3 to 4 because the sample photos are illustrations, and Gemini said so. Real photos are needed for a convincing live demo.
- Deployed app (listing-doctor.streamlit.app): live Diagnose on the sample scored 3.3 / 10 with photo-scan flags (run by Charles).
- Gemini free tier allows 20 requests per model per day; a full sample run uses about 10. The quota error named `gemini-3.6-flash`, so Google appears to serve 3.5 requests with 3.6.
- Not yet verified live: guest replies in other languages, market check, review mining.

## Screenshots (demo mode, captured Dec 1, 2026)

In `docs/screenshots/`, one per step: `1-your-listing`, `2-diagnose-fix-first-personas`, `2b-fix-first-with-all-evidence`, `3-photo-coach`, `4-market-check`, `5-reviews`, `6-rewrite-personas-trust`, `7-guest-replies`, `8-publish-pack`. They show demo-mode results (rules, not Gemini); live screenshots are still to be taken once the Gemini quota allows.
