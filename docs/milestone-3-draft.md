# Listing Doctor: Milestone III working draft

Status: draft sections for the Milestone III PDF. Scores below come from demo mode unless marked live.

## Storyboard (current scope)

Maria hosts a 3BR summer rental in Newport, RI. Her bookings trail similar homes and her listing reads like everyone else's.

1. **Sign in and load.** Maria signs in with her email (optional) and loads a saved listing, pastes her title, description, amenities, house facts and photos, or loads the sample listing.
2. **Diagnose.** The app scores her listing out of 10 on title, description and amenities, lists the problems, and shows extras seen in her photos but missing from the listing. Maria ticks the extras that are really there.
3. **Photo coach.** The app picks her cover photo, suggests an order, scores each photo with a specific fix, and lists shots she is missing.
4. **Market check.** Maria pastes up to three competing listings. The app scores all of them with the same rubric, shows her rank, and lists what competitors show that she doesn't.
4b. **Reviews.** Maria pastes her past guest reviews. The app groups what guests love and what they dislike, with how many reviews mention each and an exact quote, plus a fix for each complaint.
5. **Rewrite.** Maria picks a tone, or compares all three tones side by side and picks the best draft. The draft uses her confirmed extras, fixes the market gaps and features what guests praise. She sees the score change per category and every word that changed, and can ask for a change ("mention the 5-minute walk to the beach").
6. **Download and save.** Maria downloads the new listing and a before and after report. If she is signed in, the report is saved and her score history appears as a chart.
7. **Guest replies.** When a guest asks "Is there parking?", Maria pastes the question and gets a reply drawn only from her house facts, in the guest's language. A question her facts don't cover ("Is there a hot tub?") is flagged. Maria answers it once, the answer becomes a house fact, and the next guest who asks gets it automatically.

Changed from Milestone I: no Airbnb link import (step 1 is paste), no publish to Airbnb (step 6 is download), and guests do not message the app directly (Maria pastes their questions).

## UML diagrams

Sources in `docs/uml/*.puml` (PlantUML), rendered to PNG.

- `use-case.png`: Host is the primary actor; Gemini AI service and Supabase are secondary system actors. Diagnose listing includes Scan photos; Save work and view history includes Sign in; Rewrite listing is extended by Refine draft and Compare tones; Draft guest reply is extended by Flag question for host, which is extended by Teach answer. Review photos, Compare with market, Analyze guest reviews, and Download listing and report are separate use cases.
- `activity.png`: listing flow with optional photo, market and review steps (decisions with `[skip]` guards and merges), a `[compare tones]` / `[single tone]` branch, the refine loop (`[needs change]` / `[approved]`), and a save step guarded by `[signed in]`.
- `activity-guest.png`: guest-reply flow: `[answer in facts]` replies in the guest's language; `[else]` flags the question, and if the host answers, the answer is added to the house facts and saved when signed in.
- `component.png`: Streamlit UI uses the AI service interface (provided by GeminiService and DemoService), the report, market, review mining and store modules, and the models. GeminiService calls the external Gemini API; the account store calls Supabase (Auth and Postgres with row level security). No RAG or Airbnb integration.

Open question for the team: Milestone I showed Guest as an actor. In the current scope guests never use the app, so the diagram shows only Host and a note. Confirm this before submitting.

## Anticipated user needs

Handled in the app today (checked in the code, 20 automated tests):

- **Choosing a voice.** Three tones, and a side-by-side comparison with a score for each so the host picks with evidence.
- **Extras the host forgot.** The photo scan lists features visible in photos but missing from the text. The host unticks anything that isn't really there; the rewrite only uses the extras left ticked (tested).
- **Not knowing which photo to lead with.** The photo coach picks the cover and an order, and if the AI returns a repeated or missing photo number, the order is corrected so no photo is lost (tested).
- **Not knowing how they compare.** The market check ranks the listing against pasted competitors and lists gaps. It won't suggest something the house facts rule out (no "pet friendly" when the facts say no pets; tested).
- **Knowing what guests actually value.** Review mining counts themes across reviews and quotes them exactly, so the listing can lead with what real guests praised (tested: every quote is copied from a review).
- **Proving the change helped.** Score changes per category, a word-level diff, a downloadable report, and a saved score history.
- **Questions the listing can't answer.** Guest replies come only from the house facts. Anything else is flagged; the host answers once and the app reuses the answer (tested). The prompt forbids guessing about safety, access codes or prices.
- **International guests.** Replies come back in the guest's language (prompt rule; to be verified live).
- **Coming back later.** Optional email sign-in saves listings, reports and taught answers. Row level security keeps each host's data private; tested live with two accounts and a signed-out visitor.
- **Follow-up edits.** The host can ask for a specific change and refine the draft (live mode only).
- **Incomplete input.** The paste form requires at least a title and a description.
- **AI failures.** Network, quota or bad-key errors show a plain message and suggest demo mode instead of crashing.
- **No key or no Wi-Fi.** Demo mode runs the full sample flow offline, clearly labelled in the sidebar.
- **Pasted text with odd characters.** Listing text and AI output are escaped before display (tested).

Not handled yet:

- Very short listings or listings with no photos (the flow runs, but the advice has not been checked).
- Notifications or reminders for flagged guest questions.
- Saving photos to the account (photos stay on the device).
- Importing from or publishing to Airbnb.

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
