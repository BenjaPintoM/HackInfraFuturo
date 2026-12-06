-- =============================================================================
-- GuardaRed — Gamificación ciudadana: puntos, niveles, insignias y ranking (#61)
-- Migración idempotente (005_gamificacion.sql)
-- =============================================================================

-- 1. Tabla de vecinos (identificados por teléfono E.164; nunca expuesta al cliente)
create table if not exists public.vecinos (
  phone         text primary key,
  alias         text not null,
  perfil_token  text unique,
  comuna_id     int,
  puntos        int not null default 0 check (puntos >= 0),
  nivel         text not null default 'Vecino atento',
  created_at    timestamptz not null default now()
);

create index if not exists idx_vecinos_comuna_puntos
  on public.vecinos (comuna_id, puntos desc, created_at asc);

-- 2. Ledger idempotente de eventos de puntos
create table if not exists public.eventos_puntos (
  id          bigint generated always as identity primary key,
  phone       text not null references public.vecinos (phone) on delete cascade,
  ticket_id   bigint not null references public.tickets (id) on delete cascade,
  tipo        text not null
              check (tipo in (
                'reporte_aceptado',
                'bono_riesgo_medio',
                'bono_riesgo_critico',
                'co_reporte',
                'poda_verificada'
              )),
  puntos      int not null check (puntos >= 0),
  created_at  timestamptz not null default now(),
  unique (phone, ticket_id, tipo)
);

create index if not exists idx_eventos_puntos_phone_created
  on public.eventos_puntos (phone, created_at desc);

create index if not exists idx_eventos_puntos_ticket_id
  on public.eventos_puntos (ticket_id);

-- 3. Catálogo de insignias e insignias otorgadas a cada vecino
create table if not exists public.insignias (
  codigo       text primary key,
  nombre       text not null,
  descripcion  text not null
);

insert into public.insignias (codigo, nombre, descripcion)
values
  ('primer_reporte', 'Primer reporte', 'Primer reporte validado'),
  ('primer_reporte_critico', 'Primer reporte crítico', 'Primer reporte crítico'),
  ('podas_logradas', '3 podas logradas', '3 podas verificadas'),
  ('previsor', 'Previsor', 'Previsor por reportar antes de una ráfaga pronosticada sobre 50 km/h')
on conflict (codigo) do update
set nombre = excluded.nombre,
    descripcion = excluded.descripcion;

create table if not exists public.vecino_insignias (
  phone        text not null references public.vecinos (phone) on delete cascade,
  codigo       text not null references public.insignias (codigo) on delete cascade,
  ticket_id    bigint references public.tickets (id) on delete set null,
  detalle      text,
  otorgada_en  timestamptz not null default now(),
  primary key (phone, codigo)
);

-- 4. Cálculo de nivel y trigger que mantiene vecinos.puntos y vecinos.nivel como caché
create or replace function public.nivel_por_puntos(p_puntos int)
returns text
language sql
immutable
set search_path = public, pg_temp
as $$
  select case
    when coalesce(p_puntos, 0) >= 400 then 'GuardaRed de oro'
    when coalesce(p_puntos, 0) >= 150 then 'Guardián de la red'
    when coalesce(p_puntos, 0) >= 50  then 'Vigía del barrio'
    else 'Vecino atento'
  end;
$$;

create or replace function public.recalcular_vecino_puntos()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_phone text;
  v_total int;
begin
  if tg_op in ('INSERT', 'UPDATE') then
    v_phone := new.phone;
    select coalesce(sum(puntos), 0)::int
      into v_total
      from public.eventos_puntos
      where phone = v_phone;

    update public.vecinos
      set puntos = v_total,
          nivel = public.nivel_por_puntos(v_total)
      where phone = v_phone;
  end if;

  if tg_op = 'DELETE' or (tg_op = 'UPDATE' and old.phone is distinct from new.phone) then
    v_phone := old.phone;
    select coalesce(sum(puntos), 0)::int
      into v_total
      from public.eventos_puntos
      where phone = v_phone;

    update public.vecinos
      set puntos = v_total,
          nivel = public.nivel_por_puntos(v_total)
      where phone = v_phone;
  end if;

  return coalesce(new, old);
end;
$$;

revoke all on function public.recalcular_vecino_puntos() from public, anon, authenticated;

drop trigger if exists trg_eventos_puntos_recalcular on public.eventos_puntos;
create trigger trg_eventos_puntos_recalcular
  after insert or update or delete on public.eventos_puntos
  for each row
  execute function public.recalcular_vecino_puntos();

-- 5. Vista pública de ranking comunal (solo alias, nivel, puntos y posición; sin teléfono)
create or replace view public.ranking_comunal as
select
  comuna_id,
  alias,
  nivel,
  puntos,
  row_number() over (
    partition by comuna_id
    order by puntos desc, created_at asc
  )::int as posicion
from public.vecinos
where puntos > 0;

-- 6. Políticas RLS: vecinos, eventos_puntos y vecino_insignias solo vía service_role
alter table public.vecinos enable row level security;
alter table public.eventos_puntos enable row level security;
alter table public.insignias enable row level security;
alter table public.vecino_insignias enable row level security;

revoke all on table public.vecinos from anon, authenticated;
revoke all on table public.eventos_puntos from anon, authenticated;
revoke all on table public.vecino_insignias from anon, authenticated;

drop policy if exists vecinos_deny_all on public.vecinos;
create policy vecinos_deny_all
  on public.vecinos
  for all
  to anon, authenticated
  using (false)
  with check (false);

drop policy if exists eventos_puntos_deny_all on public.eventos_puntos;
create policy eventos_puntos_deny_all
  on public.eventos_puntos
  for all
  to anon, authenticated
  using (false)
  with check (false);

drop policy if exists vecino_insignias_deny_all on public.vecino_insignias;
create policy vecino_insignias_deny_all
  on public.vecino_insignias
  for all
  to anon, authenticated
  using (false)
  with check (false);

drop policy if exists insignias_select_public on public.insignias;
create policy insignias_select_public
  on public.insignias
  for select
  to anon, authenticated
  using (true);

grant select on public.insignias to anon, authenticated;
grant select on public.ranking_comunal to anon, authenticated;
