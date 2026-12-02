"""Supabase storage: host accounts, saved listings, report history, learned guest facts.

Optional. Without SUPABASE_URL and SUPABASE_KEY the app runs as before and
nothing is saved. Row level security (docs/supabase.sql) keeps each host's
rows private, so the public anon key is safe to use here.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .models import Diagnosis, Listing, Rewrite


class Store:
    def __init__(self, url: str, key: str, client=None):
        if client is None:
            from supabase import create_client  # imported here so the app runs without it

            client = create_client(url, key)
        self.db = client
        self.user = None

    # ---------------------------------------------------------- auth
    def sign_up(self, email: str, password: str) -> str:
        """Create an account. Returns a message; signs in when no email confirmation is needed."""
        res = self.db.auth.sign_up({"email": email, "password": password})
        if res.session:
            self.user = res.user
            return "Account created. You're signed in."
        return "Account created. Check your email to confirm it, then sign in."

    def sign_in(self, email: str, password: str):
        self.user = self.db.auth.sign_in_with_password({"email": email, "password": password}).user
        return self.user

    def sign_out(self):
        self.db.auth.sign_out()
        self.user = None

    @property
    def email(self) -> str:
        return getattr(self.user, "email", "") or ""

    # ---------------------------------------------------------- listings
    def save_listing(self, L: Listing):
        row = {"title": L.title, "location": L.location, "description": L.description,
               "amenities": L.amenities, "house_facts": L.house_facts,
               "updated_at": datetime.now(timezone.utc).isoformat()}
        self.db.table("listings").upsert(row, on_conflict="user_id,title").execute()

    def my_listings(self) -> list[Listing]:
        rows = self.db.table("listings").select("*").order("updated_at", desc=True).execute().data
        return [Listing(r["title"], r["description"], r.get("amenities") or [], r.get("location") or "",
                        r.get("house_facts") or "") for r in rows]

    # ---------------------------------------------------------- reports
    def save_report(self, L: Listing, before: Diagnosis, R: Rewrite, after: Diagnosis, tone: str, text: str):
        self.db.table("reports").insert({
            "listing_title": L.title, "tone": tone, "score_before": before.overall,
            "score_after": after.overall, "new_title": R.title, "report": text,
        }).execute()

    def history(self, title: str | None = None) -> list[dict]:
        q = self.db.table("reports").select("created_at,listing_title,tone,score_before,score_after,new_title")
        if title:
            q = q.eq("listing_title", title)
        return q.order("created_at").execute().data

    # ---------------------------------------------------------- learned facts
    def add_fact(self, title: str, question: str, answer: str):
        self.db.table("learned_facts").insert(
            {"listing_title": title, "question": question, "answer": answer}).execute()

    def facts(self, title: str) -> list[dict]:
        return (self.db.table("learned_facts").select("question,answer")
                .eq("listing_title", title).order("created_at").execute().data)


def get_store(url: str | None, key: str | None):
    if not (url and key):
        return None
    try:
        return Store(url, key)
    except Exception:
        return None
