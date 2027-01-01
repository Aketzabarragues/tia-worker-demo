"""D7: fidelidad de mensajes. Negocio = literal exacto; SDK = solo por marca."""
import ast
import sys
from pathlib import Path

import pytest

from demo_app import protocolo as p
from demo_app.cliente import Cliente
from demo_app.tia_ops_worker import (
    TRADUCCIONES_SDK,
    OperacionError,
    leer_constantes,
    mensaje_operador,
)
from demo_app.tia_ops_worker.funciones import _enviar

PYTHON_DIR = Path(__file__).resolve().parents[1]


class _ClienteFalso:
    """Devuelve una respuesta de error fija, sin tocar TIA."""

    def __init__(self, tipo: str, mensaje: str):
        self._respuesta = p.respuesta_error(1, tipo, mensaje)

    def enviar(self, op: str, args=None):
        return self._respuesta


@pytest.fixture
def cliente():
    with Cliente(
        [sys.executable, "-m", "demo_app.fake_worker"],
        cwd=str(PYTHON_DIR), timeout_default=10,
    ) as c:
        assert c.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        yield c


def test_error_de_negocio_llega_exacto_sin_prefijo(cliente):
    with pytest.raises(OperacionError) as exc:
        leer_constantes(cliente, "PLC_1", "Inexistente")
    assert str(exc.value) == "Tabla 'Inexistente' no encontrada en el PLC."
    assert "Exception:" not in str(exc.value)


def test_marca_sdk_se_traduce():
    with pytest.raises(OperacionError) as exc:
        _enviar(_ClienteFalso(p.ERROR_INTERNO,
                              "no matching TIA Portal version (V21)"),
                p.PING)
    assert str(exc.value) == TRADUCCIONES_SDK[0][1]
    assert "no matching" not in str(exc.value)


def test_sin_marca_y_sin_negocio_queda_literal():
    with pytest.raises(OperacionError) as exc:
        _enviar(_ClienteFalso(p.ERROR_INTERNO, "fallo interno de Openness"),
                p.PING)
    assert str(exc.value) == "fallo interno de Openness"
    assert "Exception:" not in str(exc.value)


def test_mensaje_operador_sin_marca_no_anade_prefijo():
    assert mensaje_operador(Exception("otra cosa")) == "otra cosa"


def test_traducciones_sdk_identicas_a_la_app():
    ruta = (Path(__file__).resolve().parents[2].parent
            / "zc-automation-suite" / "backend" / "zc_suite" / "nucleo"
            / "tia" / "servicio.py")
    if not ruta.is_file():
        pytest.skip("app de referencia no disponible")
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if (isinstance(nodo, ast.AnnAssign)
                and isinstance(nodo.target, ast.Name)
                and nodo.target.id == "TRADUCCIONES_SDK"):
            esperado = ast.literal_eval(nodo.value)
            break
    else:  # pragma: no cover - la app siempre define la tabla
        pytest.fail("TRADUCCIONES_SDK no encontrada en la app")
    assert tuple(esperado) == TRADUCCIONES_SDK
