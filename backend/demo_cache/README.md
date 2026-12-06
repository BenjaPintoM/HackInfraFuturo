# Caché del modo demo (#22)

Con `DEMO=1`, el backend graba aquí las respuestas reales de la IA y de Open-Meteo, y las reproduce cuando vuelve a recibir la misma entrada:

| Carpeta | Clave del archivo | Contenido |
|---|---|---|
| `vision/` | hash de los 3 fotogramas elegidos del video | `AnalisisVision` |
| `clima/` | coordenadas con 3 decimales (≈100 m) | `Clima` (al reproducir, las horas se trasladan al momento actual) |
| `verificacion/` | hash de las fotos del después y del antes | `VerificacionDespeje` |

`_default.json` es el escenario de respaldo de cada carpeta, y solo se usa si el servicio real falla y no hay grabación:

- `vision/_default.json`: rama de follaje denso en contacto con una línea de media tensión.
- `clima/_default.json`: pronóstico real de Open-Meteo para Las Condes capturado el 06-12-2026 (ráfagas de 33,1 km/h, factor ×1,2).
- `verificacion/_default.json`: tramo despejado (confianza 0,9).

Con esos respaldos el índice queda en 0,9 × 1,2 × 1,0 = **1,08 → crítico**.

Para grabar el video de la demo antes de presentar:

```bash
cd backend
DEMO=1 python -m app.ia ruta/al/video_demo.mp4 -33.40569 -70.51015
```

o enviarlo una vez por WhatsApp con el backend corriendo en `DEMO=1`. Para regrabar algo, borra su archivo.

## Videos reales validados y cacheados (#22)

Calibrado y verificado contra Gemini Vision + Open-Meteo (Las Condes `-33.406, -70.510`) con dos videos reales de Wikimedia Commons (transcodificados a MP4 720p H.264), luego reproducidos sin red (`DEMO=1 GEMINI_API_KEY=invalid` en < 0,9 s):

| Caso | Archivo en caché | Resultado real del pipeline |
|---|---|---|
| Crítico garantizado (ramas en contacto y arco eléctrico en tendido de media tensión) | `vision/8fda89d599110e81.json` + `clima/-33.406_-70.510.json` | `estado: analizado`, `riesgo: critico` (índice **1,02** = 0,85 × 1,2 × 1,0), confianza **0,95**, `jurisdiccion: electrica` |
| Escena inválida / filtro antiruido (solo cables de alta tensión y cielo, sin árboles) | `vision/edfc8ae69493f40d.json` | `estado: descartado`, `escena_valida: false` ("No se observa vegetacion en los fotogramas, solo cables de alta tension y cielo.") |
