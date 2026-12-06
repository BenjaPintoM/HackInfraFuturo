# Hoja de la demo (para el equipo)

Una página para dejar la demo lista y presentarla. El guion hablado está en [`docs/presentacion/guia-pitch.md`](../docs/presentacion/guia-pitch.md) y el detalle técnico, en [`README.md`](README.md) de esta carpeta.

**Roles:**
- **A (presenta):** habla y maneja el computador.
- **B (vecino):** manda el video desde su teléfono.
- **C (jefe de cuadrilla):** contesta la llamada de voz y tiene `/cuadrilla` abierto en su teléfono. Si no hay tercera persona, lo hace B.

---

## 1. Dejarla lista (una vez, antes de presentar)

Lo hace quien tenga `gcloud` con acceso al proyecto y el `.env` del repo, hoy Sebastián. Toma unos 15 minutos.

- [ ] **1.1 Backend vivo.** Debe responder `{"status":"ok",...}`:
  ```bash
  curl https://guardared-backend-440292224680.southamerica-west1.run.app/health
  ```
- [ ] **1.2 Modo demo y sin arranque en frío.** `DEMO=1` hace que el video salga crítico sin depender del viento de hoy:
  ```bash
  gcloud run services update guardared-backend --region=southamerica-west1 --min-instances=1 --update-env-vars=DEMO=1
  ```
  Vuelve a revisar 1.1: ahora debe decir `"demo":true`.
- [ ] **1.3 Limpiar ensayos.** En Supabase → SQL Editor:
  ```sql
  delete from public.tickets where id > 6;
  delete from public.reportes_pendientes;
  -- Si se usó el ticket #5 como plan B, vuelve a dejarlo esperando aprobación:
  update public.tickets set estado = 'analizado', empresa_id = null where id = 5;
  ```
  Hoy hay un ticket de ensayo (#8, en Los Arrayanes) que se confunde con el de la demo.
- [ ] **1.4 Teléfonos en Meta.** Los números de B y C deben estar en Meta for Developers → WhatsApp → Configuración de la API → "Para". Si C cambia de persona, actualiza también `JEFE_CUADRILLA_PHONE` (ver `README.md` §3).
- [ ] **1.5 Abrir la ventana de 24 h.** B y C le escriben "hola" al bot (`+1 555 648 1772`).
- [ ] **1.6 Archivos en los teléfonos.** Pásalos por Drive o cable, no por WhatsApp, que los recomprime:
  - Teléfono de B: `demo/videos/01_critico_rama_en_tendido.mp4`.
  - Teléfono de C: `demo/fotos/01_despues_despejado.jpg` (solo para el respaldo).
- [ ] **1.7 Sesiones abiertas.** Ejecuta `./scripts/magic_link.sh --prod muni` y `./scripts/magic_link.sh --prod jefe`. Cada uno imprime un `Link`; ábrelo en el dispositivo que corresponde:
  - Link de `muni`: en el computador de A. Debe abrir `https://guardared.vercel.app/dashboard`.
  - Link de `jefe`: en el teléfono de C. Debe abrir `/cuadrilla`.
- [ ] **1.8 Micrófono y sonido.** En el dashboard, el navegador debe tener permiso de micrófono para `guardared.vercel.app`, y los parlantes deben oírse en la mesa.
- [ ] **1.9 Presentación y respaldo.**
  - Google Slides con **link público**: [GuardaRed · Pitch](https://docs.google.com/presentation/d/1BFyYGuAZBaPHd8qOiXOw-WItal3dLzcinJStOYVKkoY/edit?usp=drivesdk) (lista).
  - Grabación del flujo completo descargada en el computador, por si falla internet.
- [ ] **1.10 Ensayo completo con cronómetro** (§3). Al terminar, repite 1.3.

**Listo si:**
- El dashboard muestra 6 tickets y la alerta "El ticket #5 es crítico…".
- `/ticket/3` muestra el comparador antes/después y "Descargar oficio (PDF)".
- La llamada de voz se escucha.

## 2. Antes de cada juez (30 s)

- [ ] Computador:
  - Ventana 1: la presentación en modo Presentar, en la lámina 1.
  - Ventana 2, pestaña 1: `/dashboard`.
  - Ventana 2, pestaña 2: `https://guardared.vercel.app/ticket/3`.
- [ ] B tiene el chat del bot abierto y el video a mano en la galería.
- [ ] C tiene el teléfono desbloqueado.
- [ ] Cada 3–4 jueces, limpiar con el SQL de 1.3. Si no alcanza, no importa: el ticket nuevo queda arriba.

## 3. Durante (3 minutos)

Las palabras exactas están en [`guia-pitch.md` §4](../docs/presentacion/guia-pitch.md#4-guion-de-3-minutos-con-la-demo-integrada).

| Momento | Quién | Qué hace |
|---|---|---|
| 0:00 | B | Manda el video **como video**. Cuando el bot pida la ubicación, escribe: `Los Arrayanes 1500, Las Condes`. |
| 0:00–0:45 | A | Láminas 1, 2 y 3 mientras la IA analiza (20–40 s). Termina con "hace treinta segundos mi compañero mandó un video". |
| 0:45 | A | Ventana 2, `/dashboard`: aparece el punto rojo. Clic en la alerta y muestra "Cómo se calculó el riesgo". |
| 1:00 | A | **Aprobar despacho** → **Llamar a cuadrilla (Voz IA)**. |
| 1:10 | C | Escucha al agente y responde: **"Sí, acepto la orden."** |
| 1:30 | A | El ticket pasa a "Cuadrilla en camino". C muestra el WhatsApp con la ruta. |
| 1:40 | A | Pestaña `/ticket/3`: arrastra el comparador y abre "Descargar oficio (PDF)". |
| 2:10 | A | Ventana 1, lámina 4: por qué es complejo. |
| 2:40 | A | Lámina 5: cierre y QR. Se queda en pantalla para las preguntas. |

Si sobra tiempo: en el dashboard, botón **"Simular frente 72 h"** en el mapa. Muestra qué puntos pasan a crítico con el temporal y cuáles ya están protegidos por una poda. Se sale con "Volver a real".

## 4. Si algo falla

No expliquen el error: sigan con el plan B.

| Falla | Plan B inmediato |
|---|---|
| El bot no responde o el punto no aparece en 60 s | "Les muestro uno que entró hace un rato": abre el ticket #5 (crítico, esperando aprobación) y sigue desde "Aprobar despacho". |
| El ticket quedó en "Análisis pendiente" | Botón **"Reintentar análisis"** en el detalle. Si no sale en 20 s, usa el ticket #5. |
| La llamada no conecta o no se oye | Teléfono de C, en `/cuadrilla`: **"Aceptar orden"**. Hace lo mismo que el "sí" por voz. |
| Sin internet | Grabación de respaldo. |
| Se pasó el tiempo | Salta directo a la lámina 5. Mejor terminar a tiempo que mostrar todo. |

## 5. Al terminar el día

Lo hace quien hizo 1.2:

```bash
gcloud run services update guardared-backend --region=southamerica-west1 --min-instances=0 --update-env-vars=DEMO=0
```
