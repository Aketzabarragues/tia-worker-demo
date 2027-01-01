"""Tests del worker falso ejecutado directamente como subproceso."""

import json
import os
import signal
import subprocess
import sys
import tempfile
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


def test_listar_dispositivos(proc):
    sin_conectar = pedir(proc, peticion(1, p.LISTAR_DISPOSITIVOS))
    assert sin_conectar["ok"] is False
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(3, p.LISTAR_DISPOSITIVOS))
    assert respuesta["ok"] is True
    dispositivos = respuesta["data"]["dispositivos"]
    assert [d["nombre"] for d in dispositivos] == ["PLC_1", "PLC_2", "SCADA_PROF"]
    assert all({"nombre", "tipo", "numero_items"} <= set(d) for d in dispositivos)
    assert all(d["tipo"] == "Siemens.Engineering.HW.DeviceImpl" for d in dispositivos)
    assert {d["nombre"]: d["numero_items"] for d in dispositivos} == {
        "PLC_1": 2, "PLC_2": 1, "SCADA_PROF": 3}


def test_escanear_bloques(proc):
    sin_conectar = pedir(proc, peticion(1, p.ESCANEAR_BLOQUES, plc="PLC_1"))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(3, p.ESCANEAR_BLOQUES, plc="PLC_1"))
    assert respuesta["ok"] is True
    assert isinstance(respuesta["data"]["duracion_ms"], (int, float))
    bloques = respuesta["data"]["bloques"]
    assert [b["nombre"] for b in bloques] == ["OB1", "FB1", "DB1"]
    assert [b["tipo"] for b in bloques] == ["OB", "FB", "DB"]
    assert all(
        {"nombre", "numero", "tipo", "ruta", "extended"} <= set(b) and
        {"title", "author", "version", "programming_language", "memory_layout"}
        <= set(b["extended"])
        for b in bloques
    )
    inexistente = pedir(proc, peticion(4, p.ESCANEAR_BLOQUES, plc="PLC_9"))
    assert inexistente["error"]["tipo"] == p.PLC_NO_ENCONTRADO


def test_escanear_tablas_tags(proc):
    sin_conectar = pedir(proc, peticion(1, p.ESCANEAR_TABLAS_TAGS, plc="PLC_1"))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(3, p.ESCANEAR_TABLAS_TAGS, plc="PLC_1"))
    assert respuesta["ok"] is True
    assert isinstance(respuesta["data"]["duracion_ms"], (int, float))
    tablas = respuesta["data"]["tablas"]
    assert [t["nombre"] for t in tablas] == ["Variables", "Entradas", "Salidas"]
    assert all({"nombre", "ruta"} <= set(t) for t in tablas)
    assert next(t for t in tablas if t["nombre"] == "Salidas")["ruta"] == "Procesos"
    inexistente = pedir(proc, peticion(4, p.ESCANEAR_TABLAS_TAGS, plc="PLC_9"))
    assert inexistente["error"]["tipo"] == p.PLC_NO_ENCONTRADO


def test_escanear_tipos_usuario(proc):
    sin_conectar = pedir(proc, peticion(1, p.ESCANEAR_TIPOS_USUARIO, plc="PLC_1"))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    respuesta = pedir(proc, peticion(3, p.ESCANEAR_TIPOS_USUARIO, plc="PLC_1"))
    assert respuesta["ok"] is True
    assert isinstance(respuesta["data"]["duracion_ms"], (int, float))
    tipos = respuesta["data"]["tipos"]
    assert [t["nombre"] for t in tipos] == ["TipoMotor", "TipoBomba"]
    assert all(
        {"nombre", "numero", "tipo", "ruta", "extended"} <= set(t)
        and t["numero"] is None and t["tipo"] == "UDT"
        and {"title", "author", "version", "programming_language",
             "memory_layout"} <= set(t["extended"])
        for t in tipos
    )
    assert next(t for t in tipos if t["nombre"] == "TipoBomba")["ruta"] == "Procesos"
    inexistente = pedir(proc, peticion(4, p.ESCANEAR_TIPOS_USUARIO, plc="PLC_9"))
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
    # fallo silencioso (el fake divergía; ver auditoría).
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


@pytest.mark.skipif(sys.platform == "win32",
                    reason="en Windows SIGTERM termina el proceso sin entregar "
                           "el handler de signal (TerminateProcess)")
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


