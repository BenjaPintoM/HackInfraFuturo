# Supabase

Migraciones SQL, configuración de Storage y scripts de seed para GuardaRed.

## 1. Aplicar el esquema inicial

Abre el **SQL Editor** de tu proyecto en Supabase y ejecuta el contenido completo de:

- `supabase/migrations/001_init.sql`

Esto crea (de forma idempotente):
- El enum `public.user_role`.
- Las tablas `public.profiles`, `public.tickets` (alineada con `contracts/contrato.schema.json`) y `public.reportes_pendientes`.
- El trigger `updated_at` y la publicación de **Supabase Realtime** para `public.tickets`.
- El bucket público `fotos` en Supabase Storage (para fotos `antes/`, `despues/` y oficios PDF).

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
