-- Paste into the Supabase SQL Editor to check the privacy rules on the real project.
-- It adds two fake friends, tries to break in as each kind of visitor, then undoes everything.
do $$
declare
  a uuid := gen_random_uuid();
  b uuid := gen_random_uuid();
  problems text := '';
  n integer;
  r text;
  stmt text;
begin
  begin
    insert into auth.users (id) values (a), (b);
    insert into public.friends values (a, 'Fake A', '#F2B9C8', 'blush'), (b, 'Fake B', '#6A95CE', 'sky');
    insert into public.cards (friend_id, position, type, body) values (a, 0, 'letter', 'for A'), (b, 0, 'letter', 'for B');
    insert into storage.objects (bucket_id, name) values ('photos', a || '/photo.jpg'), ('photos', b || '/photo.jpg');

    -- signed in as A: only A's page
    perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
    set local role authenticated;
    if (select auth.uid()) is distinct from a then problems := problems || 'sign-in was not simulated; '; end if;
    select count(*) into n from public.cards where friend_id = a;
    if n <> 1 then problems := problems || 'A cannot see their own cards; '; end if;
    select count(*) into n from public.friends where user_id = a;
    if n <> 1 then problems := problems || 'A cannot see their own row; '; end if;
    select count(*) into n from public.cards where friend_id <> a;
    if n <> 0 then problems := problems || 'A can see other cards; '; end if;
    select count(*) into n from public.friends where user_id <> a;
    if n <> 0 then problems := problems || 'A can see other friends; '; end if;
    select count(*) into n from storage.objects where bucket_id = 'photos' and name = a || '/photo.jpg';
    if n <> 1 then problems := problems || 'A cannot open their own photo; '; end if;
    select count(*) into n from storage.objects where bucket_id = 'photos' and name <> a || '/photo.jpg';
    if n <> 0 then problems := problems || 'A can open other photos; '; end if;

    -- nobody but the server can change anything, and signed-out visitors can't read either
    foreach r in array array['authenticated', 'anon'] loop
      execute format('set local role %I', r);
      foreach stmt in array array[
        'insert into public.cards (friend_id, position, type) values (auth.uid(), 9, ''letter'')',
        'update public.cards set body = ''changed''', 'delete from public.cards', 'truncate public.cards',
        'update public.friends set display_name = ''changed''', 'delete from public.friends',
        'truncate public.friends cascade', 'select 1 from public.cards', 'select 1 from public.friends'] loop
        continue when r = 'authenticated' and stmt like 'select%';
        begin
          execute stmt;
          problems := problems || r || ' was allowed to: ' || stmt || '; ';
        exception when insufficient_privilege then null;   -- refused, as it should be
        end;
      end loop;
    end loop;

    perform set_config('request.jwt.claims', '', true);   -- the loop left us signed out
    select count(*) into n from storage.objects where bucket_id = 'photos';
    if n <> 0 then problems := problems || 'a signed-out visitor can open photos; '; end if;

    raise exception 'undo' using errcode = 'UNDO1';
  exception when sqlstate 'UNDO1' then null;   -- leaving this block removes the fake friends
  end;

  select count(*) into n from auth.users where id in (a, b);
  if n <> 0 then problems := problems || 'the fake friends were not removed; '; end if;
  if (select public from storage.buckets where id = 'photos') then problems := problems || 'the photo bucket is public; '; end if;
  perform set_config('reel.result', case when problems = '' then 'ALL CHECKS PASSED' else 'PROBLEM: ' || problems end, false);
end $$;
select current_setting('reel.result') as result;
