"""Tests del cliente contra el worker falso: errores, timeout, muerte y cierre."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

from demo_app import protocolo as p
from demo_app.cliente import Cliente

PYTHON_DIR = Path(__file__).resolve().parents[1]


def comando_falso(*extras: str) -> list[str]:
    return [sys.executable, "-m", "demo_app.fake_worker", *extras]


def cliente_falso(*extras: str, **kwargs) -> Cliente:
    kwargs.setdefault("timeout_default", 10)
    return Cliente(comando_falso(*extras), cwd=str(PYTHON_DIR), **kwargs)


@pytest.fixture
def cliente():
    c = cliente_falso()
    c.iniciar()
    yield c
    c.cerrar()


def test_ping_ok(cliente):
    respuesta = cliente.enviar(p.PING)
    assert respuesta.ok is True
    assert respuesta.id is not None
    assert str(respuesta.data["version"]).startswith("fake")
    assert isinstance(respuesta.data["pid"], int)


def test_error_del_worker_se_propaga(cliente):
    respuesta = cliente.enviar(p.LISTAR_BLOQUES, {"plc": "PLC_1"})
    assert respuesta.ok is False
    assert respuesta.error is not None
    assert respuesta.error.tipo == p.NO_CONECTADO


def test_timeout_mata_y_relanza(cliente):
    proc_viejo = cliente.proceso
    assert proc_viejo is not None
    pid_viejo = proc_viejo.pid
    respuesta = cliente.enviar(p.DORMIR, {"segundos": 5}, timeout=0.5)
    assert respuesta.ok is False
    assert respuesta.error is not None
    assert respuesta.error.tipo == p.TIMEOUT
    proc_nuevo = cliente.proceso
    assert proc_nuevo is not None
    assert proc_nuevo.pid != pid_viejo
    assert proc_viejo.poll() is not None  # el viejo quedó muerto
    # el relanzado responde
    assert cliente.enviar(p.PING).ok is True


def test_timeout_por_operación():
    with Cliente(
        comando_falso(),
        timeouts_por_op={p.DORMIR: 0.5},
        cwd=str(PYTHON_DIR),
    ) as c:
        respuesta = c.enviar(p.DORMIR, {"segundos": 5})
        assert respuesta.error is not None
        assert respuesta.error.tipo == p.TIMEOUT


def test_worker_muerto_da_error_claro():
    with cliente_falso("--morir-despues") as c:
        respuesta = c.enviar(p.PING)
        assert respuesta.ok is False
        assert respuesta.error is not None
        assert respuesta.error.tipo == p.WORKER_MUERTO


def test_linea_json_malformada():
    with cliente_falso("--linea-invalida") as c:
        primera = c.enviar(p.PING)
        assert primera.ok is False
        assert primera.error is not None
        assert primera.error.tipo == p.RESPUESTA_INVALIDA
        # el worker sigue vivo y la siguiente respuesta es buena
        segunda = c.enviar(p.PING)
        assert segunda.ok is True


def test_lecturas_concurrentes_serializadas():
    """Sin serialización, las respuestas se cruzarían y darían id inválido."""
    with cliente_falso() as c:
        errores: list[str] = []
        pids: list[int] = []

        def lanzar(i: int) -> None:
            op = p.PING if i % 2 == 0 else p.PORTALES
            respuesta = c.enviar(op)
            if not respuesta.ok:
                errores.append(f"{op}: {respuesta.error}")
            elif op == p.PING:
                pids.append(respuesta.data["pid"])

        hilos = [threading.Thread(target=lanzar, args=(i,)) for i in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=30)
            assert not h.is_alive()
        assert errores == []
        assert len(pids) == 4
        assert len(set(pids)) == 1  # todas las respuestas del mismo worker


def test_cierre_limpio():
    c = cliente_falso()
    c.iniciar()
    proc = c.proceso
    assert proc is not None
    assert c.enviar(p.PING).ok is True
    c.cerrar()
    assert proc.poll() is not None  # esperó y el proceso terminó
    assert proc.stdin is not None and proc.stdin.closed


def test_reiniciar_cambia_de_proceso():
    with cliente_falso() as c:
        primera = c.enviar(p.PING)
        assert primera.ok is True
        pid_viejo = primera.data["pid"]
        c.reiniciar()
        segunda = c.enviar(p.PING)
        assert segunda.ok is True
        assert segunda.data["pid"] != pid_viejo


def test_enviar_relanza_si_el_worker_nunca_arrancó():
    c = cliente_falso()
    try:
        assert c.enviar(p.PING).ok is True
        assert isinstance(c.proceso, subprocess.Popen)
    finally:
        c.cerrar()
