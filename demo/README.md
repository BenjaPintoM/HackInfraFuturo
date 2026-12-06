# Demo de GuardaRed

Todo lo necesario para preparar y presentar la demo de 3 minutos: archivos, accesos, preparación, guion paso a paso y qué hacer si algo falla.

> El repo es público. Aquí no hay secretos: solo se indica dónde están.

## 1. Archivos de esta carpeta

| Archivo | Para qué | Resultado esperado |
|---|---|---|
| `videos/01_critico_rama_en_tendido.mp4` | Reporte del vecino (acto 1). Ramas de un roble en contacto con el tendido, con chispas. 7 s, 7 MB. | Ticket `analizado`, contacto directo, media tensión, riesgo **crítico** |
| `videos/02_descartado_sin_arboles.mp4` | Opcional: mostrar el filtro de escenas. Solo cables y cielo, 8 s. | Ticket `descartado` y mensaje al vecino explicando por qué |
| `fotos/01_despues_despejado.jpg` | Foto del después de la cuadrilla (acto 3). | Despeje verificado con 95 % de confianza → `cerrado` + oficio PDF |
| `fotos/02_inadecuada_oscura.jpg` | Opcional: mostrar el filtro previo de calidad. | Se rechaza al subirla: "La foto está muy oscura…" |
| `fotos/03_inadecuada_captura_pantalla.png` | Opcional: mostrar el filtro previo de contenido. | Se rechaza: "Parece una captura de pantalla…" |

**No reemplaces ni recomprimas los videos.** El modo `DEMO=1` reconoce las respuestas guardadas por el contenido exacto de los fotogramas (ver `backend/demo_cache/README.md`). Los dos videos coinciden con `vision/8fda89d599110e81.json` (crítico) y `vision/edfc8ae69493f40d.json` (descartado).

La foto del después se probó contra el fotograma del video crítico. Otras fotos de poda se rechazan por "lugar distinto al del antes", así que usa esta.

## 2. URLs

| Qué | URL |
|---|---|
| App (vecino, municipio, cuadrilla) | https://guardared.vercel.app |
| Backend | https://guardared-backend-440292224680.southamerica-west1.run.app (`/health` para revisar) |
| Seguimiento público de un ticket | `https://guardared.vercel.app/ticket/<id>` |
| Perfil vecinal de ejemplo | https://guardared.vercel.app/vecino/seed-don-carlos |
| Cómo se suman puntos | https://guardared.vercel.app/recompensas |

Detalle del despliegue y de cómo redesplegar: [`docs/deploy.md`](../docs/deploy.md).

## 3. Cuentas y credenciales

### Cuentas demo

| Rol | Correo | Entra a |
|---|---|---|
| Municipio (`admin_municipal`, Las Condes) | `muni@guardared.demo` | `/dashboard` |
| Jefe de cuadrilla (`jefe_cuadrilla`, empresa 1) | `jefe@guardared.demo` | `/cuadrilla` |
| Operario (`operario_poda`, empresa 1) | `operario@guardared.demo` | `/cuadrilla` |

No tienen contraseña ni buzón real. Se entra con un enlace o un código de 6 dígitos generado por el backend. Desde la raíz del repo, con el `.env` cargado:

```bash
./scripts/magic_link.sh --prod muni       # o jefe / operario; sin argumento genera los 3
```

Imprime un `Link` (ábrelo en el navegador y entra directo) y un `OTP`. El OTP sirve en el formulario de la home: escribe el correo, pulsa "Enviar enlace de acceso" y luego ingresa el código. Cada ejecución invalida el enlace anterior de esa cuenta.

### Número de WhatsApp del bot

`+1 555 648 1772`: número de prueba de Meta. También aparece como botón y QR en la home.

Meta solo entrega mensajes a los números registrados en la app de prueba: Meta for Developers → WhatsApp → Configuración de la API → "Para". El teléfono del vecino y el de la cuadrilla deben estar en esa lista.

### Secretos

No están en el repo. Viven en tres lugares con los mismos valores:

- `.env` en la raíz del repo de quien levanta el backend. Pídeselo a Sebastián; nunca se sube a Git.
- GitHub → Settings → Secrets and variables → Actions.
- Variables de entorno del servicio `guardared-backend` en Cloud Run (proyecto GCP `gen-lang-client-0931841220`).

Para la demo, el `.env` local solo necesita `ADMIN_SECRET`, para generar los accesos. El resto (Gemini, Meta, ElevenLabs, Supabase) ya está cargado en Cloud Run y Vercel.

Teléfonos que usa el backend:

- `JEFE_CUADRILLA_PHONE`: recibe la orden con la ruta en Maps.
- `CUADRILLA_WHATSAPP_PHONE`: recibe el aviso si la foto del después no confirma el despeje.

Los dos están en el `.env` y en Cloud Run. Si cambia quién hace de cuadrilla en la sala, actualízalos:

