# Flujos de GuardaRed

Hay tres flujos: el de la solución (qué hace el producto), el de la demo (qué se muestra en 3 minutos) y el del equipo (cómo lo construimos). Los diagramas se ven en GitHub; para una lámina, pega el bloque en [mermaid.live](https://mermaid.live) y exporta a PNG.

## 1. Flujo de la solución

### Actores y mensajes

```mermaid
sequenceDiagram
    autonumber
    actor Vecino
    participant WA as WhatsApp (Meta)
    participant API as Backend FastAPI
    participant IA as Gemini + Open-Meteo
    participant DB as Supabase
    actor Muni as Municipalidad
    participant Voz as Agente de voz
    actor Jefe as Jefe de cuadrilla

    Vecino->>WA: Video de la rama
    WA->>API: Webhook
    API-->>Vecino: "Ahora envía tu ubicación"
    Vecino->>WA: Ubicación
    API->>DB: Ticket "recibido"
    API-->>Vecino: Ticket #N + enlace de seguimiento
    API->>IA: 3 fotogramas + pronóstico 72 h
    IA-->>API: JSON (contacto, línea, follaje) + ráfagas y lluvia
    API->>DB: Riesgo = visual × viento × lluvia → "analizado"
    DB-->>Muni: Punto en vivo en el mapa (Realtime)
    Muni->>API: Aprobar despacho
    API->>DB: "aprobado"
    Muni->>Voz: Llamar a la cuadrilla
    Voz->>Jefe: "Rama en contacto con media tensión en…"
    Jefe->>Voz: "Acepto la orden"
    Voz->>API: tool aceptar_orden
    API->>DB: "despachado"
    API-->>Jefe: WhatsApp con la ruta en Google Maps
    Jefe->>API: Foto del después
    API->>IA: Compara antes / después
    IA-->>API: Despejado, confianza 95 %
    API->>DB: "cerrado" + oficio PDF + puntos
    API-->>Vecino: Aviso de cierre + oficio
```

### Estados del ticket

```mermaid
stateDiagram-v2
    [*] --> recibido: video + ubicación
    recibido --> analizado: IA + clima
    recibido --> descartado: escena no válida
    analizado --> aprobado: municipalidad, 1 clic
    aprobado --> despachado: jefe acepta (voz o web)
    despachado --> cerrado: foto del después verificada
    despachado --> despachado: foto rechazada, se pide otra
    cerrado --> [*]
    descartado --> [*]
```

Cada transición la valida el backend con la misma tabla que usa el frontend (`contracts/contrato.schema.json`). Un cambio de estado que no esté en la tabla responde `409`.

### Dónde está la inteligencia y dónde no

| Paso | Lo hace | Por qué así |
|---|---|---|
| Elegir fotogramas | OpenCV (varianza del Laplaciano) | Barato, determinista; manda al modelo solo lo útil |
| Filtrar fotos y escenas inválidas | Reglas + Gemini | Rechaza fotos oscuras, capturas de pantalla y videos sin árboles antes de gastar un despacho |
| Describir la escena | Gemini, con salida JSON validada | Es lo que un modelo hace bien |
| Calcular el riesgo | Fórmula | Auditable: la municipalidad ve `0,90 × 2,0 × 1,2 = 2,16` |
| Decidir el despacho | Una persona de la municipalidad | El sistema propone; nadie despacha una cuadrilla sin aprobación humana |
| Confirmar el cierre | Gemini compara antes y después | La evidencia queda en el oficio |

## 2. Flujo de la demo (3 minutos)

El flujo completo tarda más de 1 minuto (el análisis toma 20–40 s y la llamada otro tanto). Según las reglas de la Fase 1, se corre en vivo lo que cabe y se muestra un caso real ya cerrado para el resto.

```mermaid
flowchart LR
    T0["0:00 · Se envía el video<br/>por WhatsApp (en vivo)"] --> T1["0:00–0:45 · Pitch<br/>mientras la IA analiza"]
    T1 --> T2["0:45 · Aparece el punto rojo<br/>en el mapa (en vivo)"]
    T2 --> T3["1:00 · Aprobar + llamada<br/>de voz (en vivo)"]
    T3 --> T4["1:45 · Cierre en el ticket #3<br/>(caso real ya cerrado)"]
    T4 --> T5["2:15 · Complejidad técnica"]
    T5 --> T6["2:45 · Cierre de impacto"]
```

Guion completo: [`guia-pitch.md`](guia-pitch.md).

## 3. Flujo del equipo

### Cómo trabajamos

```mermaid
flowchart TD
    I[Issue en GitHub<br/>con criterio de aceptación] --> B[Rama por issue<br/>feat/, fix/, docs/]
    B --> D[Desarrollo con asistente de IA<br/>+ pruebas]
    D --> PR[Pull request a main]
    PR --> CI{CI de GitHub Actions}
    CI -->|contratos| C1[JSON Schema ↔ Python ↔ TS<br/>sincronizados]
    CI -->|backend| C2[pytest: 407 pruebas]
    CI -->|frontend| C3[lint + build de Next.js]
    C1 & C2 & C3 --> R[Revisión y merge]
    R --> V[Vercel: deploy automático<br/>del frontend]
    R --> CR[Cloud Run: deploy del backend<br/>con script o workflow]
    V & CR --> A[Auditorías de UX y diseño<br/>sobre producción]
    A --> I
```

### Decisiones de proceso que nos dejaron avanzar en paralelo

1. **Contrato primero.** El primer PR (#27) fue el JSON Schema del ticket y su máquina de estados. Desde ahí, backend (Python) y frontend (TypeScript) usan modelos generados del mismo archivo, y la CI falla si se desincronizan. Tres personas pudieron trabajar a la vez sin pisarse.
2. **Datos de ejemplo desde la hora 1.** El frontend avanzó con tickets de ejemplo (`contracts/ejemplos/`) mientras el pipeline de IA todavía no existía.
3. **Modo `DEMO=1`.** Graba las respuestas reales de Gemini y Open-Meteo y las reproduce, así se pudo probar el flujo completo sin gastar cuota ni depender del clima.
4. **Issues pequeños con un responsable.** 44 issues, 47 PRs fusionados en unas 14 horas (primer commit: 5 dic, 20:01; último: 6 dic, 10:07).
5. **IA como compañero de equipo, con control.** Usamos asistentes de código para implementar y para auditar (UX, diseño, accesibilidad, contraste WCAG). Cada cambio pasa por PR, CI y revisión; los informes quedan en `docs/auditoria/`.

### Números del repositorio

| Medida | Valor | Cómo se midió |
|---|---|---|
| PRs fusionados | 47 | `gh pr list --state merged` |
| Issues | 44 (5 abiertos, todos de presentación) | `gh issue list --state all` |
| Pruebas del backend | 407, todas pasan | `pytest` |
| Código | ~6.300 líneas de Python, ~8.200 de TypeScript | `wc -l` sobre `backend/app` y `web/src` |
