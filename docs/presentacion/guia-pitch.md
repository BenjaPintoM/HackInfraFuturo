# Guía del pitch · GuardaRed

Fase 1: un juez pasa por la mesa y hay **3 minutos** para tres cosas: (1) el pitch con una presentación de apoyo con link público, (2) el flujo principal de principio a fin y (3) por qué es técnicamente complejo. Los 3 mejores de cada track repiten lo mismo en el escenario.

Entrega: **domingo 6 de diciembre, 13:00 (Chile).**

---

## 1. La idea en una frase

> **GuardaRed convierte el WhatsApp de cualquier vecino en un sensor de la red eléctrica: la IA detecta la rama sobre el cable, el pronóstico dice si va a cortar la luz, un agente de voz despacha a la cuadrilla y una foto prueba que se podó.**

Versión de 10 segundos, para abrir: *"En agosto de 2024 cayeron más de 2.000 árboles sobre la red de Santiago y un millón de clientes quedó sin luz. Esas ramas estaban a la vista días antes."*

## 2. Mensajes que el juez tiene que llevarse

1. **El problema es real, caro y reciente** (impacto, 35 %).
2. **Es preventivo, no reactivo:** el riesgo se multiplica con el pronóstico de viento y lluvia a 72 h (creatividad, 25 %).
3. **Funciona de verdad, en producción, con WhatsApp, IA y voz reales** (funcionalidad, 25 %).
4. **Es un sistema, no un prompt:** visión, clima, fórmula auditable, máquina de estados, tiempo real, RLS, agente de voz con *tools* y verificación del cierre (complejidad, 15 %).

Todo lo que no empuje uno de estos cuatro mensajes **se queda fuera del pitch**: gamificación, ranking, QR, perfiles, filtros de imágenes. Si el juez pregunta, se muestran.

## 3. Presentación de apoyo (link público)

Google Slides con link público, 5 láminas. Poca letra: el protagonista es la demo.

| # | Lámina | Contenido |
|---|---|---|
| 1 | **Portada** | "GuardaRed" + la frase. Foto de una rama sobre un cable. URL `guardared.vercel.app`. |
| 2 | **El problema** | "1 de agosto de 2024: más de 2.000 árboles sobre la red · ~1 millón de clientes sin luz." Debajo: "Árboles: 2ª causa de cortes en Chile (15 %)". Fuentes en letra chica (ver §9). |
| 3 | **La cadena rota → la cadena completa** | Una fila de 6 íconos: Vecino (WhatsApp) → IA + clima → Mapa municipal → Voz a la cuadrilla → Foto del después → Oficio. "Sin apps. Sin contraseñas. Sin papel." |
| 4 | **Por qué no es trivial** | El diagrama de arquitectura del README y tres cifras: 407 pruebas · 47 PRs · en producción en Cloud Run + Vercel. La fórmula `visual × viento × lluvia` en grande. |
| 5 | **Impacto y siguiente paso** | Quién gana: el vecino (luz), el municipio (prioriza con datos y evidencia), la pyme de poda (cobra con respaldo), la distribuidora (cumple con la SEC). Siguiente paso: piloto con una comuna antes de la temporada de temporales. Créditos de fotos y videos. |

