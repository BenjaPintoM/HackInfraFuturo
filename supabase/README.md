# Supabase

Migraciones SQL, configuración de Storage y scripts de seed para GuardaRed.

## 1. Aplicar migraciones SQL (en orden)

Abre el **SQL Editor** de tu proyecto en Supabase y ejecuta, en este orden, el contenido completo de:

1. `supabase/migrations/001_init.sql` — esquema inicial (enum `public.user_role`, tablas `profiles`, `tickets` y `reportes_pendientes`, trigger `updated_at`, publicación **Supabase Realtime** y bucket público `fotos`).
2. `supabase/migrations/002_rls_comuna_empresa.sql` — políticas RLS por rol, `comuna_id` y `empresa_id` (`tickets_select_scoped`, `profiles_select_own`, bloqueo de `reportes_pendientes`).
3. `supabase/migrations/003_rls_jefe_ordenes_aprobadas.sql` — amplía `tickets_select_scoped` para que `jefe_cuadrilla` vea tickets `aprobado` sin empresa asignada dentro de su comuna (necesario para aceptar órdenes desde `/cuadrilla`), manteniendo a `operario_poda` acotado a su `empresa_id`.
4. `supabase/migrations/004_tickets_closed_at.sql` — agrega `closed_at timestamptz` e índice en `public.tickets` para registrar la fecha real de cierre y calcular el KPI de tiempo promedio de resolución (#52).
5. `supabase/migrations/005_tickets_verificacion.sql` — agrega `verificacion jsonb` en `public.tickets` con el último resultado de la verificación de la foto del después (`{despejado, confianza, descripcion}`), para que cuadrilla, dashboard y seguimiento muestren si se aprobó o hay que subir otra foto (#54).
6. `supabase/migrations/006_gamificacion.sql` — tablas `vecinos`, `eventos_puntos`, `insignias` y `vecino_insignias`, trigger de caché de puntos/nivel, vista `ranking_comunal` y políticas RLS (#61).

Todas las migraciones son idempotentes.

## 2. Cargar cuentas demo

Configura `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` en el `.env` de la raíz y ejecuta:

```bash
python3 supabase/seed/seed_demo_accounts.py
```

Por defecto crea las cuentas `muni@guardared.demo`, `jefe@guardared.demo` y `operario@guardared.demo`. Puedes sobreescribir los correos con `DEMO_EMAIL_ADMIN`, `DEMO_EMAIL_JEFE` y `DEMO_EMAIL_OPERARIO` en `.env` (útil para probar Magic Links / OTP con alias de Gmail).

Para poblar también 2 tickets de ejemplo en el mapa (subiendo antes las fotos reales de `supabase/seed/assets/` al bucket público `fotos` con `x-upsert: true`):

```bash
python3 supabase/seed/seed_demo_accounts.py --with-sample-tickets
```

Para reparar de forma idempotente cualquier ticket existente cuya `foto_antes_url` o `foto_despues_url` todavía apunte a `example.supabase.co`:

```bash
python3 supabase/seed/seed_demo_accounts.py --fix-broken-urls
```
