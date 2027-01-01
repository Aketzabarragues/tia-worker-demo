"""Tests del cliente contra el worker falso: errores, timeout, muerte y cierre."""

import subprocess
import sys
import textwrap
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
            if not respuesta.ok and respuesta.error.tipo != p.OCUPADO:
                errores.append(f"{op}: {respuesta.error}")
            elif op == p.PING and respuesta.ok:
                pids.append(respuesta.data["pid"])

        hilos = [threading.Thread(target=lanzar, args=(i,)) for i in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=30)
            assert not h.is_alive()
        # Fase 2: una segunda peticion en curso recibe 'ocupado' (no espera);
        # las que pasan tienen respuestas cruzadas imposibles (id unico).
        assert errores == []
        assert pids, "ninguna peticion concurrente tuvo exito"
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


def test_timeout_reconecta_al_pid_recordado():
    """Tras un timeout el cliente relanza y reconecta al pid de 'conectar':
    la operación siguiente ya tiene portal, sin que el llamador repita
    'conectar'."""
    with cliente_falso() as c:
        assert c.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        assert c.pid_conectado == 4321
        respuesta = c.enviar(p.DORMIR, {"segundos": 5}, timeout=0.5)
        assert respuesta.ok is False
        assert respuesta.error is not None
        assert respuesta.error.tipo == p.TIMEOUT
        # Sin reconexión automática esto daría no_conectado.
        siguiente = c.enviar(p.LISTAR_PLCS)
        assert siguiente.ok is True, siguiente.error
        assert siguiente.data["plcs"]


def test_reconexion_fallida_no_enmascara_el_timeout(tmp_path):
    """Si la reconexión falla, el error devuelto sigue siendo 'timeout'
    (con el motivo de la reconexión añadido al mensaje).

    Stub: el primer 'conectar' a 1111 ok, 'dormir' duerme, y el segundo
    'conectar' (la reconexión) falla con pid_no_encontrado.
    """
    stub = tmp_path / "stub_worker.py"
    # El estado vive en un fichero junto al stub: el cliente mata y
    # relanza el worker tras el timeout, asi que un contador en memoria
    # se reiniciaria y la reconexion saldria ok por error.
    stub.write_text(
        textwrap.dedent("""
            import json, sys, time
            from pathlib import Path

            estado = Path(__file__).with_name("estado_conectar.txt")
            for linea in sys.stdin:
                pet = json.loads(linea)
                if pet["op"] == "conectar":
                    n = int(estado.read_text()) + 1 if estado.exists() else 1
                    estado.write_text(str(n))
                    if n == 1:
                        print(json.dumps({
                            "id": pet["id"], "ok": True,
                            "data": {"pid": pet["args"]["pid"],
                                     "proyecto": None, "modo": "x"},
                        }), flush=True)
                    else:
                        print(json.dumps({
                            "id": pet["id"], "ok": False,
                            "error": {"tipo": "pid_no_encontrado",
                                      "mensaje": "pid 1111 ya no existe"},
                        }), flush=True)
                elif pet["op"] == "dormir":
                    time.sleep(5)
                    print(json.dumps({
                        "id": pet["id"], "ok": True,
                        "data": {"durmio": pet["args"]["segundos"]},
                    }), flush=True)
                else:
                    print(json.dumps({"id": pet["id"], "ok": True,
                                      "data": {}}), flush=True)
            """),
        encoding="utf-8",
    )
    with Cliente([sys.executable, str(stub)], timeout_default=10) as c:
        assert c.enviar(p.CONECTAR, {"pid": 1111}).ok is True
        respuesta = c.enviar(p.DORMIR, {"segundos": 5}, timeout=0.5)
        assert respuesta.ok is False
        assert respuesta.error is not None
        assert respuesta.error.tipo == p.TIMEOUT
        assert "reconexión" in respuesta.error.mensaje
        assert "pid_no_encontrado" in respuesta.error.mensaje


def test_conectar_colgado_se_reintenta_y_guarda_pid(tmp_path, caplog):
    """El propio 'conectar' cuelga: el cliente reintenta con el pid de la
    peticion (sin pid recordado) y, al tener exito, lo guarda."""
    with Cliente(
        comando_falso("--colgar-conectar", "2", "--estado-colgar",
                      str(tmp_path / "estado")),
        cwd=str(PYTHON_DIR),
        timeout_default=0.5,
    ) as c:
        with caplog.at_level("WARNING", logger="demo_app.cliente"):
            respuesta = c.enviar(p.CONECTAR, {"pid": 4321})
        assert respuesta.ok is True, respuesta.error
        assert respuesta.data["pid"] == 4321
        assert c.pid_conectado == 4321
        # El reintento tuvo exito: no debe salir el aviso de TIA cerrado.
        assert "TIA Portal se ha cerrado" not in caplog.text
        assert c.enviar(p.LISTAR_PLCS).ok is True


def test_conectar_fallido_no_impide_reintentar_mas_tarde(tmp_path, caplog):
    """Si todos los reintentos de 'conectar' fallan, el error lo dice y el
    cliente queda usable: un 'conectar' posterior vuelve a intentarlo."""
    with Cliente(
        comando_falso("--colgar-conectar", "3", "--estado-colgar",
                      str(tmp_path / "estado")),
        cwd=str(PYTHON_DIR),
        timeout_default=0.5,
    ) as c:
        with caplog.at_level("WARNING", logger="demo_app.cliente"):
            respuesta = c.enviar(p.CONECTAR, {"pid": 4321})
        assert respuesta.ok is False
        assert respuesta.error is not None
        assert respuesta.error.tipo == p.TIMEOUT
        assert "reconexión al pid 4321 falló" in respuesta.error.mensaje
        assert c.pid_conectado is None
        assert "TIA Portal se ha cerrado" in caplog.text
        # No queda bloqueado: el siguiente conectar (4.º intento) acierta.
        siguiente = c.enviar(p.CONECTAR, {"pid": 4321})
        assert siguiente.ok is True, siguiente.error
        assert c.pid_conectado == 4321


def test_enviar_relanza_si_el_worker_nunca_arrancó():
    c = cliente_falso()
    try:
        assert c.enviar(p.PING).ok is True
        assert isinstance(c.proceso, subprocess.Popen)
    finally:
        c.cerrar()
