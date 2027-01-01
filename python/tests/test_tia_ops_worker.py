"""Fase 2: tia_ops_worker espejo de zc_suite.tia_ops contra el fake.

Verifica formas primitivas exactas (PARIDAD.md), validaciones literales,
TRADUCCIONES_SDK, transaccion (cuerpo/commit), ocupado y TIA cerrado.
"""
import sys
import threading
from pathlib import Path

import pytest

from demo_app import protocolo as p
from demo_app.cliente import Cliente
from demo_app.tia_ops_worker import (
    AVISO_TIA_CERRADO,
    TRADUCCIONES_SDK,
    OperacionError,
    TransaccionError,
    abrir_proyecto,
    aplicar_cambios,
    cambiar_propiedad,
    cambiar_valor,
    compilar_bloques,
    compilar_plc,
    escanear_bloques,
    escanear_tablas_tags,
    escanear_tipos_de_usuario,
    exportar_bloques,
    exportar_tablas,
    importar_bloques,
    importar_tablas,
    info_proyecto,
    leer_bloques,
    leer_constantes,
    listar_plcs,
    mensaje_operador,
    renombrar,
    transaccion,
    validar_nombre,
    validar_numero,
)

PYTHON_DIR = Path(__file__).resolve().parents[1]


def _cliente(extra=None):
    comando = [sys.executable, "-m", "demo_app.fake_worker",
               "--permitir-escritura", "--permitir-crear"]
    if extra:
        comando += extra
    return Cliente(comando, cwd=str(PYTHON_DIR), timeout_default=10)


@pytest.fixture
def cliente():
    with _cliente() as c:
        assert c.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        yield c


def test_listar_plcs_forma_plana(cliente):
    plcs = listar_plcs(cliente)
    assert plcs == [
        {"nombre": "PLC_1", "designacion": "CPU 1511"},
        {"nombre": "PLC_2", "designacion": ""},
    ]


def test_info_proyecto_forma(cliente):
    info = info_proyecto(cliente)
    assert info["nombre"] == "PruebaCopiado"
    assert info["ruta"].endswith("PruebaCopiado.ap21")


def test_escanear_tablas_tags_forma(cliente):
    tablas = escanear_tablas_tags(cliente, "PLC_1")
    assert tablas == [
        {"nombre": "Variables", "ruta": ""},
        {"nombre": "Entradas", "ruta": ""},
        {"nombre": "Salidas", "ruta": "Procesos"},
    ]


def test_escanear_bloques_forma_dto(cliente):
    bloques = escanear_bloques(cliente, "PLC_1")
    assert [b["nombre"] for b in bloques] == ["OB1", "FB1", "DB1"]
    assert all({"nombre", "numero", "tipo", "ruta", "extended"} <= set(b) for b in bloques)
    assert all({"title", "author", "version", "programming_language",
                "memory_layout"} <= set(b["extended"]) for b in bloques)


def test_leer_bloques_orden_y_salta_inexistentes(cliente):
    bloques = leer_bloques(cliente, "PLC_1", ["DB1", "NO_EXISTE", "OB1"])
    assert [b["nombre"] for b in bloques] == ["DB1", "OB1"]


def test_escanear_tipos_de_usuario_forma(cliente):
    tipos = escanear_tipos_de_usuario(cliente, "PLC_1")
    assert [t["nombre"] for t in tipos] == ["TipoMotor", "TipoBomba"]
    assert all(t["tipo"] == "UDT" and t["numero"] is None for t in tipos)


def test_validar_numero_reglas():
    assert validar_numero(0) == 0
    assert validar_numero("123") == 123
    for invalido in (None, True, -1, "1.5", "abc"):
        with pytest.raises(OperacionError) as exc:
            validar_numero(invalido)
        assert f"se recibio {invalido!r}" in str(exc.value)
        assert "Debe ser un numero entero (0, 1, 2, ...)." in str(exc.value)


def test_validar_nombre_reglas():
    assert validar_nombre(" FB1 ") == "FB1"
    for invalido in (None, "", "   ", 42):
        with pytest.raises(OperacionError) as exc:
            validar_nombre(invalido)
        assert "Debe ser una cadena no vacia." in str(exc.value)


def test_cambiar_propiedad_dentro_transaccion(cliente):
    with transaccion(cliente, "test"):
        resultado = cambiar_propiedad(cliente, "PLC_1", "FB1", "Number", 7)
    assert resultado == {"bloque": "FB1", "propiedad": "Number", "valor": 7}
    assert [b["nombre"] for b in escanear_bloques(cliente, "PLC_1")].count("FB1") == 1


