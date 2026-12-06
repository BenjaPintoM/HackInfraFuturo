# PodAI / GuardaRed — Centinela Eléctrico

> Agentes de IA que previenen cortes de luz por caída de ramas.
> **Hack Infra Futuro 2026 · Track 04 · Alcance MVP**

---

## Índice

1. [Problema](#1-problema)
2. [Solución](#2-solución)
3. [Perfiles y acceso](#3-perfiles-y-acceso)
4. [Por qué multi-rol](#4-por-qué-el-modelo-multi-rol-multiplica-el-valor)
5. [Flujo de punta a punta](#5-flujo-de-punta-a-punta)
6. [Stack técnico](#6-stack-técnico)
7. [Modelo de datos y seguridad](#7-modelo-de-datos-y-seguridad)
8. [Alineación con el Track 04](#8-alineación-con-el-track-04)
9. [Demo de 3 minutos](#9-demo-de-3-minutos)
10. [Plan de trabajo de 12 horas](#10-plan-de-trabajo-de-12-horas-3-personas)
11. [Plan B](#11-plan-b)
12. [Decisiones y criterios](#12-decisiones-y-criterios)

---

## 1. Problema

- La caída de árboles y ramas es la **2ª causa histórica de cortes** de suministro en Chile (15% a nivel nacional) y la **causa #1** en gran parte de la zona sur.
- La duración promedio de las interrupciones **se duplicó en un año**: de 13,5 a 27,6 horas.
- Distribuidoras, municipios y contratistas trabajan de forma **reactiva**, pagando multas y despachos de emergencia.
- Nadie tiene **visibilidad en terreno**, y los procesos son manuales y lentos.
- Hay un **conflicto de jurisdicción**: no siempre está claro si una poda le toca al municipio o a la eléctrica.
- Las pymes de poda **tardan semanas en cobrar** porque juntan los respaldos en planillas de papel.

## 2. Solución

El sistema convierte los celulares de vecinos e inspectores municipales en una **red de monitoreo preventivo**:

1. Se envía un **video y la ubicación por WhatsApp**, sin apps ni teclado.
2. La IA **detecta ramas en riesgo** de contacto con el tendido eléctrico.
3. Ese resultado se **cruza con el pronóstico** de viento y lluvia de las próximas 72 horas.
4. La orden se **enruta a la cuadrilla correcta**, municipal o eléctrica.
5. Un agente **llama por voz** al jefe de cuadrilla para despacharla.
6. El cierre se **verifica con la foto del "después"**.
7. Se genera **automáticamente** el oficio legal.

## 3. Perfiles y acceso

El principio de diseño es que **nadie debe recordar una contraseña**.

### 3.0 Homepage e ingreso

- **Homepage pública:** explica el proyecto y tiene tres llamados a la acción:
  - **"Reportar por WhatsApp"** para vecinos: botón y código QR que abren el chat.
  - **"¿Tienes un ticket?"**: el vecino escribe su número de ticket y ve el estado, sin login. Es la misma página a la que lleva el enlace "Ver seguimiento" de WhatsApp.
  - **"Ingresar"** para cuentas institucionales.
- **Seguimiento solo con el número de ticket:** la página pública muestra el estado, la dirección y el mapa, nunca datos personales del vecino.
- **Los vecinos no inician sesión:** su identidad es su número de WhatsApp.
- **Ingreso solo con correo, sin selector de perfil:** el usuario escribe su correo y recibe un **enlace o código de acceso** (*magic link* u OTP de Supabase Auth). No hay contraseñas.
- **El rol lo define la cuenta, no el usuario:** después de ingresar, el sistema lo lleva a su vista según el `role` de su perfil.

| Rol | Vista después de ingresar |
|---|---|
| `admin_municipal` | Dashboard comunal |
| `jefe_cuadrilla` | Órdenes de trabajo de su empresa |
| `operario_poda` | Sus órdenes asignadas (vista móvil) |

- **Las cuentas se crean por invitación, no hay registro abierto:**
  - La municipalidad invita a las empresas contratistas.
  - El jefe de cuadrilla invita a sus operarios.
  - Así nadie puede hacerse pasar por funcionario municipal, y el rol queda asignado desde el origen.
- **En el MVP, las cuentas de la demo vienen precargadas** (*seed*) con su rol. La pantalla de invitación queda pendiente.

### 3.1 Ciudadano / Vecino

| Aspecto | Detalle |
|---|---|
| Acceso | Su número de WhatsApp es su identidad. Queda registrado al escribir por primera vez. |
| Reporta | Video y ubicación por WhatsApp |
| Recibe | Aviso cuando su reporte se valida y cuando se resuelve, con el número de ticket y el enlace de seguimiento |
| Consulta | Estado de su reporte en la homepage, con solo el número de ticket (sin login) |

### 3.2 Municipalidad (inspectores y dirección)

| Aspecto | Detalle |
|---|---|
| Acceso web | Solo correo institucional: enlace o código de acceso (sin contraseña) |
| Celular del inspector | Su número queda precargado en su perfil |
| Inspector en terreno | Envía videos por WhatsApp desde la calle |
| Dirección de Aseo y Ornato | Mapa de calor comunal |
| Dirección de Aseo y Ornato | Aprueba despachos críticos con 1 clic |
| Dirección de Aseo y Ornato | Descarga los oficios legales generados por IA |

### 3.3 Empresa contratista de poda

| Aspecto | Detalle |
|---|---|
| Jefe de Operaciones | Solo correo: enlace o código de acceso (sin contraseña) |
| Jefe de Operaciones | Recibe la orden en una llamada del agente de voz |
| Jefe de Operaciones | Ve las órdenes asignadas y su estado |
| Cuadrilla | Ingresa una sola vez con su correo en el celular (la sesión queda abierta) y después abre cada orden desde el enlace que le llega por WhatsApp |
| Cuadrilla | Recibe la ruta en Google Maps |
| Cuadrilla | Sube la foto del "después" para cerrar el ticket |

## 4. Por qué el modelo multi-rol multiplica el valor

- **Resuelve la jurisdicción.** La poda ornamental va a la cuadrilla municipal y el despeje de media tensión va a la contratista eléctrica. El agente enruta la orden al perfil correcto.
- **Una sola plataforma.** Municipalidad y contratista trabajan en el mismo sistema, pero cada uno ve solo lo suyo.
- **Respaldo de cumplimiento.** La foto del "después", validada por la IA, deja el respaldo listo para que la pyme de poda facture.

## 5. Flujo de punta a punta

```mermaid
flowchart TD
    A[Vecino o inspector envía video por WhatsApp] --> A2[Bot pide la ubicación como mensaje aparte]
    A2 --> A3[Une video + ubicación por teléfono, máx. 10 min, y confirma la dirección]
    A3 --> B[Identifica remitente y rol por número]
    B --> C[Extrae 3 fotogramas nítidos]
    C --> D[Gemini analiza: cables, contacto, follaje, tipo de línea]
    D --> E[Open-Meteo: ráfagas y lluvia 72 h]
    E --> F{Índice de Riesgo}
    F -->|Bajo / Medio| G[Registro en mapa]
    F -->|Crítico| K[Punto en vivo en mapa municipal]
    K --> L{Jurisdicción}
    L -->|Ornamental| M[Cuadrilla municipal]
    L -->|Media tensión| N[Contratista eléctrica]
    M --> O[Dirección aprueba con 1 clic]
    N --> O
    O --> P[Agente de voz llama al jefe de cuadrilla]
    P --> Q[Cuadrilla recibe ruta Google Maps por WhatsApp]
    Q --> R[Foto del después → IA verifica despeje]
    R --> S[Ticket cerrado + oficio PDF + aviso al vecino]
```

**Estados del ticket:** `recibido → analizado → aprobado → despachado → cerrado`

## 6. Stack técnico

| Capa | Herramienta | Uso |
|---|---|---|
| Entrada y notificaciones | WhatsApp (Meta WhatsApp Cloud API, número de prueba) | Recibe el video y la ubicación en mensajes separados (ver 6.1), avisa a vecinos y cuadrillas |
| Geocodificación | Nominatim (OpenStreetMap) | Convierte la coordenada en dirección para confirmar, y la dirección en coordenada como respaldo |
| Fotogramas | Python + FFmpeg + OpenCV | 1 fotograma cada 2 s; se quedan los 3 más nítidos (varianza del Laplaciano) |
| Visión y texto | Gemini (Google Cloud) | Análisis de imágenes en JSON, redacción del oficio, verificación del "después" |
| Clima | Open-Meteo | Ráfagas y precipitación de las próximas 72 h (gratis, sin clave) |
| Riesgo | Fórmula propia | `puntaje_visual × factor_viento × factor_lluvia`, explicable y determinista |
| Backend | FastAPI | Webhook y flujo lineal, sin orquestadores |
| Voz | Agente de ElevenLabs + número de Twilio | Llamada saliente al jefe de cuadrilla; registra si acepta mediante una *tool* |
| Documentos | Plantilla HTML → PDF | Oficio con foto, ubicación y pronóstico |
| Datos | Supabase (Postgres + Storage + Realtime) | Tickets, fotos, coordenadas y estados |
| Accesos | Supabase Auth (enlace o código por correo) + RLS | Ingreso sin contraseña, rol definido por la cuenta, aislamiento por comuna y por empresa |
| Frontend | Next.js + Leaflet | Homepage, ingreso, mapa en vivo, aprobación de despachos, descarga de oficios |

> **Modelos:** usamos un solo proveedor, Gemini (créditos de Google Cloud), para visión y texto. Mistral era el plan original, pero su API responde sin saldo; el código lo sigue soportando y se reactiva con `VISION_PROVIDERS=mistral,gemini`.

### 6.1 Ubicación: el bot la pide como mensaje aparte

WhatsApp **borra el GPS** de los videos. Por eso el bot pide la ubicación en un mensaje aparte y la asocia al video según el número de teléfono y la hora.

```
Vecino:  [video]
Bot:     ✅ Video recibido. Ahora toca 📎 → Ubicación → "Enviar mi ubicación actual"
Vecino:  [ubicación]
Bot:     📍 Recibido: Av. Los Aromos 1234, Temuco. Analizando…
```

- **Reporte pendiente por teléfono:** cada número tiene un reporte abierto durante **10 minutos**. Si se vence, el bot avisa y el usuario vuelve a empezar.
- **El orden da igual:** el video y la ubicación pueden llegar en cualquier orden. Cuando están los dos, se crea el ticket.
- **Campos de Meta:** el mensaje de ubicación trae `location.latitude` y `location.longitude`; el video trae `video.id` (se descarga con la Graph API) y `video.mime_type`.
- **Por qué Meta y no Twilio:** el número de prueba de Twilio ("Try out WhatsApp") solo envía plantillas fijas y no acepta respuestas TwiML. Cloud API permite texto libre dentro de las 24 h siguientes al último mensaje del vecino, incluso minutos después (cuando termina el análisis).
- **Confirmación:** la coordenada se convierte en una dirección legible con geocodificación inversa (Nominatim, gratis) y el bot la muestra al usuario, para que detecte si el GPS lo ubicó mal.
- **Respaldo:** si no puede compartir su ubicación, el usuario escribe la dirección ("Los Aromos con Pedro de Valdivia"). Se geocodifica y el bot pide confirmación.

## 7. Modelo de datos y seguridad

Hay una sola tabla `profiles` con una columna `role`, y políticas RLS (Row Level Security) para que cada actor vea solo lo que le corresponde.

- **Cuentas institucionales:** se crean por invitación (`auth.admin.inviteUserByEmail`), que crea la fila en `profiles` con el rol ya asignado. En el MVP se precargan con un *seed*.
- **Vecinos:** no tienen cuenta en `auth.users`. Se identifican por `phone` en sus reportes.

```sql
create type user_role as enum (
  'ciudadano', 'inspector_municipal', 'admin_municipal',
  'jefe_cuadrilla', 'operario_poda'
);

create table profiles (
  id          uuid primary key references auth.users on delete cascade,
  role        user_role not null default 'ciudadano',
  phone       text unique,          -- identidad vía WhatsApp
  comuna_id   int,                  -- para roles municipales
  empresa_id  int,                  -- para roles contratistas
  created_at  timestamptz default now()
);

create table tickets (
  id              bigint generated always as identity primary key,
  reporter_phone  text not null,
  lat             double precision not null,
  lng             double precision not null,
  comuna_id       int,
  estado          text not null default 'recibido',
  riesgo          text,             -- bajo | medio | critico
  jurisdiccion    text,             -- municipal | electrica
  analisis        jsonb,            -- salida del modelo de visión
  clima           jsonb,            -- pronóstico 72 h
  empresa_id      int,              -- contratista asignada
  foto_antes_url  text,
  foto_despues_url text,
  oficio_url      text,
  created_at      timestamptz default now()
);

-- Une video + ubicación que llegan en mensajes separados (ver 6.1)
create table reportes_pendientes (
  phone       text primary key,
  video_url   text,
  lat         double precision,
  lng         double precision,
  direccion   text,               -- geocodificación inversa, para confirmar
  expires_at  timestamptz not null default now() + interval '10 minutes'
);
-- Cuando video_url y lat están completos → se crea el ticket y se borra la fila.

alter table tickets enable row level security;

-- Municipalidad: solo tickets de su comuna
create policy muni_ve_su_comuna on tickets for select using (
  comuna_id = (select comuna_id from profiles where id = auth.uid())
);

-- Contratista: solo tickets asignados a su empresa
create policy contratista_ve_lo_suyo on tickets for select using (
  empresa_id = (select empresa_id from profiles where id = auth.uid())
);
```

> El backend escribe con la `service_role key` (los usuarios de WhatsApp no inician sesión). La RLS protege las lecturas desde el frontend.

## 8. Alineación con el Track 04

| Criterio | Cómo lo cumplimos |
|---|---|
| Ojos en el mundo físico | Visión computacional sobre videos de inspectores municipales y reportes de vecinos |
| Sin computador ni teclado | WhatsApp, llamada de voz y enlace sin contraseña para las cuadrillas |
| Agentes de principio a fin | Detecta, enruta, llama, verifica y documenta |
| Superpoderes al chico | Las pymes de poda reciben órdenes y respaldo de cumplimiento sin papeleo |
| Cuello de botella crítico | Continuidad eléctrica y coordinación público-privada |

## 9. Demo de 3 minutos

> Preparación, accesos, archivos y guion detallado: [`demo/README.md`](demo/README.md).

1. Un "vecino" manda un video y su ubicación por WhatsApp desde la sala.
2. La IA detecta una rama sobre media tensión con viento fuerte pronosticado: riesgo **CRÍTICO**.
3. El punto rojo aparece en vivo en el mapa municipal.
4. La Dirección aprueba el despacho con 1 clic.
5. **El agente de voz llama en vivo** al "jefe de cuadrilla" en la sala, que acepta la orden.
6. La cuadrilla envía la foto del "después" y el ticket se cierra.
7. El vecino recibe el aviso y se muestra el oficio en PDF.

## 10. Plan de trabajo de 12 horas (3 personas)

**Equipo:**
- **Sebastián:** ingesta e IA (WhatsApp, fotogramas, visión con Gemini, clima, riesgo, oficio).
- **Benjamín:** datos y acción (Supabase, API, agente de voz, mensajes salientes, ingreso).
- **María:** frontend y pitch (homepage, seguimiento, dashboard, vista de cuadrilla, presentación).

**Recortado desde el inicio para caber en 12 h:** la verificación del reporte vecinal por un inspector. El reporte crítico va directo al mapa y la Dirección lo aprueba.

### Estructura del repositorio

```
/backend   FastAPI: webhook WhatsApp, IA, clima, riesgo, PDF, API
/web       Next.js + Leaflet: homepage, seguimiento, ingreso, dashboard, cuadrilla
/supabase  schema.sql + seed.sql
```

Despliegue: el **backend se expone con un túnel** (cloudflared o ngrok) desde un notebook, porque Meta (WhatsApp) y ElevenLabs necesitan una URL pública. El **frontend va en Vercel**.

### Cronograma

| Hora | Sebastián | Benjamín | María |
|---|---|---|---|
| **H0–1** | WhatsApp (Meta Cloud API) + túnel público. Con María: contrato JSON de visión | Repo, `.env.example`, Supabase: tablas, bucket de fotos, seed de cuentas demo | Next.js base + estilos del mockup |
| **H1–3** | Webhook: video, ubicación y texto; `reportes_pendientes` (10 min); respuestas del bot; Nominatim | API: ticket público, aprobar despacho, aceptar orden, subir foto del después | Homepage: hero, WhatsApp + QR, "¿Tienes un ticket?", "Iniciar sesión" |
| **H3–5** | Fotogramas (FFmpeg + OpenCV), prompt de visión (Gemini), Open-Meteo, fórmula de riesgo y jurisdicción | Agente ElevenLabs: prompt, voz, *tool* `aceptar_orden`, número Twilio | Seguimiento del ticket (+ error) y dashboard: mapa Leaflet con Realtime |
| **H5** | **Checkpoint 1:** un video por WhatsApp aparece como ticket con riesgo en el mapa | ← | ← |
| **H5–8** | Verificación de la foto del después (Gemini) y oficio PDF | Disparo de la llamada al aprobar; WhatsApp salientes (vecino: aviso + enlace; cuadrilla: orden + Google Maps); ingreso por correo y redirección por rol | Dashboard: KPIs, tarjeta del ticket, botón "Aprobar despacho", actividad del agente; vista móvil de la cuadrilla: orden y cierre |
| **H8** | **Checkpoint 2:** flujo completo de punta a punta | ← | ← |
| **H8–10** | Modo `DEMO=1` con caché; ajustar el prompt con videos reales | Pruebas de punta a punta; corrección de errores | Slides y guion de 3 min; grabación de pantalla de respaldo |
| **H10** | **Congelar código** | ← | ← |
| **H10–12** | Ensayar la demo 3 veces y dejar margen para imprevistos | ← | ← |

### Si vamos atrasados en el checkpoint 2, se recorta en este orden

1. **RLS:** filtrar por comuna o empresa en la consulta del frontend.
2. **Envío de correos del ingreso:** usar enlaces generados para las cuentas demo (`auth.admin.generateLink`).
3. **Oficio PDF:** mostrarlo como página HTML imprimible.
4. **Jurisdicción:** fijarla en "contratista eléctrica".

**No se recortan:** la entrada por WhatsApp, la visión con el riesgo, el mapa con "Aprobar despacho", la llamada de voz y la foto del después.

## 11. Plan B

- Un video ya probado que da riesgo crítico.
- Modo `DEMO=1` con respuestas de la IA y del clima guardadas en caché.
- Grabación de pantalla del flujo completo por si falla la conexión.

## 12. Decisiones y criterios

- **Todo lo que no se ve en la demo, se posterga.** Las herramientas no se integran solo porque estén disponibles o tengan premios.
- **El LLM no decide el riesgo.** Entrega datos estructurados y una fórmula calcula el índice, así se puede explicar y siempre da lo mismo.
- **Un solo proveedor de IA (Gemini)**, para tener menos integraciones y menos puntos de falla.
- **Usamos ElevenLabs por la demo, no por el premio.** Una llamada real en la sala muestra mejor que nada el "sin teclado" y el "de principio a fin". Alternativa de menor riesgo: Twilio `<Say>` con "presione 1".
- **Ingreso solo con correo y cuentas por invitación:** sin contraseñas ni selector de perfil; el rol viene de la cuenta, y una invitación evita que cualquiera se registre como municipalidad o contratista.
- **Ubicación por mensaje aparte:** WhatsApp borra el GPS de los videos; el bot la pide y la une al video (ver 6.1).
- **Normativa:** las distancias de seguridad a las líneas se toman de la normativa SEC vigente, verificada por el equipo. No se le piden al LLM.

## Miro

https://miro.com/app/board/uXjVEGZeUwE=/?share_link_id=477285117575

## Prototipo en Figma

https://www.figma.com/design/7KGUs2AwBuim7eRgHYOWQU/Untitled?node-id=2-3&t=T4RH4TePtHLmEeMD-1
