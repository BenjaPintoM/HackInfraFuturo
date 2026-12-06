# Contrato de datos v1 (issue #4)

Fuente de verdad compartida entre el pipeline de IA, el backend y el frontend.

| Archivo | Para quién |
|---|---|
| [`contrato.schema.json`](contrato.schema.json) | **Fuente de verdad** (JSON Schema 2020-12). También se pasa a Mistral como `response_format`. |
| [`python/contrato.py`](python/contrato.py) | Backend: modelos Pydantic v2 y máquina de estados |
| [`typescript/contrato.ts`](typescript/contrato.ts) | Frontend: tipos, transiciones, etiquetas y colores |
| [`typescript/ejemplos.ts`](typescript/ejemplos.ts) | Frontend: mocks tipados a partir de `ejemplos/` |
| [`ejemplos/`](ejemplos/) | Payloads de ejemplo (usar como mocks) |

**Regla:** si cambias el schema, actualiza los dos lenguajes y los ejemplos, y corre las verificaciones:

```bash
uv run --no-project --with pydantic --with jsonschema --with rfc3339-validator --with pytest \
  pytest contracts/python
npx -y -p typescript@5.6.3 tsc -p contracts/typescript
```

## 1. Análisis de visión (`tickets.analisis`)

Mistral recibe los 3 fotogramas más nítidos y devuelve **solo datos observables**. **El riesgo no lo decide el LLM**: lo calcula la fórmula (sección 3).

```json
{
  "escena_valida": true,
  "contacto": "contacto",
  "tipo_linea": "media_tension",
  "follaje": "denso",
  "confianza": 0.86,
  "descripcion": "Rama de aromo apoyada sobre línea de media tensión",
  "fotograma_principal": 1
}
```

| Campo | Valores | Significado |
|---|---|---|
| `escena_valida` | `bool` | `false` si no se ven vegetación y cables a la vez (video equivocado, oscuro o borroso). El ticket pasa a `descartado`. |
| `contacto` | `contacto` · `cerca` · `despejado` | `contacto`: la rama toca el cable o se apoya en él. `cerca`: está a menos de ~1 m o podría tocarlo con viento. `despejado`: hay una distancia segura visible. |
| `tipo_linea` | `media_tension` · `baja_tension` · `telecomunicaciones` · `desconocida` | Define la jurisdicción. |
| `follaje` | `denso` · `moderado` · `ralo` | Densidad de la vegetación junto al tendido. |
| `confianza` | `0`–`1` | Confianza del modelo en `contacto`. |
| `descripcion` | texto, ≤ 200 caracteres | Una frase para el dashboard y el oficio. |
| `fotograma_principal` | `0`–`2` | Fotograma que se sube como `foto_antes_url`. |

Si `escena_valida = false`, el resto de los campos se ignora. Mistral los rellena con `despejado` / `desconocida` / `ralo` / `0` / `0` y pone el motivo en `descripcion`. Ejemplo: [`ticket_descartado.json`](ejemplos/ticket_descartado.json).

## 2. Clima (`tickets.clima`)

Resumen de Open-Meteo para las próximas 72 h: `rafaga_max_kmh`, `hora_rafaga_max`, `precipitacion_total_mm` y `consultado_en`. Hay un ejemplo en [`ejemplos/ticket_critico.json`](ejemplos/ticket_critico.json).

## 3. Riesgo (`tickets.riesgo` + `tickets.riesgo_detalle`)

`indice = puntaje_visual × factor_viento × factor_lluvia`, redondeado a 2 decimales. De ahí sale `nivel` (`bajo` · `medio` · `critico`). El desglose se guarda para explicar la decisión en el dashboard y en el oficio. Los valores de cada factor y los umbrales se definen en el issue #10.

**Jurisdicción:** `media_tension` → `electrica`. Cualquier otro tipo → `municipal`.

## 4. Máquina de estados del ticket

```mermaid
stateDiagram-v2
    [*] --> recibido: video + ubicación unidos
    recibido --> analizado: IA + clima + riesgo OK
    recibido --> descartado: escena_valida = false o respuesta inválida
    analizado --> aprobado: admin_municipal aprueba
    aprobado --> despachado: jefe_cuadrilla acepta en la llamada
    despachado --> cerrado: IA valida la foto del después
    cerrado --> [*]
    descartado --> [*]
```

| Transición | Actor | Disparador |
|---|---|---|
| — → `recibido` | sistema | Webhook de WhatsApp: se completan video y ubicación en `reportes_pendientes` (#6) |
| `recibido` → `analizado` | sistema | Pipeline: fotogramas → Mistral → Open-Meteo → riesgo (#9, #10) |
| `recibido` → `descartado` | sistema | `escena_valida = false`, video ilegible, o Mistral devuelve una salida inválida después de 1 reintento. Se avisa al vecino por WhatsApp. Si la falla es nuestra (sin saldo, servicio caído), el ticket se queda en `recibido` para reintentar. |
| `analizado` → `aprobado` | `admin_municipal` | Botón "Aprobar despacho" (`POST /api/tickets/{id}/aprobar`) (#7, #20) |
| `aprobado` → `despachado` | `jefe_cuadrilla` | Acepta en la llamada de voz (tool `aceptar_orden`) y se fija `empresa_id` (#11, #16) |
| `despachado` → `cerrado` | sistema | `operario_poda` sube la foto del después y Mistral confirma el despeje (#14). Si la rechaza, el ticket sigue en `despachado`. |

- Cualquier nivel de riesgo se puede aprobar. El dashboard destaca los `critico`.
- Si el jefe de cuadrilla rechaza la orden o no contesta, el ticket sigue en `aprobado` y se puede volver a llamar.
- Una transición inválida responde **409** (`validar_transicion` en Python, `puedeTransicionar` en TS).

## 5. Payloads

- **`Ticket`:** fila completa de `tickets`, tal como la lee el dashboard por Supabase o Realtime. Ejemplos: [`ticket_critico.json`](ejemplos/ticket_critico.json), [`ticket_bajo.json`](ejemplos/ticket_bajo.json), [`ticket_recibido.json`](ejemplos/ticket_recibido.json) y [`ticket_descartado.json`](ejemplos/ticket_descartado.json).
- `reporter_phone` va en formato E.164 (`+56912345678`), sin el prefijo `whatsapp:` que manda Twilio.
- **`TicketPublico`:** respuesta de `GET /api/tickets/{id}/publico` para la página de seguimiento. **No incluye** `reporter_phone` ni `analisis`. Ejemplo: [`ticket_publico.json`](ejemplos/ticket_publico.json).

## 6. Cambios propuestos al esquema SQL (para #2)

Respecto de la sección 7 del README principal, la tabla `tickets` necesita:

```sql
alter table tickets
  add column direccion      text,          -- confirmada vía Nominatim, se muestra en seguimiento
  add column riesgo_detalle jsonb,         -- desglose del índice (sección 3)
  add column updated_at     timestamptz not null default now(),
  add constraint tickets_estado_chk check (estado in
    ('recibido','analizado','aprobado','despachado','cerrado','descartado')),
  add constraint tickets_riesgo_chk check (riesgo in ('bajo','medio','critico')),
  add constraint tickets_jurisdiccion_chk check (jurisdiccion in ('municipal','electrica'));
```
