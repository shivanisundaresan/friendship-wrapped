-- Photos and stickers live in a private bucket, one folder per friend, named after their user ID.
-- A friend can open files in their own folder only. Nobody but the server can add, change or delete them.
insert into storage.buckets (id, name, public) values ('photos', 'photos', false)
  on conflict (id) do update set public = false;

drop policy if exists "friends open their own photos" on storage.objects;
create policy "friends open their own photos" on storage.objects
  for select to authenticated
  using (bucket_id = 'photos' and (storage.foldername(name))[1] = (select auth.uid())::text);