def test_vci_listar_workspaces_y_formatos(proc):
    sin_conectar = pedir(proc, peticion(1, p.VCI_LISTAR_WORKSPACES))
    assert sin_conectar["error"]["tipo"] == p.NO_CONECTADO
    pedir(proc, peticion(2, p.CONECTAR, pid=4321))
    workspaces = pedir(proc, peticion(3, p.VCI_LISTAR_WORKSPACES))["data"]["workspaces"]
    assert [ws["nombre"] for ws in workspaces] == ["Workspace_1", "ZC_PLANTILLAS"]
    assert all({"nombre", "root", "idioma", "ruta_biblioteca_global",
                "objetos_mapeados"} <= set(ws) for ws in workspaces)
    formatos = pedir(proc, peticion(4, p.VCI_FORMATOS, plc="PLC_1", bloque="FB1"))
    assert formatos["data"]["formatos"] == ["SimaticML", "SimaticSD"]
    inexistente = pedir(proc, peticion(5, p.VCI_FORMATOS, plc="PLC_1", bloque="FB9"))
    assert inexistente["error"]["tipo"] == p.BLOQUE_NO_ENCONTRADO


def test_listar_copias_maestras_y_abrir_biblioteca(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    proyecto = pedir(proc, peticion(2, p.LISTAR_COPIAS_MAESTRAS, biblioteca="proyecto"))
    copias = proyecto["data"]["copias_maestras"]
    scada = next(c for c in copias if c["nombre"] == "SCADA_PROF")
    assert scada["autor"] == "Demo" and scada["carpeta"] == "SCADA"
    # ContentDescriptions reales: SCADA_PROF es un dispositivo, no un bloque.
    assert scada["tipo"] == "Siemens.Engineering.HW.DeviceImpl"
    assert scada["contenido"] == [{"nombre": "SCADA_PROF",
                                   "tipo": "Siemens.Engineering.HW.DeviceImpl"}]
    assert all({"nombre", "autor", "carpeta", "tipo", "contenido"} <= set(c)
                for c in copias)
    global_ = pedir(proc, peticion(3, p.LISTAR_COPIAS_MAESTRAS,
                                   biblioteca=r"global:C:\Librerias\Global.al21"))
    assert global_["data"]["copias_maestras"][0]["nombre"] == "GLOBAL_FB1"
    # .zal21 comprimida: mismo contrato (el real usa Retrieve, Base.xml:80122).
    comprimida = pedir(proc, peticion(4, p.LISTAR_COPIAS_MAESTRAS,
                                      biblioteca=r"global:C:\Librerias\Global.zal21"))
    assert comprimida["data"]["copias_maestras"][0]["nombre"] == "GLOBAL_FB1"
    mala = pedir(proc, peticion(5, p.LISTAR_COPIAS_MAESTRAS, biblioteca="otra"))
    assert mala["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    abierta = pedir(proc, peticion(6, p.ABRIR_BIBLIOTECA,
                                   ruta=r"C:\Librerias\Global.al21"))
    assert abierta["data"]["nombre"] == "Global"
    assert abierta["data"]["copias_maestras"] == 1
    abierta_zal21 = pedir(proc, peticion(7, p.ABRIR_BIBLIOTECA,
                                         ruta=r"C:\Librerias\Global.zal21"))
    assert abierta_zal21["data"]["nombre"] == "Global"
    assert abierta_zal21["data"]["ruta"] == r"C:\Librerias\Global.zal21"
    assert abierta_zal21["data"]["copias_maestras"] == 1
    sin_extension = pedir(proc, peticion(8, p.ABRIR_BIBLIOTECA, ruta=r"C:\x.txt"))
    # Orden del real (AbrirGlobal): existencia antes que extension, asi
    # que una .txt inexistente da el mensaje de fichero inexistente.
    assert sin_extension["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert sin_extension["error"]["mensaje"] == (
        r"no existe el fichero de biblioteca global: C:\x.txt")
    # insertar_copia_maestra desde global .zal21 (mismo prefijo global:).
    insertada = pedir(proc, peticion(9, p.INSERTAR_COPIA_MAESTRA,
                                     plc="PLC_1",
                                     biblioteca=r"global:C:\Librerias\Global.zal21",
                                     copia="GLOBAL_FB1", grupo="", modo="rename"))
    assert insertada["ok"] is True
    assert insertada["data"]["nombre"] == "GLOBAL_FB1"


