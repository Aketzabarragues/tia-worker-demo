"""Tests del worker falso ejecutado directamente como subproceso."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from demo_app import protocolo as p

PYTHON_DIR = Path(__file__).resolve().parents[1]


def lanzar(*extras: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "demo_app.fake_worker", *extras],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        bufsize=1,
        cwd=str(PYTHON_DIR),
    )


def pedir(proc: subprocess.Popen[str], peticion: dict, timeout: float = 10) -> dict:
    """Escribe una petición y devuelve la respuesta descodificada."""
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps(peticion, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    linea = proc.stdout.readline()
    assert linea != "", "el worker cerró stdout sin responder"
    return json.loads(linea)


def peticion(id_: int, op: str, **args) -> dict:
    return {"id": id_, "op": op, "args": args}


def leer_journal(journal: Path) -> list[dict]:
    return [json.loads(linea) for linea in journal.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def proc():
    proceso = lanzar("--permitir-escritura")
    yield proceso
    if proceso.poll() is None:
        proceso.kill()
        proceso.wait(timeout=5)


def test_ping_campos(proc):
    respuesta = pedir(proc, peticion(1, p.PING))
    assert respuesta["ok"] is True
    datos = respuesta["data"]
    assert str(datos["version"]).startswith("fake")
    assert "python" in datos["entorno"]
    assert "falso" in datos["resolvedor"]
    assert isinstance(datos["pid"], int)
    assert datos["ruta_instalacion_tia"] is None


def test_portales(proc):
    respuesta = pedir(proc, peticion(1, p.PORTALES))
    procesos = respuesta["data"]["procesos"]
    assert len(procesos) == 2
    assert all({"pid", "proyecto", "modo"} <= set(pr) for pr in procesos)


def test_conectar_y_proyecto_info(proc):
    mala = pedir(proc, peticion(1, p.CONECTAR, pid=999999))
    assert mala["ok"] is False and mala["error"]["tipo"] == p.PID_NO_ENCONTRADO
    buena = pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    assert buena["ok"] is True
    info = pedir(proc, peticion(3, p.PROYECTO_INFO))
    assert info["data"]["nombre"] == "PruebaCopiado"
    assert info["data"]["ruta"].endswith("PruebaCopiado.ap21")


def test_listar_plcs_y_bloques(proc):
    sin_conectar = pedir(proc, peticion(1, p.LISTAR_PLCS))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    plcs = pedir(proc, peticion(3, p.LISTAR_PLCS))["data"]["plcs"]
    assert [plc["nombre"] for plc in plcs] == ["PLC_1", "PLC_2"]
    assert all({"nombre", "grupo", "ruta"} <= set(plc) for plc in plcs)
    sin_grupo = next(plc for plc in plcs if plc["nombre"] == "PLC_1")
    con_grupo = next(plc for plc in plcs if plc["nombre"] == "PLC_2")
    assert sin_grupo["grupo"] is None and sin_grupo["ruta"] == []
    assert con_grupo["grupo"] == "GrupoPrueba" and con_grupo["ruta"] == ["GrupoPrueba"]
    bloques = pedir(proc, peticion(4, p.LISTAR_BLOQUES, plc="PLC_1"))
    nombres = [b["nombre"] for b in bloques["data"]["bloques"]]
    assert nombres == ["OB1", "FB1", "DB1"]
    assert all({"nombre", "numero", "lenguaje"} <= set(b) for b in bloques["data"]["bloques"])
    inexistente = pedir(proc, peticion(5, p.LISTAR_BLOQUES, plc="PLC_9"))
    assert inexistente["error"]["tipo"] == p.PLC_NO_ENCONTRADO


def test_listar_atributos(proc):
    sin_conectar = pedir(proc, peticion(1, p.LISTAR_ATRIBUTOS, plc="PLC_1", bloque="FB1"))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(3, p.LISTAR_ATRIBUTOS, plc="PLC_1", bloque="FB1"))
    accesos = {a["nombre"]: a["acceso"] for a in respuesta["data"]["atributos"]}
    # Nombres de atributo estilo Openness (no claves internas del bloque):
    # Name/Number son los escribibles de la whitelist zc (lectura_y_escritura)
    # y Title/Comment/Author/Version solo_lectura.
    assert accesos == {"Name": "lectura_y_escritura",
                       "Number": "lectura_y_escritura",
                       "Title": "solo_lectura",
                       "Comment": "solo_lectura",
                       "Author": "solo_lectura",
                       "Version": "solo_lectura"}
    inexistente = pedir(proc, peticion(4, p.LISTAR_ATRIBUTOS, plc="PLC_1", bloque="FB9"))
    assert inexistente["error"]["tipo"] == p.BLOQUE_NO_ENCONTRADO


def test_listar_bibliotecas(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(2, p.LISTAR_BIBLIOTECAS))
    assert respuesta["data"]["bibliotecas"][0]["nombre"] == "LibreriaGlobal"


def test_exportar_bloque_escribe_fichero(proc, tmp_path):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    carpeta = tmp_path / "exports"
    respuesta = pedir(proc, peticion(2, p.EXPORTAR_BLOQUE, plc="PLC_1", bloque="FB1",
                                     carpeta=str(carpeta)))
    assert respuesta["ok"] is True
    ruta = Path(respuesta["data"]["ruta"])
    assert ruta.exists()
    assert "FB1" in ruta.read_text(encoding="utf-8")
    assert respuesta["data"]["bytes"] == ruta.stat().st_size
    bloque_inexistente = pedir(proc, peticion(3, p.EXPORTAR_BLOQUE, plc="PLC_1",
                                              bloque="FB404", carpeta=str(carpeta)))
    assert bloque_inexistente["error"]["tipo"] == p.BLOQUE_NO_ENCONTRADO


def test_exportar_bloque_no_sobrescribe(proc, tmp_path):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    carpeta = str(tmp_path / "exports")
    primera = pedir(proc, peticion(2, p.EXPORTAR_BLOQUE, plc="PLC_1", bloque="FB1",
                                   carpeta=carpeta))
    assert primera["ok"] is True
    segunda = pedir(proc, peticion(3, p.EXPORTAR_BLOQUE, plc="PLC_1", bloque="FB1",
                                   carpeta=carpeta))
    assert segunda["ok"] is False
    assert segunda["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_dormir(proc):
    inicio = time.monotonic()
    respuesta = pedir(proc, peticion(1, p.DORMIR, segundos=0.3))
    assert respuesta["ok"] is True and respuesta["data"]["durmio"] == 0.3
    assert time.monotonic() - inicio >= 0.25
    negativo = pedir(proc, peticion(2, p.DORMIR, segundos=-1))
    assert negativo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    demasiado = pedir(proc, peticion(3, p.DORMIR, segundos=3601))
    assert demasiado["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_escrituras_prohibidas_sin_flag():
    with lanzar() as proc:
        for op, args in [
            (p.TRANSACCION_INICIAR, {"texto": "x"}),
            (p.TRANSACCION_CONFIRMAR, {}),
            (p.TRANSACCION_REVERTIR, {}),
            (p.CAMBIAR_PROPIEDAD, {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name",
                                   "valor": "v"}),
            (p.CREAR_PROYECTO, {"carpeta": "/tmp", "nombre": "P"}),
        ]:
            respuesta = pedir(proc, peticion(1, op, **args))
            assert respuesta["ok"] is False, op
            assert respuesta["error"]["tipo"] == p.ESCRITURA_NO_PERMITIDA, op


def test_transaccion_completa_confirmar(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    iniciar = pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="cambio"))
    assert iniciar["ok"] is True
    duplicada = pedir(proc, peticion(3, p.TRANSACCION_INICIAR, texto="otra"))
    assert duplicada["error"]["tipo"] == p.TRANSACCION_YA_ACTIVA
    cambio = pedir(proc, peticion(4, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                  propiedad="Name", valor="hola"))
    assert cambio["ok"] is True
    assert cambio["data"]["valor"] == "hola"
    confirmar = pedir(proc, peticion(5, p.TRANSACCION_CONFIRMAR))
    assert confirmar["ok"] is True and confirmar["data"]["confirmada"] is True
    otra_vez = pedir(proc, peticion(6, p.TRANSACCION_CONFIRMAR))
    assert otra_vez["error"]["tipo"] == p.TRANSACCION_NO_ACTIVA


def test_cambiar_propiedad_requiere_transaccion(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(2, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                     propiedad="Name", valor="x"))
    assert respuesta["error"]["tipo"] == p.TRANSACCION_NO_ACTIVA


def test_cambiar_propiedad_no_escribible_parametros_invalidos(proc):
    # Alineado con el worker REAL y con docs/PROTOCOLO.md: una propiedad
    # fuera de la whitelist {Name, Number} es parametros_invalidos, NO
    # fallos silencioso (el fake divergía; ver auditoría).
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="t"))
    respuesta = pedir(proc, peticion(3, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                     propiedad="Title", valor="x"))
    assert respuesta["ok"] is False
    assert respuesta["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_cambiar_propiedad_simular_fallo_silencioso():
    # Con --simular-fallo-silencioso el atributo ES escribible pero la
    # escritura NO se aplica: el releer detecta el fallo silencioso, igual
    # que en un TIA real que acepta SetAttribute y no cambia el valor.
    with lanzar("--permitir-escritura", "--simular-fallo-silencioso") as proc:
        pedir(proc, peticion(1, p.CONECTAR, pid=4321))
        pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="t"))
        respuesta = pedir(proc, peticion(3, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                         propiedad="Name", valor="hola"))
        assert respuesta["ok"] is False
        assert respuesta["error"]["tipo"] == p.FALLO_SILENCIOSO
        # El valor anterior sigue intacto: la escritura no se aplicó.
        bloques = pedir(proc, peticion(4, p.LISTAR_BLOQUES, plc="PLC_1"))["data"]["bloques"]
        fb1 = next(b for b in bloques if b["nombre"] == "FB1")
        assert fb1["nombre"] == "FB1"


def test_cambiar_propiedad_valida_tipos(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="t"))
    # Name: cadena no vacía tras strip (regla validar_nombre de zc).
    vacio = pedir(proc, peticion(3, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                 propiedad="Name", valor="   "))
    assert vacio["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    # Number: entero JSON; se rechazan cadenas y bool (regla validar_numero).
    numero_cadena = pedir(proc, peticion(4, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                         propiedad="Number", valor="123"))
    assert numero_cadena["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    bool_no_entero = pedir(proc, peticion(5, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                          propiedad="Number", valor=True))
    assert bool_no_entero["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    # Entero válido (incluido 0): se aplica.
    cero = pedir(proc, peticion(6, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                propiedad="Number", valor=0))
    assert cero["ok"] is True and cero["data"]["valor"] == 0
    # Negativos rechazados (regla zc: entero NO negativo, bloques.py:201-234).
    negativo = pedir(proc, peticion(7, p.CAMBIAR_PROPIEDAD, plc="PLC_1", bloque="FB1",
                                    propiedad="Number", valor=-1))
    assert negativo["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_revertir_explicita_registra_journal(tmp_path):
    journal = tmp_path / "journal.log"
    with lanzar("--permitir-escritura", "--journal", str(journal)) as proc:
        pedir(proc, peticion(1, p.CONECTAR, pid=4321))
        pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="lo que sea"))
        revertir = pedir(proc, peticion(3, p.TRANSACCION_REVERTIR))
        assert revertir["ok"] is True and revertir["data"]["revertida"] is True
    lineas = leer_journal(journal)
    assert lineas == [{"evento": "reversion", "texto": "lo que sea", "motivo": "explicita"}]


def test_eof_con_transaccion_abierta_reviente_y_sale(tmp_path):
    journal = tmp_path / "journal.log"
    proc = lanzar("--permitir-escritura", "--journal", str(journal))
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="a medias"))
    assert proc.stdin is not None
    proc.stdin.close()
    assert proc.wait(timeout=10) == 0
    lineas = leer_journal(journal)
    assert lineas == [{"evento": "reversion", "texto": "a medias", "motivo": "stdin_cerrado"}]


def test_sigterm_con_transaccion_abierta_reviente(tmp_path):
    journal = tmp_path / "journal.log"
    proc = lanzar("--permitir-escritura", "--journal", str(journal))
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="muerto a mitad"))
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=10) == 0
    lineas = leer_journal(journal)
    assert lineas == [{"evento": "reversion", "texto": "muerto a mitad", "motivo": "sigterm"}]


def test_crear_proyecto_proteccion_y_creacion(tmp_path):
    with lanzar("--permitir-escritura") as proc:
        sin_crear = pedir(proc, peticion(1, p.CREAR_PROYECTO, carpeta=str(tmp_path),
                                         nombre="ProyectoNuevo"))
        assert sin_crear["error"]["tipo"] == p.CREAR_PROYECTO_NO_PERMITIDO
    with lanzar("--permitir-escritura", "--permitir-crear") as proc:
        creado = pedir(proc, peticion(1, p.CREAR_PROYECTO, carpeta=str(tmp_path),
                                      nombre="ProyectoNuevo"))
        assert creado["ok"] is True
        destino = Path(creado["data"]["ruta"])
        assert destino == tmp_path / "ProyectoNuevo"
        assert (destino / "proyecto_simulado.txt").exists()
        escape = pedir(proc, peticion(2, p.CREAR_PROYECTO, carpeta=str(tmp_path),
                                      nombre=".."))
        assert escape["error"]["tipo"] == p.PARAMETROS_INVALIDOS
        ruta_absoluta = pedir(proc, peticion(3, p.CREAR_PROYECTO,
                                             carpeta=str(tmp_path / "sub"),
                                             nombre=os.path.join(os.pardir, "fuera")))
        assert ruta_absoluta["error"]["tipo"] == p.PARAMETROS_INVALIDOS
        carpeta_vacia = pedir(proc, peticion(4, p.CREAR_PROYECTO, carpeta="",
                                             nombre="ProyectoVacio"))
        assert carpeta_vacia["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_crear_proyecto_con_transaccion_activa_falla(tmp_path):
    with lanzar("--permitir-escritura", "--permitir-crear") as proc:
        pedir(proc, peticion(1, p.CONECTAR, pid=4321))
        iniciar = pedir(proc, peticion(2, p.TRANSACCION_INICIAR, texto="viva"))
        assert iniciar["ok"] is True
        crear = pedir(proc, peticion(3, p.CREAR_PROYECTO, carpeta=str(tmp_path),
                                     nombre="ProyectoConTransaccion"))
        assert crear["ok"] is False
        assert crear["error"]["tipo"] == p.PARAMETROS_INVALIDOS
        assert not (tmp_path / "ProyectoConTransaccion").exists()


def test_linea_malformada_no_mata_el_worker(proc):
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write("esto no es json\n")
    proc.stdin.flush()
    respuesta = json.loads(proc.stdout.readline())
    assert respuesta["ok"] is False
    assert respuesta["error"]["tipo"] == p.MENSAJE_INVALIDO
    assert respuesta["id"] is None
    viva = pedir(proc, peticion(1, p.PING))
    assert viva["ok"] is True


def test_operacion_desconocida(proc):
    respuesta = pedir(proc, peticion(1, "borrar_todo"))
    assert respuesta["ok"] is False
    assert respuesta["error"]["tipo"] == p.OPERACION_DESCONOCIDA
