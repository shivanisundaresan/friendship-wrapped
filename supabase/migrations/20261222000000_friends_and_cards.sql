-- One row per friend, one row per piece of their page.
-- Friends can only read their own rows; only the server (service_role) can write.
-- Phone numbers and emails are never uploaded.

create table public.friends (
  user_id      uuid primary key references auth.users (id) on delete cascade,
  display_name text not null check (length(display_name) between 1 and 60),
  accent_color text not null check (accent_color ~ '^#[0-9A-Fa-f]{6}$'),
  theme        text not null check (theme in ('blush', 'sky'))
);

create table public.cards (
  id          uuid primary key default gen_random_uuid(),
  friend_id   uuid not null references public.friends (user_id) on delete cascade,
  position    integer not null check (position >= 0),
  type        text not null check (type in ('intro', 'total_texts', 'pictures', 'top_emoji', 'busiest_month',
                                            'top_stickers', 'unique', 'memory', 'letter')),
  title       text,
  body        text,
  photo_path  text,   -- a path in the private photo bucket, never a public link
  photo_alt   text,
  happened_on date,   -- optional: some memories have no date
  stats       jsonb check (jsonb_typeof(stats) = 'object'),
  unique (friend_id, position),
  check (photo_path is null or photo_alt is not null)
);

-- Start from no access at all, then grant only what each role needs.
-- (Row Level Security doesn't cover TRUNCATE, so the grants matter too.)
revoke all on public.friends, public.cards from public, anon, authenticated;
grant select on public.friends, public.cards to authenticated;
grant all on public.friends, public.cards to service_role;

alter table public.friends enable row level security;
alter table public.cards enable row level security;

create policy "friends read their own row" on public.friends
  for select to authenticated using (user_id = (select auth.uid()));

create policy "friends read their own cards" on public.cards
  for select to authenticated using (friend_id = (select auth.uid()));
