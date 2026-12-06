"""Re-exporta el contrato compartido para usarlo como `from app.contrato import ...`.

Fuente única: contracts/python/contrato.py (no copiar ni editar aquí).
"""

import sys
from pathlib import Path

_RUTA = Path(__file__).resolve().parents[2] / "contracts" / "python"
if str(_RUTA) not in sys.path:
    sys.path.insert(0, str(_RUTA))

from contrato import *  # noqa: E402,F401,F403
from contrato import TRANSICIONES, TransicionInvalida, puede_transicionar, validar_transicion  # noqa: E402,F401
