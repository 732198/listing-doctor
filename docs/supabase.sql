-- Listing Doctor: run once in Supabase > SQL Editor.
-- Every row belongs to the signed-in host; row level security keeps hosts apart.

create table if not exists public.listings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  title text not null,
  location text default '',
  description text not null,
  amenities text[] default '{}',
  house_facts text default '',
  updated_at timestamptz default now(),
  unique (user_id, title)
);

create table if not exists public.reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  listing_title text not null,
  tone text,
  score_before numeric not null,
  score_after numeric not null,
  new_title text,
  report text,
  created_at timestamptz default now()
);

create table if not exists public.learned_facts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  listing_title text not null,
  question text not null,
  answer text not null,
  created_at timestamptz default now()
);

alter table public.listings enable row level security;
alter table public.reports enable row level security;
alter table public.learned_facts enable row level security;

drop policy if exists "own listings" on public.listings;
drop policy if exists "own reports" on public.reports;
drop policy if exists "own facts" on public.learned_facts;
create policy "own listings" on public.listings for all
  using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own reports" on public.reports for all
  using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own facts" on public.learned_facts for all
  using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Newer Supabase projects do not grant table access automatically.
-- Signed-in hosts get access; the policies above still limit them to their own rows.
grant select, insert, update, delete on public.listings, public.reports, public.learned_facts to authenticated;

-- Keep only the privileges the app uses (TRUNCATE would skip row level security).
revoke references, trigger, truncate on public.listings, public.reports, public.learned_facts from authenticated;