def test_cambiar_propiedad_propiedad_no_editable(cliente):
    with pytest.raises(OperacionError) as exc:
        cambiar_propiedad(cliente, "PLC_1", "FB1", "Title", "x")
    assert "La propiedad 'Title' de un bloque no se puede cambiar." in str(exc.value)
    assert "['Name', 'Number']" in str(exc.value)


def test_aplicar_cambios_orden_number_name_y_nombre_original(cliente):
    with transaccion(cliente, "lote"):
        resultado = aplicar_cambios(cliente, "PLC_1", "FB1", {"Name": "FB9", "Number": 9})
    assert resultado["bloque"] == "FB1"
    assert resultado["cambios"] == [
        {"propiedad": "Number", "valor": 9},
        {"propiedad": "Name", "valor": "FB9"},
    ]
    assert any(b["nombre"] == "FB9" for b in escanear_bloques(cliente, "PLC_1"))


def test_aplicar_cambios_claves_desconocidas(cliente):
    with transaccion(cliente, "lote"), pytest.raises(OperacionError) as exc:
        aplicar_cambios(cliente, "PLC_1", "FB1", {"Title": "x"})
    assert "Propiedades de bloque no editables: ['Title']" in str(exc.value)


def test_transaccion_cuerpo_falla_relanza_original_y_revierte(cliente):
    # El cuerpo falla: la excepcion ORIGINAL sube (no TransaccionError) y
    # la transaccion queda revertida (cambiar_propiedad ya no funciona).
    with pytest.raises(ValueError), transaccion(cliente, "falla"):
        raise ValueError("fallo del cuerpo")
    with pytest.raises(OperacionError):
        cambiar_propiedad(cliente, "PLC_1", "FB1", "Number", 5)


def test_transaccion_commit_falla_rollback(cliente, monkeypatch):
    # Confirmar falla: rollback y TransaccionError de commit.
    original = Cliente.enviar

    def enviar_fallido(self, op, args=None, timeout=None):
        if op == p.TRANSACCION_CONFIRMAR:
            return p.respuesta_error(1, p.ERROR_INTERNO, "commit roto")
        return original(self, op, args, timeout)

    monkeypatch.setattr(Cliente, "enviar", enviar_fallido)
    with pytest.raises(TransaccionError) as exc, transaccion(cliente, "commit"):
        pass
    assert "Fallo del commit de la transaccion 'commit'" in str(exc.value)
    assert "rollback dejo el proyecto como estaba" in str(exc.value)


def test_leer_constantes_forma(cliente):
    assert leer_constantes(cliente, "PLC_1", "Variables") == [
        {"nombre": "POTENCIA", "valor": "10"},
        {"nombre": "TIEMPO", "valor": "30"},
    ]


def test_constantes_no_encontradas(cliente):
    with pytest.raises(OperacionError) as exc:
        leer_constantes(cliente, "PLC_1", "Inexistente")
    assert "Tabla 'Inexistente' no encontrada en el PLC." in str(exc.value)
    with transaccion(cliente, "const"), pytest.raises(OperacionError) as exc:
        cambiar_valor(cliente, "PLC_1", "Variables", "FALTA", "1")
    assert "Constante 'FALTA' no encontrada en la tabla 'Variables'." in str(exc.value)


def test_cambiar_valor_y_renombrar(cliente):
    with transaccion(cliente, "constantes"):
        assert cambiar_valor(cliente, "PLC_1", "Variables", "POTENCIA", "42") == {
            "nombre": "POTENCIA", "valor": "42"}
        assert renombrar(cliente, "PLC_1", "Variables", "TIEMPO", "TIEMPO2") == {
            "nombre": "TIEMPO", "nuevo_nombre": "TIEMPO2"}
    nombres = [c["nombre"] for c in leer_constantes(cliente, "PLC_1", "Variables")]
    assert nombres == ["POTENCIA", "TIEMPO2"]


def test_compilar_plc_y_bloques(cliente):
    assert compilar_plc(cliente, "PLC_1") == {
        "tiene_errores": False, "errores": [], "avisos": [],
        "resumen": "Compiling finished"}
    resultado = compilar_bloques(cliente, "PLC_1", ["FB1", "FALTA"])
    assert resultado["no_encontrados"] == ["FALTA"]
    assert resultado["n_no_encontrados"] == 1
    assert resultado["n_compilados_ok"] == 1
    assert resultado["compilados"][0]["era_inconsistente"] is True
    with pytest.raises(OperacionError) as exc:
        compilar_bloques(cliente, "PLC_1", [])
    assert "Se requiere la lista de bloques a compilar." in str(exc.value)


