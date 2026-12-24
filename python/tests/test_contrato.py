"""Contrato: el worker falso acepta los mismos mensajes que define el protocolo.

Casos numerados C1..C15, uno por operación; los mismos números aparecen en
docs/PROTOCOLO.md y se reutilizarán en las pruebas manuales de Windows.
"""

import sys
from pathlib import Path

import pytest

from demo_app import protocolo as p
from demo_app.cliente import Cliente

PYTHON_DIR = Path(__file__).resolve().parents[1]

# (número, op, args, precondition, esperado)
# esperado: ("ok", claves_data) o ("error", tipo)
CASOS_DE_CONTRATO: list[tuple] = [
    ("C1", p.PING, {}, None, ("ok", {"version", "entorno", "resolvedor", "pid",
                                     "ruta_instalacion_tia"})),
    ("C2", p.PORTALES, {}, None, ("ok", {"procesos"})),
    ("C3", p.CONECTAR, {"pid": 4321}, None, ("ok", {"pid", "proyecto", "modo"})),
    ("C4", p.PROYECTO_INFO, {}, "conectado", ("ok", {"nombre", "ruta"})),
    ("C5", p.LISTAR_PLCS, {}, "conectado", ("ok", {"plcs"})),
    ("C6", p.LISTAR_BLOQUES, {"plc": "PLC_1"}, "conectado", ("ok", {"bloques"})),
    ("C7", p.LISTAR_BIBLIOTECAS, {}, "conectado", ("ok", {"bibliotecas"})),
    ("C8", p.EXPORTAR_BLOQUE, {"plc": "PLC_1", "bloque": "FB1", "carpeta": None},
     "conectado", ("ok", {"ruta", "bytes"})),
    ("C9", p.DORMIR, {"segundos": 0.05}, None, ("ok", {"durmio"})),
    ("C10", p.TRANSACCION_INICIAR, {"texto": "contrato"}, "conectado", ("ok", {"texto"})),
    # C11: Name es una de las dos propiedades escribibles verificadas en zc
    # (PROPIEDADES_EDITABLES = {"Name", "Number"}, bloques.py:58). El caso usa
    # Name con cadena no vacía; la validación de Number (entero) y los
    # rechazos de tipo se cubren en test_fake_worker
    # ::test_cambiar_propiedad_valida_tipos. El comportamiento REAL de TIA
    # con SetAttribute("Name") se confirma en Windows.
    ("C11", p.CAMBIAR_PROPIEDAD,
     {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor": "FB1_nuevo"},
     "transaccion", ("ok", {"plc", "bloque", "propiedad", "valor_anterior", "valor"})),
    ("C12", p.TRANSACCION_CONFIRMAR, {}, "transaccion", ("ok", {"confirmada", "texto"})),
    # tras confirmar no hay transacción activa: revertir debe dar error tipado
    ("C13", p.TRANSACCION_REVERTIR, {}, None, ("error", p.TRANSACCION_NO_ACTIVA)),
    ("C14", p.CREAR_PROYECTO, {"carpeta": None, "nombre": "ProyectoContrato"},
     None, ("ok", {"nombre", "ruta"})),
    ("C15", p.LISTAR_ATRIBUTOS, {"plc": "PLC_1", "bloque": "FB1"}, "conectado",
     ("ok", {"atributos"})),
]


def test_el_contrato_cubre_todas_las_ops():
    ops_del_contrato = {caso[1] for caso in CASOS_DE_CONTRATO}
    assert ops_del_contrato == set(p.TODAS_LAS_OPS)
    assert len(CASOS_DE_CONTRATO) == 15


@pytest.mark.parametrize("numero,op,args,pre,esperado", CASOS_DE_CONTRATO,
                         ids=[c[0] for c in CASOS_DE_CONTRATO])
def test_caso_de_contrato(numero, op, args, pre, esperado, tmp_path):
    if "carpeta" in args and args["carpeta"] is None:
        args = dict(args)
        args["carpeta"] = str(tmp_path)
    with Cliente(
        [sys.executable, "-m", "demo_app.fake_worker", "--permitir-escritura", "--permitir-crear"],
        cwd=str(PYTHON_DIR),
        timeout_default=10,
    ) as cliente:
        if pre in ("conectado", "transaccion"):
            assert cliente.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        if pre == "transaccion":
            assert cliente.enviar(p.TRANSACCION_INICIAR, {"texto": "previa"}).ok is True

        respuesta = cliente.enviar(op, args)
        modo, detalle = esperado
        if modo == "ok":
            assert respuesta.ok is True, respuesta.error
            assert detalle <= set(respuesta.data), respuesta.data
        else:
            assert respuesta.ok is False
            assert respuesta.error is not None
            assert respuesta.error.tipo == detalle

        if op == p.CREAR_PROYECTO:
            destino = tmp_path / "ProyectoContrato"
            assert destino.is_dir()
            assert (destino / "proyecto_simulado.txt").exists()

        if op == p.LISTAR_PLCS:
            # Cada PLC lleva su posición en los grupos de dispositivos.
            assert respuesta.data["plcs"], "listar_plcs devolvió cero PLCs"
            assert all({"nombre", "grupo", "ruta"} <= set(plc)
                       for plc in respuesta.data["plcs"])

        if op == p.LISTAR_ATRIBUTOS:
            assert respuesta.data["atributos"], "listar_atributos devolvió cero atributos"
            assert all({"nombre", "acceso"} <= set(atributo)
                       for atributo in respuesta.data["atributos"])
