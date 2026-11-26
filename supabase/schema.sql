-- ════════════════════════════════════════════════════════════
--  Nos plans — synchro à deux (Supabase)
--  À coller une seule fois dans : Supabase → SQL Editor → Run
-- ════════════════════════════════════════════════════════════
--  Principe : une seule table, inaccessible directement (RLS sans policy).
--  L'appli passe par deux fonctions qui exigent le « code secret de l'espace »
--  (32 caractères générés dans les réglages). Sans ce code, rien n'est lisible.

create sequence if not exists public.td_srv_seq;

create table if not exists public.td_items (
  space   text    not null,
  id      text    not null,
  data    jsonb   not null,
  ts      bigint  not null,                       -- horodatage de la modif (côté appareil)
  deleted boolean not null default false,
  srv     bigint  not null default nextval('public.td_srv_seq'), -- curseur serveur (toujours croissant)
  primary key (space, id)
);
create index if not exists td_items_space_srv on public.td_items (space, srv);

alter table public.td_items enable row level security;   -- aucune policy => aucun accès direct
revoke all on public.td_items from anon, authenticated;

-- Lire ce qui a changé depuis le dernier passage
create or replace function public.td_pull(p_space text, p_since bigint default 0)
returns table (id text, data jsonb, ts bigint, deleted boolean, srv bigint)
language sql security definer set search_path = public as $$
  select t.id, t.data, t.ts, t.deleted, t.srv
  from td_items t
  where t.space = p_space and length(p_space) >= 16 and t.srv > coalesce(p_since, 0)
  order by t.srv
  limit 2000;
$$;

-- Envoyer des modifications (la plus récente gagne)
create or replace function public.td_push(p_space text, p_items jsonb)
returns void
language plpgsql security definer set search_path = public as $$
begin
  if length(p_space) < 16 then raise exception 'code espace trop court'; end if;
  insert into td_items as t (space, id, data, ts, deleted, srv)
  select p_space, x->>'id', x->'data', (x->>'ts')::bigint, coalesce((x->>'deleted')::boolean, false),
         nextval('public.td_srv_seq')
  from jsonb_array_elements(p_items) x
  where x ? 'id' and x ? 'ts'
  on conflict (space, id) do update
    set data = excluded.data, ts = excluded.ts, deleted = excluded.deleted, srv = excluded.srv
    where t.ts <= excluded.ts;
end;
$$;

revoke all on function public.td_pull(text, bigint) from public;
revoke all on function public.td_push(text, jsonb) from public;
grant execute on function public.td_pull(text, bigint) to anon, authenticated;
grant execute on function public.td_push(text, jsonb) to anon, authenticated;
