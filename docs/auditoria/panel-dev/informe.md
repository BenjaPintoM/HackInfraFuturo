# Auditoría del panel municipal en la rama `dev`

Fecha: 2026-12-06 · Alcance: `/dashboard` con lo que agregaron `78bce8b` y `7da84a7` (simulador de temporal, radar oscuro 72 h, ruta preventiva, IA explicable, Sala de Crisis, QR en vivo). Recorrido como `admin_municipal` en Chrome a 1440 px, con el temporal apagado y encendido, la ruta y la Sala de Crisis.

Supuesto: "sobrecargado" significa demasiados controles, cifras y avisos repetidos compitiendo por atención. La tarea principal del administrador sigue siendo **revisar la evidencia y aprobar el despacho**; el simulador es una herramienta de apoyo y de demo.

## Inventario

| Medida | Valor | Comando |
|---|---|---|
| Líneas de `dashboard/page.tsx` | 1665 (antes de `dev`: ~910) | `wc -l web/src/app/dashboard/page.tsx` |
| Líneas nuevas en `web/` con `dev` | +2839 / −226 en 11 archivos | `git diff --stat main...dev` |
| Líneas con `useState` en la página (tras las correcciones) | 23 | `grep -c useState web/src/app/dashboard/page.tsx` |
| Textos de menos de 11 px | 13 (10 px y 9 px) | script en consola (ver abajo) |

## Hallazgos (gravedad estimada 0–4)

### Controles repetidos
1. **Tres formas de encender el temporal y tres de apagarlo** (3, observado). Para encender: el botón "Simular temporal" de la cabecera, "Simular frente 72 h" y los botones de escenario. Para apagar: la píldora roja de la cabecera ("Temporal 85 km/h · Salir"), "Volver a real" y el escenario "Pronóstico real".
2. **Acciones de un solo ticket en la navegación global** (2, observado). Los enlaces "Página pública del #5" y "QR en vivo del #5" están en la barra lateral, y el QR se repite en el detalle. El destino del menú cambia según la fila seleccionada.
3. **Los botones de escenario se ven siempre** (2, observado). Con el temporal apagado, la barra muestra cinco botones; solo sirven con la simulación activa.

### Datos repetidos o en conflicto
4. **La ráfaga se muestra tres veces y con valores distintos** (3, observado). Con el temporal en 85 km/h, el medidor del detalle dice 85 km/h, mientras que "Pronóstico 72 h" y el paso "Riesgo evaluado" siguen diciendo 68 km/h.
5. **Píldoras flotantes sobre el mapa** (2, observado). "RADAR TEMPORAL · 85 km/h · 35 mm" y "RUTA ÓPTIMA · 4 paradas · 9,8 km" repiten lo que ya dicen la barra del simulador y la franja de la ruta, justo encima, y tapan parte del mapa.
6. **Tarjeta "~360 hogares (est.)"** (2, observado). Es un número inventado: 180 clientes multiplicados por cada punto salvado. Se presenta con el mismo peso que dos conteos reales y es fácil tomarlo como un dato.
7. **"IA explicable · fórmula determinista"** (1, observado). Es jerga técnica, y el panel muestra una cuenta, no una IA.

### Defectos
8. **La Sala de Crisis tiene el título invisible** (3, medido). `Card` siempre incluye `bg-white` y la Sala le agrega `bg-transparent`. En Tailwind una clase no anula a la otra, así que gana `bg-white` y el título blanco queda sobre fondo blanco. Comprobado con `getComputedStyle`: `rgb(255,255,255)` en el fondo y en el texto.
9. **La Sala de Crisis no se comporta como un diálogo** (2, medido). No tiene `role="dialog"` y el foco se queda en el botón que la abrió, detrás de la capa oscura.
10. **Los marcadores anuncian el riesgo antiguo** (2, observado). Leaflet no actualiza `title` ni `alt` después de crear el marcador. Con el temporal activo, el lector de pantalla seguía diciendo "Ticket #8 · Riesgo medio" mientras el mapa lo pintaba crítico.
11. **Textos de 9–10 px** (2, medido): las marcas H+0…H+72, la escala 0,00–2,00, los números de las paradas y el ✓ de la leyenda.

## Probablemente están bien
- El **radar oscuro** como señal de "estás simulando": el cambio de tono es intencional y ayuda a distinguir la simulación de los datos reales.
- La **ruta preventiva** y su enlace a Google Maps: es útil y solo aparece si se pide.
- La **fórmula del riesgo** en el detalle: es la única explicación del índice y vale la pena conservarla, con otro nombre.
- Los **5 indicadores de la cabecera**: son pocos y no cambian con la simulación.

## Correcciones aplicadas (2026-12-06)

