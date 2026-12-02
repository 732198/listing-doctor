# Listing Doctor: Milestone III working draft

Status: draft sections for the Milestone III PDF. Scores below come from demo mode unless marked live. Live Gemini numbers are still to be recorded.

## Storyboard (current scope)

Maria hosts a 3BR summer rental in Newport, RI. Her bookings trail similar homes and her listing reads like everyone else's.

1. **Load.** Maria opens Listing Doctor and pastes her title, description, amenities, house facts and photos (or loads the sample listing).
2. **Diagnose.** The app scores her listing out of 10 on title, description and amenities, lists the problems, and shows extras seen in her photos but missing from the listing. Maria ticks the extras that are really there.
3. **Rewrite.** Maria picks a tone. The app writes a new title and description using her confirmed extras and re-scores it. If she wants a change ("mention the 5-minute walk to the beach"), she types it and the draft is refined.
4. **Download.** Maria downloads the new listing as a text file and pastes it into Airbnb's listing editor.
5. **Guest replies.** When a guest asks "Is there parking?", Maria pastes the question and gets a reply drawn only from her house facts. A question her facts do not cover ("Is there a hot tub?") gets a holding reply and is flagged for her to answer.

Changed from Milestone I: no Airbnb link import (step 1 is paste), no publish to Airbnb (step 4 is download), and guests do not message the app directly (Maria pastes their questions).

## UML diagrams

Sources in `docs/uml/*.puml` (PlantUML), rendered to PNG.

- `use-case.png`: Host is the primary actor; Gemini AI service is a secondary system actor. Use cases: Load listing, Diagnose listing (includes Scan photos), Rewrite listing (extended by Refine draft), Download listing, Draft guest reply (extended by Flag question for host).
- `activity.png`: listing flow from load to download, with a merge node before review and a decision with guards `[needs change]` and `[approved]`.
- `activity-guest.png`: guest-reply flow with a decision `[answer in facts]` / `[else]` and a merge before the reply is shown.
- `component.png`: Streamlit UI depends on the AI service interface, which GeminiService and DemoService both provide; GeminiService uses the prompts and calls the external Gemini API; Listing models load the sample data artifact. No database, RAG or Airbnb integration.

Open question for the team: Milestone I showed Guest as an actor. In the current scope guests never use the app, so the diagram shows only Host and a note. Confirm this before submitting.

## Anticipated user needs

Handled in the app today (checked in the code):

- **Choosing a voice.** Three tones (warm and casual, polished and upscale, short and punchy), because hosts want the listing to sound like them.
- **Extras the host forgot.** The photo scan lists features visible in photos but missing from the text. Each one appears as a ticked checkbox, and Maria unticks anything that is not really there; the rewrite only uses the extras left ticked (covered by a test).
- **Questions the listing cannot answer.** Guest replies come only from her facts. Anything else gets a holding reply and is flagged for Maria, and the prompt forbids guessing about safety, access codes or prices.
- **Follow-up edits.** Maria can ask for a specific change and refine the draft (live mode only; demo mode explains that this needs a Gemini key).
- **Incomplete input.** The paste form requires at least a title and a description.
- **AI failures.** Network, quota or bad-key errors show a plain message and suggest demo mode instead of crashing.
- **No key or no Wi-Fi.** Demo mode runs the full sample flow offline, clearly labelled in the sidebar.
- **Pasted text with odd characters.** Listing text and AI output are escaped before display, so a title containing `<` or stray markup cannot break the page (covered by a test).

Not handled yet (only list in the PDF as planned if the team agrees):

- Non-English guest questions (untested).
- Very short listings or listings with no photos (the flow runs, but the advice has not been checked).
- Notifications or reminders for flagged guest questions.
- Saved history between sessions (cut with the database).

## Live Gemini run (Dec 1, 2026, sample Newport listing, gemini-3.5-flash)

`gemini-2.5-flash` is closed to new API users, and `gemini-3.8-flash` / `gemini-3.7-flash` returned 503 (high demand), so the app now defaults to `gemini-3.5-flash`.

- Diagnose: 4.0 / 10 (title 5, description 3, amenities 4), about 7 seconds. Photo scan found: outdoor shower, bicycles, outdoor seating / lawn chairs.
- Rewrite, re-scored by Gemini: Warm and casual 7.7, Polished and upscale 7.0, Short and punchy 8.0.
- Guest replies: parking, beach distance and pets answered from the house facts; "Is there a hot tub?" and "What is the door code?" flagged for the host.
- Live scores vary between runs, because Gemini judges against the rubric each time. These replace the demo-mode 5.2 to 9.2.
