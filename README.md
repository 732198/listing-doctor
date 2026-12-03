# Listing Doctor

A Streamlit app that helps independent short-term rental hosts get more bookings. It scores a listing, spots extras in the photos that the host forgot to list, rewrites the listing in the host's chosen tone, and drafts replies to guest questions using only the host's own facts.

OIM 3641 · Declan Hehir · Charles Zhang · Alexander Kozin

## How to build and run

You need Python 3.10 or newer ([python.org/downloads](https://www.python.org/downloads/)). On Mac, type `python3` where it says `python`.

```bash
python run.py setup   # once: creates .venv and installs everything (about 2 minutes)
python run.py test    # runs the 111 tests
python run.py app     # opens the app at http://localhost:8501 (Ctrl+C to stop)
```

`python run.py` on its own prints the full guide. `python run.py check` shows what's installed and what to run next.

**Live AI (optional):** `python run.py key` saves your Gemini API key to `.streamlit/secrets.toml` (git ignores this file). Get a free key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey). Without a key the app runs in **demo mode**: the sample listing works fully offline. Optional: set `GEMINI_MODEL` to pick the first model to try; the app then falls back to `gemini-3.6-flash` then `gemini-3.5-flash` (override the list with `GEMINI_FALLBACK_MODELS="a,b"`). `GEMINI_TIMEOUT` sets the per-request timeout in seconds (default 30); a slow model hands over to the next one. After `GEMINI_DEADLINE` seconds of failed attempts (default 60) the app falls back to sample mode, so a slow Gemini never stalls a demo. Gemini is only called when the host clicks a button, never on page load.

### Live AI troubleshooting

The sidebar runs one tiny Gemini call per session and shows either **Live AI: connected (model)** or the exact problem. When a call fails, the app still shows a demo-mode result, names the cause, and puts the HTTP code and model under **Details**. The key is never shown.

| Sidebar / warning says | Cause | What the deployer does |
|---|---|---|
| Key rejected by Google | 400 `API_KEY_INVALID`, 401, 403 | Make a new key at aistudio.google.com/apikey, paste it as `GEMINI_API_KEY` in the app's Streamlit Secrets, reboot the app. |
| Model not available | 404 on every model tried | Set `GEMINI_MODEL` in Secrets to a model listed in AI Studio (e.g. `gemini-3.5-flash`). |
| Quota used up | 429 `RESOURCE_EXHAUSTED` | Wait for the daily reset, or use a key on a paid project. Switching models won't help. |
| Gemini is overloaded | 500/503 after 2 quick retries on each model | Nothing to fix; try again in a minute. |
| Timed out / can't reach Google | timeout or network error | Retry; if it persists, check Streamlit Cloud status. |
| Unexpected answer | Gemini's JSON didn't match the schema | Retry; if it repeats, pin a different `GEMINI_MODEL`. |

Click **Check again** in the sidebar after changing Secrets.

GitHub runs the tests on every push (`.github/workflows/tests.yml`).

## Flow

1. **Your listing**: load Maria's Newport sample or paste your own text and photos.
2. **Diagnose**: score title, description and amenities (0 to 10) and list issues. Gemini also looks at the photos and lists features that aren't in the listing. The host confirms which are real.
3. **Rewrite**: pick a tone, get a new title, description and amenities list, plus a new score. Type a change ("mention the 5-minute walk") to refine. Download as text.
4. **Guest replies**: answers come only from the listing and house facts. If the answer isn't there, the reply says the host will follow up and the message is flagged.

## Code map

| File | Layer | What it does |
|---|---|---|
| `app.py` | UI | Streamlit screens, session state, error handling |
| `core/models.py` | Data | `Listing`, `Photo`; Pydantic schemas `Diagnosis`, `Rewrite`, `GuestReply` (also Gemini's JSON response schemas) |
| `core/prompts.py` | AI | Scoring rubric and prompt templates |
| `core/ai.py` | AI | `GeminiService` (live) and `DemoService` (offline) with the same three methods: `diagnose`, `rewrite`, `answer` |
| `core/variants.py` | Logic | Seasonal title/opening versions (Makeover > Keep it fresh) and the manual A/B test plan |
| `core/pdf.py` | Export | PDF publish pack and house manual (fpdf2), offered in Publish |
| `data/` | Data | Sample listing JSON and freely licensed sample photos (credits in `data/photos/CREDITS.md`) |
| `tests/test_core.py` | Tests | Unit tests plus a full click-through with Streamlit's `AppTest` |
| `run.py` | Tooling | Setup, test, run and API-key commands with built-in help |

## Out of scope for the MVP

Airbnb link import, host account connection and auto-publish; vector database / LlamaIndex RAG (one listing fits in a single prompt); saved history (SQLite); performance dashboard; pricing; other platforms.

## Accounts and saved work (optional, Supabase)

1. Create a Supabase project and run `docs/supabase.sql` in its SQL Editor.
2. Add `SUPABASE_URL` and `SUPABASE_KEY` (the anon public key) to `.streamlit/secrets.toml`, or to the app's Secrets on Streamlit Cloud.
3. Hosts can then sign in with email to save listings, keep a score history and keep the answers they teach the guest-reply assistant.

Without these settings the app runs as before and saves nothing.
