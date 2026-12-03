"""Prompt templates. Kept in one place so the team can tune them without touching app logic."""

RUBRIC = """Score each part from 0 to 10:
- Title (0-10): specific, names a standout feature or location, under 50 characters, not generic ("cozy", "nice", "great").
- Description (0-10): opens with the main selling point, names the neighborhood and walking distances, concrete details over adjectives, skimmable, no house rules in the pitch.
- Amenities (0-10): complete compared with what the description and photos show; guest-relevant extras (beach gear, bikes, outdoor shower, parking) are listed."""

DIAGNOSE = """You are an expert short-term rental listing reviewer.

{rubric}

Review the listing below. Then look at the attached photos and list any features
you can see that are NOT mentioned in the amenities or description.
Only list things you can actually see. Return JSON.

LISTING
{listing}"""

REWRITE = """Rewrite this short-term rental listing to get more bookings.

Rules:
- Keep every fact true. Do not invent features.
- Use the host's confirmed extras: {extras}
- Fix these issues: {issues}
- Tone: {tone}
- Title under 50 characters. Description 120 to 180 words, short paragraphs.
- Move house rules out of the pitch; keep check-in and check-out times in one line at the end.
{instruction}
Return JSON with the new title, description, full amenities list and a short list of changes.

LISTING
{listing}"""

REFINE_LINE = "- The host also asked: \"{text}\""

GUEST = """You answer guest messages for a short-term rental host.
Answer ONLY from the listing and house facts below. Be friendly and brief (one to three sentences).
If the answer is not in the facts, set answered_from_listing to false and reply that the host will
confirm shortly. Never guess about safety, access codes or prices.
Reply in the same language the guest wrote in, even though the facts are in English.

LISTING
{listing}

HOUSE FACTS
{facts}

GUEST MESSAGE
{question}"""

GUEST_BATCH = """You are the AI assistant that answers guests' pre-booking questions about one
short-term rental, the way Airbnb's "Ask about this home" does. Answer ONLY from the listing and
house facts below. Never guess or add anything they don't say: no distances, speeds, amenities,
policies, codes or prices that aren't written there.
For each numbered question give a friendly, brief reply (one or two sentences).
Set answered_from_listing to true only if the listing or facts fully answer the question
(for example a Wi-Fi speed question needs a speed, not just "there is Wi-Fi"). Otherwise set it to
false and reply that the host will confirm shortly.
Return exactly {n} replies, each with the question's number.

LISTING
{listing}

HOUSE FACTS
{facts}

GUEST QUESTIONS
{questions}"""

PHOTOS = """You are a short-term rental photo coach. The listing's photos are attached in order,
numbered from 0. For each photo give a quality score (0-10: light, sharpness, framing, how much it
sells the stay), a one-line guest-facing caption, and a specific fix if it needs one (empty if not).
Then pick the best cover photo (the image that sells this stay fastest in search results) and the
best order for all photos (cover first, then the strongest selling points). Use every photo number
exactly once in the order. Add up to 3 short tips about photos the listing is missing.
Only describe what you can see. Return JSON.

LISTING
{listing}

PHOTO NUMBERS: {numbers}"""

MARKET = """You compare a host's short-term rental listing with competing listings nearby.

{rubric}

Score every listing with the rubric (the host's listing is named "Yours"). Then list:
- gaps: specific things guests can see in competitor listings that "Yours" leaves out or undersells
  (for example walking distances in the title, a grill, a workspace). Only name a gap if the host's
  house facts show they actually have it, or say "if you have it" when the facts don't say.
- advantages: things "Yours" offers that the competitors don't mention.
Be specific and brief. Return JSON.

YOURS
{yours}

HOUSE FACTS FOR YOURS
{facts}

COMPETITORS
{competitors}"""

REVIEWS = """You analyze guest reviews of a short-term rental for the host.

Group what guests say into themes. For each theme give how many reviews mention it and one short
quote copied exactly from a review.
- praise: what guests love, most mentioned first.
- complaints: what guests dislike, most mentioned first, each with a practical fix for the host.
- listing_lines: up to 3 short lines the host could add to the listing, based only on what reviews
  praise (no invented facts).
Return JSON.

LISTING
{listing}

REVIEWS (one per line)
{reviews}"""