def test_exportar_importar_bloques_y_tablas(cliente, tmp_path):
    destino = tmp_path / "export"
    resultado = exportar_bloques(cliente, "PLC_1", destino, nombres=["FB1", "FALTA"])
    assert resultado["exportado_a"] == str(destino)
    assert resultado["nombres"] == ["FB1"]
    assert resultado["omitidos"] == ["FALTA"]
    assert resultado["cantidad"] == 1
    assert (destino / "FB1.s7dcl").exists()
    with pytest.raises(OperacionError):
        exportar_bloques(cliente, "PLC_1", destino, nombres=[])
    destino_t = tmp_path / "tablas"
    resultado_t = exportar_tablas(cliente, "PLC_1", destino_t, mantener_estructura=True)
    assert resultado_t["cantidad"] == 3
    origen = tmp_path / "importar"
    (origen / "sub").mkdir(parents=True)
    (origen / "FB1.s7dcl").write_text("x", encoding="utf-8")
    (origen / "sub" / "DB1.s7res").write_text("x", encoding="utf-8")
    importado = importar_bloques(cliente, "PLC_1", origen)
    assert importado["ficheros"] == ["FB1.s7dcl", "sub/DB1.s7res"]
    assert importado["num_ficheros"] == 2
    assert importado["carpeta_destino"] == ""
    origen_t = tmp_path / "importar_tablas"
    (origen_t / "sub").mkdir(parents=True)
    (origen_t / "Variables.xml").write_text("x", encoding="utf-8")
    (origen_t / "sub" / "Entradas.xml").write_text("x", encoding="utf-8")
    (origen_t / "nota.txt").write_text("x", encoding="utf-8")
    importado_t = importar_tablas(cliente, "PLC_1", origen_t)
    assert importado_t["ficheros"] == ["Variables.xml", "nota.txt", "sub/Entradas.xml"]
    assert importado_t["num_ficheros"] == 3
    assert importado_t["carpeta_destino"] == ""
    assert importado_t["fallos"] == []


def test_abrir_proyecto_exige_fichero_en_disco(cliente, tmp_path):
    with pytest.raises(OperacionError) as exc:
        abrir_proyecto(cliente, str(tmp_path / "no_existe.ap21"))
    assert "El archivo de proyecto no existe" in str(exc.value)
    fichero = tmp_path / "Prueba.ap21"
    fichero.write_text("", encoding="utf-8")
    assert abrir_proyecto(cliente, str(fichero)) == {"abierto": True, "ruta": str(fichero)}


def test_traducciones_sdk_por_entrada():
    assert len(TRADUCCIONES_SDK) == 2
    assert mensaje_operador(Exception("no matching TIA Portal version")) == \
        TRADUCCIONES_SDK[0][1]
    assert mensaje_operador(Exception("OpennessAccessException: denied")) == \
        TRADUCCIONES_SDK[1][1]
    assert mensaje_operador(Exception("otra cosa")) == "otra cosa"


def test_ocupado_segunda_peticion():
    with _cliente() as cliente:
        assert cliente.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        resultados = {}

        def lenta():
            resultados["lenta"] = cliente.enviar(p.DORMIR, {"segundos": 1.5})

        hilo = threading.Thread(target=lenta)
        hilo.start()
        while not cliente.ocupado():
            pass
        segunda = cliente.enviar(p.PING)
        assert segunda.ok is False
        assert segunda.error.tipo == p.OCUPADO
        assert "Hay un trabajo en curso" in segunda.error.mensaje
        hilo.join()
        assert resultados["lenta"].ok is True


def test_progreso_callback(cliente):
    eventos = []
    cliente.poner_callback_progreso(lambda e: eventos.append(e))
    leer_bloques(cliente, "PLC_1", ["OB1", "FB1"])
    assert len(eventos) == 2
    assert all(e["evento"] == "progreso" for e in eventos)
    assert eventos[-1]["actual"] == 2 and eventos[-1]["total"] == 2


def test_tia_cerrado_timeout_aviso():
    # Timeout/worker_muerto -> AVISO_TIA_CERRADO (mismo aviso que la app).
    class Falso:
        def enviar(self, op, args=None, timeout=None):
            return p.respuesta_error(1, p.TIMEOUT, "timeout de 1s")

    with pytest.raises(OperacionError) as exc:
        escanear_bloques(Falso(), "PLC_1")
    assert str(exc.value) == AVISO_TIA_CERRADO


def test_timeout_reconecta_solo_recordando_pid(cliente):
    # Tras un timeout el cliente relanza y reconecta solo al pid recordado.
    assert cliente.enviar(p.DORMIR, {"segundos": 5}, timeout=0.2).error.tipo == p.TIMEOUT
    assert cliente.pid_conectado == 4321
    assert escanear_bloques(cliente, "PLC_1")[0]["nombre"] == "OB1"