```bash
gcloud run services update guardared-backend --region=southamerica-west1 \
  --update-env-vars=JEFE_CUADRILLA_PHONE=+569XXXXXXXX,CUADRILLA_WHATSAPP_PHONE=+569XXXXXXXX
```

## 4. Preparación

### El día anterior

- [ ] `curl https://guardared-backend-440292224680.southamerica-west1.run.app/health` responde `{"status":"ok",...}`.
- [ ] La home carga, y el dashboard muestra los 6 tickets de ejemplo en Las Condes.
- [ ] Los teléfonos del vecino y de la cuadrilla están en la lista "Para" de Meta (ver §3).
- [ ] `videos/01_critico_rama_en_tendido.mp4` está en la galería del teléfono del vecino, y `fotos/01_despues_despejado.jpg` en la del teléfono de la cuadrilla. Pásalos por Drive o un cable; si los reenvías por WhatsApp, se recomprimen.
- [ ] Hay saldo en ElevenLabs y la cuota de Gemini está disponible.
- [ ] Hiciste un ensayo completo (§5) y luego limpiaste los datos (§7).

### Una hora antes

- [ ] **Evitar el arranque en frío** de Cloud Run (unos 10 s en la primera petición):
  ```bash
  gcloud run services update guardared-backend --region=southamerica-west1 --min-instances=1
  ```
  Al terminar, vuelve a `--min-instances=0` para no pagar la instancia ociosa.
- [ ] **Garantizar el riesgo crítico** (recomendado). El video da un índice base de 0,85 (contacto + follaje moderado), y solo pasa a crítico (≥ 1,0) si el pronóstico trae ráfagas de 30 km/h o más: 0,85 × 1,2 = 1,02. Con `DEMO=1` se usa el clima guardado para Los Arrayanes (ráfagas de 32,4 km/h), así que el resultado no depende del tiempo del día:
  ```bash
  gcloud run services update guardared-backend --region=southamerica-west1 --update-env-vars=DEMO=1
  ```
  En ese modo, la ubicación del reporte debe ser **"Los Arrayanes 1500, Las Condes"**, enviada como texto (ver acto 1). Al terminar, vuelve con `--update-env-vars=DEMO=0`.
- [ ] **Abrir la ventana de 24 h de WhatsApp.** Meta solo permite que el bot escriba a quien le escribió en las últimas 24 h. Desde el teléfono del vecino y desde el de la cuadrilla, envía "hola" al bot.
- [ ] **Sesiones abiertas:**
  - Computador del presentador: `/dashboard` con `muni`.
  - Teléfono de la cuadrilla: `/cuadrilla` con `jefe`.

  Genera los accesos con `./scripts/magic_link.sh --prod`.
