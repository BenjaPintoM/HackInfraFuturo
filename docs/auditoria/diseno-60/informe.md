# Auditoría de diseño del frontend — #60

**Fecha:** 2026-12-06 · **Rama:** `main` (7127d74) · **Vistas:** `/`, `/ticket/[id]`, `/dashboard`, `/cuadrilla`, a 1366 px y 375 px.
Complementa la auditoría de flujo de #54 (`docs/auditoria/ux-54/informe.md`), que trae las capturas.

## Notas

| Nota | Auditoría | Tras las correcciones | Cómo se obtuvo |
|---|---|---|---|
| **Diseño** | **D** (63,7/100) | **B** (80,0/100) | Es mi juicio: puntué 12 categorías y `design_scorer.py` solo las promedia. No es una medición. |
| **Genérico (AI slop)** | **B** (8,5/10) | **B** (8,5/10) | El detector da los mismos falsos positivos antes y después (ver abajo). La nota es juicio. |
| **Accesibilidad** | **C** (6/10) | **B** (8/10) | Contraste **medido**: 47 de 57 pares pasaban AA; ahora pasan 76 de 77. Áreas táctiles **medidas**. El resto es revisión manual. |

Las correcciones están en la sección [Correcciones](#correcciones-2026-12-06), al final.

**Supuestos:** el nivel es WCAG 2.1 AA, como pide el issue. **No comparé con el mockup de Figma (#5)** porque el conector de Figma no está autorizado en esta sesión, así que el primer criterio del issue queda pendiente. La consistencia que reporto es interna (tokens de `@theme` contra el código).

## Mediciones

### Contraste (WCAG AA): 47 pasan, 10 fallan

Pares de color sacados de las vistas renderizadas, con el color resuelto en el navegador (`pares_color.json`, salida en `contraste.txt`).

| Par | Ratio | Necesita | Corrección |
|---|---|---|---|
| `slate-400` sobre blanco: “Reportado el…” (`/ticket`) | 2,63 | 4,5 | `slate-500` o más oscuro |
| `slate-400` sobre `#f8fafc`: “JPEG, PNG o WebP…” (`/cuadrilla`) | 2,51 | 4,5 | ídem |
| `slate-400` sobre `#f4f6f9`: “En terreno” (`/cuadrilla`) | 2,43 | 4,5 | ídem |
| `slate-500` sobre `#f4f6f9`: “Órdenes asignadas” | 4,40 | 4,5 | `slate-600` |
| Blanco sobre `riesgo-bajo` `#16a34a`: badge “BAJO” de 10 px | 3,30 | 4,5 | `riesgo-bajo` → `#15803d` |
| `#aa602d` sobre `#fef6e7`: “Cálculo de riesgo…” | 4,42 | 4,5 | `amber-800` |
| Placeholder `/ticket` `#868a94` | 3,46 | 4,5 | `placeholder:text-slate-500` |
| Borde de input `slate-300` sobre blanco | 1,49 | 3 (UI) | `border-slate-400` |
| Borde de input `slate-200` sobre blanco (`/`) | 1,23 | 3 (UI) | `border-slate-400` |
| Marcador `riesgo-medio` `#f59e0b` sobre blanco | 2,15 | 3 (UI) | borde oscuro o `#d97706` |

Hay 18 usos de `text-slate-400` en el código (`tokens.txt`). Casi todos son texto secundario pequeño.

### Tokens y sistema (`bash docs/auditoria/diseno-60/tokens.sh web/src`)

| Qué | Resultado |
|---|---|
| Clases de color con tokens del proyecto | 104 |
| Clases de color con la paleta por defecto de Tailwind | **335** (225 slate, 46 amber, 40 emerald, 19 red) |
| Hex sueltos en clases | 11 |
| Tamaños de texto arbitrarios | 42 (`text-[11px]` 30, `text-[10px]` 12) |
| Radios | `xl` 66, `lg` 23, `2xl` 17, `full` 13, `md` 5 |
| Componentes de `ui.tsx` usados | 0 de 4 (inventario de #54) |
| `focus:outline-none` | 4 (inputs; el reemplazo es un cambio de color de borde) |

### Áreas táctiles a 375 px (`getBoundingClientRect`)

Miden menos de 44 px: “Ingresar” en `/` (29 px), “Inicio” en `/cuadrilla` (16 px), y “Google Maps” y “Abrir Waze” (40 px). Los botones principales miden 44-48 px.

### Responsive

No hay scroll horizontal a 375 px en ninguna de las cuatro vistas (`scrollWidth == innerWidth`). **No probé a 360 px ni en un teléfono real.**

### Detector de patrones genéricos

Corrí `ai_slop_detector.py` sobre el HTML y el CSS servidos de `/` (`slop_home.txt`). Dio nota C con 5 patrones, y los 5 son falsos positivos:

- 4 “placeholder” son el atributo HTML y la variante `placeholder:` de Tailwind.
- “ionicons” sale de la cadena `ion-` dentro de `transition-colors`.
- El SVG relleno es el código QR.

Al repetir sin los atributos (`slop_home_sin_atributos.txt`) queda solo el de iconos. El detector está pensado para landings y no evalúa las vistas de la app.

## Hallazgos priorizados

Uso la escala que pide el issue. **Crítico** equivale a critical, **importante** a high y medium, y **menor** a low y cosmetic. El detalle y la corrección de cada uno están en `hallazgos.json`.

### Crítico (antes del congelamiento, H10)

1. **`/dashboard`: la acción principal no se ve y el ticket que espera aprobación no se alcanza.** Al cargar se selecciona el #6 (ya despachado). El crítico #5 comparte coordenadas con el #1, así que su marcador queda tapado, y no hay lista. *Corrección:* lista de tickets por urgencia junto al mapa, con “Aprobar despacho” en la fila, y seleccionar al cargar el primer ticket que espera aprobación. Cubre también la alternativa textual al mapa, que pide el criterio de accesibilidad.

### Importante

2. **Contraste:** los 10 pares de la tabla. El cambio de mayor efecto es `text-slate-400` → `text-slate-500` en texto, junto con `riesgo-bajo` y los bordes de input.
3. **Resultado de la verificación de la foto del después:** no se muestra en cuadrilla, dashboard ni seguimiento (queda “en verificación” para siempre). Faltan los estados verificada y rechazada.
4. **Áreas táctiles menores a 44 px** en las cabeceras y en los botones de navegación de la cuadrilla.
5. **Cuatro cabeceras distintas.** El logotipo y “Cerrar sesión” cambian de lugar en cada vista.
6. **Enlaces sin destino:** “Cambiar perfil” e “Inicio” llevan a `/`, que redirige de vuelta.
7. **Página 404 por defecto,** en inglés y sin navegación.
8. **Fuera del sistema:** 335 clases de la paleta por defecto contra 104 de tokens, 11 hex sueltos y `Button`/`Card` sin usar. Esto corresponde al criterio de consistencia, pero sin Figma no puedo decir cuánto se aleja del mockup.
9. **Escala tipográfica:** 42 tamaños arbitrarios de 10-11 px.
10. **Jerga técnica** visible para la municipalidad (“Supabase Realtime”, “Open-Meteo”, “ENTORNO OPERATIVO”).
11. **Aviso de priorización** que no es clicable, y KPI con el mismo peso que lo accionable.
12. **CTA de la cuadrilla:** “Subir foto del después” se ve deshabilitado y la zona de carga no parece un botón.

### Menor

Mapa a pantalla completa en móvil · tercera pestaña de orden cortada · foco de inputs débil · globo nativo en la validación del correo · pestañas de orden sin rol `tab` · eyebrows en mayúsculas en cada tarjeta · radios mezclados · hueco bajo el mapa del dashboard · `flyTo` sin `prefers-reduced-motion` · “Verificando sesión…” sin esqueleto · nombres de estado distintos entre vistas · mismo título en todas las pestañas · titular del hero genérico.

## Estados de carga, vacío y error

- **Seguimiento:** tiene estados consistentes y bien resueltos (“No encontramos el ticket”, “No pudimos consultar el estado” con Reintentar).
- **Dashboard y cuadrilla:** usan textos sueltos (“Verificando sesión…”).
- **Sin ver en pantalla:** no había tickets en `recibido` ni `descartado`, y no ejecuté acciones (aprobar, subir), así que esos estados no los vi.

## Siguiente paso

Corregir es otro trabajo. El crítico (1) y el contraste (2) son los de mayor efecto por línea cambiada. Para medir de nuevo después de los cambios:

```bash
cd ~/.claude/skills/design-auditor
python3 scripts/color_contrast_checker.py --input <repo>/docs/auditoria/diseno-60/pares_color.json --level AA
python3 scripts/design_scorer.py --input <nuevos hallazgos> --baseline <repo>/docs/auditoria/diseno-60/hallazgos.json
bash <repo>/docs/auditoria/diseno-60/tokens.sh <repo>/web/src
```

Los pares de color se vuelven a extraer en el navegador con la función de `extraer_pares.js`.

## Correcciones (2026-12-06)

Rama `feat/54-60-correcciones-ux`. Puntaje nuevo en `puntaje_despues.txt` (`design_scorer.py --baseline hallazgos.json`); hallazgos que quedan en `hallazgos_despues.json`.

### Mediciones repetidas

| Medición | Antes | Después | Archivo |
|---|---|---|---|
| Pares de contraste que pasan AA | 47 de 57 | 76 de 77 | `contraste_despues.txt`, `pares_color_despues.json` |
| Tamaños de texto arbitrarios (`text-[10px]`, `text-[11px]`) | 42 | 0 | `tokens_despues.txt` |
| `text-slate-400` en texto | 18 | 0 | `tokens_despues.txt` |
| Hex sueltos en clases (`bg-[#…]`) | 11 | 0 | `tokens_despues.txt` |
| `focus:outline-none` | 4 | 0 (foco visible global en `globals.css`) | `tokens_despues.txt` |
| Clases de la paleta por defecto | 335 | 320 | `tokens_despues.txt` |
| Desborde horizontal a 375 px | ninguno | ninguno (`/`, `/ticket/6`, `/dashboard`, `/cuadrilla`, 404) | medido en el navegador |
| Errores de consola | 0 | 0 en las cinco vistas | medido en el navegador |

El único par que seguía fallando (badge “Riesgo crítico” atenuado con `opacity-80` en las filas resueltas del dashboard, 3,53:1) se corrigió quitando la opacidad. Ese par no se volvió a medir.

Los usos de tokens bajan de 104 a 76 porque los botones, tarjetas y badges ahora salen de `ui.tsx`. Cada clase aparece una vez en el componente en lugar de repetirse en cada vista.

### Qué cambió, por hallazgo

| # | Hallazgo | Estado |
|---|---|---|
| 1 | Acción principal del dashboard | Corregido. La lista “Tickets por urgencia” va junto al mapa y queda ordenada por urgencia. Al cargar se selecciona el primer ticket que espera aprobación. “Aprobar despacho” queda arriba del detalle. Los marcadores con la misma ubicación se reparten en un círculo pequeño, y el mapa encuadra todos los tickets (`fitBounds`). |
| 2 | Contraste | Corregido. `riesgo-bajo` pasa a `#15803d` y `riesgo-medio` a `#d97706`. Los bordes de input usan el token `line-strong` (`#8792a2`). El texto pasa de slate-400 a slate-500/600. |
| 3 | Resultado de la verificación | Corregido. Ver la nota de la migración 005 más abajo. Hay tres estados (en verificación, rechazada, verificada) en cuadrilla, dashboard y seguimiento (`lib/verificacion.ts`). |
| 4 | Áreas táctiles | Corregido. `min-h-11` (44 px) en la Navbar, los botones del sistema, las pestañas de orden y el campo “Ir a ticket”. |
| 5 | Cuatro cabeceras | Corregido. Una sola `<Navbar>` (clara u oscura) en `/`, `/ticket`, `/cuadrilla` y 404. El dashboard conserva su barra lateral, con el mismo logotipo y “Cerrar sesión”. |
| 6 | Enlaces sin destino | Corregido. Se quitaron “Cambiar perfil” e “Inicio” con sesión. El logotipo lleva al espacio de trabajo del rol. |
| 7 | 404 | Corregido. `app/not-found.tsx` está en español, con Navbar y “Ir al inicio”. |
| 8 | Fuera del sistema | Parcial. Ya no quedan hex sueltos, y `Button`, `Card`, `RiskBadge` y `PantallaCargando` se usan en todas las vistas. Siguen 320 clases slate/amber/emerald de la paleta por defecto. |
| 9 | Escala tipográfica | Corregido. El token `text-2xs` (11 px) reemplaza los tamaños arbitrarios, y casi todo el texto de 10-11 px subió a 12 px. |
| 10 | Jerga técnica | Corregido. Se reemplazó por “En vivo”, “Pronóstico 72 h”, “Análisis del video” y “Riesgo evaluado”. |
| 11 | Aviso de priorización | Corregido. Ahora es un aviso rojo clicable que nombra el ticket y lo selecciona. |
| 12 | CTA de la cuadrilla | Corregido. “Tomar foto del después” es el botón primario. “Enviar foto para cerrar la orden” aparece solo después de elegir el archivo. |
| Menores | — | Corregidos: mapa sin zoom con la rueda ni arrastre con un dedo, pestañas que pasan a otra fila, foco visible, errores en línea con `aria-invalid` y `aria-describedby`, pestañas con `role="tab"` y flechas, eyebrows quitados, radios casi unificados (quedan 6 `rounded-lg` y 3 `rounded-md`), `flyTo` que respeta `prefers-reduced-motion`, esqueleto de carga, mismos nombres de estado, título por ruta, titular concreto del hero, QR oculto en móvil y mapa en el seguimiento. |

### Qué falta

- **Migración 005 sin aplicar.** El resultado de la verificación se guarda en la columna nueva `tickets.verificacion`, que crea `supabase/migrations/005_tickets_verificacion.sql`. Hay que aplicarla en Supabase. Mientras tanto, el frontend reintenta la consulta sin esa columna y muestra “en verificación” en vez de “rechazada”.
- **Fotos de demo.** Las fotos del después de los tickets #3 y #6 muestran árboles sin cables. El equipo las reemplaza por fotos reales.
- **Figma (#5).** Sigue sin compararse con el mockup.
- **Pruebas pendientes:** 360 px exactos, un teléfono real y una pasada con lector de pantalla.
- **Servidor de la demo.** El servidor en `localhost:3000` corre `next start` con una compilación anterior a estos cambios. Hay que volver a compilar y reiniciarlo para verlos. La verificación se hizo con `next dev` en `:3001` y una API en `:8001`, ambos ya detenidos.