| # | Cambio | Archivo |
|---|---|---|
| 1 | Se quitó el botón del temporal de la cabecera: el simulador se controla solo desde la barra del mapa y se sale con "Volver a real". | `dashboard/page.tsx` |
| 1, 3 | Los escenarios solo aparecen con el temporal activo y se quitó "Pronóstico real", que duplicaba "Volver a real". Con el temporal apagado la barra tiene 2 botones. | `SimuladorTemporalBar.tsx` |
| 2 | La barra lateral quedó solo con "Vista comunal". "Página pública" pasó al detalle, junto a "QR en vivo". | `dashboard/page.tsx` |
| 4 | El detalle muestra "Responsable" en lugar de "Pronóstico 72 h"; el viento y la lluvia quedan solo en el medidor, que sí refleja la simulación. Se quitó la ráfaga del paso "Riesgo evaluado". | `dashboard/page.tsx` |
| 5 | Se quitaron las dos píldoras flotantes del mapa. | `dashboard/page.tsx` |
| 6 | Se quitó la tarjeta de hogares estimados; quedan dos tarjetas con conteos reales. | `SimuladorTemporalBar.tsx` |
| 7 | "IA explicable · fórmula determinista" → "Cómo se calculó el riesgo". | `MedidorRiesgoIA.tsx` |
| 8 | `Card` acepta `superficie={false}` para no poner fondo, borde ni relleno. La Sala de Crisis lo usa. | `ui.tsx`, `dashboard/page.tsx` |
| 9 | La Sala de Crisis es `role="dialog"` con `aria-modal`. Al abrirla, el foco pasa a "Salir de Sala de Crisis"; al cerrarla, vuelve al botón. | `dashboard/page.tsx` |
| 10 | La `key` del marcador incluye su etiqueta, así que se vuelve a crear cuando cambia el riesgo, la parada o el estado de protegido. | `MapaComunal.tsx` |
| 11 | `text-[10px]` y `text-[9px]` → `text-2xs` (11 px, el token del proyecto). | `SimuladorTemporalBar.tsx`, `MedidorRiesgoIA.tsx`, `dashboard/page.tsx` |

Se verificó con `tsc --noEmit` y `eslint` sin errores, y en el navegador con datos de ejemplo (`NEXT_PUBLIC_DEMO_FALLBACK=1`, puerto 3001):
- La barra lateral, la cabecera y el simulador compacto se ven bien.
- Con el temporal activo aparecen solo dos escenarios.
- El título de la Sala de Crisis se ve (fondo `transparent`, `role=dialog`) y el foco entra y sale.
- El detalle muestra "Responsable", "Cómo se calculó el riesgo" y los dos botones.

Falta probar:
- Que el `title` de los marcadores cambie al escalar. Los datos de ejemplo no tienen tickets que escalen; hay que comprobarlo con datos reales.
- La vista a 390 px. La ventana de Chrome no se pudo achicar.

`next build` pasa. Se compiló una copia en una carpeta temporal para no pisar el `.next` del servidor de producción del puerto 3000.

## Resto de las vistas (2026-12-06)

Se recorrieron con datos reales en un entorno paralelo: frontend en el puerto 3001 y API en el 8001 con `CORS_ORIGINS` para ese origen. En `/cuadrilla` se entró con la cuenta demo del jefe, usando un código de respaldo de `scripts/magic_link.sh`. Ninguna de estas vistas está sobrecargada; los cambios son puntuales.

| Vista | Hallazgo | Gravedad | Corrección |
|---|---|---|---|
| `/ticket/[id]` | "Consultar otro ticket" está entre el mapa y la evidencia y corta la lectura del propio reporte. | 2 | Se movió al final, antes de la nota de privacidad. |
| `/ticket/[id]` | La foto dice "Después · IA 95%": al vecino le sobra la confianza del modelo. | 1 | Dice "Después · verificado". El panel municipal sigue viendo el porcentaje (`mostrarConfianza`). |
| `/cuadrilla` | Abre una orden ya resuelta (#6) aunque hay una por aceptar (#2): `lista[0]` venía por fecha de creación. | 3 | Abre la primera según `ordenarOrdenes`: en terreno, luego por aceptar, luego cerradas. |
| `/cuadrilla` | El aviso le habla al jefe en tercera persona ("el jefe de cuadrilla puede aceptar…"). | 1 | "Falta que aceptes esta orden · Si no alcanzaste a aceptarla en la llamada, acéptala aquí." |
| `/vecino/[token]`, `/recompensas` | El título de la pestaña repite la marca ("… · GuardaRed · GuardaRed") porque la plantilla del layout ya la agrega. | 1 | Los títulos ya no repiten la marca. |
| `/` | Hay dos enlaces a recompensas ("Cómo ganar puntos →" y "Cómo sumar" en el ranking). | 0 | Se dejan: están en contextos distintos. |

No se probó "Aceptar orden" para no cambiar el estado de un ticket real.

## Cómo volver a medir
Textos de menos de 11 px, en la consola de `/dashboard`:
```js
[...document.querySelectorAll('main *')].filter(e=>!e.children.length&&e.textContent.trim()&&parseFloat(getComputedStyle(e).fontSize)<11).map(e=>getComputedStyle(e).fontSize+' '+e.textContent.trim())
```

No se proponen prioridades: qué arreglar primero depende de un contexto que esta auditoría no tuvo.
