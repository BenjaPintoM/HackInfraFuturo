-- =============================================================================
-- GuardaRed — Visibilidad de órdenes aprobadas sin empresa para jefe_cuadrilla
-- (003_rls_jefe_ordenes_aprobadas.sql)
-- Issue #65: Desbloquear la aceptación de órdenes desde /cuadrilla (#51)
-- =============================================================================
-- Requiere haber aplicado previamente 001_init.sql y 002_rls_comuna_empresa.sql.
--
-- Cuando la municipalidad aprueba un despacho (estado = 'aprobado'), el ticket
-- todavía no tiene empresa_id asignado hasta que un jefe_cuadrilla acepta la
-- orden. Esta migración amplía tickets_select_scoped para que únicamente
-- jefe_cuadrilla pueda ver tickets aprobados sin empresa de su misma comuna,
-- manteniendo a operario_poda acotado a los tickets ya asignados a su empresa.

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
    or (
      public.current_user_role() = 'jefe_cuadrilla'
      and tickets.estado = 'aprobado'
      and tickets.empresa_id is null
      and public.current_user_comuna_id() is not null
      and tickets.comuna_id = public.current_user_comuna_id()
    )
  );
