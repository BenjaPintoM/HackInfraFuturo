import pytest

from app.ia import prefiltro


@pytest.fixture(autouse=True)
def _sin_filtro_de_contenido(request, monkeypatch):
    """El filtro de contenido llama al modelo de visión: fuera de sus pruebas, aprueba todo."""
    if request.module.__name__.endswith("test_prefiltro"):
        return
    monkeypatch.setattr(prefiltro, "revisar_contenido", lambda *a, **k: None)
