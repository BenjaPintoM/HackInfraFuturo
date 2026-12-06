# GuardaRed

**Agentes de IA que detectan ramas sobre los cables antes del temporal, despachan la poda por voz y verifican el despeje con una foto.**

Hack Infra Futuro 2026 · Track 04 · [guardared.vercel.app](https://guardared.vercel.app)

[![CI GuardaRed](https://github.com/BenjaPintoM/HackInfraFuturo/actions/workflows/ci.yml/badge.svg)](https://github.com/BenjaPintoM/HackInfraFuturo/actions/workflows/ci.yml)

---

## El problema

El 1 y 2 de agosto de 2024, un sistema frontal dejó a cerca de **1 millón de clientes sin luz** en Chile, más de 600 mil de ellos en la Región Metropolitana ([SEC, vía The Clinic](https://www.theclinic.cl/2024/08/02/el-balance-del-temporal-de-viento-y-lluvia-en-la-rm/)). Enel explicó la demora de la reposición por la **caída de más de 2.000 árboles** sobre su red ([declaración de Enel Chile, 7 ago 2024](https://enel.cl/content/dam/enel-cl/prensa/comunicados_de_prensa/2024/20240807-Declaracion-Enel-Chile.pdf)).

No fue un caso aislado. Un análisis de 14 años de interrupciones, hecho con datos obtenidos por Transparencia, ubica a los árboles como la **segunda causa de cortes en Chile (15 %)**, con 318.974 interrupciones desde 2010 ([CNN Chile y Unholster](https://www.cnnchile.com/pais/a-pesar-de-las-grandes-alzas-la-principal-razon-de-los-cortes-de-luz-en-chile-son-los-fallos-en-trabajos-de-las-mismas-empresas-electricas/)).

La rama que corta la luz suele estar a la vista días antes. Lo que falla es la cadena: el vecino no sabe a quién avisar, el municipio no sabe si le toca a él o a la eléctrica, la cuadrilla recibe la orden por teléfono o papel, y el cierre no queda respaldado.

## La solución

GuardaRed une esa cadena de punta a punta, sin apps ni contraseñas:

1. **El vecino o el inspector graba la rama y la envía por WhatsApp.** El bot le pide la ubicación (WhatsApp borra el GPS de los videos).
2. **La IA mira el video.** Extrae los 3 fotogramas más nítidos y Gemini devuelve un JSON: contacto con el cable, tipo de línea y follaje.
3. **El riesgo lo calcula una fórmula, no el modelo:** `puntaje visual × factor viento × factor lluvia`. El viento y la lluvia vienen del pronóstico de Open-Meteo a 72 h. Es explicable y siempre da lo mismo.
4. **El punto aparece en vivo en el mapa municipal,** ordenado por urgencia y con la jurisdicción resuelta: municipio o eléctrica.
5. **La municipalidad aprueba con 1 clic y un agente de voz (ElevenLabs) llama al jefe de cuadrilla.** Si acepta, la orden queda despachada y le llega la ruta por WhatsApp.
6. **La cuadrilla sube la foto del después.** La IA la compara con la del antes. Si confirma el despeje, cierra el ticket, genera el **oficio PDF** y avisa al vecino, que suma puntos.

Para preparar la temporada de temporales, el panel municipal incluye un **simulador de temporal**: anima un frente de 72 h, muestra qué puntos pasarían a crítico y traza la **ruta preventiva** de poda.

## Pruébalo

| Qué | Dónde |
|---|---|
| App (vecino, municipio, cuadrilla) | https://guardared.vercel.app |
| Seguimiento público de un ticket | https://guardared.vercel.app/ticket/3 |
| Perfil vecinal de ejemplo | https://guardared.vercel.app/vecino/seed-don-carlos |
| Backend (estado) | https://guardared-backend-440292224680.southamerica-west1.run.app/health |
| Bot de WhatsApp | `+1 555 648 1772` (número de prueba de Meta: solo responde a teléfonos registrados) |

Las cuentas institucionales entran con un enlace o un código por correo. Las de la demo se generan con `./scripts/magic_link.sh` (ver [`demo/README.md`](demo/README.md)).

## Cómo funciona

```mermaid
flowchart LR
    V[Vecino / inspector<br/>video + ubicación<br/>por WhatsApp] --> W[Webhook FastAPI]
    W --> F[FFmpeg + OpenCV<br/>3 fotogramas nítidos]
    F --> P{Filtro previo<br/>calidad y escena}
    P -->|no sirve| X[Descartado<br/>+ motivo al vecino]
    P --> G[Gemini<br/>JSON estructurado]
    G --> R[Fórmula de riesgo<br/>× viento × lluvia 72 h]
    R --> DB[(Supabase<br/>Postgres + Realtime)]
    DB --> M[Panel municipal<br/>mapa en vivo]
    M -->|Aprobar| VOZ[Agente de voz<br/>ElevenLabs]
    VOZ -->|tool aceptar_orden| DB
    DB --> C[Cuadrilla<br/>ruta + foto del después]
    C --> VER[Gemini compara<br/>antes / después]
    VER --> CIERRE[Cerrado + oficio PDF<br/>+ aviso y puntos al vecino]
```

**Estados del ticket:** `recibido → analizado → aprobado → despachado → cerrado`, más `descartado`. La máquina de estados vive en un contrato JSON Schema compartido entre Python y TypeScript.

Flujos detallados (de la solución y del equipo): [`docs/presentacion/flujos.md`](docs/presentacion/flujos.md).

## Stack

| Capa | Herramienta |
|---|---|
| Entrada y avisos | Meta WhatsApp Cloud API |
| Visión y texto | Gemini (Google Cloud), con salida JSON validada por el contrato |
| Fotogramas | FFmpeg + OpenCV (varianza del Laplaciano) |
| Clima | Open-Meteo, ráfagas y lluvia a 72 h |
| Geocodificación | Nominatim (OpenStreetMap) |
| Voz | Agente de ElevenLabs con la *tool* `aceptar_orden` |
| Backend | FastAPI en Google Cloud Run (Santiago) |
| Datos y acceso | Supabase: Postgres, Storage, Realtime, Auth sin contraseña y RLS por comuna y empresa |
| Frontend | Next.js 16 + Leaflet en Vercel |
| Documentos | Plantilla HTML → PDF (oficio) |

## Decisiones que importan

- **El LLM describe, la fórmula decide.** El modelo devuelve datos estructurados y el índice se calcula con una fórmula, así que se puede auditar y explicar a un funcionario.
- **Nadie instala nada ni recuerda una contraseña.** El vecino usa WhatsApp, la cuadrilla recibe una llamada y un enlace, y la municipalidad entra con su correo.
- **El rol lo define la cuenta.** Las cuentas se crean por invitación y la RLS de Postgres aísla los datos por comuna y por empresa.
- **El cierre necesita evidencia.** Sin una foto del después verificada, el ticket no se cierra. Con ella queda el oficio que la pyme de poda necesita para facturar.
- **Modo `DEMO=1`.** Graba y reproduce las respuestas de la IA y del clima, para que la demo no dependa de la cuota de Gemini ni del tiempo del día.

## Correr en local

Requisitos: Python 3.12+, Node 20+, FFmpeg y un proyecto de Supabase con las migraciones de [`supabase/`](supabase/README.md).

```bash
cp .env.example .env   # completa las claves
```

```bash
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000
```

```bash
cd web && npm install && npm run dev
```

Pruebas:

```bash
cd backend && pip install -r requirements-dev.txt && pytest
```

```bash
cd web && npm run lint && npm run build
```

## Estructura

```
backend/    FastAPI: webhook de WhatsApp, pipeline de IA, riesgo, voz, oficio, API
web/        Next.js: home, seguimiento, panel municipal, cuadrilla, perfil vecinal
contracts/  JSON Schema del ticket + modelos Python y tipos TypeScript generados
supabase/   migraciones, RLS y seed de la demo
demo/       videos, fotos y guion de la demo
docs/       despliegue, auditorías de UX y diseño, presentación
scripts/    accesos demo, túnel, despliegue
```

## Documentación

- [Guía del pitch y de la demo](docs/presentacion/guia-pitch.md)
- [Flujos de la solución y del equipo](docs/presentacion/flujos.md)
- **[Hoja de la demo para el equipo](demo/CHECKLIST.md)**
- [Preparación y guion de la demo](demo/README.md)
- [Despliegue en producción](docs/deploy.md)
- [Plan original de la hackathon](docs/plan-hackathon.md)
- [Tablero en Miro](https://miro.com/app/board/uXjVEGZeUwE=/?share_link_id=477285117575)
- [Prototipo en Figma](https://www.figma.com/design/7KGUs2AwBuim7eRgHYOWQU/Untitled?node-id=2-3&t=T4RH4TePtHLmEeMD-1)
- Auditorías: [UX](docs/auditoria/ux-54/informe.md) · [diseño](docs/auditoria/diseno-60/informe.md) · [panel de `dev`](docs/auditoria/panel-dev/informe.md)

## Equipo

- **Sebastián Herrera:** ingesta, IA, despliegue.
- **Benjamín Pinto:** datos, API, agente de voz, ingreso.
- **María Poddubnaya:** frontend y pitch.

Créditos de los videos y fotos de la demo: [`demo/README.md` §8](demo/README.md#8-créditos-de-los-archivos).
