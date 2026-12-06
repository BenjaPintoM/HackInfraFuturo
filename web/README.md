# Frontend — GuardaRed (`/web`)

Aplicación Next.js + Leaflet para la homepage pública, seguimiento ciudadano, dashboard comunal y vista móvil de cuadrillas.

## Configuración local

1. Copia el archivo de ejemplo de variables de entorno y completa los valores:
   - `NEXT_PUBLIC_SUPABASE_URL`: URL del proyecto Supabase.
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: clave pública anónima (`anon` / `publishable`) de Supabase.
   - `NEXT_PUBLIC_WHATSAPP_NUMBER`: número del sandbox de Twilio (ej. `+14155238886`).
   - `NEXT_PUBLIC_WHATSAPP_TEXTO`: mensaje inicial requerido por el sandbox (ej. `join palabra-clave`).

2. Instala dependencias y levanta el servidor de desarrollo:
   `npm ci && npm run dev`
