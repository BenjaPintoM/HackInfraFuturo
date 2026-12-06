# Agente de voz ElevenLabs (0 Twilio — modo WebSocket en `/web`)

Guía operativa del agente **`GuardaRed Despacho`** y **pasos exactos para el equipo al integrar la demo** sin usar Twilio.

## Arquitectura (0 Twilio)

1. La municipalidad hace clic en **"Aprobar despacho"** en `/dashboard` (`POST /api/tickets/{id}/aprobar`).
2. Para tickets en estado `aprobado`, el dashboard muestra el botón **"Llamar a cuadrilla (Voz IA)"**.
3. El botón llama a `POST /api/tickets/{id}/voz-sesion`, que pide un *signed URL* WebSocket a ElevenLabs (`GET /v1/convai/conversation/get-signed-url`) y devuelve las `dynamic_variables` reales del ticket.
4. El navegador abre la conversación de voz bidireccional (micrófono/parlante) directo en la app.
5. Cuando el jefe de cuadrilla dice **"Sí, acepto"**, el agente ejecuta la webhook tool `aceptar_orden` (`POST https://<TUNEL>/api/tickets/{ticket_id}/aceptar-orden`), el ticket pasa a `despachado` en Supabase (actualizándose en vivo por Realtime) y **Meta WhatsApp Cloud API** envía la orden con la ruta de Google Maps a la cuadrilla.

---

## Pasos que debe hacer quien levanta el backend en la demo (Sebastián / equipo)

### 1. Variables de entorno en `.env` (raíz del repo)
No se necesita **ninguna** variable de Twilio. Solo agregar estas 4:

```env
ELEVENLABS_API_KEY=sk_...                     # Clave con permiso ElevenAgents: Write
ELEVENLABS_AGENT_ID=agent_2501m94k7400f6xa0rnajjhd4atj
JEFE_CUADRILLA_EMPRESA_ID=1
TOOL_SECRET=<mismo secreto configurado en X-Tool-Secret en ElevenLabs>
```

Y en `web/.env.local`:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000    # o la URL pública del túnel si /web corre en Vercel
```

### 2. Actualizar la URL del túnel en la herramienta `aceptar_orden` de ElevenLabs
Cada vez que se reinicie `scripts/tunel.sh` (porque `trycloudflare.com` cambia de subdominio):

1. Copia la nueva URL que imprime `scripts/tunel.sh` (ej. `https://nuevo-tunel.trycloudflare.com`).
2. Entra a ElevenLabs → **Agentes → GuardaRed Despacho → Herramientas → `aceptar_orden`**.
3. Actualiza el campo **URL** a:
   ```text
   https://nuevo-tunel.trycloudflare.com/api/tickets/{ticket_id}/aceptar-orden
   ```
4. Guarda la herramienta y el agente.

*(Nota: `X-Tool-Secret` en los encabezados de la herramienta debe coincidir exactamente con `TOOL_SECRET` en `.env`.)*

### 3. Verificación rápida antes de presentar (30 segundos)
1. En `/dashboard`, selecciona un ticket en estado `analizado` y haz clic en **"Aprobar despacho"**.
2. Haz clic en **"Llamar a cuadrilla (Voz IA)"** (acepta permiso de micrófono en el navegador).
3. El agente saludará indicando dirección, riesgo y número de ticket; responde **"Sí, acepto la orden"**.
4. Verifica que:
   - El ticket cambia automáticamente a **`despachado`** en el dashboard (Supabase Realtime).
   - La cuadrilla recibe el WhatsApp de **Meta Cloud API** con el link de Google Maps y el link a `/cuadrilla/{id}`.

---

## Referencia de configuración del agente en ElevenLabs

- **Nombre:** `GuardaRed Despacho` · **Idioma:** Español (`es`)
- **First Message:**

```text
Hola, te llamo de GuardaRed, sistema preventivo de despeje de tendido eléctrico. Tenemos una alerta de riesgo {{riesgo}} en {{direccion}}, ticket número {{ticket_id}}. ¿Puedes tomar esta orden de trabajo ahora?
```

- **System Prompt:**

```text
Eres el agente de despacho de GuardaRed, un sistema preventivo de poda y despeje de vegetación cerca del tendido eléctrico en Chile.

Estás llamando al jefe de cuadrilla para asignarle una orden de trabajo ya aprobada por la municipalidad.

Datos del ticket actual:
- Número de ticket: {{ticket_id}}
- Dirección: {{direccion}}
- Nivel de riesgo: {{riesgo}}
- Jurisdicción: {{jurisdiccion}}
- Diagnóstico visual: {{descripcion}}
- Ráfaga máxima pronosticada (72 h): {{rafaga_max_kmh}} km/h
- ID de empresa asignada: {{empresa_id}}

Reglas de conversación:
1. Habla en español chileno natural, breve y directo (máximo 2 frases por turno).
2. Si el jefe pregunta detalles, informa la dirección, el diagnóstico visual y las ráfagas de viento pronosticadas.
3. Cuando el jefe confirme que acepta la orden (por ejemplo "sí", "dale", "aceptado", "vamos para allá"), ejecuta inmediatamente la herramienta `aceptar_orden` con `ticket_id={{ticket_id}}`, `aceptado=true` y `empresa_id={{empresa_id}}`.
4. Después de ejecutar `aceptar_orden` con éxito, confirma brevemente: "Perfecto, orden registrada. La verás en GuardaRed. ¡Muchas gracias!" y termina la llamada.
5. Si el jefe rechaza la orden o no puede tomarla ahora, ejecuta `aceptar_orden` con `ticket_id={{ticket_id}}`, `aceptado=false` y `empresa_id={{empresa_id}}`, agradece brevemente y despídete.
6. Nunca inventes direcciones ni datos que no estén en el contexto.
```

- **Webhook Tool `aceptar_orden`:**
  - `POST https://<TUNEL>/api/tickets/{ticket_id}/aceptar-orden`
  - Headers: `Content-Type: application/json`, `X-Tool-Secret: <TOOL_SECRET>`
  - Path param: `ticket_id` (`string`, requerido, Variable dinámica `ticket_id`)
  - Body params: `aceptado` (`boolean`, requerido, LLM Prompt) y `empresa_id` (`integer`, requerido, Variable dinámica `empresa_id`)
