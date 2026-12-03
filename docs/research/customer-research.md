# Listing Doctor: customer research and feature priorities

Prepared Dec 2, 2026 for Milestone III. Every number has a source link. Anything marked **(est.)** is our own arithmetic or assumption, not a published figure. Vendor sources (PriceLabs, Guesty, Hostaway, Touchstay and others) sell tools to hosts, so we note that wherever we rely on them.

---

## 1. TL;DR

- **The user is real and large.** About 92% of Airbnb hosts had two or fewer listings in 2023 ([Airbnb, Oregon](https://news.airbnb.com/our-host-community-in-oregon)), a figure Airbnb reports about itself. Small hosts (1 to 4 listings) spend **8.3 hrs/week** managing them. **63%** worry about their ranking on Airbnb, Booking.com and Vrbo, **71%** are anxious about negative reviews, **47%** call AI "overwhelming", and only **14%** say AI actually helps them ([PriceLabs Global Host Report 2025, n=1,400+](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)).
- **Accuracy matters more to guests than wording.** Just under half of guests (n=1,204) named accuracy of photos and description as their top concern when comparing listings, ahead of price and reviews ([Touchstay 2026](https://touchstay.com/blog/listing-accuracy)). A Landing survey (Sept 2026, n=1,000) reportedly found 52% of Americans have booked a rental that looked significantly different from its photos. We saw this figure only in a search summary and did not find the original, so treat it as unverified.
- **Why now (1): Airbnb's own AI now reads, rewrites and answers for the listing.** The May 2026 release added Smart Setup (AI writes the listing from photos and an address), "Ask about this home" (AI answers guests from listing data, and the host never sees the question) and Review Highlights ([RentalScaleup](https://www.rentalscaleup.com/airbnb-ai-strategy-2026-summer-release/)). On Sept 30, 2026, AI listing descriptions and AI comparisons reached US search results ([Skift](https://skift.com/2026/09/30/airbnb-launches-ai-tools-catching-up-to-ota-rivals/)). One analysis says 8 of 13 AI touchpoints have no host setting. Hosts report misreads such as a pool table becoming a "swimming pool" and a jetted tub becoming a "hot tub" ([Specrom, Oct 2026](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/)).
- **Why now (2): the fee change.** Airbnb's single host-only fee (about 15.5%) became mandatory for all remaining hosts on Sept 15, 2026 (Oct 13 in the EU). To keep the same payout, a host has to raise prices about 14.8% ([Hostfully](https://www.hostfully.com/blog/airbnb-host-fees/), [Hostaway](https://www.hostaway.com/blog/airbnb-service-fee-change/)). Airbnb ranks partly on price compared with similar listings ([Airbnb](https://www.airbnb.com/resources/hosting-homes/a/how-search-works-on-airbnb-460)), so higher prices now need a better listing to justify them.
- **Implication for us.** Plain "AI rewrite" is now a commodity: Airbnb gives it away free in Smart Setup. Listing Doctor's defensible edge is the part Airbnb's AI lacks: **evidence-checked facts** (trust check, grounded replies, review-backed fixes). We should sharpen the pitch to *"make your listing true, complete and AI-readable"* and stop leading with "rewrite".

---

## 2. Who the user is and what they struggle with

**Persona check (Maria, Newport RI, 1 to 3 self-managed rentals).** The data supports her:
- Newport has about 607 active listings, **57% occupancy, $497 ADR, about $81.6K average annual revenue** ([AirDNA Newport, Oct 2026](https://www.airdna.co/vacation-rental-data/app/us/rhode-island/newport/overview)). Third-party sources disagree a lot: Rabbu shows 25% occupancy and $271 ADR ([Rabbu](https://rabbu.com/airbnb-data/newport-ri)).
- The market is strongly seasonal. ADR peaks in July and bottoms in January, and occupancy is about **56% in peak season versus about 24% in Jan to Mar** ([AirROI](https://airroi.com/report/world/united-states/rhode-island/newport)).
- At the national level the market is flat to positive. 2026 occupancy is forecast at about 57.4%, RevPAR is up 2.9% driven by rate, and new supply growth is about 2.5 to 2.7% ([AirDNA midyear 2026](https://www.airdna.co/blog/u.s.-mid-year-outlook-report-2026), [AirDNA July 2026](https://airdna.co/blog/u.s.-review-july-2026)). The problem is less "no demand" and more **the gap between average listings and top listings**.

**Pain points, ranked by how much evidence we found:**

| # | Pain | Evidence |
|---|---|---|
| 1 | **Ranking and visibility.** "Why am I not showing up?" | 63% of small hosts worry about ranking ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)). Airbnb names its ranking inputs as price vs. comparable listings, quality (photos, reviews, details), popularity (bookings, views, wishlists), response rate, Instant Book, availability, Superhost status and complaints ([Airbnb, How search works](https://www.airbnb.com/resources/hosting-homes/a/how-search-works-on-airbnb-460)) |
| 2 | **Reviews and ratings anxiety** | 71% are anxious about negative reviews ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)). Ratings are inflated (the average Airbnb listing scored 4.7, and about 94 to 95% were at 4.5+ in the 2015 data) ([Zervas et al.](https://people.bu.edu/zg/publications/airbnbreviews.pdf)), so one 4-star review hurts. Superhost requires a 4.8 rating and a 90% response rate ([Airbnb](https://www.airbnb.com/resources/hosting-homes/a/how-to-become-a-superhost-702)). Guest Favorites average above 4.9 ([Airbnb](https://news.airbnb.com/airbnb-introduces-guest-favorites/)). Airbnb has removed 400K+ low-quality listings since 2023 ([Airbnb Global Quality Report](https://news.airbnb.com/airbnb-global-quality-report/?utm_)) |
| 3 | **Listing accuracy and expectation gaps** | Accuracy is guests' #1 comparison concern, and "everything matched the listing" is the top reason for a 5-star review ([Touchstay 2026](https://touchstay.com/blog/listing-accuracy)). 31% of guests say a unit was not as described on arrival ([DebtHammer survey, n=1,075, undated](https://debthammer.org/short-term-vacation-rentals-survey)) |
| 4 | **Photos and the cover** | The first five photos are the most viewed ([Airbnb Engineering](https://medium.com/airbnb-engineering/when-a-picture-is-worth-more-than-words-17718860dcc2)). Airbnb Pro Photography listings saw **+19% bookings and +21% earnings** (14,700 listings vs. 62,300, 2024 to 2025, published by Airbnb about its own program) ([Airbnb](https://www.airbnb.com/professional_photography)). Airbnb's AI may now choose which of the first five photos becomes the cover ([Specrom](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/)) |
| 5 | **Repetitive guest messaging** | Hosts answer the same questions every stay: check-in, parking, Wi-Fi, trash day, door, heat/AC, early or late check-out. "Guests skim past it, then message from the driveway." "For most hosts, it's a repetition problem." Repeat questions mean the listing or instructions need fixing ([BiggerPockets thread, Nov 2026](https://www.biggerpockets.com/posts/7327999); [Guesty common inquiries](https://www.guesty.com/blog/most-common-guest-inquiries/)). Response rate (replies within 24h) affects search ([Airbnb](https://www.airbnb.com/resources/hosting-homes/a/why-its-so-important-to-respond-quickly-to-guests-374)) |
| 6 | **Titles and platform rules** | Airbnb's 2026 guidance: keep titles under 50 characters (they are truncated on small screens), no all caps or emojis, don't repeat what the search card already shows (city, bed count) ([Airbnb, Feb 2026](https://www.airbnb.com/resources/hosting-homes/a/guidelines-for-writing-your-listing-title-533)). Our sample title, "Cozy 3BR Newport Home Near Town", breaks two of these rules (it repeats the city and the bed count) |
| 7 | **Pricing, fees and seasonality** | Fee change: about +14.8% to hold the same payout ([Hostfully](https://www.hostfully.com/blog/airbnb-host-fees/)). Newport off-season occupancy is about 24% ([AirROI](https://airroi.com/report/world/united-states/rhode-island/newport)). This is the space PriceLabs and similar tools already serve, so we should not compete on it (see section 4) |
| 8 | **AI fatigue and loss of control** | 47% of hosts find AI overwhelming and only 14% find it helpful ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)). Airbnb's AI changes titles, highlights, covers and amenities with no off switch, and one host found about 1 in 10 amenities wrong ([Specrom](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/)). These are host reports, not verified |

---

## 3. Jobs-to-be-done and where money is lost

| Job ("When I..., I want to..., so I can...") | Moment of loss | How big (sourced or estimated) |
|---|---|---|
| When my bookings slow down, I want to know **which 3 things** are costing me, so I don't waste a weekend on the wrong fix | Search card: title, cover, price and rating get scrolled past | Photos: +19% bookings for pro photos ([Airbnb](https://www.airbnb.com/professional_photography)). For an average Newport listing ($81.6K/yr), a 5% booking lift is about **$4K/yr (est.)** |
| When a guest compares my home with others, I want **every claim to be true and visible** so they book and leave 5 stars | Accuracy gap leads to a 4-star review, which hurts ranking and badges | Guest Favorites average above 4.9 ([Airbnb](https://news.airbnb.com/airbnb-introduces-guest-favorites/)); Superhost needs 4.8 |
| When Airbnb's AI answers a guest for me, I want it to **have the facts** so it doesn't say "I don't know" or get it wrong | "Ask about this home" happens before booking, and the host never sees the question | No public conversion data. The inquiry can end there ([RentalScaleup](https://www.rentalscaleup.com/airbnb-ai-strategy-2026-summer-release/)). Size: **unquantified** |
| When guests ask the same thing every stay, I want to **fix the source** (the listing or arrival message) and keep ready answers | Late-night "how do I get in", slow replies, lower response rate | 8.3 hrs/week of total management ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)). Share spent on messaging: **unknown**. We assume 1 to 2 hrs/week (est.) |
| When the fee change forces me to raise prices, I want my listing to **justify the higher price** | Ranking compares price with similar listings | About +14.8% price needed for the same payout ([Hostfully](https://www.hostfully.com/blog/airbnb-host-fees/)) |
| When the off-season comes, I want a **winter version** of my listing (remote work, cozy, events) | Jan to Mar occupancy is about 24% vs. 56% in peak | ([AirROI](https://airroi.com/report/world/united-states/rhode-island/newport)) |

---

## 4. Gap analysis

### What Listing Doctor already does well (keep it, lead with it)
1. **Trust check and grounded replies.** This is the most defensible feature. It is the opposite of Airbnb's AI, which invents amenities and misreads features. It maps directly to guests' #1 concern (accuracy) and to the Accuracy review category.
2. **Fix-first board with evidence.** This answers "what do I fix first" and the "AI is overwhelming" complaint (47%) with a short ranked list instead of 40 suggestions.
3. **Review mining that turns complaints into fixes.** Airbnb now summarizes reviews for guests (Review Highlights), so a complaint that keeps coming up (Wi-Fi) will appear on the listing no matter what. Our job is to fix it, not summarize it.
4. **Publish pack and house manual.** A concrete deliverable that is worth paying for.

### Weak or redundant (be honest)
| Feature | Problem | Recommendation |
|---|---|---|
| **Rewrite with a 3-tone comparison** | Commodity: Airbnb Smart Setup, AirDNA's free generator ([AirDNA](https://tools.airdna.co/airbnb-description-generator)), Hostaway and ChatGPT all do this. Three tones cost 3 Gemini calls on a free tier of 20/day | Keep, but present it as "the rewrite that passed the trust check". Default to one tone and make the comparison optional |
| **Persona "scroll-past" simulator (demo mode)** | Keyword rules dressed up as people, and a sharp judge will notice. No live run has been done yet | Keep for the story, but run it live once. Tie each persona to Airbnb's new AI filters ("baby" brings up crib and playground filters, per [Skift](https://skift.com/2026/09/30/airbnb-launches-ai-tools-catching-up-to-ota-rivals/)) so it reads as "what the search filter would see" |
| **Market check (paste up to 3 competitors)** | Heavy friction, since hosts must copy other listings by hand. Not verified live | Keep as optional. Don't demo it unless time allows |
| **Photo coach** | It only scores 3 to 4 on the illustrated sample photos | Shoot 6 real phone photos for the live demo, or the feature looks broken |
| **8 tabs** | Sprawl: the 4-step prove → fix → publish → learn story gets lost | In the demo, show Diagnose → Rewrite + Trust → Guest replies → Publish. Mention the rest in one line |
| **Supabase accounts** | Plumbing, not the story | Mention only as "comes back after each stay" (retention) |

### Missing and important (ranked by evidence × fit)
1. **Readiness for Airbnb's AI.** Nothing in the app checks whether the facts would let Airbnb's AI answer guests correctly, or flags wording AI misreads. This is the strongest "why now".
2. **Platform title rules.** The rubric checks length (<50) but not the caps, emoji or repeated-info rules ([Airbnb 2026](https://www.airbnb.com/resources/hosting-homes/a/guidelines-for-writing-your-listing-title-533)), and there is no truncation preview.
3. **Closing the loop from repeat questions to fixes.** Flagged and taught questions are saved but don't feed back into Fix-first or a pre-arrival message.
4. **Money framing.** No card turns fixes into dollars, which the business-model slide needs.

### Competitor features we should NOT copy
| Competitor | What they do | Why we skip it |
|---|---|---|
| PriceLabs ($14.49 to $19.99/listing/mo, [plans](https://hello.pricelabs.co/plans/), [help](https://help.pricelabs.co/portal/en/kb/articles/how-much-does-pricelabs-costs)), Airbnb's own coming dynamic pricing ([Skift](https://skift.com/2026/09/30/airbnb-launches-ai-tools-catching-up-to-ota-rivals/)) | Dynamic pricing | Needs market data feeds. Crowded, and the platform is building it |
| Hospitable (free tier includes AI message assistant; paid plans about $59 to $99/mo per [GetApp](https://www.getapp.com/hospitality-travel-software/a/smartbnb/)), Hostaway, Guesty | Unified inbox, automated messaging, PMS sync | Needs platform API access we don't have. Our reply bank plus trust check is the safer, lighter version |
| Rankbreeze (about $29+/mo, sources disagree, [review](https://www.bnbcalc.com/reviews/rankbreeze-review-2026)) | Rank tracking, A/B tests | Needs scraping. Rankings are personalized, so tracking them is unreliable |
| Airbnb Smart Setup / AI photo tour | Write the listing from photos, sort photos into rooms | Free and native, so we can't beat it. We **audit** what it produces instead |

---

## 5. Recommended features

Scoring: P0 = buildable in about 1 day with rules or a single Gemini call that reuses existing code, demo-impressive, and on the prove → fix → publish → learn story. P1 = next sprint. P2 = roadmap.

### P0

**P0-1. "What Airbnb's AI will tell guests" (AI-readiness check)** (learn → fix)
- *Problem:* Airbnb's "Ask about this home" answers guests from listing data. The host never sees the question, and wrong or missing facts lead to "I don't know" or a wrong answer.
- *Evidence:* [RentalScaleup](https://www.rentalscaleup.com/airbnb-ai-strategy-2026-summer-release/), [Specrom](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/), [Skift](https://skift.com/2026/09/30/airbnb-launches-ai-tools-catching-up-to-ota-rivals/). The common question list comes from [BiggerPockets](https://www.biggerpockets.com/posts/7327999) and [Guesty](https://www.guesty.com/blog/most-common-guest-inquiries/).
- *Build:* Run 10 to 12 standard pre-booking questions (beach distance, parking, Wi-Fi speed, workspace, crib, pets, stairs, AC/heat, check-in method, early check-in, trash, noise) through the **existing** `answer()` + `guard_reply()`. Show a coverage score ("7/12 answerable from your facts") and list each gap as a Fix-first card ("Add Wi-Fi speed in Mbps"). Add a small rules lint for terms AI misreads ("pool table" → "billiards table", "jetted tub" ≠ "hot tub", "lake view" without a distance). Cost: 0 extra code paths for answers. In demo mode it is rules only. Live it runs as one batched Gemini call (est.).
- *Value:* Fixes lost pre-booking questions and the expectation gaps behind 4-star reviews. A capability Airbnb can't offer hosts, because its AI doesn't show hosts what it says.
- *30-second demo:* "Airbnb's AI now answers guests for you, and you never see it. Here's Maria's house: 5 of 12 questions come back 'I don't know', including Wi-Fi speed and beach distance. She adds three facts and taps re-check: 11 of 12. And the trust check made sure the AI can't promise 'fast Wi-Fi'."

**P0-2. Search-card preview and title rules** (prove)
- *Problem:* The title and cover are the first click. Hosts break Airbnb's rules without knowing.
- *Evidence:* [Airbnb title guidelines, Feb 2026](https://www.airbnb.com/resources/hosting-homes/a/guidelines-for-writing-your-listing-title-533); first five photos are the most viewed ([Airbnb Engineering](https://medium.com/airbnb-engineering/when-a-picture-is-worth-more-than-words-17718860dcc2)); square crop in search ([Airbnb help 477](https://airbnb.com/help/article/477)).
- *Build:* Rules in `fixfirst`: flag a title over 50 characters, ALL CAPS words, emojis or repeated symbols, a repeated city or bed count, and generic words ("cozy", "nice"). Render a fake search card: square-cropped cover, title truncated with an ellipsis, rating. Show it before and after. Pure Streamlit with no AI call.
- *Value:* Puts Airbnb's own rules behind the "prove" step, and visibly so.
- *30-second demo:* "This is how Maria shows up in search: 'Cozy 3BR Newport Home Near Town'. Airbnb's own guide says don't repeat the city or bed count, because the card already shows them. After: 'Walk to Easton's Beach, outdoor shower', with the cover moved to the backyard."

**P0-3. Repeat questions → listing fix plus a pre-arrival message** (learn → publish)
- *Problem:* Hosts answer the same 5 to 8 questions every stay. Repeat questions mean the listing or instructions are unclear.
- *Evidence:* [BiggerPockets, Nov 2026](https://www.biggerpockets.com/posts/7327999) ("Guests skim past it, then message from the driveway"); response rate affects ranking ([Airbnb](https://www.airbnb.com/resources/hosting-homes/a/why-its-so-important-to-respond-quickly-to-guests-374)).
- *Build:* (a) Group flagged and taught questions by topic. When a topic appears 2+ times, create a Fix-first card ("Parking asked 3×: add it to description line 2"). (b) Fill a **pre-arrival message** template from house facts (door code timing, parking, Wi-Fi, checkout, trash), using placeholders for anything missing, the same way the house manual does. Add it to the publish pack. Rules only.
- *Value:* Closes the "learn" loop the story promises, and cuts messaging time (savings **est.**, not measured).
- *30-second demo:* "Three guests asked about parking. Listing Doctor turns that into a fix card and writes the pre-arrival message Maria sends the morning of check-in. It's in the publish pack."

**P0-4. "Why this is worth it" impact card** (prove, business model)
- *Problem:* Hosts, and judges, need to see money, not scores.
- *Evidence:* +19% bookings / +21% earnings from Airbnb pro photos ([Airbnb](https://www.airbnb.com/professional_photography)); Newport $497 ADR, 57% occupancy, $81.6K/yr ([AirDNA](https://www.airdna.co/vacation-rental-data/app/us/rhode-island/newport/overview)); fee change adds about 14.8% to prices ([Hostfully](https://www.hostfully.com/blog/airbnb-host-fees/)).
- *Build:* Host enters nightly rate and booked nights (or uses the Newport defaults). The card shows a conservative scenario of a few extra booked nights from top fixes, clearly labeled "**estimate, not a prediction**", plus a fee check: "to keep the same payout after the 15.5% fee, your $X rate becomes $Y". Arithmetic only.
- *Value:* Makes the paid Makeover Pack price feel small. Shows the reason to act now.
- *30-second demo:* "Two extra summer nights at Newport's $497 average is about $1,000 (est.), many times any price we'd charge for a one-time pack (price not yet set). And because of Airbnb's fee change, Maria's rate has to rise about 15%, so her listing has to earn it."

### P1 (next)
1. **Off-season listing refresh.** A seasonal variant of the opening lines and cover (winter remote-work or event angle) for Newport's January to March dip ([AirROI](https://airroi.com/report/world/united-states/rhode-island/newport)). Reuses rewrite with one instruction.
2. **Chore-list and house-rules check.** Flags checkout chore lists that guests dislike ([Travel Off Path, Jan 2026](https://www.traveloffpath.com/travelers-have-spoken-mediocre-airbnbs-with-chore-lists-are-done-in-2026/), commentary only) and rules buried in the pitch. Airbnb is also moving to structured house rules ([Hosthub](https://www.hosthub.com/?p=72043)).
3. **Quirks disclosure.** Prompts the host to state stairs, street noise or a compact kitchen up front. This protects the Accuracy rating ([Airbnb, setting expectations](https://www.airbnb.com/resources/hosting-homes/a/setting-clear-expectations-with-every-guest-571)). Extends the trust check.
4. **Amenity drift audit.** Host pastes the current live amenity list, and we diff it against house facts, catching amenities Airbnb's AI added or removed ([Specrom](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/)).
5. **Translated top-5 answers** in the reply bank. Guests reading English as a second language skim more ([BiggerPockets](https://www.biggerpockets.com/posts/7327999)).
6. **Live-verify** persona panel, market check, review mining and multi-language replies (currently demo-mode only).

### P2 (roadmap)
- Import a listing from a link and a monthly 30-day re-check with score history (retention for Host Pro).
- Vrbo and Booking.com export variants (Vrbo rewards complete amenity tags and keywords in the title, per vendor guides: [Hostaway](https://www.hostaway.com/blog/rank-higher-on-vrbo-search/)).
- Before/after A/B planner (change one thing, note bookings over 2 weeks).
- Photo shoot booking or retouch partners (referral revenue).

---

## 6. Presentation talking points (with sources)

1. **The user is the majority.** About 92% of Airbnb hosts have two or fewer listings ([Airbnb](https://news.airbnb.com/our-host-community-in-oregon)), and they spend 8.3 hrs/week managing them with no staff ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)).
2. **They're worried, not lazy.** 63% worry about ranking and 71% about bad reviews, yet 47% say AI tools are overwhelming and only 14% say AI helps ([PriceLabs](https://shorttermrentalz.com/news/ai-global-host-report-pricelabs/)). *"Hosts don't need 40 AI suggestions. They need the first 3 fixes that matter."*
3. **Guests pick the listing they believe.** Accuracy is guests' #1 concern when comparing ([Touchstay 2026, n=1,204](https://touchstay.com/blog/listing-accuracy)), and "matched the listing" is the top reason for 5 stars. That's why our AI isn't allowed to make things up.
4. **Airbnb's AI now speaks for your listing.** Since 2026 it writes descriptions on search cards, compares homes, and answers guests' questions without the host seeing them ([Skift](https://skift.com/2026/09/30/airbnb-launches-ai-tools-catching-up-to-ota-rivals/), [RentalScaleup](https://www.rentalscaleup.com/airbnb-ai-strategy-2026-summer-release/)), and it misreads listings ([Specrom](https://www.specrom.com/str-intel/insights/airbnb-ai-listing-optimization-host-controls/)). The facts you give it are now your sales pitch.
5. **The bar is 4.9.** Guest Favorites average 4.92 ([Airbnb](https://news.airbnb.com/airbnb-introduces-guest-favorites/)), and Airbnb has removed 400K+ low-quality listings ([Airbnb](https://news.airbnb.com/airbnb-global-quality-report/?utm_)). One expectation gap costs you the badge.
6. **Prices just went up about 15%.** The host-only 15.5% fee became mandatory in Sept/Oct 2026 ([Hostfully](https://www.hostfully.com/blog/airbnb-host-fees/)), and Airbnb ranks on price against comparable listings ([Airbnb](https://www.airbnb.com/resources/hosting-homes/a/how-search-works-on-airbnb-460)). A better listing is the cheapest way to justify the higher price.
7. **Photos pay.** Airbnb's own data: +19% bookings and +21% earnings for pro-photo listings ([Airbnb](https://www.airbnb.com/professional_photography)), which Airbnb publishes about its own paid program. Our photo coach tells Maria which 3 shots to retake with her phone.
8. **Why us.** PriceLabs prices, Hospitable messages and Airbnb writes. **No tool checks that what's said about the house is true.** We do it for the cost of a one-time pack, while the tools above charge monthly ($14.49+/listing for PriceLabs, $29+/mo for Rankbreeze).

**One-line value proposition:**
> *Listing Doctor shows independent hosts the three fixes that win bookings, and makes sure every word is true before guests, or Airbnb's AI, read it.*

---

## 7. Caveats
- Airbnb's ranking weights are not public. All "ranking factor" claims come from Airbnb's qualitative guidance.
- The 2026 AI feature details come from trade press (RentalScaleup, Specrom, Hosthub, Skift), not Airbnb's newsroom. Specrom's error examples are individual host reports.
- The fee-change dates come from PMS vendor blogs. Check the date in Airbnb's help center before putting it on a slide.
- Newport figures vary by provider (AirDNA 57% occupancy vs. Rabbu 25%). Quote AirDNA and name the source.
- Survey sources (PriceLabs, Touchstay, Guesty) are vendors with an interest in the result. The Landing 52% figure came through a search summary and we did not read the original.
