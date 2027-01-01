"""D1/D2/D6: cancelacion real durante lotes, normalizacion y progreso por id."""
import sys
import threading
import time
from pathlib import Path

import pytest

from demo_app import protocolo as p
from demo_app.cliente import Cliente
from demo_app.tia_ops_worker import (
    CanceladoError,
    aplicar_cambios,
    cambiar_propiedad,
    cancelar,
    leer_bloques,
    transaccion,
)

PYTHON_DIR = Path(__file__).resolve().parents[1]


def _cliente():
    return Cliente(
        [sys.executable, "-m", "demo_app.fake_worker",
         "--permitir-escritura", "--permitir-crear"],
        cwd=str(PYTHON_DIR), timeout_default=10)


@pytest.fixture
def cliente():
    with _cliente() as c:
        assert c.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        yield c


def test_cancelar_durante_lote_detiene_y_tipo_cancelado(cliente):
    eventos = []
    cliente.poner_callback_progreso(lambda e: eventos.append(e))
    resultado = {}

    def lote():
        resultado["r"] = cliente.enviar(
            p.LEER_BLOQUES, {"plc": "PLC_1", "nombres": ["FB1"] * 30})

    hilo = threading.Thread(target=lote)
    hilo.start()
    time.sleep(0.15)
    assert cliente.cancelar().ok is True
    hilo.join(timeout=10)
    assert not hilo.is_alive()
    assert resultado["r"].ok is False
    assert resultado["r"].error.tipo == p.CANCELADO
    # Se detuvo entre elementos: menos eventos que el total pedido.
    assert 0 < len(eventos) < 30
    assert all(e["total"] == 30 for e in eventos)


def test_cancelar_con_transaccion_hace_rollback(cliente):
    captura = {}

    def lote():
        try:
            with transaccion(cliente, "lote"):
                aplicar_cambios(cliente, "PLC_1", "FB1",
                                {"Number": 9, "Name": "FB9"})
        except BaseException as exc:  # noqa: BLE001 - se relanza abajo
            captura["exc"] = exc

    hilo = threading.Thread(target=lote)
    hilo.start()
    time.sleep(0.15)
    assert cancelar(cliente) is True
    hilo.join(timeout=10)
    assert not hilo.is_alive()
    assert isinstance(captura.get("exc"), CanceladoError)
    # Rollback ejecutado: se puede iniciar otra transaccion sin
    # 'transaccion_ya_activa'.
    assert cliente.enviar(p.TRANSACCION_INICIAR, {"texto": "despues"}).ok is True


def test_aplicar_cambios_normaliza_valor_y_total_progreso(cliente):
    eventos = []
    cliente.poner_callback_progreso(lambda e: eventos.append(e))
    with transaccion(cliente, "norm"):
        resultado = aplicar_cambios(
            cliente, "PLC_1", "FB1", {"Name": " FB9 ", "Number": 9})
    assert resultado["cambios"] == [
        {"propiedad": "Number", "valor": 9},
        {"propiedad": "Name", "valor": "FB9"},
    ]
    assert all(e["total"] == 2 for e in eventos)
    assert eventos[-1]["actual"] == 2
    # Un solo cambio: total real 1, no el literal 2.
    eventos.clear()
    with transaccion(cliente, "norm1"):
        aplicar_cambios(cliente, "PLC_1", "FB9", {"Number": 10})
    assert eventos and all(e["total"] == 1 for e in eventos)


def test_cambiar_propiedad_devuelve_valor_normalizado(cliente):
    with transaccion(cliente, "norm"):
        resultado = cambiar_propiedad(cliente, "PLC_1", "FB1", "Name", " FB9 ")
    assert resultado["valor"] == "FB9"


def test_progreso_con_id_de_la_peticion_en_curso(cliente):
    # El protocolo serializa peticiones (excepto 'cancelar'): la segunda
    # concurrente recibe 'ocupado' y los eventos de progreso llevan el
    # id de la peticion en curso, no el de la rechazada.
    eventos = []
    cliente.poner_callback_progreso(lambda e: eventos.append(e))
    hilo = threading.Thread(
        target=lambda: leer_bloques(cliente, "PLC_1", ["FB1"] * 10))
    hilo.start()
    while not cliente.ocupado():
        time.sleep(0.01)
    segunda = cliente.enviar(p.PING)
    assert segunda.ok is False and segunda.error.tipo == p.OCUPADO
    hilo.join(timeout=10)
    assert eventos
    assert len({e["id"] for e in eventos}) == 1
    assert all(e["total"] == 10 for e in eventos)
