# Frontend — GuardaRed (`/web`)

Aplicación Next.js + Leaflet para la homepage pública, seguimiento ciudadano, dashboard comunal y vista móvil de cuadrillas.

## Configuración local

1. Copia el archivo de ejemplo de variables de entorno y completa los valores:
   - `NEXT_PUBLIC_SUPABASE_URL`: URL del proyecto Supabase.
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`: clave pública anónima (`anon` / `publishable`) de Supabase.
   - `NEXT_PUBLIC_WHATSAPP_NUMBER`: número de prueba de Meta WhatsApp Cloud API (ej. `15556481772`).
   - `NEXT_PUBLIC_WHATSAPP_TEXTO`: mensaje inicial sugerido (ej. `Hola`). Con Meta no hace falta código `join`, pero cada teléfono debe estar en la lista de destinatarios del número de prueba.

2. Instala dependencias y levanta el servidor de desarrollo:
   `npm ci && npm run dev`
