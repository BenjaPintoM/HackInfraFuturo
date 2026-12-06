-- =============================================================================
-- GuardaRed — Políticas RLS por comuna y por empresa (002_rls_comuna_empresa.sql)
-- Issue #19: Aislamiento de acceso por rol, comuna_id y empresa_id
-- =============================================================================

-- 1. Funciones auxiliares para consultar el perfil del usuario autenticado sin recursión RLS
create or replace function public.current_user_role()
returns public.user_role
language sql
stable
security definer
set search_path = public
as $$
  select role
  from public.profiles
  where id = auth.uid();
$$;

create or replace function public.current_user_comuna_id()
returns int
language sql
stable
security definer
set search_path = public
as $$
  select comuna_id
  from public.profiles
  where id = auth.uid();
$$;

create or replace function public.current_user_empresa_id()
returns int
language sql
stable
security definer
set search_path = public
as $$
  select empresa_id
  from public.profiles
  where id = auth.uid();
$$;

revoke all on function public.current_user_role() from public;
revoke all on function public.current_user_comuna_id() from public;
revoke all on function public.current_user_empresa_id() from public;

grant execute on function public.current_user_role() to authenticated;
grant execute on function public.current_user_comuna_id() to authenticated;
grant execute on function public.current_user_empresa_id() to authenticated;

-- 2. Habilitar RLS en profiles, tickets y reportes_pendientes
alter table public.profiles enable row level security;
alter table public.tickets enable row level security;
alter table public.reportes_pendientes enable row level security;

-- 3. Políticas en public.profiles
-- Cada usuario autenticado solo puede leer su propio perfil
drop policy if exists profiles_select_own on public.profiles;
create policy profiles_select_own
  on public.profiles
  for select
  to authenticated
  using (id = auth.uid());

-- 4. Políticas en public.reportes_pendientes
-- Tabla temporal de ingesta WhatsApp: sin acceso directo para anon ni authenticated
-- (el backend accede mediante service_role)
drop policy if exists reportes_pendientes_deny_all on public.reportes_pendientes;
create policy reportes_pendientes_deny_all
  on public.reportes_pendientes
  for all
  to anon, authenticated
  using (false)
  with check (false);

-- 5. Políticas en public.tickets
-- Se elimina cualquier lectura anónima directa para proteger reporter_phone y datos operativos;
-- el seguimiento público debe pasar por GET /api/tickets/{id}/publico en el backend.
drop policy if exists tickets_select_scoped on public.tickets;
create policy tickets_select_scoped
  on public.tickets
  for select
  to authenticated
  using (
    (
      public.current_user_role() in ('admin_municipal', 'inspector_municipal')
      and public.current_user_comuna_id() is not null
      and tickets.comuna_id = public.current_user_comuna_id()
    )
    or (
      public.current_user_role() in ('jefe_cuadrilla', 'operario_poda')
      and public.current_user_empresa_id() is not null
      and tickets.empresa_id = public.current_user_empresa_id()
    )
  );

-- Actualizaciones directas desde cliente autenticado acotadas a su ámbito
-- (las transiciones críticas y subidas de evidencia se realizan vía backend con service_role)
drop policy if exists tickets_update_scoped on public.tickets;
create policy tickets_update_scoped
  on public.tickets
  for update
  to authenticated
  using (
    (
      public.current_user_role() in ('admin_municipal', 'inspector_municipal')
      and public.current_user_comuna_id() is not null
      and tickets.comuna_id = public.current_user_comuna_id()
    )
    or (
      public.current_user_role() in ('jefe_cuadrilla', 'operario_poda')
      and public.current_user_empresa_id() is not null
      and tickets.empresa_id = public.current_user_empresa_id()
    )
  )
  with check (
    (
      public.current_user_role() in ('admin_municipal', 'inspector_municipal')
      and public.current_user_comuna_id() is not null
      and tickets.comuna_id = public.current_user_comuna_id()
    )
    or (
      public.current_user_role() in ('jefe_cuadrilla', 'operario_poda')
      and public.current_user_empresa_id() is not null
      and tickets.empresa_id = public.current_user_empresa_id()
    )
  );
