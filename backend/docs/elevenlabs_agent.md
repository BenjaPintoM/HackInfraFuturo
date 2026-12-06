# Configuración del agente de voz en ElevenLabs (#11 y #16)

Guía rápida para dejar operativo el agente saliente de **GuardaRed** en ElevenLabs conectado a Twilio y al backend en FastAPI.

## 1. Crear el agente en ElevenLabs

En [elevenlabs.io](https://elevenlabs.io) → **Conversational AI → Agents → Create Agent (Blank)**:

- **Nombre:** `GuardaRed Despacho`
- **Idioma:** Español (`es`)
- **Voz:** elegir una voz en español latinoamericano clara y natural (ej. *Valentina*, *Mateo* o similar).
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

## 2. Configurar la herramienta (Webhook Tool) `aceptar_orden`

En el agente → **Tools → Add Tool → Webhook**:

- **Name:** `aceptar_orden`
- **Description:** `Registra en el backend de GuardaRed si el jefe de cuadrilla acepta o rechaza la orden de trabajo.`
- **Method:** `POST`
- **URL:** `https://<TU-TUNEL-PUBLICO>/api/tickets/{ticket_id}/aceptar-orden`
- **Headers:**
  - `Content-Type`: `application/json`
  - `X-Tool-Secret`: `<el mismo valor que pusiste en TOOL_SECRET en .env>`
- **Path parameters:**
  - `ticket_id` (string, required): `Número de ticket recibido en la variable dinámica {{ticket_id}}.`
- **Body parameters (JSON):**
  - `aceptado` (boolean, required): `true si el jefe acepta la orden, false si la rechaza.`
  - `empresa_id` (integer, required): `ID numérico de la empresa asignada ({{empresa_id}}).`

## 3. Conectar el número de Twilio en ElevenLabs

1. En ElevenLabs → **Phone Numbers → Import Phone Number (Twilio)**.
2. Ingresa tu número de Twilio con capacidad de voz (`+1...` o `+56...`), `TWILIO_ACCOUNT_SID` y `TWILIO_AUTH_TOKEN`.
3. Asigna el agente `GuardaRed Despacho` a ese número.
4. Copia el **Phone Number ID** (`phnum_...`) y el **Agent ID** (`agent_...`).

*(Nota: si usas cuenta Trial de Twilio, agrega el teléfono del jefe de cuadrilla en Twilio → **Verified Caller IDs**).*

## 4. Variables en `.env`

```env
ELEVENLABS_API_KEY=sk_...
ELEVENLABS_AGENT_ID=agent_...
ELEVENLABS_AGENT_PHONE_NUMBER_ID=phnum_...
JEFE_CUADRILLA_PHONE=+569XXXXXXXX
JEFE_CUADRILLA_EMPRESA_ID=1
TOOL_SECRET=secreto-compartido-demo
```

## 5. Prueba rápida

Con FastAPI corriendo y expuesto por el túnel público:

```bash
# 1) Aprobar un ticket en estado 'analizado' (dispara la llamada automáticamente)
curl -X POST http://localhost:8000/api/tickets/1/aprobar

# 2) Reintentar llamada manualmente para un ticket en estado 'aprobado'
curl -X POST http://localhost:8000/api/tickets/1/llamar
```