Lámina opcional de respaldo (no se presenta, sirve para preguntas): el flujo de trabajo del equipo ([`flujos.md` §3](flujos.md#3-flujo-del-equipo)).

## 4. Guion de 3 minutos

Dos personas: **A** habla, **B** maneja el teléfono del vecino y el computador. Una tercera (o el propio juez) hace de jefe de cuadrilla en la llamada.

| Tiempo | Pantalla | Quién | Qué se dice / hace |
|---|---|---|---|
| **0:00** | Lámina 2 | B | **Envía el video por WhatsApp** y la ubicación (ver §5). La IA trabaja mientras A habla. |
| 0:00–0:20 | Lámina 2 | A | "El 1 de agosto de 2024 cayeron más de 2.000 árboles sobre la red de Santiago y cerca de un millón de clientes quedó sin luz. Los árboles son la segunda causa de cortes en Chile. Y casi siempre la rama estaba a la vista días antes." |
| 0:20–0:45 | Lámina 3 | A | "Lo que falla es la cadena: el vecino no sabe a quién avisar, el municipio no sabe si le toca a él o a la eléctrica, y la cuadrilla trabaja con papel. GuardaRed une esa cadena con agentes de IA, sin apps ni contraseñas. Lo están viendo en vivo: hace 40 segundos mi compañero mandó un video por WhatsApp." |
| 0:45–1:00 | Panel municipal | A | "Ese punto rojo acaba de aparecer, sin recargar. La IA vio contacto directo con una línea de media tensión. Pero el riesgo no lo decide el modelo: es una fórmula. Visual 0,85 por el viento pronosticado a 72 horas: crítico." *(señala el medidor "Cómo se calculó el riesgo")* |
| 1:00–1:45 | Panel municipal | A + jefe | "La municipalidad aprueba con un clic…" *(Aprobar despacho)* "…y un agente de voz llama al jefe de cuadrilla." *(Llamar a cuadrilla)* El agente lee la orden; el jefe responde **"Sí, acepto la orden"**. "Aceptó: el ticket pasó a despachado y la cuadrilla ya tiene la ruta en su WhatsApp." |
| 1:45–2:15 | `/ticket/3` | A | "La poda tarda horas, así que les muestro un caso real que ya cerramos. La cuadrilla sube la foto del después y la IA la compara con la del antes." *(arrastra el comparador; sin `dev` en producción se ven las dos fotos lado a lado)* "Solo con evidencia se cierra el ticket, se genera este oficio en PDF y se le avisa al vecino." |
| 2:15–2:45 | Lámina 4 | A | "¿Por qué no es trivial? Es un sistema distribuido: webhook de WhatsApp, extracción de fotogramas con OpenCV, Gemini con salida estructurada y validada, pronóstico a 72 horas, una máquina de estados compartida entre Python y TypeScript, mapa en tiempo real con seguridad por comuna y empresa, y un agente de voz que actúa sobre la base de datos. 407 pruebas, en producción en Cloud Run y Vercel." |
| 2:45–3:00 | Lámina 5 | A | "Antes del próximo temporal, cada comuna puede saber qué ramas van a cortar la luz y cuáles ya podó. GuardaRed: la luz se cuida antes de que se corte." |

Si la demo en vivo falla en cualquier punto: "Les muestro la grabación" y se pasa al video de respaldo **sin explicar el error**.

Si sobra tiempo o el juez pregunta por la prevención: abre el **simulador de temporal** con "Temporal Ago-2024" y muestra cuántos puntos pasan a crítico y cuáles ya están protegidos por una poda previa. Solo si `dev` ya está en producción (ver §6).

## 5. Demo paso a paso

**Para el equipo: la hoja de una página es [`demo/CHECKLIST.md`](../../demo/CHECKLIST.md).** El detalle operativo (cuentas, URLs, qué hacer si falla, limpieza) está en [`demo/README.md`](../../demo/README.md). Resumen para el día:

**Antes del juez (cada vez):**

1. Panel municipal abierto en el computador con la cuenta `muni`, con el sonido y el micrófono probados.
2. Teléfono del vecino con el chat del bot abierto y `demo/videos/01_critico_rama_en_tendido.mp4` en la galería.
3. Pestaña con `https://guardared.vercel.app/ticket/3` (caso cerrado, con comparador y oficio).
4. Presentación abierta en la lámina 2.
5. Ticket de la vuelta anterior: ya no molesta, el nuevo aparece arriba. Limpia con el SQL de `demo/README.md` §7 cada 3–4 jueces.

**Durante:**

1. B envía el video **como video** y luego escribe `Los Arrayanes 1500, Las Condes` (con `DEMO=1`).
2. Cuando aparece el punto rojo: clic en la alerta "El ticket #N es crítico…" → **Aprobar despacho** → **Llamar a cuadrilla (Voz IA)**.
3. El jefe dice "Sí, acepto la orden". Muestra el estado `despachado`.
4. Cambia a la pestaña del ticket #3: comparador, "Descargar oficio (PDF)".

**Sobre la llamada:** en la demo, el agente de ElevenLabs corre en el navegador (sesión WebSocket) para no depender de la telefonía de la sala. La llamada saliente por teléfono también está implementada (`services/elevenlabs.py`). Si el juez pregunta, se dice tal cual.

**Sobre `DEMO=1`:** reproduce respuestas reales de Gemini y del clima ya grabadas, para que el riesgo salga crítico sin depender del viento de hoy. El pipeline es el mismo. Si el juez pregunta, se explica; no se esconde.

## 6. Checklist: listo antes de las 13:00

| Hora | Tarea | Responsable | Hecho |
|---|---|---|---|
| Ya | Decidir si `dev` pasa a producción: trae el simulador, el comparador antes/después, el QR y las correcciones de las auditorías. Si sí: PR `dev` → `main`, esperar el deploy de Vercel y probar el panel y `/ticket/3` en producción. Si no hay tiempo para probarlo, **no se muestra** y el guion usa las dos fotos lado a lado. | Sebastián | [ ] |
| Ya | Presentación de 5 láminas en Google Slides con **link público** (lo exige la entrega). | María | [ ] |
| Ya | Grabación de pantalla de respaldo del flujo completo, 2–3 min (issue #24). | María | [ ] |
| 11:30 | `DEMO=1` y `--min-instances=1` en Cloud Run (comandos en `demo/README.md` §4). | Sebastián | [ ] |
| 11:30 | Teléfonos del vecino y del jefe en la lista "Para" de Meta y con "hola" enviado al bot (ventana de 24 h). | Benjamín | [ ] |
| 11:45 | Ensayo 1 con cronómetro. Limpiar datos después. | Todos | [ ] |
| 12:00 | Ensayo 2 y 3. Cada uno debe terminar en ≤ 3:00. | Todos | [ ] |
| 12:30 | Entrega en la plataforma: repo, link de la presentación, link de la app. | Sebastián | [ ] |
| 12:45 | Sesiones abiertas, sonido, batería, hotspot de respaldo. | Todos | [ ] |
| Al terminar | Volver `DEMO=0` y `--min-instances=0`. | Sebastián | [ ] |

## 7. Preguntas probables y respuestas cortas

| Pregunta | Respuesta |
|---|---|
| ¿Qué pasa si el modelo se equivoca? | El modelo solo describe; el índice lo calcula una fórmula y una persona aprueba cada despacho. El cierre exige una foto verificada. |
| ¿Por qué no lo hace la distribuidora con satélites o LiDAR? | Eso cubre kilómetros de red con frecuencia baja. GuardaRed suma miles de ojos en la calle, cada día, y conecta al municipio y a la pyme de poda, que hoy trabajan con papel. Son complementarios. |
| ¿Quién paga? | La municipalidad, por licencia anual, o la distribuidora, que tiene la obligación legal de mantener la red despejada y hoy paga multas y despachos de emergencia. La pyme de poda gana porque cobra con respaldo. |
| ¿Y los reportes falsos o el spam? | Filtro previo de calidad y de escena, límite diario por número, co-reportes cercanos que no suman doble, y aprobación humana antes de despachar. |
| ¿Privacidad del vecino? | El teléfono nunca se muestra; la página pública solo tiene el estado y la ubicación. RLS aísla datos por comuna y empresa. |
| ¿La llamada es real? | El agente de voz es real (ElevenLabs) y actúa sobre la base de datos con una *tool*. En la demo corre en el navegador; la llamada telefónica saliente está implementada. |
| ¿Funciona con otros videos? | Sí, el pipeline es el mismo. La demo usa `DEMO=1` para no depender del clima del día. |
| ¿Cuánto cuesta por reporte? | Una llamada a Gemini con 3 imágenes y una consulta gratuita a Open-Meteo. Centavos de dólar. |

## 8. Evaluación honesta contra la rúbrica

Nota estimada por criterio, de 0 a 10. Es nuestra lectura, no la del jurado.

| Criterio | Peso | Nota | Ponderado |
|---|---|---|---|
| Impacto | 35 % | 7 | 2,45 |
| Creatividad | 25 % | 6,5 | 1,63 |
| Funcionalidad | 25 % | 8 (si la demo sale) · 5 (si falla sin respaldo) | 2,00 |
| Complejidad técnica | 15 % | 8,5 | 1,28 |
| **Total** | | | **≈ 7,4 / 10** |

Estamos para pelear un puesto entre los 3 del track, **si la demo sale limpia y el impacto se cuenta bien**. Hoy el riesgo no está en el código: está en el pitch.

### Impacto (35 %): 7

**A favor:** el problema es real, reciente y se puede medir. El temporal de agosto de 2024 es un recuerdo compartido y el dato de los 2.000 árboles es de la propia Enel. Beneficia a cuatro actores a la vez.

**En contra:**
- **No hay validación con nadie real.** Ni una municipalidad, ni una pyme de poda, ni una distribuidora. Es la debilidad más grande en el criterio que más pesa. Si alguien del equipo conoce a un funcionario de Aseo y Ornato o a un contratista, una cita de una línea en la lámina 5 vale más que cualquier feature.
- **No sabemos cuánto corte evitaríamos.** Quitamos la estimación de "hogares protegidos" porque era inventada. Mejor decir "cada rama crítica podada antes del temporal es un corte que no ocurre" que inventar un número.
- **"¿Quién paga?" no está en el producto.** Hay que tener la respuesta lista (ver §7).
- El README antiguo usaba "15 % nacional" y "de 13,5 a 27,6 horas" sin fuente. El primero tiene fuente (CNN Chile y Unholster); **el segundo no lo encontramos: no lo usen**.

### Creatividad (25 %): 6,5

**A favor:** la combinación sí es nueva: el riesgo ponderado por el pronóstico, el despacho por voz con un agente que actúa sobre la base de datos y el cierre verificado con un oficio legal. Cierra el ciclo completo, no solo el reporte.

**En contra:** los "reporta un problema por la app" existen (apps municipales de denuncias, FixMyStreet) y las distribuidoras ya hacen gestión de vegetación con imágenes satelitales y LiDAR. Si el juez nos ve como "otra app de denuncias con IA", bajamos a 5. **La diferencia hay que decirla en voz alta:** preventivo con el clima, de punta a punta, y con evidencia de cierre.

### Funcionalidad (25 %): 8 si sale, 5 si no

**A favor:** está en producción, con WhatsApp real, Gemini real, voz real, mapa en tiempo real, PDF real, 407 pruebas y CI. Pocos equipos llegan con el flujo completo funcionando.

**En contra:**
- **El número de WhatsApp es de prueba:** el juez no puede mandar un video desde su teléfono. No lo ofrezcan.
- **`DEMO=1`** puede parecer trampa si se descubre sin explicarlo. Explíquenlo ustedes primero si preguntan por el clima.
- **La llamada corre en el navegador,** no por teléfono. Dicho con naturalidad está bien; descubierto, resta.
- **Hay muchas piezas en vivo** (Meta, Gemini, Cloud Run, ElevenLabs, micrófono, wifi). Sin una grabación de respaldo, cualquier falla baja este criterio a la mitad. **La grabación (#24) no es opcional.**
- `dev` tiene el simulador y las correcciones del panel, pero **no está en producción**. Un merge a última hora sin probar es un riesgo; si no se prueba, no se muestra.

### Complejidad técnica (15 %): 8,5

**A favor:** es un sistema real y no una capa sobre una API: ingesta asíncrona con reportes en dos mensajes, visión con salida validada por un contrato, fórmula determinista, máquina de estados compartida entre dos lenguajes, RLS por comuna y empresa, Realtime, agente de voz con *tool calling*, verificación antes/después y generación de PDF. Pesa poco (15 %), así que no gasten más de 30 segundos aquí.

**En contra:** si el juez pregunta "¿qué entrenaron?", la respuesta es "nada": usamos Gemini. Respóndanlo con orgullo: la complejidad está en la orquestación y en no dejar que el modelo decida lo crítico.

### Lo que más sube la nota en las 3 horas que quedan

1. **Ensayar 3 veces con cronómetro.** Un pitch de 3:30 pierde puntos en todo.
2. **Grabación de respaldo.**
3. **Una cita o un dato de validación real** en la lámina 5, si existe.
4. **Cortar features del pitch,** no agregarlas. Cero código nuevo después de las 12:00.

## 9. Fuentes para las láminas

- Temporal del 1–2 de agosto de 2024, clientes sin luz según la SEC: [The Clinic, balance del temporal](https://www.theclinic.cl/2024/08/02/el-balance-del-temporal-de-viento-y-lluvia-en-la-rm/).
- Más de 2.000 árboles sobre la red: [Declaración de Enel Chile, 7 de agosto de 2024](https://enel.cl/content/dam/enel-cl/prensa/comunicados_de_prensa/2024/20240807-Declaracion-Enel-Chile.pdf).
- Árboles como 2ª causa de cortes (15 %) y 318.974 interrupciones desde 2010: [CNN Chile y Unholster](https://www.cnnchile.com/pais/a-pesar-de-las-grandes-alzas-la-principal-razon-de-los-cortes-de-luz-en-chile-son-los-fallos-en-trabajos-de-las-mismas-empresas-electricas/).
- Créditos de videos y fotos de la demo: [`demo/README.md` §8](../../demo/README.md#8-créditos-de-los-archivos).
