-- #54/#60: guardar el resultado de la verificación de la foto del después para
-- que cuadrilla, dashboard y seguimiento muestren si se aprobó o se rechazó.
-- Forma: VerificacionDespeje del contrato ({despejado, confianza, descripcion}).
-- Se vuelve a null cada vez que la cuadrilla sube una foto nueva.
alter table public.tickets
  add column if not exists verificacion jsonb;
