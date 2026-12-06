# Auditoría UX del frontend — #54

**Fecha:** 2026-12-06 · **Rama:** `main` (7127d74) · **Método:** inventario del código con script + recorrido en Chrome.

## Alcance y supuestos

- **Producto:** GuardaRed. Vecinos reportan ramas en riesgo por WhatsApp, la municipalidad aprueba el despacho, la cuadrilla poda y sube la foto del después, y el ticket se cierra con oficio.
- **Flujos recorridos:** (1) vecino: homepage → seguimiento del ticket; (2) municipalidad: ingreso → dashboard → aprobar despacho; (3) cuadrilla: ingreso → orden → foto del después → cierre.
- **Entorno:** `next dev` en `localhost:3000` y backend en `localhost:8000`, contra el Supabase real con los tickets #1 a #6. Al empezar, `NEXT_PUBLIC_API_URL` apuntaba a un túnel de trycloudflare caído. El equipo lo cambió a `localhost:8000` durante la auditoría (ver H-1).
- **Ingreso:** enlaces de respaldo de `scripts/magic_link.sh` (PR #75) para `muni@` y `jefe@guardared.demo`. No probé la cuenta de operario.
- **Acciones no ejecutadas:** no aprobé despachos, no subí fotos, no envié correos de acceso ni inicié llamadas, porque cambian datos de la demo. Por eso no observé los estados “aprobando”, “subiendo” ni los errores de esas acciones.
- No había tickets en estado `recibido` ni `descartado`, así que no vi esos estados en pantalla.
- Cada hallazgo es una observación. Nadie ha decidido todavía si importa. La severidad es una estimación (0 no es problema, 1 cosmético, 2 menor, 3 mayor, 4 impide la tarea).

## Inventario

Todo sale de `bash docs/auditoria/ux-54/inventario.sh web/src`. La columna indica la sección del script.

| Qué | Resultado | Sección |
|---|---|---|
| Rutas | 6: `/`, `/ticket/[id]`, `/dashboard`, `/cuadrilla`, `/cuadrilla/[id]`, `/auth/callback` | Rutas |
| Componentes de `ui.tsx` (`Button`, `Card`, `RiskBadge`, `StatusBadge`) usados fuera de su archivo | **0 de 4** | Componentes exportados |
| `<button>` sin el componente del sistema vs `<Button>` | 24 vs 0 | button crudos |
| Divs con aspecto de tarjeta vs `<Card>` | 10 vs 0 | Card |
| Cabeceras propias (`<header>`) | 4 archivos (`page.tsx`, `dashboard`, `cuadrilla` y `Navbar`). `<Navbar>` solo se usa en `/ticket/[id]` | header propios / Uso de Navbar |
| Tokens `@theme` definidos | 14. Sin uso: `warning-card` (0) | Tokens |
| Colores hex sueltos en `.tsx` | 13, de ellos 11 como clases arbitrarias `bg-[#…]`. La mayoría están en `ui.tsx` (sin uso). Fuera de ahí: `layout.tsx:19` `bg-[#f8fafc]`, `page.tsx:178` `bg-[#EAF6EE]`, `page.tsx:190` `hover:bg-[#166534]` | Colores hex |
| Otros valores arbitrarios (`text-[10px]`, `max-w-[1360px]`…) | 46 | Otros valores arbitrarios |
| `style={{}}` inline | 1 (`MapaComunal.tsx`) | style inline |
| Enlaces a tickets fijos (`/ticket/<n>`) | 0. El criterio de #54 sobre la Navbar ya se cumple | Enlaces a IDs fijos |
| `console.*` en el código | 0 | console |
| `<img>` sin `alt` | El script cuenta 8, **pero es un falso positivo**: `alt` va en la línea siguiente. Revisado a mano, las 8 tienen `alt` | img sin alt |

## Hallazgos por flujo

### Flujo 1 — Vecino (homepage → seguimiento)

**V-1 · `/` → `/ticket/[id]`, ticket inexistente con la API caída.** Al buscar `999999`, la página dijo “No pudimos consultar el estado ahora” y no “no existe”. Con la API en `localhost:8000` muestra bien “No encontramos el ticket #999999”. Los dos estados están bien diferenciados. El problema era el entorno (H-1). *Severidad 0 · observado* — `capturas/03`, `capturas/04`.

**V-2 · `/ticket/3` (y `/ticket/6`), línea de tiempo vs evidencia.** El estado marca “Cuadrilla en camino” y “Resuelto” sigue pendiente, pero la sección de evidencia ya muestra “DESPUÉS DE LA PODA” con foto. El vecino ve el árbol podado y el ticket abierto, sin explicación de que la foto está en verificación. *Severidad 2 · observado* — `capturas/07`.

**V-3 · `/ticket/3`, fotos del antes y del después iguales.** Las dos fotos del ticket #3 se ven idénticas, y la del después del #6 (Temuco) muestra la misma calle de Las Condes. Es un problema de los datos de demo, no del código, pero en la demo se lee como “la poda no hizo nada”. *Severidad 2 · observado* — `capturas/07`, `capturas/17`.

**V-4 · `/ticket/2` (`analizado`), sin explicación del siguiente paso.** Después de “Analizado por IA” no se dice qué pasa ahora (por ejemplo, “La municipalidad está revisando tu reporte”). *Severidad 1 · observado* — `capturas/06`.

**V-5 · `/ticket/[id]`, sin mapa.** El README (§3.0) dice que el seguimiento muestra “el estado, la dirección y el mapa”. La página solo muestra la dirección en texto. *Severidad 1 · observado*.

**V-6 · `/`, validación del correo en el idioma del navegador.** Con el correo vacío o inválido aparece el globo nativo del navegador (en inglés en este Chrome), no el estilo de error en español que usa el campo de ticket (“Ingresa un número de ticket válido”). *Severidad 1 · observado* — `capturas/10`.

**V-7 · `/` en móvil, código QR en el teléfono.** A 375 px el QR de “Escanea para reportar” sigue visible, pero ahí el vecino ya está en el teléfono y le basta el botón. *Severidad 1 · observado* — `capturas/09`.

### Flujo 2 — Municipalidad (dashboard → aprobar despacho)

**M-1 · `/dashboard`, el ticket crítico que espera aprobación queda inalcanzable.** Los tickets #5 (crítico, `analizado`, espera aprobación) y #1 (crítico, `cerrado`) tienen las mismas coordenadas. Medido con `document.querySelectorAll('.leaflet-marker-icon')`: los dos están en (819, 407). Al hacer clic se selecciona el #1. No hay lista ni tabla de tickets, así que el mapa es el único camino hasta el botón **Aprobar despacho** del #5. Lo mismo pasa con #6 y #2 (3 px de diferencia). *Severidad 4 · observado + medido* — `capturas/12`.

**M-2 · `/dashboard`, al cargar se selecciona el ticket más reciente, no el urgente.** Se abre en el #6 (bajo, ya despachado) por `lista[0]` ordenado por `created_at` (`dashboard/page.tsx:306`). El aviso “Priorización activa — 1 punto crítico en seguimiento” no es clicable ni dice cuál es. La acción principal del rol (aprobar) no se ve en la primera pantalla. *Severidad 3 · observado* — `capturas/11`.

**M-3 · `/dashboard`, tickets fuera del encuadre.** El mapa abre con zoom 15 en Temuco. Los tickets #3 y #4 (Santiago) están en el DOM pero a decenas de miles de píxeles fuera de vista, y nada indica que existen. Coincide con el punto 3 del comentario de #54 (`fitBounds`). *Severidad 3 · medido* — salida de JS: `x: 43475, y: -151259`.

**M-4 · `/dashboard`, la rueda del mouse sobre el mapa hace zoom.** Al bajar por la página con el puntero sobre el mapa, el mapa se aleja hasta Chile entero y la página no avanza. *Severidad 2 · observado* — `capturas/13`.

**M-5 · `/dashboard`, “Cambiar perfil” no lleva a ningún lado.** Apunta a `/`, y `/` con sesión redirige otra vez a `/dashboard`. Pasa lo mismo con “Inicio” en `/cuadrilla`. Además, el rol lo define la cuenta (README §3.0), así que no hay perfil que cambiar. *Severidad 2 · observado* — `capturas/14`; `location.pathname` devolvió `/cuadrilla` después de navegar a `/`.

**M-6 · `/dashboard`, el globo del marcador se sale del mapa.** Al seleccionar el #1, el globo queda cortado arriba y no se cierra con Escape. *Severidad 1 · observado* — `capturas/12`.

**M-7 · `/dashboard`, jerga técnica.** Aparecen “Conectado a Supabase Realtime”, “ENTORNO OPERATIVO”, “Open-Meteo” y el prefijo “03 / MUNICIPALIDAD”. *Severidad 1 · observado* — `capturas/11`.

**M-8 · `/dashboard`, la foto en verificación no aparece.** Los tickets #6 y #3 tienen foto del después “en verificación” (según la cuadrilla), pero el panel del #6 solo dice “Cuadrilla en camino”. La municipalidad no ve que ya hay evidencia. *Severidad 2 · observado*.

**M-9 · `/dashboard` en móvil, el mapa ocupa la pantalla.** A 375 px no hay desborde horizontal (`scrollWidth 367 = innerWidth`). Al bajar con el dedo sobre el mapa se arrastra el mapa, y el detalle del ticket queda debajo. *Severidad 1 · observado* — `capturas/15`.

### Flujo 3 — Cuadrilla (orden → foto del después → cierre)

**C-1 · `/cuadrilla`, la verificación de la foto no termina nunca en pantalla.** Las órdenes #6 y #3 dicen “Foto enviada, en verificación”. El backend verifica en segundo plano (`services/cierre.py:270`) y cierra el ticket o “solicita una nueva foto”, pero la vista no muestra ni el rechazo ni el cierre (el único texto es `cuadrilla/page.tsx:644`). En la demo, el cierre no se vería sin recargar o sin mirar otra vista. *Severidad 3 · observado + código*.

**C-2 · `/cuadrilla`, las órdenes resueltas se mezclan con las pendientes.** “Órdenes asignadas (3)” incluye la #1 `Resuelto` en primer lugar, aunque la seleccionada al cargar es la #6. *Severidad 1 · observado* — `capturas/16`.

**C-3 · `/cuadrilla` en móvil, áreas táctiles pequeñas.** “Inicio” mide 16 px de alto, y “Google Maps” y “Abrir Waze” 40 px (medido con `getBoundingClientRect`, umbral 44 px). *Severidad 1 · medido*.

**C-4 · `/cuadrilla` en móvil, la tercera pestaña de orden queda cortada.** Se lee “Orden #3” a medias y no hay indicación de que se puede deslizar. *Severidad 1 · observado* — `capturas/17`.

## Transversales

**T-1 · Cuatro cabeceras distintas.** `/` tiene cabecera propia oscura, `/ticket` usa `<Navbar>` clara, `/dashboard` una barra lateral y `/cuadrilla` otra cabecera oscura (inventario: 4 `<header>`). Ya estaba anotado en el comentario de #54. *Severidad 2 · medido*.

**T-2 · Página 404 por defecto de Next.** Sale negra, en inglés (“This page could not be found.”) y sin enlace de vuelta. *Severidad 2 · observado* — `capturas/18`.

**T-3 · Mismo título en todas las pestañas.** Siempre dice “GuardaRed · Prevención inteligente de cortes eléctricos”, también en `/dashboard`, `/cuadrilla` y `/ticket/1`. *Severidad 1 · observado*.

**T-4 · Consola.** Capturé la consola desde el primer paso en todas las páginas recorridas y no registró mensajes. El criterio de #54 de “sin errores en consola” se cumple en lo recorrido. *Severidad 0 · observado*.

## Entorno

**H-1 · `NEXT_PUBLIC_API_URL` apuntaba a un túnel caído** (`curl` → `000`, DNS falla). Hacía fallar todo el seguimiento. No es un defecto del código, pero si pasa durante la demo el error se ve igual. El equipo ya lo corrigió en `.env.local`.

## Probablemente bien

- **`ui.tsx` sin uso (0 de 4 componentes) y 24 `<button>` sueltos:** es deuda de consistencia, no de flujo. Corresponde a #60 y nadie lo va a notar en la demo.
- **46 valores arbitrarios de Tailwind:** casi todos son tamaños de texto pequeños (`text-[10px]`, `text-[11px]`) y anchos máximos. Le toca a #60.
- **Hex sueltos fuera de `ui.tsx` (3):** son equivalentes a tokens que ya existen (`background`, `whatsapp-hover`). Cambiarlos es trivial y no se nota.
- **Token `warning-card` sin uso:** no afecta nada.
- **Foco con teclado:** usa el contorno por defecto del navegador (`outline: auto`), que se ve. #60 puede revisarlo más a fondo.
- **`/ticket/abc`:** se trata como no encontrado, que es razonable.
- **Sin desborde horizontal a 375 px** en `/`, `/ticket/3`, `/dashboard` ni `/cuadrilla` (`scrollWidth == innerWidth` en las cuatro).

## Prioridades propuestas

*Es una propuesta. La decide quien sea responsable de la demo.* Sale del criterio de #54 (“recorrido vecino → municipalidad → cuadrilla → cierre sin pasos confusos”) y del congelamiento en H10.

1. **M-1 + M-2:** que la municipalidad llegue al ticket que espera aprobación. Por ejemplo, una lista de tickets ordenada por urgencia junto al mapa, o seleccionar al cargar el primer `analizado` crítico. Sin esto, el paso central de la demo depende de qué marcador queda encima.
2. **C-1 (+ V-2, M-8):** mostrar el resultado de la verificación (cerrado o “sube otra foto”) con Realtime en cuadrilla, dashboard y seguimiento. Es el cierre del recorrido.
3. **V-3:** cambiar las fotos de demo de #3 y #6 por pares antes/después creíbles. Es barato y evita una pregunta incómoda en el pitch.
4. **M-3 + M-4:** `fitBounds` inicial y `scrollWheelZoom={false}` en el mapa. Son dos líneas en `MapaComunal.tsx`.
5. **M-5 + T-2:** quitar “Cambiar perfil” y “Inicio” cuando no llevan a nada, y agregar `app/not-found.tsx` en español.

## Cómo repetirla

```bash
bash docs/auditoria/ux-54/inventario.sh web/src
```

Recorrido: levantar `web` y `backend`, generar enlaces con `./scripts/magic_link.sh muni jefe` y repetir los tres flujos de arriba a 1366 px y a 375 px.

---

> This is a findings list. It does not say what to fix first, what to leave alone, or which of these is costing you customers. Those are decisions, and they take someone who knows the product and its plans and is accountable for the answer. If you want them made, send this report to hello@product.inc. Alex Zapadenko turns findings into a build order as a fixed-scope audit: https://www.product.inc/hire

## Correcciones (2026-12-06)

Rama `feat/54-60-correcciones-ux`. Las verifiqué en el navegador a 1400 px y 375 px. La consola no mostró errores en `/`, `/ticket/6`, `/dashboard`, `/cuadrilla` ni en la 404.

| Hallazgo | Estado |
|---|---|
| V-1 | Sin cambio. No había defecto: era el entorno. |
| V-2 | Corregido. La línea de tiempo y la etiqueta de la foto dicen “en verificación”, “no confirmó el despeje” o “verificado”. |
| V-3 | Pendiente del equipo. Hay que subir fotos reales del después para #3 y #6. No se tocaron los datos de Supabase. |
| V-4 | Corregido. Un recuadro “qué sigue” describe el próximo paso de cada estado. |
| V-5 | Corregido. El seguimiento tiene un mapa de solo lectura (`MapaUbicacion`). |
| V-6 | Corregido. Los formularios usan `noValidate` y muestran el error en línea en español, con `aria-invalid` y `aria-describedby`. |
| V-7 | Corregido. El QR solo aparece desde `md`. |
| M-1 | Corregido. La lista “Tickets por urgencia” es el camino sin mapa, y los marcadores que coinciden se reparten. |
| M-2 | Corregido. Al cargar se selecciona el ticket más urgente. El aviso rojo es clicable y nombra el ticket. |
| M-3 | Corregido. `fitBounds` al cargar, más el botón “Ver todos”. |
| M-4 | Corregido. `scrollWheelZoom={false}`. |
| M-5 | Corregido. Se quitaron los enlaces “Cambiar perfil” e “Inicio”. |
| M-6 | Corregido. El globo se reemplazó por un tooltip y el detalle va en la tarjeta lateral. |
| M-7 | Corregido. La jerga se cambió por lenguaje municipal. |
| M-8 | Corregido. Se muestra el estado de la foto del después y la foto en el panel. |
| M-9 | Corregido. En pantallas táctiles el mapa no captura el arrastre con un dedo. |
| C-1 | Corregido, con migración pendiente. El backend guarda `verificacion` al rechazar y al cerrar, y la vista muestra el rechazo con su motivo. Falta aplicar `supabase/migrations/005_tickets_verificacion.sql`. |
| C-2 | Corregido. Orden: despachadas, aprobadas y resueltas al final. |
| C-3 | Corregido. Todo mide al menos 44 px. |
| C-4 | Corregido. Las pestañas pasan a otra fila (`flex-wrap`) y tienen `role="tab"` con navegación por flechas. |
| T-1 | Corregido. Hay una sola Navbar (el dashboard mantiene su barra lateral). |
| T-2 | Corregido. La 404 es propia y está en español. |
| T-3 | Corregido. Cada ruta tiene su título (“Panel municipal · GuardaRed”, “Ticket #6 · GuardaRed”…). |

**Backend y contrato:** se agregó `verificacion` (opcional) a `Ticket` y `TicketPublico` en el esquema JSON, Python, TypeScript y los ejemplos. Pasan los 354 tests del backend y los 26 del contrato. `npm run lint`, `tsc` y `next build` pasan sin errores.

**Para verlo en `localhost:3000`:** ese servidor corre `next start` con una compilación anterior. Hay que ejecutar `npm run build` y reiniciarlo.
