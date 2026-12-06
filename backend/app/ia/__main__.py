"""Prueba el pipeline con un video local, sin Supabase (lee las API keys del .env).

Con DEMO=1 graba en backend/demo_cache/ las respuestas reales para reproducirlas en la demo.

    cd backend
    python -m app.ia ruta/al/video.mp4 -38.7359 -72.5904 [--guardar-fotos carpeta/]
"""

import argparse
import json
from pathlib import Path

from app.ia.frames import mejores_fotogramas
from app.ia.pipeline import analizar_video, campos_ticket
from app.ia.riesgo import explicar_riesgo


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path)
    p.add_argument("lat", type=float)
    p.add_argument("lng", type=float)
    p.add_argument("--guardar-fotos", type=Path, help="carpeta donde dejar los 3 fotogramas elegidos")
    a = p.parse_args()

    fotogramas = mejores_fotogramas(a.video)
    if a.guardar_fotos:
        a.guardar_fotos.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(fotogramas):
            (a.guardar_fotos / f"{i}_s{f.segundo:g}_nitidez{f.nitidez:.0f}.jpg").write_bytes(f.jpeg)

    r = analizar_video(a.video, a.lat, a.lng, fotogramas=fotogramas)
    salida = campos_ticket(r, foto_antes_url=None)
    salida["motivo"] = r.motivo
    if r.riesgo_detalle and r.clima:
        salida["explicacion"] = explicar_riesgo(r.riesgo_detalle, r.clima, r.analisis)
    print(json.dumps(salida, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
