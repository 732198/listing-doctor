# Listing Doctor: Milestone III feature list (lead engineer)

Sources: `docs/research/customer-research.md` (customer evidence) and `docs/ux/ux-audit.md` (UX audit and redesign spec).

**Positioning:** Listing Doctor shows independent hosts the three fixes that win bookings, and makes sure every word is true before guests, or Airbnb's AI, read it.

**Story:** prove → fix → publish → learn. Every feature below either sharpens that story or is cut.

## P0: building on `m3-upgrade` for the Dec 3 demo

| # | Feature | User problem (evidence) | Owner |
|---|---|---|---|
| 1 | **Guided 5-step flow** (Start → Checkup → Evidence → Makeover → Publish) with a persistent score header, one primary action per screen, and prerequisites that can't be skipped | 8 equal tabs with hidden dependencies, so hosts reach dead ends (UX S1-1) | Frontend |
| 2 | **One-click "See Maria's makeover"** from the landing page: load, score and run the guest panel in one action | The "aha" moment is 5+ clicks deep (UX S1-2) | Frontend |
| 3 | **AI Answer Readiness:** "What Airbnb's AI will tell your guests." 12 common guest questions, answerable X/12, and each gap becomes a fix card | Airbnb's AI answers guests from the listing without the host seeing it; accuracy is guests' #1 concern (research) | Backend + Frontend |
| 4 | **Search-card preview and Airbnb title rules:** length, all caps, emoji, repeated city or bed count, shown as it appears in search | The title and first lines decide the scroll; the sample title breaks two of the rules (research) | Backend + Frontend |
| 5 | **Trust-first makeover:** safer wording is applied before scoring, so the draft on screen and the publish pack never contain a blocked claim, and confirming a fact can only raise the score | Today the rewrite says "fast Wi-Fi" while the trust check, further down, says it's unsupported (UX S1-3) | Backend + Frontend |
| 6 | **Before/After reveal:** side-by-side listing, score 5.2 → 9.x, guests flipping from "scroll past" to "book" | The best moment is hidden as four plain number widgets (UX S1-2) | Frontend |
| 7 | **Booking impact card:** estimated revenue from extra booked nights and the rate needed after the 15.5% fee change, every input shown and labeled as an estimate | Hosts need a reason in dollars; the mandatory fee change raises prices about 14.8% (research) | Backend + Frontend |
| 8 | **Learn loop:** repeated or flagged guest questions become fix cards and house facts; the publish pack adds a pre-arrival message | Hosts spend 8.3 hrs/week; repeat questions are avoidable work (research) | Backend |
| 9 | **Robust demo:** unticking an extra no longer collapses the rewrite to a template; real-looking sample photos | Demo fragility and clip-art photos (UX S1-4, S1-5) | Backend + vuegen |
| 10 | **Live AI you can trust:** the real error is shown, models fall back, the connection is checked; the AI-mode label stays visible after a fallback | Production bug (fixed in 69bddd8) and silent fallback (UX S2-4) | Done / Frontend |

## P1: next, if time allows
- Off-season (winter) version of the listing.
- Flag checkout chore lists and buried house rules.
- Prompt hosts to disclose quirks up front (stairs, noise, small kitchen).
- Translated top-5 guest answers.
- Run the persona, market and review features live and record the results.

## Cut, on purpose
Dynamic pricing (PriceLabs, and Airbnb is building its own), unified inbox and auto-messaging (Hospitable, Hostaway), rank tracking (Rankbreeze), and writing the listing from photos (Airbnb does this for free). The three-tone comparison drops to one tone by default, because it spends 3 of the 20 free daily Gemini calls.