def test_biblioteca_global_ya_abierta_por_tia(proc):
    """La global real de PLC que TIA ya tiene abierta (IsOpen): el fake
    devuelve ok con SCADA_PROF (autor ABH, carpeta SCADA, dispositivo),
    igual que el worker real usando la instancia viva sin reabrirla."""
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    ruta = (r"C:\ZC_Proyectos\Libreria\ZC_ESTANDAR_ALIMENTACION-0.0.1"
            r"\ZC_ESTANDAR_ALIMENTACION-0.0.1.al21")
    abierta = pedir(proc, peticion(2, p.ABRIR_BIBLIOTECA, ruta=ruta))
    assert abierta["ok"] is True, abierta
    assert abierta["data"]["nombre"] == "ZC_ESTANDAR_ALIMENTACION-0.0.1"
    assert abierta["data"]["ruta"] == ruta
    assert abierta["data"]["copias_maestras"] == 1
    copias = pedir(proc, peticion(3, p.LISTAR_COPIAS_MAESTRAS,
                                  biblioteca="global:" + ruta))
    assert copias["ok"] is True, copias
    assert copias["data"]["copias_maestras"] == [
        {"nombre": "SCADA_PROF", "autor": "ABH", "carpeta": "SCADA",
         "tipo": "Siemens.Engineering.HW.DeviceImpl",
         "contenido": [{"nombre": "SCADA_PROF",
                        "tipo": "Siemens.Engineering.HW.DeviceImpl"}]}]
    # Insensible a mayusculas: misma biblioteca con ruta en minusculas.
    minusculas = pedir(proc, peticion(4, p.LISTAR_COPIAS_MAESTRAS,
                                      biblioteca="global:" + ruta.lower()))
    assert minusculas["ok"] is True
    assert minusculas["data"]["copias_maestras"][0]["nombre"] == "SCADA_PROF"


def test_biblioteca_global_inexistente(proc):
    """Mismo contrato de errores que AbrirGlobal del worker real:
    .al21/.zal21 inexistentes -> parametros_invalidos con 'no existe el
    fichero...'; ruta vacia -> mensaje de ruta no vacia; .txt inexistente
    -> existencia antes que extension. Solo las rutas simuladas
    (C:\\Librerias\\Global.*) o reales en disco se consideran existentes."""
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    no_existe = r"C:\no\existe\no.existe.zal21"
    no_existe_al21 = r"C:\no\existe\no.existe.al21"
    casos = [
        (pedir(proc, peticion(2, p.ABRIR_BIBLIOTECA, ruta=no_existe)), no_existe),
        (pedir(proc, peticion(3, p.ABRIR_BIBLIOTECA, ruta=no_existe_al21)),
         no_existe_al21),
        (pedir(proc, peticion(4, p.LISTAR_COPIAS_MAESTRAS,
                              biblioteca="global:" + no_existe)), no_existe),
        (pedir(proc, peticion(5, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                              biblioteca="global:" + no_existe,
                              copia="GLOBAL_FB1", grupo="", modo="rename")),
         no_existe),
    ]
    for respuesta, ruta in casos:
        assert respuesta["ok"] is False, respuesta
        assert respuesta["error"]["tipo"] == p.PARAMETROS_INVALIDOS
        assert respuesta["error"]["mensaje"] == (
            "no existe el fichero de biblioteca global: " + ruta)
    vacia = pedir(proc, peticion(6, p.ABRIR_BIBLIOTECA, ruta=""))
    assert vacia["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert vacia["error"]["mensaje"] == (
        "'ruta' debe ser una ruta no vacia a una biblioteca .al21 o .zal21")
    txt = pedir(proc, peticion(7, p.LISTAR_COPIAS_MAESTRAS,
                               biblioteca=r"global:C:\temp\cosa.txt"))
    assert txt["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert txt["error"]["mensaje"] == (
        r"no existe el fichero de biblioteca global: C:\temp\cosa.txt")
    # Extension invalida pero fichero real en disco: extension, no existencia.
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
        ruta_txt_real = tmp.name
    try:
        real_txt = pedir(proc, peticion(8, p.ABRIR_BIBLIOTECA, ruta=ruta_txt_real))
        assert real_txt["error"]["tipo"] == p.PARAMETROS_INVALIDOS
        assert real_txt["error"]["mensaje"].startswith(
            "'ruta' debe terminar en .al21 (extraida) o .zal21")
    finally:
        os.unlink(ruta_txt_real)