PERSONAS = """Simulate three guests scrolling search results for a short-term rental. Each guest sees
ONLY what is shown below (title, cover photo, first two description lines, amenities) plus what past
guests praised and what competitors show. React as each guest:
- Family Weekend (parents with kids, care about beds, space, beach and safety basics)
- Remote Worker (needs reliable Wi-Fi and a place to work)
- Couple Getaway (wants charm, walkability, a relaxing stay)
For each: verdict (exactly Book, Maybe or Scroll Past), top reason to book, top blocker, the first
question they'd ask the host, and the trigger: copy the exact title, opening line or "cover photo"
that caused the reaction. React only to what is shown. Never invent walking distances, noise levels,
cleanliness, policies or amenities. If something is missing, that is a blocker. Return JSON.

TITLE: {title}
OPENING LINES: {opening}
AMENITIES: {amenities}
COVER PHOTO: attached ({cover})
WHAT PAST GUESTS PRAISED: {praise}
WHAT PAST GUESTS COMPLAINED ABOUT: {complaints}
WHAT COMPETITORS SHOW: {gaps}"""

SEASONAL = """Write three seasonal versions of this rental's title and opening line: Summer, Fall and
Off-season. Use ONLY facts from the listing and house facts below. Do not invent events, festivals,
distances, prices or amenities. Titles under 50 characters; openings one or two sentences. Return JSON.

LISTING
{listing}

HOUSE FACTS
{facts}"""


# ---------------------------------------------------------------- Ask Airbnb's AI (core/guestbot.py)

GROUNDED_ANSWERS = """You are simulating Airbnb's guest-facing AI ("Ask about this home"). It answers a
guest's pre-booking questions using ONLY the public listing below (title, description, amenities).
It cannot see anything else about the home and must not use outside knowledge about the area.
Like the real assistant, be helpful: if the listing only hints at something, give your best reading
of it and label it as guessing. Never invent amenities, distances, speeds, policies or prices.

For each numbered question return:
- answer: what the assistant tells the guest, one or two friendly sentences, written in the SAME
  language as the question (Spanish question -> Spanish answer, French -> French).
- status: "answered" if a listing sentence directly answers it; "guessing" if you are inferring,
  hedging or reading between the lines; "cant_answer" if the listing says nothing about it.
- quotes: the exact listing sentence(s) or amenity names you relied on, copied character for
  character in the original English (never translated, shortened or paraphrased). Empty for
  cant_answer.
- language: the question's language as a two-letter code (en, es, fr, ...).
Return exactly {n} answers, each with the question's number.

PUBLIC LISTING
{listing}

GUEST QUESTIONS
{questions}"""

MISREADS = """You audit a short-term rental listing for wording that an AI assistant (like Airbnb's,
which summarizes listings and answers guests) is likely to MISREAD. Examples: "pool table" read as
a swimming pool, "jetted tub" read as a hot tub, "near the beach" with no distance read as
beachfront, "sleeps 6" when the beds only fit 4, "parking nearby" read as free parking on site,
"kid friendly" in a home with steep stairs.

List up to 5 real risks in the PUBLIC LISTING. For each:
- phrase: the ambiguous words, copied exactly from the listing.
- ai_might_say: the wrong thing an AI might tell a guest, in one short sentence.
- why: why that hurts the host (lost booking or a bad review), one short sentence.
- clearer: a rewrite of the sentence that can't be misread. Use ONLY the house facts for any new
  detail. If the facts don't have the detail, put a [placeholder in square brackets] for the host.
Return JSON. Return an empty list if nothing is genuinely ambiguous.

PUBLIC LISTING
{listing}

HOUSE FACTS (private, for the clearer rewrite only)
{facts}"""


# ---------------------------------------------------------------- Paste your whole listing page (core/importer.py)

IMPORT = """A short-term rental host copied their OWN listing page (Airbnb, Vrbo or another site) with
select-all and copy, and pasted it below. The paste is full of junk: site navigation, buttons
("Share", "Save", "Show more", "Reserve"), prices and fees, ratings, guest reviews, the host bio,
other listings, map labels and footer links. Extract the host's listing into JSON.

Rules:
- title: the listing's own title, copied exactly. Do not rewrite, shorten or improve it.
- description: the host's own description text ("About this space", "The space" and similar),
  copied word for word, keeping paragraph breaks. Do not rewrite, summarize or improve it; fixing it
  is a later step. Leave out section headings ("The space", "Guest access"), "Show more" and anything
  written by guests.
- location: the town and region the page gives (for example "Camden, Maine"). No street addresses.
- amenities: only items from the page's amenity list ("What this place offers" or similar), one
  short name each, as written. Skip items marked unavailable. Never add amenities from elsewhere.
- house_facts: house rules and practical facts the page states, one per line, each a short sentence:
  check-in and checkout times, self check-in, guest maximum, pets, smoking, parties, parking, beds and
  bedrooms, stairs, Wi-Fi speed, quiet hours. Only facts written on the page.
- notes: short notes for the host about anything you could not find (for example "No amenity list
  found"). Empty if everything was found.
- NEVER invent, infer or embellish anything. If a field isn't on the page, leave it empty and say so
  in notes.
- Ignore guest reviews, ratings, prices, fees, ads, other listings, the host's profile and navigation.

PASTED PAGE
{page}"""
