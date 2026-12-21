-- ============================================================================
-- My KKNEKKI Collection – Supabase-Schema für den Browser-Betrieb (GitHub Pages)
-- ============================================================================
-- Einmalig im Supabase Dashboard ausführen:
--   SQL Editor → New query → diesen Inhalt einfügen → Run
--
-- Das Skript ist idempotent und kann gefahrlos erneut ausgeführt werden.
-- Es legt nur die beiden Tabellen für Sammlung und Wunschliste an und schützt
-- sie mit Row Level Security (RLS): Jede angemeldete Person sieht und ändert
-- ausschließlich ihre eigenen Einträge (auth.uid() = user_id).
--
-- Konten, Passwörter, E-Mail-Bestätigung und Passwort-Reset werden von
-- Supabase Auth verwaltet (auth.users). Es sind keine weiteren Tabellen nötig;
-- der Benutzername liegt in auth.users.user_metadata.username.
-- ============================================================================

-- ---------------------------------------------------------------- Sammlung --
create table if not exists public.collection_items (
  user_id    uuid        not null references auth.users (id) on delete cascade,
  product_id text        not null check (product_id ~ '^[A-Za-z0-9_-]{1,64}$'),
  added_at   timestamptz not null default now(),
  created_at timestamptz not null default now(),
  primary key (user_id, product_id)
);

comment on table public.collection_items is
  'Persönliche Sammlung ("Besitze ich") je Nutzer; product_id verweist auf data/products.json.';

create index if not exists idx_collection_items_user_added
  on public.collection_items (user_id, added_at desc, product_id);

-- -------------------------------------------------------------- Wunschliste --
create table if not exists public.wishlist_items (
  user_id    uuid        not null references auth.users (id) on delete cascade,
  product_id text        not null check (product_id ~ '^[A-Za-z0-9_-]{1,64}$'),
  added_at   timestamptz not null default now(),
  created_at timestamptz not null default now(),
  primary key (user_id, product_id)
);

comment on table public.wishlist_items is
  'Persönliche Wunschliste je Nutzer; product_id verweist auf data/products.json.';

create index if not exists idx_wishlist_items_user_added
  on public.wishlist_items (user_id, added_at desc, product_id);

-- ------------------------------------------------- Row Level Security (RLS) --
alter table public.collection_items enable row level security;
alter table public.wishlist_items enable row level security;

-- Kein Zugriff für nicht angemeldete Besucher (anon) und kein Sammel-Recht für public.
revoke all on table public.collection_items from public, anon, authenticated;
revoke all on table public.wishlist_items from public, anon, authenticated;

-- Angemeldete Nutzer dürfen lesen/schreiben; die Policies unten grenzen auf die eigene user_id ein.
grant select, insert, update, delete on table public.collection_items to authenticated;
grant select, insert, update, delete on table public.wishlist_items to authenticated;

-- --- Policies: collection_items
drop policy if exists collection_items_select_own on public.collection_items;
create policy collection_items_select_own
  on public.collection_items for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists collection_items_insert_own on public.collection_items;
create policy collection_items_insert_own
  on public.collection_items for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists collection_items_update_own on public.collection_items;
create policy collection_items_update_own
  on public.collection_items for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists collection_items_delete_own on public.collection_items;
create policy collection_items_delete_own
  on public.collection_items for delete
  to authenticated
  using ((select auth.uid()) = user_id);

-- --- Policies: wishlist_items
drop policy if exists wishlist_items_select_own on public.wishlist_items;
create policy wishlist_items_select_own
  on public.wishlist_items for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists wishlist_items_insert_own on public.wishlist_items;
create policy wishlist_items_insert_own
  on public.wishlist_items for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists wishlist_items_update_own on public.wishlist_items;
create policy wishlist_items_update_own
  on public.wishlist_items for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists wishlist_items_delete_own on public.wishlist_items;
create policy wishlist_items_delete_own
  on public.wishlist_items for delete
  to authenticated
  using ((select auth.uid()) = user_id);

-- ============================================================================
-- Hinweise zur Einrichtung im Supabase Dashboard
-- ============================================================================
-- 1. Authentication → URL Configuration:
--      Site URL:        https://<dein-github-name>.github.io/<repo>/
--      Redirect URLs:   https://<dein-github-name>.github.io/<repo>/**
--                       https://<dein-github-name>.github.io/<repo>/
--                       http://localhost:8080/**   (optional für lokale Tests)
--    Ohne diese Einträge landen Bestätigungs- und Reset-Links nicht in der App.
--
-- 2. Authentication → Providers → Email: aktiviert lassen.
--    "Confirm email" kann an bleiben (die App zeigt dann einen Hinweis nach der
--    Registrierung) oder aus sein (sofortige Anmeldung nach der Registrierung).
--
-- 3. Authentication → Email Templates:
--    Die Standardvorlagen für "Confirm signup" und "Reset password" funktionieren.
--    Der Link muss auf die Site-URL zeigen ({{ .ConfirmationURL }} bzw.
--    {{ .RedirectTo }}); die App verarbeitet sowohl ?code=… (PKCE),
--    ?token_hash=…&type=… als auch #access_token=… (Implicit-Flow).
--
-- 4. Niemals den Secret Key (sb_secret_…) oder service_role-Key im Frontend
--    (assets/js/supabase-config.js) eintragen. Dieser Schlüssel umgeht RLS.
-- ============================================================================