def test_vci_asignar_sincronizar_desasignar(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    asignar = pedir(proc, peticion(2, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                   workspace="Workspace_1",
                                   carpeta_relativa="bloques",
                                   nombre_fichero="FB1", formato="SimaticML"))
    assert asignar["ok"] is True
    assert asignar["data"] == {"plc": "PLC_1", "bloque": "FB1",
                               "tipo_objeto": "bloque",
                               "workspace": "Workspace_1", "archivo": "FB1",
                               "carpeta_relativa": "Bloques de programa",
                               "api": "export", "estado": "Equal"}
    listado = pedir(proc, peticion(3, p.VCI_LISTAR_WORKSPACES))["data"]["workspaces"]
    assert next(ws for ws in listado if ws["nombre"] == "Workspace_1")["objetos_mapeados"] == 1
    formato_malo = pedir(proc, peticion(4, p.VCI_ASIGNAR, plc="PLC_1", bloque="DB1",
                                        workspace="Workspace_1",
                                        carpeta_relativa="bloques",
                                        nombre_fichero="DB1", formato="XML"))
    assert formato_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    workspace_malo = pedir(proc, peticion(5, p.VCI_ASIGNAR, plc="PLC_1", bloque="DB1",
                                          workspace="NoExiste",
                                          carpeta_relativa="bloques",
                                          nombre_fichero="DB1", formato="SimaticML"))
    assert workspace_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    sincronizar = pedir(proc, peticion(6, p.VCI_SINCRONIZAR, plc="PLC_1", bloque="FB1",
                                       modo="proyecto_a_workspace"))
    assert sincronizar["ok"] is True
    assert sincronizar["data"] == {"plc": "PLC_1", "bloque": "FB1",
                                   "tipo_objeto": "bloque",
                                   "modo": "proyecto_a_workspace", "estado": "Equal"}
    modo_malo = pedir(proc, peticion(7, p.VCI_SINCRONIZAR, plc="PLC_1", bloque="FB1",
                                     modo="otro"))
    assert modo_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    desasignar = pedir(proc, peticion(8, p.VCI_DESASIGNAR, plc="PLC_1", bloque="FB1"))
    assert desasignar["ok"] is True and desasignar["data"]["desasignado"] is True
    sin_mapeo = pedir(proc, peticion(9, p.VCI_DESASIGNAR, plc="PLC_1", bloque="FB1"))
    assert sin_mapeo["error"]["tipo"] == p.BLOQUE_NO_ENCONTRADO
    assert "vci_asignar" in sin_mapeo["error"]["mensaje"]


def test_vci_listar_mapeos_y_traduccion_errores(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    # Sin asignar: lista vacía; workspace inexistente: parametros_invalidos.
    vacio = pedir(proc, peticion(2, p.VCI_LISTAR_MAPEOS, workspace="Workspace_1"))
    assert vacio["ok"] is True and vacio["data"]["mapeos"] == []
    malo = pedir(proc, peticion(3, p.VCI_LISTAR_MAPEOS, workspace="NoExiste"))
    assert malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    # Asignar sin carpeta_relativa (opcional): directorio = RootPath exacto.
    asignar = pedir(proc, peticion(4, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                   workspace="Workspace_1",
                                   nombre_fichero="FB1", formato="SimaticML"))
    assert asignar["ok"] is True, asignar
    assert asignar["data"]["carpeta_relativa"] == "Bloques de programa"
    mapeos = pedir(proc, peticion(5, p.VCI_LISTAR_MAPEOS,
                                  workspace="Workspace_1"))["data"]["mapeos"]
    assert mapeos == [{"nombre_fichero": "FB1", "formato": "SimaticML",
                       "directorio": r"Z:\Compartida VM\\",
                       "estado": "Equal", "objeto": "FB1", "tipo_objeto": "bloque"}]
    # Reasignar en el MISMO workspace con estado Equal: reconecta (connect),
    # no falla con "Files are already mapped.".
    reconectar = pedir(proc, peticion(6, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                      workspace="Workspace_1",
                                      nombre_fichero="FB1", formato="SimaticML"))
    assert reconectar["ok"] is True, reconectar
    assert reconectar["data"]["api"] == "connect"
    assert reconectar["data"]["estado"] == "Equal"
    assert reconectar["data"]["carpeta_relativa"] == "Bloques de programa"
    # RootPath UNC no accesible: parametros_invalidos con mensaje claro.
    unc = pedir(proc, peticion(7, p.VCI_ASIGNAR, plc="PLC_1", bloque="DB1",
                               workspace="ZC_PLANTILLAS",
                               nombre_fichero="DB1", formato="SimaticML"))
    assert unc["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert "no existe en disco" in unc["error"]["mensaje"]
    # Con carpeta_relativa: se acepta y se valida, pero el export real
    # usa el RootPath exacto y la subcarpeta la decide el workspace por
    # tipo (bloque -> "Bloques de programa"), no el argumento pedido.
    pedir(proc, peticion(8, p.VCI_DESASIGNAR, plc="PLC_1", bloque="FB1"))
    con_carpeta = pedir(proc, peticion(9, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                       workspace="Workspace_1",
                                       carpeta_relativa="bloques",
                                       nombre_fichero="FB1", formato="SimaticML"))
    assert con_carpeta["ok"] is True
    assert con_carpeta["data"]["carpeta_relativa"] == "Bloques de programa"
    mapeos2 = pedir(proc, peticion(10, p.VCI_LISTAR_MAPEOS,
                                   workspace="Workspace_1"))["data"]["mapeos"]
    assert mapeos2[0]["directorio"] == r"Z:\Compartida VM\\"


def test_vci_asignar_tabla_y_udt(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    tabla = pedir(proc, peticion(2, p.VCI_ASIGNAR, plc="PLC_1", bloque="Variables",
                                 tipo_objeto="tabla", workspace="Workspace_1",
                                 carpeta_relativa=r"Bloques de programa\2000",
                                 nombre_fichero="Variables", formato="SimaticML"))
    assert tabla["ok"] is True, tabla
    assert tabla["data"]["api"] == "export"
    assert tabla["data"]["tipo_objeto"] == "tabla"
    assert tabla["data"]["carpeta_relativa"] == "Variables PLC"
    assert tabla["data"]["estado"] == "Equal"
    formato_malo = pedir(proc, peticion(3, p.VCI_ASIGNAR, plc="PLC_1",
                                        bloque="Entradas", tipo_objeto="tabla",
                                        workspace="Workspace_1",
                                        nombre_fichero="Entradas",
                                        formato="SimaticSD"))
    assert formato_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    sinc_tabla = pedir(proc, peticion(4, p.VCI_SINCRONIZAR, plc="PLC_1",
                                      bloque="Variables", tipo_objeto="tabla",
                                      modo="workspace_a_proyecto"))
    assert sinc_tabla["ok"] is True
    assert sinc_tabla["data"]["tipo_objeto"] == "tabla"
    assert sinc_tabla["data"]["estado"] == "Equal"
    des_tabla = pedir(proc, peticion(5, p.VCI_DESASIGNAR, plc="PLC_1",
                                     bloque="Variables", tipo_objeto="tabla"))
    assert des_tabla["ok"] is True and des_tabla["data"]["desasignado"] is True
    udt = pedir(proc, peticion(6, p.VCI_ASIGNAR, plc="PLC_1", bloque="TipoMotor",
                               tipo_objeto="udt", workspace="Workspace_1",
                               nombre_fichero="TipoMotor", formato="SimaticSD"))
    assert udt["ok"] is True, udt
    assert udt["data"]["api"] == "export" and udt["data"]["tipo_objeto"] == "udt"
    assert udt["data"]["carpeta_relativa"] == "Tipos de datos PLC"
    sinc_udt = pedir(proc, peticion(7, p.VCI_SINCRONIZAR, plc="PLC_1",
                                    bloque="TipoMotor", tipo_objeto="udt",
                                    modo="proyecto_a_workspace"))
    assert sinc_udt["ok"] is True and sinc_udt["data"]["estado"] == "Equal"
    tipo_malo = pedir(proc, peticion(8, p.VCI_DESASIGNAR, plc="PLC_1",
                                     bloque="TipoMotor", tipo_objeto="otro"))
    assert tipo_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_vci_subcarpeta_real_por_tipo_y_desasignar(proc):
    # Comportamiento verificado en vivo contra TIA V21 (2027-01-01): la
    # subcarpeta la decide el workspace por tipo; el argumento pedido
    # no influye y un connect devuelve la subcarpeta real del mapeo.
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))

    def asignar(id_, plc, bloque, tipo, formato, **extra):
        return pedir(proc, peticion(id_, p.VCI_ASIGNAR, plc=plc, bloque=bloque,
                                    tipo_objeto=tipo, workspace="Workspace_1",
                                    nombre_fichero=bloque, formato=formato, **extra))

    bloque = asignar(2, "PLC_1", "FB1", "bloque", "SimaticML",
                     carpeta_relativa="otra\\inventada")
    assert bloque["data"]["api"] == "export"
    assert bloque["data"]["carpeta_relativa"] == "Bloques de programa"
    reconectar = asignar(3, "PLC_1", "FB1", "bloque", "SimaticML")
    assert reconectar["data"]["api"] == "connect"
    assert reconectar["data"]["estado"] == "Equal"
    assert reconectar["data"]["carpeta_relativa"] == "Bloques de programa"

    tabla = asignar(4, "PLC_1", "Variables", "tabla", "SimaticML")
    assert tabla["data"]["api"] == "export"
    assert tabla["data"]["carpeta_relativa"] == "Variables PLC"
    reconectar_tabla = asignar(5, "PLC_1", "Variables", "tabla", "SimaticML")
    assert reconectar_tabla["data"]["api"] == "connect"
    assert reconectar_tabla["data"]["carpeta_relativa"] == "Variables PLC"
    # La tabla con grupo cae bajo Variables PLC\<grupo>.
    tabla_grupo = asignar(6, "PLC_1", "Salidas", "tabla", "SimaticML")
    assert tabla_grupo["data"]["carpeta_relativa"] == r"Variables PLC\Procesos"

    udt = asignar(7, "PLC_1", "TipoMotor", "udt", "SimaticSD")
    assert udt["data"]["api"] == "export"
    assert udt["data"]["carpeta_relativa"] == "Tipos de datos PLC"
    reconectar_udt = asignar(8, "PLC_1", "TipoMotor", "udt", "SimaticSD")
    assert reconectar_udt["data"]["api"] == "connect"
    assert reconectar_udt["data"]["carpeta_relativa"] == "Tipos de datos PLC"
    udt_grupo = asignar(9, "PLC_1", "TipoBomba", "udt", "SimaticSD")
    assert udt_grupo["data"]["carpeta_relativa"] == r"Tipos de datos PLC\Procesos"

    # vci_sincronizar de los tres tipos deja el estado en Equal.
    for id_, bloque, tipo, modo in (
            (10, "FB1", "bloque", "proyecto_a_workspace"),
            (11, "Variables", "tabla", "workspace_a_proyecto"),
            (12, "TipoMotor", "udt", "proyecto_a_workspace")):
        sinc = pedir(proc, peticion(id_, p.VCI_SINCRONIZAR, plc="PLC_1",
                                    bloque=bloque, tipo_objeto=tipo, modo=modo))
        assert sinc["ok"] is True, sinc
        assert sinc["data"]["estado"] == "Equal"

    # Desasignar borra el mapeo; el siguiente asignar vuelve a export.
    des = pedir(proc, peticion(13, p.VCI_DESASIGNAR, plc="PLC_1", bloque="FB1"))
    assert des["ok"] is True and des["data"]["desasignado"] is True
    mapeos = pedir(proc, peticion(14, p.VCI_LISTAR_MAPEOS,
                                  workspace="Workspace_1"))["data"]["mapeos"]
    assert all(m["objeto"] != "FB1" for m in mapeos)
    reasignar = asignar(15, "PLC_1", "FB1", "bloque", "SimaticML")
    assert reasignar["data"]["api"] == "export"
    assert reasignar["data"]["carpeta_relativa"] == "Bloques de programa"

    # Formato no soportado y tipo_objeto inválido: parametros_invalidos.
    formato_malo = asignar(16, "PLC_1", "DB1", "bloque", "XML")
    assert formato_malo["ok"] is False
    assert formato_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    tipo_malo = asignar(17, "PLC_1", "FB1", "otro", "SimaticML")
    assert tipo_malo["ok"] is False
    assert tipo_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def test_vci_homonimo_entre_plcs(proc):
    # OB1 existe en PLC_1 y en PLC_2: asignar en PLC_1 no debe
    # sincronizar el de PLC_2 (desambiguacion por PLC).
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    asignar = pedir(proc, peticion(2, p.VCI_ASIGNAR, plc="PLC_1", bloque="OB1",
                                   workspace="Workspace_1",
                                   nombre_fichero="OB1", formato="SimaticML"))
    assert asignar["ok"] is True and asignar["data"]["api"] == "export"
    ajeno = pedir(proc, peticion(3, p.VCI_SINCRONIZAR, plc="PLC_2", bloque="OB1",
                                 modo="proyecto_a_workspace"))
    assert ajeno["ok"] is False
    assert ajeno["error"]["tipo"] == p.BLOQUE_NO_ENCONTRADO
    propio = pedir(proc, peticion(4, p.VCI_SINCRONIZAR, plc="PLC_1", bloque="OB1",
                                  modo="proyecto_a_workspace"))
    assert propio["ok"] is True and propio["data"]["estado"] == "Equal"
    asignar2 = pedir(proc, peticion(5, p.VCI_ASIGNAR, plc="PLC_2", bloque="OB1",
                                    workspace="Workspace_1",
                                    nombre_fichero="OB1", formato="SimaticML"))
    assert asignar2["ok"] is True and asignar2["data"]["api"] == "export"
    # Cada homónimo conecta su propio mapeo, no el del otro PLC.
    for id_, plc in ((6, "PLC_1"), (7, "PLC_2")):
        reconectar = pedir(proc, peticion(id_, p.VCI_ASIGNAR, plc=plc, bloque="OB1",
                                          workspace="Workspace_1",
                                          nombre_fichero="OB1", formato="SimaticML"))
        assert reconectar["ok"] is True, reconectar
        assert reconectar["data"]["api"] == "connect"
        assert reconectar["data"]["carpeta_relativa"] == "Bloques de programa"
    # Desasignar el de PLC_1 no borra el de PLC_2.
    pedir(proc, peticion(8, p.VCI_DESASIGNAR, plc="PLC_1", bloque="OB1"))
    queda = pedir(proc, peticion(9, p.VCI_ASIGNAR, plc="PLC_2", bloque="OB1",
                                 workspace="Workspace_1",
                                 nombre_fichero="OB1", formato="SimaticML"))
    assert queda["data"]["api"] == "connect"


def test_vci_duplicado_en_otro_workspace_y_carpeta_invalida(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    asignar = pedir(proc, peticion(2, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                   workspace="Workspace_1",
                                   nombre_fichero="FB1", formato="SimaticML"))
    assert asignar["ok"] is True and asignar["data"]["api"] == "export"
    duplicado = pedir(proc, peticion(3, p.VCI_ASIGNAR, plc="PLC_1", bloque="FB1",
                                     workspace="ZC_PLANTILLAS",
                                     nombre_fichero="FB1", formato="SimaticML"))
    assert duplicado["ok"] is False
    assert duplicado["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert "Files are already mapped." in duplicado["error"]["mensaje"]
    invalida = pedir(proc, peticion(4, p.VCI_ASIGNAR, plc="PLC_1", bloque="DB1",
                                    workspace="Workspace_1",
                                    carpeta_relativa=r"..\fuera",
                                    nombre_fichero="DB1", formato="SimaticML"))
    assert invalida["error"]["tipo"] == p.PARAMETROS_INVALIDOS


def _worker_directo():
    import argparse

    from demo_app.fake_worker import FakeWorker
    args = argparse.Namespace(journal=None, permitir_escritura=True,
                              permitir_crear=False, linea_invalida=False,
                              morir_despues=False, simular_fallo_silencioso=False)
    worker = FakeWorker(args)
    worker.conectado_pid = 4321
    return worker


def test_vci_asignar_unequal_sincroniza_y_falta_fichero_exporta():
    worker = _worker_directo()
    base = {"plc": "PLC_1", "bloque": "FB1", "workspace": "Workspace_1",
            "nombre_fichero": "FB1", "formato": "SimaticML"}
    assert worker.op_vci_asignar(base)["api"] == "export"
    mapeo = worker.workspaces[0]["mapeos"][0]
    mapeo["estado"] = "Unequal"
    resultado = worker.op_vci_asignar(base)
    assert resultado["api"] == "synchronize"
    assert resultado["estado"] == "Equal"
    assert resultado["carpeta_relativa"] == "Bloques de programa"
    assert mapeo["estado"] == "Equal"
    mapeo["estado"] = "WorkspaceFileMissing"
    resultado2 = worker.op_vci_asignar(base)
    assert resultado2["api"] == "export"
    assert resultado2["estado"] == "Equal"
    assert resultado2["carpeta_relativa"] == "Bloques de programa"
    assert worker.workspaces[0]["mapeos"][0]["estado"] == "Equal"


def test_insertar_copia_maestra(proc):
    pedir(proc, peticion(1, p.CONECTAR, pid=4321))
    # FB_PLANTILLA es un bloque: destino por defecto "bloque".
    insertar = pedir(proc, peticion(2, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                    biblioteca="proyecto", copia="FB_PLANTILLA",
                                    grupo="", modo="rename"))
    assert insertar["ok"] is True
    assert insertar["data"]["nombre"] == "FB_PLANTILLA"
    assert insertar["data"]["destino"] == "bloque"
    assert isinstance(insertar["data"]["numero"], int)
    bloques = pedir(proc, peticion(3, p.LISTAR_BLOQUES, plc="PLC_1"))["data"]["bloques"]
    assert any(b["nombre"] == "FB_PLANTILLA" for b in bloques)
    # SCADA_PROF es un dispositivo (DeviceImpl): en destino bloque debe
    # fallar con parametros_invalidos, no con la excepcion cruda de Openness.
    bloque_malo = pedir(proc, peticion(4, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                       biblioteca="proyecto", copia="SCADA_PROF",
                                       grupo="", modo="rename"))
    assert bloque_malo["ok"] is False
    assert bloque_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert "Siemens.Engineering.HW.DeviceImpl" in bloque_malo["error"]["mensaje"]
    assert "dispositivo" in bloque_malo["error"]["mensaje"]
    # ...y con destino dispositivo (sin plc) inserta.
    dispositivo = pedir(proc, peticion(5, p.INSERTAR_COPIA_MAESTRA,
                                       biblioteca="proyecto", copia="SCADA_PROF",
                                       destino="dispositivo",
                                       modo="throw_if_exists"))
    assert dispositivo["ok"] is True, dispositivo
    assert dispositivo["data"]["destino"] == "dispositivo"
    assert dispositivo["data"]["nombre"] == "SCADA_PROF"
    # CreateFrom(MasterCopy) de hardware no admite MasterCopyMode, pero
    # 'rename' se acepta: inserta y, sin 'nombre', TIA da un nombre
    # automatico ante el conflicto (SCADA_PROF_1).
    modo_hw = pedir(proc, peticion(6, p.INSERTAR_COPIA_MAESTRA,
                                   biblioteca="proyecto", copia="SCADA_PROF",
                                   destino="dispositivo", modo="rename"))
    assert modo_hw["ok"] is True, modo_hw
    assert modo_hw["data"]["nombre"] == "SCADA_PROF_1"
    # Con 'nombre' explicito (rename tras CreateFrom) devuelve el nuevo.
    con_nombre = pedir(proc, peticion(11, p.INSERTAR_COPIA_MAESTRA,
                                      biblioteca="proyecto", copia="SCADA_PROF",
                                      destino="dispositivo", modo="rename",
                                      nombre="PRUEBA_SCADA_01"))
    assert con_nombre["ok"] is True, con_nombre
    assert con_nombre["data"]["nombre"] == "PRUEBA_SCADA_01"
    # Repetir el mismo nombre: duplicado tipado, no error_interno.
    duplicado = pedir(proc, peticion(12, p.INSERTAR_COPIA_MAESTRA,
                                     biblioteca="proyecto", copia="SCADA_PROF",
                                     destino="dispositivo", modo="rename",
                                     nombre="PRUEBA_SCADA_01"))
    assert duplicado["ok"] is False
    assert duplicado["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert "PRUEBA_SCADA_01" in duplicado["error"]["mensaje"]
    # 'replace' en hardware sigue sin aplicar (sin sobrecarga con modo).
    replace_hw = pedir(proc, peticion(13, p.INSERTAR_COPIA_MAESTRA,
                                      biblioteca="proyecto", copia="SCADA_PROF",
                                      destino="dispositivo", modo="replace"))
    assert replace_hw["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    # 'nombre' en destino bloque: devuelve y registra el nombre pedido.
    bloque_nombre = pedir(proc, peticion(14, p.INSERTAR_COPIA_MAESTRA,
                                         plc="PLC_1", biblioteca="proyecto",
                                         copia="FB_PLANTILLA", grupo="",
                                         modo="rename", nombre="FB_RENOMBRADO"))
    assert bloque_nombre["ok"] is True, bloque_nombre
    assert bloque_nombre["data"]["nombre"] == "FB_RENOMBRADO"
    bloques2 = pedir(proc, peticion(15, p.LISTAR_BLOQUES, plc="PLC_1"))["data"]["bloques"]
    assert any(b["nombre"] == "FB_RENOMBRADO" for b in bloques2)
    inexistente = pedir(proc, peticion(7, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                       biblioteca="proyecto", copia="NO_HAY",
                                       grupo="", modo="rename"))
    assert inexistente["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    modo_malo = pedir(proc, peticion(8, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                     biblioteca="proyecto", copia="FB_PLANTILLA",
                                     grupo="", modo="otro"))
    assert modo_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    destino_malo = pedir(proc, peticion(9, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                        biblioteca="proyecto", copia="FB_PLANTILLA",
                                        grupo="", modo="rename", destino="otro"))
    assert destino_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    # Bloque con destino udt: tipo incompatible.
    udt_malo = pedir(proc, peticion(10, p.INSERTAR_COPIA_MAESTRA, plc="PLC_1",
                                    biblioteca="proyecto", copia="FB_PLANTILLA",
                                    grupo="", modo="rename", destino="udt"))
    assert udt_malo["error"]["tipo"] == p.PARAMETROS_INVALIDOS
    assert "PlcBlock" in udt_malo["error"]["mensaje"]


def test_escrituras_vci_prohibidas_sin_flag():
    with lanzar() as proc:
        pedir(proc, peticion(1, p.CONECTAR, pid=4321))
        for op, args in [
            (p.VCI_ASIGNAR, {"plc": "PLC_1", "bloque": "FB1", "workspace": "Workspace_1",
                             "carpeta_relativa": "bloques", "nombre_fichero": "FB1",
                             "formato": "SimaticML"}),
            (p.VCI_SINCRONIZAR, {"plc": "PLC_1", "bloque": "FB1",
                                  "modo": "proyecto_a_workspace"}),
            (p.VCI_DESASIGNAR, {"plc": "PLC_1", "bloque": "FB1"}),
            (p.INSERTAR_COPIA_MAESTRA, {"plc": "PLC_1", "biblioteca": "proyecto",
                                         "copia": "SCADA_PROF", "grupo": "",
                                         "modo": "rename"}),
        ]:
            respuesta = pedir(proc, peticion(2, op, **args))
            assert respuesta["ok"] is False, op
            assert respuesta["error"]["tipo"] == p.ESCRITURA_NO_PERMITIDA, op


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


def test_bom_utf8_inicial_no_rompe_la_primera_peticion(proc):
    # Mismo criterio que worker/Program.cs (QuitarBomInicial): el BOM
    # UTF-8 (EF BB BF) al inicio de la primera línea no debe dar
    # mensaje_invalido; la segunda línea, sin BOM, tampoco. Una línea
    # que tras quitar el BOM queda en blanco se ignora sin respuesta.
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write("\ufeff" + json.dumps(peticion(1, p.PING)) + "\n")
    proc.stdin.flush()
    primera = json.loads(proc.stdout.readline())
    assert primera["ok"] is True and primera["id"] == 1
    proc.stdin.write("\ufeff\n")
    proc.stdin.flush()
    proc.stdin.write(json.dumps(peticion(2, p.PING)) + "\n")
    proc.stdin.flush()
    segunda = json.loads(proc.stdout.readline())
    assert segunda["ok"] is True and segunda["id"] == 2
