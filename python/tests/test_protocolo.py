"""Tests del protocolo: serialización, parseo y validación tipada."""

import json
import re
from pathlib import Path

import pytest

from demo_app import protocolo as p

RUTA_PROTOCOLO_CS = Path(__file__).resolve().parents[2] / "worker" / "Protocolo.cs"


def test_tipos_error_coinciden_con_el_worker_csharp():
    """Python y C# definen el MISMO conjunto de tipos de error.

    El test LEE worker/Protocolo.cs y extrae las constantes de TiposError
    (no están hardcodeadas aquí): si alguien añade un tipo en un solo lado,
    el contrato se rompe en este test.
    """
    texto = RUTA_PROTOCOLO_CS.read_text(encoding="utf-8")
    clase = texto.split("class TiposError", 1)[1]
    tipos_cs = set(re.findall(r'public const string \w+ = "([^"]+)";', clase))
    assert tipos_cs, "no se encontraron constantes en TiposError del C#"
    assert tipos_cs == set(p.TIPOS_ERROR_WORKER)


def test_version_es_cadena():
    assert isinstance(p.VERSION, str) and p.VERSION


def test_todas_las_ops_tienen_args_requeridos_definidos():
    assert set(p.ARGS_REQUERIDOS) == set(p.TODAS_LAS_OPS)
    assert len(p.TODAS_LAS_OPS) == 14


def test_roundtrip_peticion():
    peticion = p.Peticion(id=7, op=p.LISTAR_BLOQUES, args={"plc": "PLC_1"})
    linea = p.serializar_peticion(peticion)
    assert p.parsear_peticion(linea) == peticion


def test_peticion_sin_args_es_valida():
    peticion = p.Peticion(id=1, op=p.PING)
    assert p.parsear_peticion(p.serializar_peticion(peticion)) == peticion


@pytest.mark.parametrize(
    "linea",
    [
        "esto no es json",
        "",
        "[1, 2, 3]",
        '{"id": "siete", "op": "ping"}',
        '{"id": true, "op": "ping"}',
        '{"id": 1}',
        '{"id": 1, "op": 5}',
        '{"id": 1, "op": "ping", "args": "no-es-dict"}',
    ],
)
def test_peticion_malformada(linea):
    with pytest.raises(p.ErrorProtocolo):
        p.parsear_peticion(linea)


def test_operacion_desconocida():
    with pytest.raises(p.OperacionDesconocida):
        p.parsear_peticion('{"id": 1, "op": "borrar_todo"}')


def test_falta_argumento_requerido():
    with pytest.raises(p.ParametrosInvalidos):
        p.parsear_peticion('{"id": 1, "op": "listar_bloques", "args": {}}')


def test_roundtrip_respuesta_ok():
    respuesta = p.respuesta_ok(3, {"plcs": ["PLC_1"]})
    linea = p.serializar_respuesta(respuesta)
    leida = p.parsear_respuesta(linea)
    assert leida == respuesta
    assert leida.ok is True
    assert leida.data == {"plcs": ["PLC_1"]}


def test_roundtrip_respuesta_error():
    respuesta = p.respuesta_error(4, p.TIMEOUT, "tarde")
    leida = p.parsear_respuesta(p.serializar_respuesta(respuesta))
    assert leida == respuesta
    assert leida.ok is False
    assert leida.error is not None
    assert leida.error.tipo == p.TIMEOUT
    assert leida.error.mensaje == "tarde"


@pytest.mark.parametrize(
    "linea",
    [
        "basura",
        '{"id": 1}',
        '{"id": 1, "ok": "si"}',
        '{"id": 1, "ok": false}',
        '{"id": 1, "ok": false, "error": {"mensaje": "sin tipo"}}',
        '{"id": 1, "ok": false, "error": {"tipo": "x"}}',
        '{"id": "uno", "ok": true}',
    ],
)
def test_respuesta_malformada(linea):
    with pytest.raises(p.MensajeInvalido):
        p.parsear_respuesta(linea)


def test_respuesta_error_sin_data_serializa_sin_data():
    linea = p.serializar_respuesta(p.respuesta_error(1, p.NO_CONECTADO, "ajá"))
    data = json.loads(linea)
    assert data == {"id": 1, "ok": False, "error": {"tipo": p.NO_CONECTADO, "mensaje": "ajá"}}