- [ ] **Micrófono y parlantes:** en el dashboard, el navegador debe tener permiso de micrófono para guardared.vercel.app, porque la llamada de voz corre en el navegador. Revisa el volumen de la sala.
- [ ] La grabación de respaldo está a mano (#24). Revisa batería e internet (ideal: hotspot de respaldo).

## 5. Guion paso a paso

### Acto 1 — El vecino reporta (≈ 40 s)

1. Desde el teléfono del vecino, abre el chat con el bot y envía `videos/01_critico_rama_en_tendido.mp4` como **video**.
2. Envía la ubicación:
   - Con `DEMO=1`: escribe `Los Arrayanes 1500, Las Condes`.
   - Sin `DEMO=1`: comparte la ubicación actual o cualquier punto de Las Condes.
3. El bot responde con el número de ticket. En unos 20 a 40 s llega el resultado del análisis y los puntos ganados.
4. En el dashboard aparece el punto rojo **en vivo**, sin recargar, con la alerta "El ticket #N es crítico y espera tu aprobación".

### Acto 2 — La municipalidad prioriza y despacha (≈ 60 s)

1. En `/dashboard`, abre el ticket crítico. Muestra la foto del antes, el análisis del video ("Contacto directo, media tensión") y el pronóstico de ráfagas a 72 h.
2. Pulsa **"Aprobar despacho"**.
3. Pulsa **"Llamar a cuadrilla (Voz IA)"**. El agente saluda con la dirección, el riesgo y el número de ticket.
4. Quien hace de jefe de cuadrilla responde **"Sí, acepto la orden"**. El agente confirma y corta.
5. El ticket pasa a `despachado` en vivo, y el teléfono de la cuadrilla recibe el WhatsApp con la ruta en Google Maps.

### Acto 3 — La cuadrilla corta y cierra (≈ 60 s)

1. En el teléfono de la cuadrilla (`/cuadrilla`), abre la orden. Se ven los botones de Google Maps y Waze y la foto del antes.
2. Pulsa **"Tomar foto del después"** y elige `fotos/01_despues_despejado.jpg` desde la galería.
3. En unos 10 s la IA compara el antes con el después, confirma el despeje y cierra el ticket con su oficio PDF.
4. El vecino recibe por WhatsApp el aviso de cierre y el PDF del oficio.
5. Para cerrar la demo:
   - Abre `https://guardared.vercel.app/ticket/<id>` (seguimiento público, "Descargar oficio (PDF)").
   - Muestra el perfil del vecino con sus puntos y el ranking de la home.

### Extras si sobra tiempo

- **Filtro de calidad:** en el acto 3, sube primero `fotos/02_inadecuada_oscura.jpg`. Se rechaza al instante sin guardarse.
- **Filtro de contenido:** sube `fotos/03_inadecuada_captura_pantalla.png`. Se rechaza en 1 a 2 s.
- **Filtro de escena:** envía `videos/02_descartado_sin_arboles.mp4` con una ubicación. El ticket se descarta, y el vecino recibe el motivo y no suma puntos.

## 6. Qué puede fallar y cómo seguir

| Síntoma | Qué hacer |
|---|---|
| El bot no responde por WhatsApp | Revisa que el teléfono esté en la lista "Para" de Meta y que haya escrito "hola" en las últimas 24 h. Revisa `/health`. Si nada funciona, pasa a la grabación de respaldo. |
| El ticket queda en "Recibido" (la IA tardó o falló) | En el dashboard, pulsa **"Reintentar análisis"**. Con `DEMO=1`, si Gemini falla se usan los escenarios de respaldo (`_default.json`). |
| El ticket sale "medio" en vez de "crítico" | El pronóstico del día tiene ráfagas bajo 30 km/h. Usa `DEMO=1` con la dirección de Los Arrayanes (§4), o cuéntalo como parte de la historia: el riesgo depende del clima. |
| La llamada de voz no conecta o no se escucha | Revisa el permiso de micrófono. Si sigue fallando, en `/cuadrilla` usa **"Aceptar orden"**: hace lo mismo que el "sí" por voz. |
| "Foto rechazada" en el acto 3 | Usa exactamente `fotos/01_despues_despejado.jpg` y pulsa **"Tomar otra foto del después"**. |
| No llega el correo de acceso | Es normal, porque las cuentas demo no tienen buzón. Usa `./scripts/magic_link.sh --prod`. |
| Sin internet en la sala | Grabación de pantalla de respaldo (#24). |

Para ver qué está pasando en el backend durante la demo:

```bash
gcloud logging tail 'resource.type="cloud_run_revision" AND resource.labels.service_name="guardared-backend"' \
  --project=gen-lang-client-0931841220 --format='value(textPayload)'
```

(`gcloud logging tail` requiere el componente beta; si no lo tienes, mira los registros en la consola de Cloud Run.)

## 7. Limpiar después de un ensayo

Los tickets de ejemplo son del #1 al #6. Para borrar los creados en ensayos, ejecuta en Supabase → SQL Editor:

```sql
-- Borra los tickets de ensayo. Los puntos se recalculan solos: eventos_puntos se borra en cascada.
delete from public.tickets where id > 6;
-- Descarta reportes a medio enviar (por ejemplo, un video sin ubicación).
delete from public.reportes_pendientes;
```

Antes de presentar, confirma que el dashboard vuelve a mostrar 6 tickets.

## 8. Créditos de los archivos

| Archivo | Fuente | Autor | Licencia |
|---|---|---|---|
| `videos/01_critico_rama_en_tendido.mp4` | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2026-11-26_16_26_50_Electrical_utility_wire_sparking_and_catching_fire_within_the_branches_of_a_Pin_Oak_during_a_storm_along_Terrace_Boulevard_in_the_Parkway_Village_section_of_Ewing_Township,_Mercer_County,_New_Jersey.webm) (recortado a 7 s y convertido a MP4) | Famartin | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) |
| `videos/02_descartado_sin_arboles.mp4` | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:REN_overhead_power_line_maintenance_PT_2018_E.webm) (recortado y convertido a MP4) | Fernando Moital | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) |
| `fotos/01_despues_despejado.jpg` y `fotos/02_inadecuada_oscura.jpg` (versión oscurecida) | [Flickr: "Slingshots for Goliath"](https://www.flickr.com/photos/84652765@N00/483123711) | bdunnette | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0) |
| `fotos/03_inadecuada_captura_pantalla.png` | Captura de la home de GuardaRed | Equipo GuardaRed | — |

Las fotos de los tickets de ejemplo en `supabase/seed/assets/` (`rama_critico.jpg`, `rama_bajo.jpg`) son imágenes generadas con IA. La foto del después del ticket #3 es ["split ginkgo"](https://www.flickr.com/photos/50457550@N00/3629494246) de Genista (CC BY-SA 2.0). Si se muestran en la presentación, menciona estos créditos en la última lámina.
