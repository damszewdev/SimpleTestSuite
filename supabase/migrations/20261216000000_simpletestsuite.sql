-- SimpleTestSuite cloud sync: one encrypted vault + latest encrypted snapshot
-- per authenticated Supabase user. RLS is the security boundary; never put a
-- service_role/secret key in the desktop or Android client.

create table if not exists public.sts_sync_meta (
    user_id uuid primary key default auth.uid()
        references auth.users(id) on delete cascade,
    vault jsonb not null,
    updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.sts_snapshots (
    user_id uuid primary key default auth.uid()
        references auth.users(id) on delete cascade,
    device_id text not null,
    envelope jsonb not null,
    sha256 text not null,
    size_bytes bigint not null default 0,
    updated_at timestamptz not null default timezone('utc', now())
);

alter table public.sts_sync_meta enable row level security;
alter table public.sts_snapshots enable row level security;

revoke all on table public.sts_sync_meta from anon;
revoke all on table public.sts_snapshots from anon;
grant select, insert, update, delete on table public.sts_sync_meta to authenticated;
grant select, insert, update, delete on table public.sts_snapshots to authenticated;

drop policy if exists "Users manage their own sync vault" on public.sts_sync_meta;
create policy "Users manage their own sync vault"
    on public.sts_sync_meta
    for all
    to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

drop policy if exists "Users manage their own sync snapshot" on public.sts_snapshots;
create policy "Users manage their own sync snapshot"
    on public.sts_snapshots
    for all
    to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);
