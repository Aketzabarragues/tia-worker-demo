"""Contrato: el worker falso acepta los mismos mensajes que define el protocolo.

Casos numerados C1..C28, uno por operación; los mismos números aparecen en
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
    ("C16", p.ESCANEAR_BLOQUES, {"plc": "PLC_1"}, "conectado",
     ("ok", {"bloques", "duracion_ms"})),
    ("C17", p.VCI_LISTAR_WORKSPACES, {}, "conectado", ("ok", {"workspaces"})),
    ("C18", p.VCI_FORMATOS, {"plc": "PLC_1", "bloque": "FB1"}, "conectado",
     ("ok", {"plc", "bloque", "formatos"})),
    ("C19", p.LISTAR_COPIAS_MAESTRAS, {"biblioteca": "proyecto"}, "conectado",
     ("ok", {"biblioteca", "copias_maestras"})),
    ("C20", p.ABRIR_BIBLIOTECA, {"ruta": r"C:\Librerias\Global.al21"},
     "conectado", ("ok", {"nombre", "ruta", "copias_maestras"})),
    # C21 sin carpeta_relativa: es opcional (solo carpeta de trabajo;
    # ConnectObject recibe el RootPath exacto del workspace).
    ("C21", p.VCI_ASIGNAR, {"plc": "PLC_1", "bloque": "FB1",
                             "workspace": "Workspace_1",
                             "nombre_fichero": "FB1", "formato": "SimaticML"},
     "conectado", ("ok", {"workspace", "archivo", "estado"})),
    ("C25", p.VCI_LISTAR_MAPEOS, {"workspace": "Workspace_1"},
     "conectado", ("ok", {"workspace", "mapeos"})),
    # C22/C23 necesitan un bloque ya asignado: la precondition "asignado"
    # hace conectar + vci_asignar antes de la operación del caso.
    ("C22", p.VCI_SINCRONIZAR, {"plc": "PLC_1", "bloque": "FB1",
                                 "modo": "proyecto_a_workspace"},
     "asignado", ("ok", {"plc", "bloque", "modo", "estado"})),
    ("C23", p.VCI_DESASIGNAR, {"plc": "PLC_1", "bloque": "FB1"},
     "asignado", ("ok", {"plc", "bloque", "workspace", "desasignado"})),
    # C24 usa FB_PLANTILLA (bloque): SCADA_PROF es un dispositivo
    # (DeviceImpl), no insertable en PlcBlockComposition.
    ("C24", p.INSERTAR_COPIA_MAESTRA, {"plc": "PLC_1", "biblioteca": "proyecto",
                                        "copia": "FB_PLANTILLA", "grupo": "",
                                        "modo": "rename"},
     "conectado", ("ok", {"plc", "nombre", "numero", "grupo"})),
    ("C26", p.ESCANEAR_TABLAS_TAGS, {"plc": "PLC_1"}, "conectado",
     ("ok", {"tablas", "duracion_ms"})),
    ("C27", p.ESCANEAR_TIPOS_USUARIO, {"plc": "PLC_1"}, "conectado",
     ("ok", {"tipos", "duracion_ms"})),
    ("C28", p.LISTAR_DISPOSITIVOS, {}, "conectado", ("ok", {"dispositivos"})),
    ("C29", p.LEER_BLOQUES, {"plc": "PLC_1", "nombres": ["FB1", "FALTA"]},
     "conectado", ("ok", {"bloques"})),
    ("C30", p.APLICAR_CAMBIOS, {"plc": "PLC_1", "bloque": "FB1",
                                "cambios": {"Number": 3}},
     "transaccion", ("ok", {"bloque", "cambios"})),
    ("C31", p.COMPILAR_PLC, {"plc": "PLC_1"}, "conectado",
     ("ok", {"tiene_errores", "errores", "avisos", "resumen"})),
    ("C32", p.COMPILAR_BLOQUES, {"plc": "PLC_1", "nombres": ["FB1", "FALTA"]},
     "conectado", ("ok", {"compilados", "sin_cambios", "no_encontrados", "errores",
                          "con_errores", "n_compilados_ok", "n_compilados_error",
                          "n_sin_cambios", "n_no_encontrados", "n_errores"})),
    ("C33", p.LEER_CONSTANTES, {"plc": "PLC_1", "tabla": "Variables"},
     "conectado", ("ok", {"constantes"})),
    ("C34", p.CAMBIAR_VALOR, {"plc": "PLC_1", "tabla": "Variables",
                              "nombre": "POTENCIA", "valor": "42"},
     "transaccion", ("ok", {"nombre", "valor"})),
    ("C35", p.RENOMBRAR_CONSTANTE, {"plc": "PLC_1", "tabla": "Variables",
                                    "nombre": "TIEMPO", "nuevo_nombre": "TIEMPO2"},
     "transaccion", ("ok", {"nombre", "nuevo_nombre"})),
    ("C36", p.EXPORTAR_BLOQUES, {"plc": "PLC_1", "destino": None,
                                 "nombres": ["FB1"], "mantener_estructura": False},
     "conectado", ("ok", {"exportado_a", "cantidad", "nombres", "omitidos"})),
    ("C37", p.EXPORTAR_TABLAS, {"plc": "PLC_1", "destino": None,
                                "mantener_estructura": True},
     "conectado", ("ok", {"exportado_a", "cantidad", "nombres", "omitidos"})),
    ("C38", p.IMPORTAR_BLOQUES, {"plc": "PLC_1", "origen": None},
     "conectado", ("ok", {"importado_de", "carpeta_destino", "num_ficheros", "ficheros"})),
    ("C39", p.IMPORTAR_TABLAS, {"plc": "PLC_1", "origen": None},
     "conectado", ("ok", {"importado_de", "carpeta_destino", "num_ficheros", "ficheros"})),
    ("C40", p.ABRIR_PROYECTO, {"ruta": None}, "conectado", ("ok", {"abierto", "ruta"})),
    ("C41", p.CANCELAR, {}, None, ("ok", {"cancelado"})),
    ("C42", p.ESCANEAR_TIPOS_DE_USUARIO, {"plc": "PLC_1"}, "conectado",
     ("ok", {"tipos", "duracion_ms"})),
]


def test_el_contrato_cubre_todas_las_ops():
    ops_del_contrato = {caso[1] for caso in CASOS_DE_CONTRATO}
    assert ops_del_contrato == set(p.TODAS_LAS_OPS)
    assert len(CASOS_DE_CONTRATO) == 42


@pytest.mark.parametrize("numero,op,args,pre,esperado", CASOS_DE_CONTRATO,
                         ids=[c[0] for c in CASOS_DE_CONTRATO])
def test_caso_de_contrato(numero, op, args, pre, esperado, tmp_path):
    if "carpeta" in args and args["carpeta"] is None:
        args = dict(args)
        args["carpeta"] = str(tmp_path)
    if "destino" in args and args["destino"] is None:
        args = dict(args)
        args["destino"] = str(tmp_path / "export")
    if "origen" in args and args["origen"] is None:
        args = dict(args)
        origen = tmp_path / "importar"
        origen.mkdir(exist_ok=True)
        (origen / "FB1.s7dcl").write_text("x", encoding="utf-8")
        args["origen"] = str(origen)
    if "ruta" in args and args["ruta"] is None:
        args = dict(args)
        fichero = tmp_path / "Prueba.ap21"
        fichero.write_text("", encoding="utf-8")
        args["ruta"] = str(fichero)
    with Cliente(
        [sys.executable, "-m", "demo_app.fake_worker", "--permitir-escritura", "--permitir-crear"],
        cwd=str(PYTHON_DIR),
        timeout_default=10,
    ) as cliente:
        if pre in ("conectado", "transaccion", "asignado"):
            assert cliente.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        if pre == "transaccion":
            assert cliente.enviar(p.TRANSACCION_INICIAR, {"texto": "previa"}).ok is True
        if pre == "asignado":
            assert cliente.enviar(p.VCI_ASIGNAR, {
                "plc": "PLC_1", "bloque": "FB1", "workspace": "Workspace_1",
                "nombre_fichero": "FB1",
                "formato": "SimaticML"}).ok is True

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

        if op == p.LISTAR_DISPOSITIVOS:
            dispositivos = respuesta.data["dispositivos"]
            assert dispositivos, "listar_dispositivos devolvió cero dispositivos"
            assert all({"nombre", "tipo", "numero_items"} <= set(dispositivo)
                       and isinstance(dispositivo["numero_items"], int)
                       for dispositivo in dispositivos)
            scada = next(d for d in dispositivos if d["nombre"] == "SCADA_PROF")
            assert scada["tipo"] == "Siemens.Engineering.HW.DeviceImpl"
            assert scada["numero_items"] == 3

        if op == p.LISTAR_ATRIBUTOS:
            assert respuesta.data["atributos"], "listar_atributos devolvió cero atributos"
            assert all({"nombre", "acceso"} <= set(atributo)
                       for atributo in respuesta.data["atributos"])

        if op == p.ESCANEAR_BLOQUES:
            # Mismo DTO que la suite (bloques.py:384-390): nombre, numero,
            # tipo, ruta y extended con sus cinco claves; duracion_ms numérica.
            assert respuesta.data["bloques"], "escanear_bloques devolvió cero bloques"
            assert isinstance(respuesta.data["duracion_ms"], (int, float))
            assert all(
                {"nombre", "numero", "tipo", "ruta", "extended"} <= set(bloque)
                and {"title", "author", "version", "programming_language",
                     "memory_layout"} <= set(bloque["extended"])
                for bloque in respuesta.data["bloques"]
            )

        if op == p.ESCANEAR_TABLAS_TAGS:
            assert respuesta.data["tablas"], "escanear_tablas_tags devolvió cero tablas"
            assert isinstance(respuesta.data["duracion_ms"], (int, float))
            assert all({"nombre", "ruta"} <= set(tabla)
                       for tabla in respuesta.data["tablas"])

        if op == p.ESCANEAR_TIPOS_USUARIO:
            assert respuesta.data["tipos"], "escanear_tipos_usuario devolvió cero tipos"
            assert isinstance(respuesta.data["duracion_ms"], (int, float))
            assert all(
                {"nombre", "numero", "tipo", "ruta", "extended"} <= set(tipo)
                and tipo["numero"] is None and tipo["tipo"] == "UDT"
                and {"title", "author", "version", "programming_language",
                     "memory_layout"} <= set(tipo["extended"])
                for tipo in respuesta.data["tipos"]
            )

        if op == p.VCI_LISTAR_WORKSPACES:
            assert respuesta.data["workspaces"], "vci_listar_workspaces devolvió cero"
            assert all(
                {"nombre", "root", "idioma", "ruta_biblioteca_global",
                 "objetos_mapeados"} <= set(ws)
                for ws in respuesta.data["workspaces"])

        if op == p.LISTAR_COPIAS_MAESTRAS:
            assert respuesta.data["copias_maestras"], "listar_copias_maestras devolvió cero"
            assert all({"nombre", "autor", "carpeta", "tipo", "contenido"}
                       <= set(copia)
                       for copia in respuesta.data["copias_maestras"])
            scada = next(c for c in respuesta.data["copias_maestras"]
                         if c["nombre"] == "SCADA_PROF")
            assert scada["tipo"] == "Siemens.Engineering.HW.DeviceImpl"

        if op == p.INSERTAR_COPIA_MAESTRA:
            bloques = cliente.enviar(p.LISTAR_BLOQUES, {"plc": "PLC_1"}).data["bloques"]
            assert any(b["nombre"] == respuesta.data["nombre"] for b in bloques)


def test_destino_dispositivo_y_tipo_incompatible():
    """SCADA_PROF (dispositivo) no entra en bloque; entra en dispositivo."""
    with Cliente(
        [sys.executable, "-m", "demo_app.fake_worker", "--permitir-escritura"],
        cwd=str(PYTHON_DIR),
        timeout_default=10,
    ) as cliente:
        assert cliente.enviar(p.CONECTAR, {"pid": 4321}).ok is True
        bloque = cliente.enviar(p.INSERTAR_COPIA_MAESTRA, {
            "plc": "PLC_1", "biblioteca": "proyecto", "copia": "SCADA_PROF",
            "grupo": "", "modo": "rename"})
        assert bloque.ok is False
        assert bloque.error.tipo == p.PARAMETROS_INVALIDOS
        assert "DeviceImpl" in bloque.error.mensaje
        dispositivo = cliente.enviar(p.INSERTAR_COPIA_MAESTRA, {
            "biblioteca": "proyecto", "copia": "SCADA_PROF",
            "destino": "dispositivo", "modo": "throw_if_exists"})
        assert dispositivo.ok is True, dispositivo.error
        assert dispositivo.data["destino"] == "dispositivo"
        # 'nombre' opcional en hardware: rename tras CreateFrom.
        renombrado = cliente.enviar(p.INSERTAR_COPIA_MAESTRA, {
            "biblioteca": "proyecto", "copia": "SCADA_PROF",
            "destino": "dispositivo", "modo": "rename",
            "nombre": "PRUEBA_SCADA_01"})
        assert renombrado.ok is True, renombrado.error
        assert renombrado.data["nombre"] == "PRUEBA_SCADA_01"
        duplicado = cliente.enviar(p.INSERTAR_COPIA_MAESTRA, {
            "biblioteca": "proyecto", "copia": "SCADA_PROF",
            "destino": "dispositivo", "modo": "rename",
            "nombre": "PRUEBA_SCADA_01"})
        assert duplicado.ok is False
        assert duplicado.error.tipo == p.PARAMETROS_INVALIDOS
