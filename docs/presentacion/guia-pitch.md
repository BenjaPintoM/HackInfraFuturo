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

**[GuardaRed · Pitch Hack Infra Futuro 2026](https://docs.google.com/presentation/d/1BFyYGuAZBaPHd8qOiXOw-WItal3dLzcinJStOYVKkoY/edit?usp=drivesdk)** en Google Slides, con link público. 5 láminas más un anexo. Cada lámina trae notas del orador.

| # | Lámina | Qué tiene | Para qué sirve en el pitch |
|---|---|---|---|
| 1 | **Portada** | Foto de la rama con chispas sobre el cable. "La rama que corta la luz estaba a la vista antes del temporal." Y la URL. | La gran idea en una frase. 5 segundos. |
| 2 | **El problema** | **30.211** clientes sin luz en la RM (SEC), barras por comuna, y abajo el contexto: 15 % de los cortes, >2.000 árboles y ~1 millón de clientes en agosto de 2024. | Un número que se recuerda. Cubre el análisis de la IA. |
| 3 | **Hoy vs. con GuardaRed** | Arriba, un cable cortado en 4 eslabones. Abajo, un cable continuo con los 6 pasos. | El contraste entre lo que pasa hoy y lo que puede ser. Puente a la demo. |
| 4 | **Por qué no es trivial** | `riesgo = visual × viento × lluvia`, el pipeline, 407 pruebas · 47 PRs · en producción, y la captura real del ticket #3. | Complejidad técnica (15 %). |
| 5 | **Cierre** | "Próximo temporal: la rama ya estaba podada." Quién gana, el pedido del piloto y un **QR** a la app. | Lo que el juez se lleva. Queda en pantalla durante las preguntas. |
| 6 | **Anexo** | Cómo trabajamos: issue → PR → CI → deploy → auditoría. | Solo si preguntan. No se presenta. |

**Cómo manejar las pantallas.** Usen dos ventanas de Chrome, no pestañas:

- **Ventana 1:** la presentación en modo **Presentar**, a pantalla completa.
- **Ventana 2:** con dos pestañas, `/dashboard` y `https://guardared.vercel.app/ticket/3`.

Para cambiar entre ventanas, `Alt+Tab` en Windows y Linux, o `Cmd` + la tecla del acento grave (\`) en Mac. Así no se sale del modo presentación y la lámina queda donde la dejaron. Ensáyenlo: el salto tiene que tomar menos de un segundo.

## 4. Guion de 3 minutos, con la demo integrada

**La idea:** la demo no va después del pitch, va adentro. B manda el video en el segundo 0, y las láminas 1 a 3 llenan exactamente el tiempo que tarda la IA (20 a 40 s). Cuando A termina la lámina 3, el punto ya está en el mapa.

**Roles:** A habla y maneja el computador. B es el vecino y manda el video. C es el jefe de cuadrilla y contesta la llamada. Si no hay C, lo hace B.

### 0:00 – 0:05 · Lámina 1 (portada)

*B, en silencio, manda el video por WhatsApp y escribe la dirección (§5).*

> **A:** "Somos GuardaRed. Nuestra idea en una frase: la rama que corta la luz estaba a la vista antes del temporal."

*A pasa a la lámina 2.*

### 0:05 – 0:25 · Lámina 2 (el problema)

> **A:** "En el último reporte de la SEC por viento, 30.211 clientes quedaron sin luz en la Región Metropolitana; 13 mil solo en Puente Alto. Y no es un caso aislado: los árboles son la segunda causa de cortes de luz en Chile. En agosto de 2024 cayeron más de 2.000 sobre la red y un millón de clientes quedó a oscuras."

### 0:25 – 0:45 · Lámina 3 (hoy vs. con GuardaRed)

> **A** *(señala la fila de arriba)*: "Hoy el problema no es podar, es avisar. El vecino no sabe a quién llamar, el municipio no sabe si le toca a él o a la eléctrica, la orden llega por teléfono y el cierre no queda respaldado."
>
> *(señala la fila de abajo)* "GuardaRed une esa cadena con agentes de IA, sin apps ni contraseñas. Y no se los voy a contar: hace treinta segundos mi compañero mandó un video por WhatsApp."

*A cambia a la ventana 2, pestaña `/dashboard`.*

### 0:45 – 1:00 · Demo: el punto aparece

> **A:** "Ese punto rojo acaba de llegar, sin recargar. La IA vio la rama tocando una línea de media tensión."

*Clic en la alerta "El ticket #N es crítico…". Señala "Cómo se calculó el riesgo".*

> **A:** "Pero el riesgo no lo inventa el modelo. Lo calcula una fórmula: lo que vio la IA, multiplicado por el viento y la lluvia de las próximas 72 horas. Crítico."

> Si en 60 s no aparece: "Les muestro uno que entró hace un rato." Abre el ticket #5 y sigue igual.

### 1:00 – 1:40 · Demo: despacho por voz

> **A:** "La municipalidad aprueba con un clic…" *(**Aprobar despacho**)* "…y un agente de voz llama al jefe de cuadrilla." *(**Llamar a cuadrilla (Voz IA)**)*

*El agente lee la orden. C responde:* **"Sí, acepto la orden."**

> **A:** "Aceptó. El ticket pasó a despachado y la cuadrilla ya tiene la ruta en su WhatsApp." *(C levanta el teléfono con el mensaje.)*

> Si la llamada no se oye: C aprieta **"Aceptar orden"** en `/cuadrilla`. A dice: "También puede aceptarla desde su teléfono" y sigue.

### 1:40 – 2:10 · Demo: el cierre con evidencia

*A cambia a la pestaña `/ticket/3`.*

> **A:** "Podar toma horas, así que les muestro un caso que ya cerramos. La cuadrilla sube la foto del después y la IA la compara con la del antes." *(arrastra el comparador)* "Sin evidencia no se cierra. Con ella, se genera este oficio" *(abre "Descargar oficio (PDF)")* "y el vecino recibe el aviso."

*A vuelve a la ventana 1 y pasa a la lámina 4.*

### 2:10 – 2:40 · Lámina 4 (complejidad)

> **A:** "Lo que acaban de ver no es un prompt, es un sistema. El modelo solo describe la escena en un JSON validado; el riesgo lo decide esta fórmula, así que un funcionario puede auditarlo. Detrás hay extracción de fotogramas, pronóstico a 72 horas, un mapa en tiempo real con permisos por comuna y empresa, y un agente de voz que escribe en la base de datos. 407 pruebas, y todo en producción: lo que ven a la derecha es el ticket real."

### 2:40 – 3:00 · Lámina 5 (cierre)

> **A:** "Así se ve el próximo temporal: la rama ya estaba podada. Buscamos una comuna para un piloto antes de la temporada de temporales. El QR los lleva a la app. Gracias."

*Se queda la lámina 5 en pantalla para las preguntas.*

### Reglas para que salga en 3:00

- **El reloj manda.** Si a los 2:30 siguen en la demo, salten directo a la lámina 5. Mejor terminar a tiempo que mostrar todo.
- **Nunca expliquen un error.** Usen el plan B de cada paso y sigan hablando.
- **No lean las láminas.** Tienen poca letra a propósito: el guion de arriba va de memoria, y las notas del orador sirven de apoyo.
- **Si sobra tiempo** o el juez pregunta por la prevención, abran **"Simular frente 72 h"** en el mapa: muestra qué puntos pasan a crítico con el temporal y cuáles ya están protegidos por una poda.
- **Fecha del reporte de la SEC:** el guion dice "el último reporte". Si confirman que es de hoy, digan "esta mañana": pega más fuerte.

## 5. Demo paso a paso

**Para el equipo: la hoja de una página es [`demo/CHECKLIST.md`](../../demo/CHECKLIST.md).** El detalle operativo (cuentas, URLs, qué hacer si falla, limpieza) está en [`demo/README.md`](../../demo/README.md). Resumen para el día:

**Antes del juez (cada vez):**

1. Panel municipal abierto en el computador con la cuenta `muni`, con el sonido y el micrófono probados.
2. Teléfono del vecino con el chat del bot abierto y `demo/videos/01_critico_rama_en_tendido.mp4` en la galería.
3. Pestaña con `https://guardared.vercel.app/ticket/3` (caso cerrado, con comparador y oficio).
4. Presentación en modo Presentar, en la lámina 1 (ventana 1).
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
| Ya | Presentación en Google Slides con **link público** (lo exige la entrega): lista, link en §3. | María | [x] |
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
