-- =============================================================================
-- GuardaRed — Migración inicial (001_init.sql)
-- Alineado con README.md (sección 7) y contracts/contrato.schema.json (v1)
-- =============================================================================

-- 1. Tipo enum de roles
do $$
begin
  if not exists (select 1 from pg_type where typname = 'user_role') then
    create type public.user_role as enum (
      'ciudadano',
      'inspector_municipal',
      'admin_municipal',
      'jefe_cuadrilla',
      'operario_poda'
    );
  end if;
end $$;

-- 2. Tabla de perfiles institucionales (enlazada a auth.users)
create table if not exists public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  role        public.user_role not null default 'ciudadano',
  phone       text unique,          -- identidad vía WhatsApp (E.164)
  comuna_id   int,                  -- para roles municipales
  empresa_id  int,                  -- para roles contratistas
  created_at  timestamptz not null default now()
);

-- 3. Tabla principal de tickets
create table if not exists public.tickets (
  id               bigint generated always as identity primary key,
  reporter_phone   text not null,
  lat              double precision not null,
  lng              double precision not null,
  direccion        text,
  comuna_id        int,
  estado           text not null default 'recibido'
                   check (estado in ('recibido', 'analizado', 'aprobado', 'despachado', 'cerrado', 'descartado')),
  riesgo           text
                   check (riesgo is null or riesgo in ('bajo', 'medio', 'critico')),
  riesgo_detalle   jsonb,            -- puntaje_visual, factor_viento, factor_lluvia, indice, nivel
  jurisdiccion     text
                   check (jurisdiccion is null or jurisdiccion in ('municipal', 'electrica')),
  analisis         jsonb,            -- salida estructurada de Mistral (AnalisisVision)
  clima            jsonb,            -- pronóstico 72 h de Open-Meteo (Clima)
  empresa_id       int,              -- contratista asignada
  foto_antes_url   text,
  foto_despues_url text,
  oficio_url       text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create index if not exists idx_tickets_estado on public.tickets (estado);
create index if not exists idx_tickets_comuna_id on public.tickets (comuna_id);
create index if not exists idx_tickets_empresa_id on public.tickets (empresa_id);
create index if not exists idx_tickets_created_at on public.tickets (created_at desc);

-- Trigger para mantener updated_at al día en cada UPDATE
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists trg_tickets_updated_at on public.tickets;
create trigger trg_tickets_updated_at
  before update on public.tickets
  for each row
  execute function public.set_updated_at();

-- 4. Reportes pendientes (une video + ubicación enviados por separado vía WhatsApp)
create table if not exists public.reportes_pendientes (
  phone       text primary key,
  video_url   text,
  lat         double precision,
  lng         double precision,
  direccion   text,                 -- geocodificación inversa para confirmar
  expires_at  timestamptz not null default now() + interval '10 minutes'
);

-- 5. Habilitar Supabase Realtime para la tabla tickets (mapa en vivo)
do $$
begin
  if not exists (
    select 1
    from pg_publication_tables
    where pubname = 'supabase_realtime'
      and schemaname = 'public'
      and tablename = 'tickets'
  ) then
    alter publication supabase_realtime add table public.tickets;
  end if;
end $$;

-- 6. Bucket de Storage para fotos (antes/después) y oficios PDF
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'fotos',
  'fotos',
  true,
  10485760, -- 10 MB
  array['image/jpeg', 'image/png', 'image/webp', 'application/pdf']
)
on conflict (id) do update
set public = excluded.public,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

-- Lectura pública de objetos del bucket 'fotos' (escritura vía service_role desde el backend)
do $$
begin
  if not exists (
    select 1
    from pg_policies
    where schemaname = 'storage'
      and tablename = 'objects'
      and policyname = 'fotos_lectura_publica'
  ) then
    create policy fotos_lectura_publica
      on storage.objects
      for select
      using (bucket_id = 'fotos');
  end if;
end $$;
