"""Worker falso en Python: mismo protocolo y mismo transporte que el worker C#.

Simula portales, PLCs, bloques, bibliotecas, transacciones y escrituras sin
tocar TIA Portal. Pensado para probar el cliente y la TUI en Linux.

Uso: python3 -m demo_app.fake_worker [--journal RUTA] [--permitir-escritura]
        [--permitir-crear] [--morir-despues] [--linea-invalida]
        [--simular-fallo-silencioso]
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import os
import queue
import signal
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from demo_app import protocolo as p

VERSION_WORKER = "fake-0.1.0"

_BLOQUES_INICIALES: dict[str, list[dict[str, Any]]] = {
    "PLC_1": [
        {"nombre": "OB1", "numero": 1, "lenguaje": "KOP"},
        {"nombre": "FB1", "numero": 1, "lenguaje": "SCL"},
        {"nombre": "DB1", "numero": 1, "lenguaje": "DB"},
    ],
    "PLC_2": [
        {"nombre": "OB1", "numero": 1, "lenguaje": "KOP"},
    ],
}

# Tablas de tags simuladas: mismo DTO que la suite (tablas.py:16-36,
# {"nombre", "ruta"}; ruta vacía en la raíz del PLC).
_TABLAS_INICIALES: dict[str, list[dict[str, Any]]] = {
    "PLC_1": [
        {"nombre": "Variables", "ruta": ""},
        {"nombre": "Entradas", "ruta": ""},
        {"nombre": "Salidas", "ruta": "Procesos"},
    ],
    "PLC_2": [
        {"nombre": "Variables", "ruta": ""},
    ],
}

# UDT simulados: mismo DTO que la suite (bloques.py:164-195, _dto :373-390):
# tipo "UDT", numero None y extended con las cinco claves.
_TIPOS_INICIALES: dict[str, list[dict[str, Any]]] = {
    "PLC_1": [
        {"nombre": "TipoMotor", "numero": None, "tipo": "UDT", "ruta": "",
         "extended": {"title": "TipoMotor", "author": "Demo", "version": "1.0",
                      "programming_language": None, "memory_layout": None}},
        {"nombre": "TipoBomba", "numero": None, "tipo": "UDT", "ruta": "Procesos",
         "extended": {"title": "TipoBomba", "author": "Demo", "version": "1.0",
                      "programming_language": None, "memory_layout": None}},
    ],
    "PLC_2": [],
}

# PLCs simulados con su posición en los grupos de dispositivos: mismo contrato
# que el worker C# (nombre, grupo del padre directo y ruta de grupos; sin
# grupo → None y lista vacía).
_PLCS_INICIALES: list[dict[str, Any]] = [
    {"nombre": "PLC_1", "designacion": "CPU 1511", "grupo": None, "ruta": []},
    {"nombre": "PLC_2", "designacion": "", "grupo": "GrupoPrueba", "ruta": ["GrupoPrueba"]},
]

# Dispositivos simulados (Project.Devices del worker real): nombre por la
# propiedad CLR, tipo = nombre completo del tipo CLR (p. ej. DeviceImpl) y
# numero_items = recuento de DeviceItems directos.
_DISPOSITIVOS_INICIALES: list[dict[str, Any]] = [
    {"nombre": "PLC_1", "tipo": "Siemens.Engineering.HW.DeviceImpl",
     "numero_items": 2},
    {"nombre": "PLC_2", "tipo": "Siemens.Engineering.HW.DeviceImpl",
     "numero_items": 1},
    {"nombre": "SCADA_PROF", "tipo": "Siemens.Engineering.HW.DeviceImpl",
     "numero_items": 3},
]

# Propiedades que el simulador deja escribir: whitelist verificada en zc
# (PROPIEDADES_EDITABLES = {"Name", "Number"}, backend/zc_suite/tia_ops/
# bloques.py:58). IGUAL que el worker real: cualquier otra propiedad
# responde "parametros_invalidos" (EscrituraOperaciones.TipoDePropiedadEscriturable).
# El fallo silencioso se simula con --simular-fallo-silencioso (la escritura
# se acepta pero NO se aplica; el releer lo detecta, como en TIA real).
PROPIEDADES_ESCRITIBLES = {"Name", "Number"}

# Mapa de atributos Openness reales a las claves del bloque simulado: el
# worker falso guarda los bloques con claves de protocolo (nombre/numero) y
# traduce Name/Number a ellas.
_ATRIBUTOS_A_CLAVES = {"Name": "nombre", "Number": "numero"}

# Workspaces simulados (mismo contrato que el worker real): cada uno lleva
# sus mapeos (asignaciones VCI) para que objetos_mapeados sea el recuento
# vivo de MappedObjects, igual que Workspace.MappedObjects.Count.
_WORKSPACES_INICIALES: list[dict[str, Any]] = [
    {"nombre": "Workspace_1", "root": r"Z:\Compartida VM\\", "idioma": "en-US",
     "ruta_biblioteca_global": None, "mapeos": []},
    {"nombre": "ZC_PLANTILLAS", "root": r"\\192.168.0.131\produccion\\",
     "idioma": "es-ES", "ruta_biblioteca_global": None, "mapeos": []},
]

# Formatos soportados por un bloque en V21 (verificado en la sonda).
_FORMATOS_BLOQUE = ["SimaticML", "SimaticSD"]

# Copias maestras de la biblioteca del proyecto (la real visible en la
# máquina: carpeta SCADA, copia SCADA_PROF). 'tipo'/'contenido' replican
# MasterCopy.ContentDescriptions (ContentName + ContentType.FullName,
# Base.xml): SCADA_PROF es un dispositivo (Siemens.Engineering.HW.
# DeviceImpl, verificado por sonda contra TIA V21 real), NO un bloque;
# FB_PLANTILLA y GLOBAL_FB1 son bloques.
_COPIAS_PROYECTO: list[dict[str, Any]] = [
    {"nombre": "SCADA_PROF", "autor": "Demo", "carpeta": "SCADA",
     "tipo": "Siemens.Engineering.HW.DeviceImpl",
     "contenido": [{"nombre": "SCADA_PROF",
                    "tipo": "Siemens.Engineering.HW.DeviceImpl"}]},
    {"nombre": "FB_PLANTILLA", "autor": "Demo", "carpeta": "",
     "tipo": "Siemens.Engineering.SW.Blocks.PlcBlock",
     "contenido": [{"nombre": "FB_PLANTILLA",
                    "tipo": "Siemens.Engineering.SW.Blocks.PlcBlock"}]},
]

# Rutas de biblioteca global que el fake considera existentes aunque no
# haya fichero en disco (rutas ficticias de los tests: C20 y la comparativa
# fake vs real). El worker real usa File.Exists (OperacionBase.AbrirGlobal);
# el fake acepta ademas cualquier ruta que exista de verdad en disco.
_RUTAS_GLOBALES_SIMULADAS = frozenset({
    r"c:\librerias\global.al21",
    r"c:\librerias\global.zal21",
    r"c:\zc_estandar\alimentacion\zc_estandar_alimentacion-v0.0.1"
    r"\hmi\zc_estandar_alimentacion-0.0.1.zal21",
    # Biblioteca global real de PLC que TIA tiene YA ABIERTA en esta
    # maquina: el fake la simula como ya abierta (sin reabrirla).
    r"c:\zc_proyectos\libreria\zc_estandar_alimentacion-0.0.1"
    r"\zc_estandar_alimentacion-0.0.1.al21",
})

# Ruta de la biblioteca global YA ABIERTA por TIA en esta maquina
# (GetGlobalLibraryInfos/IsOpen, Base.xml:80094/80279): el worker real
# usa la instancia viva solo para lectura y no la cierra. El fake la
# reconoce y devuelve su copia maestra real (SCADA_PROF, autor ABH,
# carpeta SCADA, dispositivo) en vez de parametros_invalidos.
_RUTA_GLOBAL_YA_ABIERTA = (
    r"C:\ZC_Proyectos\Libreria\ZC_ESTANDAR_ALIMENTACION-0.0.1"
    r"\ZC_ESTANDAR_ALIMENTACION-0.0.1.al21")
_COPIAS_GLOBAL_YA_ABIERTA: list[dict[str, Any]] = [
    {"nombre": "SCADA_PROF", "autor": "ABH", "carpeta": "SCADA",
     "tipo": "Siemens.Engineering.HW.DeviceImpl",
     "contenido": [{"nombre": "SCADA_PROF",
                    "tipo": "Siemens.Engineering.HW.DeviceImpl"}]},
]


def _es_global_ya_abierta(ruta: str) -> bool:
    """True si la ruta es la global ya abierta por TIA (insensible a
    mayusculas y separadores, como FileInfo.FullName en el worker real)."""
    return (ruta.replace("/", "\\").lower()
            == _RUTA_GLOBAL_YA_ABIERTA.replace("/", "\\").lower())

# Biblioteca global simulada para una ruta .al21 o .zal21 existente
# (comprimida: el real la abre con Retrieve, Base.xml:80122): una copia.
_COPIAS_GLOBALES: list[dict[str, Any]] = [
    {"nombre": "GLOBAL_FB1", "autor": "Demo", "carpeta": "",
     "tipo": "Siemens.Engineering.SW.Blocks.PlcBlock",
     "contenido": [{"nombre": "GLOBAL_FB1",
                    "tipo": "Siemens.Engineering.SW.Blocks.PlcBlock"}]},
]

# Destinos de insertar_copia_maestra y que tipo de ContentType acepta
# cada uno (espejo de OperacionBase.DestinoDeTipo / EscrituraOperaciones).
DESTINOS_COPIA = (
    "bloque", "udt", "tabla_tags", "tag", "constante", "documento",
    "fuente_externa", "dispositivo", "item_dispositivo",
    "grupo_dispositivos", "subred",
)
DESTINOS_HARDWARE = ("dispositivo", "item_dispositivo",
                     "grupo_dispositivos", "subred")
_ACEPTA_DESTINO = {
    "bloque": "copias de bloque (PlcBlockComposition.CreateFrom)",
    "udt": "copias de tipo/UDT (PlcTypeComposition.CreateFrom)",
    "tabla_tags": "copias de tabla de tags (PlcTagTableComposition.CreateFrom)",
    "tag": "copias de tag (PlcTagComposition.CreateFrom)",
    "constante": "copias de constante de usuario (PlcUserConstantComposition.CreateFrom)",
    "documento": "copias de documento (PlcDocumentComposition.CreateFrom)",
    "fuente_externa": "copias de fuente externa (PlcExternalSourceComposition.CreateFrom)",
    "dispositivo": "copias de dispositivo (DeviceComposition.CreateFrom)",
    "item_dispositivo": "copias de item de dispositivo (DeviceItemComposition.CreateFrom)",
    "grupo_dispositivos": "copias de grupo de dispositivos (DeviceUserGroupComposition.CreateFrom)",
    "subred": "copias de subred (SubnetComposition.CreateFrom)",
}


def destino_de_tipo(tipo: str | None) -> str | None:
    """Mapea un ContentType.FullName al destino que lo acepta (o None)."""
    if not tipo:
        return None
    if "DeviceUserGroup" in tipo:
        return "grupo_dispositivos"
    if "DeviceItem" in tipo:
        return "item_dispositivo"
    if "Subnet" in tipo:
        return "subred"
    if "PlcTagTable" in tipo:
        return "tabla_tags"
    if "PlcUserConstant" in tipo:
        return "constante"
    if "PlcTag" in tipo:
        return "tag"
    if "PlcDocument" in tipo:
        return "documento"
    if "PlcExternalSource" in tipo:
        return "fuente_externa"
    if "PlcType" in tipo or "PlcStruct" in tipo or ".Types." in tipo:
        return "udt"
    if ("PlcBlock" in tipo or "FunctionBlock" in tipo
            or "ProgramBlock" in tipo or "DataBlock" in tipo
            or "CodeBlock" in tipo or ".Blocks." in tipo):
        return "bloque"
    if "Device" in tipo:
        return "dispositivo"
    return None


def validar_tipo_para_destino(copia: dict[str, Any], destino: str) -> None:
    """Espejo de OperacionBase.ValidarTipoParaDestino: parametros_invalidos
    honesto, sin dejar pasar la excepcion cruda de Openness."""
    contenido = copia.get("contenido") or []
    if not contenido:
        raise ErrorFake(
            p.PARAMETROS_INVALIDOS,
            f"la copia maestra {copia['nombre']!r} no expone "
            f"ContentDescriptions; no se puede validar su tipo contra el "
            f"destino {destino!r} ({_ACEPTA_DESTINO[destino]})")
    for entrada in contenido:
        tipo_real = entrada.get("tipo")
        if destino_de_tipo(tipo_real) != destino:
            inferido = destino_de_tipo(tipo_real)
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"la copia maestra {copia['nombre']!r} es de tipo "
                f"{tipo_real!r} (MasterCopyContentDescription.ContentType) "
                f"y el destino {destino!r} solo acepta "
                f"{_ACEPTA_DESTINO[destino]}"
                + (f"; usa destino {inferido!r} para insertarla"
                   if inferido else "; tipo de copia no reconocido"))


class ErrorFake(Exception):
    """Fallo esperado del worker falso; se traduce a respuesta de error."""

    def __init__(self, tipo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.tipo = tipo
        self.mensaje = mensaje


class FakeWorker:
    def __init__(self, args: argparse.Namespace) -> None:
        self.journal: str | None = args.journal
        self.permitir_escritura: bool = args.permitir_escritura
        self.permitir_crear: bool = args.permitir_crear
        self.linea_invalida: bool = args.linea_invalida
        self.morir_despues: bool = args.morir_despues
        self.simular_fallo_silencioso: bool = args.simular_fallo_silencioso
        self.colgar_conectar: int = getattr(args, "colgar_conectar", 0)
        self.estado_colgar: str | None = getattr(args, "estado_colgar", None)
        self.conectado_pid: int | None = None
        self.transaccion: dict[str, Any] | None = None
        self.bloques = copy.deepcopy(_BLOQUES_INICIALES)
        self.tablas_tags = copy.deepcopy(_TABLAS_INICIALES)
        self.tipos_usuario = copy.deepcopy(_TIPOS_INICIALES)
        self.portales = [
            {"pid": 4321, "proyecto": r"C:\Proyectos\PruebaCopiado\PruebaCopiado.ap21",
             "modo": "WithUserInterface"},
            {"pid": 8765, "proyecto": None, "modo": "WithoutUserInterface"},
        ]
        # Forma alineada con el worker C#: objetos {"nombre", "tipo"}
        # (globales vía TiaPortal.GlobalLibraries + biblioteca del proyecto).
        self.bibliotecas = [
            {"nombre": "LibreriaGlobal", "tipo": "global"},
            {"nombre": "PruebaCopiado", "tipo": "proyecto"},
        ]
        self.workspaces = copy.deepcopy(_WORKSPACES_INICIALES)
        self.copias_proyecto = copy.deepcopy(_COPIAS_PROYECTO)
        # Fase 2: constantes de usuario por PLC y tabla (constantes.py).
        self.constantes: dict[str, dict[str, list[dict[str, Any]]]] = {
            "PLC_1": {
                "Variables": [
                    {"nombre": "POTENCIA", "valor": "10"},
                    {"nombre": "TIEMPO", "valor": "30"},
                ],
                "Entradas": [{"nombre": "ENTRADA_1", "valor": "True"}],
            },
            "PLC_2": {"Variables": [{"nombre": "POTENCIA", "valor": "5"}]},
        }
        self.cancelado = False
        self._bloqueo_salida = threading.Lock()
        self._id_actual: int | None = None
        # Simulacion de insertar_copia_maestra fuera de bloques: dispositivos
        # y demas destinos no son bloques del PLC.
        self.dispositivos: list[str] = []
        self.otros_insertados: list[dict[str, Any]] = []
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
            op: getattr(self, f"op_{op}") for op in p.TODAS_LAS_OPS
        }

    # --- journal y rollback ---

    def _registrar_journal(self, evento: dict[str, Any]) -> None:
        if self.journal is None:
            return
        with open(self.journal, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(evento, ensure_ascii=False) + "\n")
            fichero.flush()

    def _revertir(self, motivo: str) -> None:
        """Revirtiendo la transacción abierta (si hay) y lo registra."""
        if self.transaccion is None:
            return
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._registrar_journal({"evento": "reversion", "texto": texto, "motivo": motivo})
        self._log(f"transacción {texto!r} revertida ({motivo})")

    def _manejador_sigterm(self, _signum: int, _frame: Any) -> None:
        self._revertir("sigterm")
        os._exit(0)

    @staticmethod
    def _log(mensaje: str) -> None:
        print(mensaje, file=sys.stderr, flush=True)

    # --- guardas ---

    def _exigir_conectado(self) -> None:
        if self.conectado_pid is None:
            raise ErrorFake(p.NO_CONECTADO, "no hay portal conectado; usa 'conectar' primero")

    def _exigir_escritura(self) -> None:
        if not self.permitir_escritura:
            raise ErrorFake(
                p.ESCRITURA_NO_PERMITIDA,
                "escritura_no_permitida: relanza el worker con --permitir-escritura "
                "(solo contra un proyecto de prueba copiado)",
            )

    def _plc(self, nombre: str) -> list[dict[str, Any]]:
        self._exigir_conectado()
        bloques = self.bloques.get(nombre)
        if bloques is None:
            raise ErrorFake(p.PLC_NO_ENCONTRADO, f"no existe el PLC {nombre!r}")
        return bloques

    def _bloque(self, plc: str, nombre: str) -> dict[str, Any]:
        for bloque in self._plc(plc):
            if bloque["nombre"] == nombre:
                return bloque
        raise ErrorFake(p.BLOQUE_NO_ENCONTRADO, f"no existe el bloque {nombre!r} en {plc!r}")

    # --- operaciones de lectura ---

    def op_ping(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {
            "version": VERSION_WORKER,
            "entorno": f"python {sys.version.split()[0]}",
            "resolvedor": "falso (sin Openness)",
            "pid": os.getpid(),
            "ruta_instalacion_tia": None,
        }

    def op_portales(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"procesos": copy.deepcopy(self.portales)}

    def op_conectar(self, args: dict[str, Any]) -> dict[str, Any]:
        # Cuelga las primeras N conexiones (contador en fichero, que
        # sobrevive al relanzamiento del worker): simula un conectar
        # colgado contra TIA zombi. El cliente debe reintentarlo.
        if self.colgar_conectar and self.estado_colgar:
            try:
                with open(self.estado_colgar, encoding="utf-8") as fichero:
                    n = int(fichero.read()) + 1
            except (OSError, ValueError):
                n = 1
            with open(self.estado_colgar, "w", encoding="utf-8") as fichero:
                fichero.write(str(n))
            if n <= self.colgar_conectar:
                time.sleep(5)
        pid = args["pid"]
        if not isinstance(pid, int) or isinstance(pid, bool):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'pid' debe ser un entero")
        proceso = next((pr for pr in self.portales if pr["pid"] == pid), None)
        if proceso is None:
            raise ErrorFake(p.PID_NO_ENCONTRADO, f"no hay proceso TIA con pid {pid}")
        self.conectado_pid = pid
        return {"pid": pid, "proyecto": proceso["proyecto"], "modo": proceso["modo"]}

    def op_proyecto_info(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        proceso = next(pr for pr in self.portales if pr["pid"] == self.conectado_pid)
        ruta = proceso["proyecto"]
        # La ruta simulada es Windows; en Linux basename no parte backslashes.
        nombre = os.path.splitext(ruta.replace("\\", "/").rsplit("/", 1)[-1])[0] if ruta else None
        return {"nombre": nombre, "ruta": ruta}

    def op_listar_plcs(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"plcs": copy.deepcopy(_PLCS_INICIALES)}

    def op_listar_dispositivos(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"dispositivos": copy.deepcopy(_DISPOSITIVOS_INICIALES)}

    def op_listar_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        plc = args["plc"]
        if not isinstance(plc, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' debe ser una cadena")
        return {"bloques": copy.deepcopy(self._plc(plc))}

    def op_escanear_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        # Mismo contrato que el worker C# (y que zc bloques.py:92, DTO
        # :384-390): {"bloques": [...], "duracion_ms": <float>}, cada
        # bloque con nombre/numero/tipo/ruta y extended{title, author,
        # version, programming_language, memory_layout}. Se deriva de los
        # bloques simulados vivos (self.bloques), igual que listar_bloques,
        # para que un renombrado previo se refleje en el escaneo.
        plc = args["plc"]
        if not isinstance(plc, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' debe ser una cadena")
        inicio = time.perf_counter()
        bloques = [self._dto_escanear(bloque) for bloque in self._plc(plc)]
        return {"bloques": bloques, "duracion_ms": time.perf_counter() - inicio}

    @staticmethod
    def _dto_escanear(bloque: dict[str, Any]) -> dict[str, Any]:
        # tipo: replica la deduccion de la suite (bloques.py:_tipo
        # :519-552) con los datos que el simulador guarda: lenguaje DB ->
        # DB; prefijo FB/OB/FC -> FB/OB/FC; lenguaje de codigo -> FC;
        # si no, OTHER. No hay UDT en el simulador.
        nombre = bloque["nombre"]
        lenguaje = bloque["lenguaje"]
        if lenguaje == "DB":
            tipo = "DB"
        elif nombre.upper().startswith("FB"):
            tipo = "FB"
        elif nombre.upper().startswith("OB"):
            tipo = "OB"
        elif nombre.upper().startswith("FC") or lenguaje in {
            "SCL", "LAD", "FBD", "STL", "GRAPH", "CFC"
        }:
            tipo = "FC"
        else:
            tipo = "OTHER"
        return {
            "nombre": nombre,
            "numero": bloque["numero"],
            "tipo": tipo,
            # El simulador no guarda jerarquia de grupos: los bloques
            # estan en la raiz del PLC, como en el worker real.
            "ruta": "",
            "extended": {
                "title": nombre,
                "author": "Demo",
                "version": "1.0",
                "programming_language": lenguaje,
                "memory_layout": "Optimized" if tipo in {"FB", "FC"} else "Standard",
            },
        }

    def op_escanear_tablas_tags(self, args: dict[str, Any]) -> dict[str, Any]:
        # Mismo contrato que el worker C# y la suite (tablas.py:16-36):
        # {"tablas": [{"nombre", "ruta"}], "duracion_ms": <float>}. El
        # tiempo se mide solo alrededor del bucle, como en la suite.
        plc = args["plc"]
        if not isinstance(plc, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' debe ser una cadena")
        self._plc(plc)  # exige conectado y PLC existente
        inicio = time.perf_counter()
        tablas = copy.deepcopy(self.tablas_tags.get(plc, []))
        return {"tablas": tablas, "duracion_ms": (time.perf_counter() - inicio) * 1000}

    def op_escanear_tipos_usuario(self, args: dict[str, Any]) -> dict[str, Any]:
        # Mismo contrato que el worker C# y la suite (bloques.py:164-195,
        # DTO _dto :373-390): {"tipos": [...], "duracion_ms": <float>},
        # cada tipo con nombre, numero None, tipo "UDT", ruta y extended.
        plc = args["plc"]
        if not isinstance(plc, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' debe ser una cadena")
        self._plc(plc)  # exige conectado y PLC existente
        inicio = time.perf_counter()
        tipos = copy.deepcopy(self.tipos_usuario.get(plc, []))
        return {"tipos": tipos, "duracion_ms": (time.perf_counter() - inicio) * 1000}

    def op_listar_atributos(self, args: dict[str, Any]) -> dict[str, Any]:
        plc = args["plc"]
        bloque = args["bloque"]
        if not isinstance(plc, str) or not isinstance(bloque, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' y 'bloque' deben ser cadenas")
        self._bloque(plc, bloque)
        # Nombres de atributo ESTILO OPENNESS (los reales los da
        # GetAttributeInfos; Core.cs:91), no las claves internas del bloque:
        # Name/Number son los escribibles de la whitelist zc
        # (bloques.py:58, lectura_y_escritura); Title/Comment/Author/Version
        # son la ruta offline del simulador SD (simatic/sd/propiedades.py:46)
        # y se simulan solo_lectura.
        return {"atributos": [
            {"nombre": "Name", "acceso": "lectura_y_escritura"},
            {"nombre": "Number", "acceso": "lectura_y_escritura"},
            {"nombre": "Title", "acceso": "solo_lectura"},
            {"nombre": "Comment", "acceso": "solo_lectura"},
            {"nombre": "Author", "acceso": "solo_lectura"},
            {"nombre": "Version", "acceso": "solo_lectura"},
        ]}

    def op_listar_bibliotecas(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"bibliotecas": copy.deepcopy(self.bibliotecas)}

    def op_exportar_bloque(self, args: dict[str, Any]) -> dict[str, Any]:
        plc, bloque, carpeta = args["plc"], args["bloque"], args["carpeta"]
        if not isinstance(carpeta, str) or not carpeta.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'carpeta' debe ser una ruta no vacía")
        bloque_dict = self._bloque(plc, bloque)
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, f"{plc}_{bloque}.xml")
        if os.path.exists(ruta):
            # Igual que el worker C#: no sobrescribir en silencio.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el destino ya existe: {ruta} (exportar_bloque no sobrescribe; "
                "usa otra carpeta o borra el fichero)",
            )
        contenido = (
            f"<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            f"<BloqueSimulado plc={plc!r} nombre={bloque!r} "
            f"numero={bloque_dict['numero']} lenguaje={bloque_dict['lenguaje']} />\n"
        )
        # newline="": en Windows el modo texto traduce \n a \r\n y el
        # fichero pesaria 2 bytes mas que los bytes declarados.
        with open(ruta, "w", encoding="utf-8", newline="") as fichero:
            fichero.write(contenido)
        return {"ruta": ruta, "bytes": len(contenido.encode("utf-8"))}

    # --- VCI y copias maestras (lectura) ---

    def op_vci_listar_workspaces(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"workspaces": [
            {"nombre": ws["nombre"], "root": ws["root"], "idioma": ws["idioma"],
             "ruta_biblioteca_global": ws["ruta_biblioteca_global"],
             "objetos_mapeados": len(ws["mapeos"])}
            for ws in self.workspaces
        ]}

    def op_vci_formatos(self, args: dict[str, Any]) -> dict[str, Any]:
        plc, bloque = args["plc"], args["bloque"]
        if not isinstance(plc, str) or not isinstance(bloque, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' y 'bloque' deben ser cadenas")
        self._bloque(plc, bloque)
        return {"plc": plc, "bloque": bloque, "formatos": list(_FORMATOS_BLOQUE)}

    @staticmethod
    def _validar_ruta_global(ruta: object) -> None:
        # Espejo de OperacionBase.AbrirGlobal: primero vacia, luego
        # existencia (fichero real o ruta simulada) y al final la
        # extension; .al21 extraida (Open) o .zal21 comprimida
        # (Retrieve, Base.xml:80122). Mismos tipos y mensajes que el real.
        if not isinstance(ruta, str) or not ruta.strip():
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'ruta' debe ser una ruta no vacia a una biblioteca .al21 o .zal21")
        if ruta.lower() not in _RUTAS_GLOBALES_SIMULADAS and not os.path.isfile(ruta):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "no existe el fichero de biblioteca global: " + ruta)
        if not ruta.lower().endswith((".al21", ".zal21")):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'ruta' debe terminar en .al21 (extraida) o .zal21 "
                "(comprimida/archivada): " + ruta)

    def _copias_de_biblioteca(self, biblioteca: str) -> list[dict[str, Any]]:
        if biblioteca == "proyecto":
            return copy.deepcopy(self.copias_proyecto)
        if isinstance(biblioteca, str) and biblioteca.startswith("global:"):
            ruta = biblioteca[len("global:"):]
            self._validar_ruta_global(ruta)
            if _es_global_ya_abierta(ruta):
                return copy.deepcopy(_COPIAS_GLOBAL_YA_ABIERTA)
            return copy.deepcopy(_COPIAS_GLOBALES)
        raise ErrorFake(
            p.PARAMETROS_INVALIDOS,
            "'biblioteca' debe ser 'proyecto' o 'global:<ruta .al21 o .zal21>'")

    def op_listar_copias_maestras(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        biblioteca = args["biblioteca"]
        if not isinstance(biblioteca, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'biblioteca' debe ser una cadena")
        return {"biblioteca": biblioteca,
                "copias_maestras": self._copias_de_biblioteca(biblioteca)}

    def op_abrir_biblioteca(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        ruta = args["ruta"]
        self._validar_ruta_global(ruta)
        nombre = ruta.replace("\\", "/").rsplit("/", 1)[-1]
        nombre = os.path.splitext(nombre)[0]
        # La global ya abierta por TIA se usa tal cual (solo lectura):
        # su copia maestra es SCADA_PROF, no la GLOBAL_FB1 simulada.
        copias = _COPIAS_GLOBAL_YA_ABIERTA if _es_global_ya_abierta(ruta) \
            else _COPIAS_GLOBALES
        return {"nombre": nombre, "ruta": ruta,
                "copias_maestras": len(copias)}

    def op_dormir(self, args: dict[str, Any]) -> dict[str, Any]:
        segundos = args["segundos"]
        if (
            not isinstance(segundos, (int, float))
            or isinstance(segundos, bool)
            or segundos < 0
            or segundos > 3600
        ):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS, "'segundos' debe ser un número entre 0 y 3600"
            )
        time.sleep(float(segundos))
        return {"durmio": segundos}

    # --- operaciones de escritura ---

    def op_transaccion_iniciar(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        self._exigir_conectado()
        texto = args["texto"]
        if not isinstance(texto, str) or not texto:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'texto' debe ser una cadena no vacía")
        if self.transaccion is not None:
            raise ErrorFake(
                p.TRANSACCION_YA_ACTIVA,
                f"ya hay una transacción activa: {self.transaccion['texto']!r}",
            )
        self.transaccion = {"texto": texto}
        self._log(f"transacción iniciada: {texto!r}")
        return {"texto": texto}

    def op_transaccion_confirmar(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._log(f"transacción confirmada: {texto!r}")
        return {"confirmada": True, "texto": texto}

    def op_transaccion_revertir(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._registrar_journal({"evento": "reversion", "texto": texto, "motivo": "explicita"})
        self._log(f"transacción revertida: {texto!r}")
        return {"revertida": True, "texto": texto}

    def op_cambiar_propiedad(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        self._exigir_conectado()
        if self.transaccion is None:
            raise ErrorFake(
                p.TRANSACCION_NO_ACTIVA,
                "cambiar_propiedad requiere una transacción activa (transaccion_iniciar)",
            )
        plc, nombre, propiedad, valor = (
            args["plc"], args["bloque"], args["propiedad"], args["valor"]
        )
        if not isinstance(propiedad, str) or not propiedad:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'propiedad' debe ser una cadena no vacía")
        if propiedad not in PROPIEDADES_ESCRITIBLES:
            # Whitelist Name/Number (zc bloques.py:58): IGUAL que el worker
            # real (EscrituraOperaciones.TipoDePropiedadEscriturable): una
            # propiedad fuera de la whitelist es parametros_invalidos, NO
            # fallo silencioso. El fallo silencioso simulable vive en
            # --simular-fallo-silencioso.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"la propiedad {propiedad!r} no es escribible; las propiedades "
                "escribibles de un bloque son Name (cadena) y Number (entero)")
        # Validación ANTES de tocar el bloque simulado (misma lección que zc:
        # con un valor inválido no se toca TIA en absoluto).
        if propiedad == "Name":
            if not isinstance(valor, str) or not valor.strip():
                raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                "'valor' de Name debe ser una cadena no vacía")
            valor = valor.strip()
        else:  # Number
            # Regla de zc (bloques.py:201-234, validar_numero): entero NO
            # negativo incluido 0; bool rechazado pese a isinstance(True, int);
            # los negativos se rechazan igual que en el worker real.
            if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
                raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                "'valor' de Number debe ser un entero no negativo "
                                "(0, 1, 2, ...)")
        bloque = self._bloque(plc, nombre)
        clave = _ATRIBUTOS_A_CLAVES[propiedad]
        anterior = bloque.get(clave)
        if not self.simular_fallo_silencioso:
            bloque[clave] = valor
        # Releer y comparar: igual que el worker real (SetAttribute +
        # GetAttribute). Con --simular-fallo-silencioso la escritura se
        # acepta pero NO se aplica: el releer detecta el fallo silencioso,
        # como en un TIA que acepta la escritura y no cambia el valor.
        releido = bloque.get(clave)
        if releido != valor:
            raise ErrorFake(
                p.FALLO_SILENCIOSO,
                f"la propiedad {propiedad!r} de {plc!r}/{nombre!r} no cambió "
                f"(valor anterior {anterior!r}, releído {releido!r})",
            )
        return {"plc": plc, "bloque": nombre, "propiedad": propiedad,
                "valor_anterior": anterior, "valor": releido}

    def op_crear_proyecto(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if not self.permitir_crear:
            raise ErrorFake(
                p.CREAR_PROYECTO_NO_PERMITIDO,
                "crear_proyecto_no_permitido: relanza el worker con --permitir-crear "
                "y --permitir-escritura",
            )
        if self.transaccion is not None:
            # Igual que el worker C#: prohibido dentro de transacción
            # (SKILL.md:236-239, citado en 01_patrones_openness.md:138).
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"no se puede crear un proyecto con una transacción activa "
                f"({self.transaccion['texto']!r}); confirma o revierte primero",
            )
        carpeta, nombre = args["carpeta"], args["nombre"]
        if not isinstance(carpeta, str) or not carpeta.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'carpeta' debe ser una ruta no vacía")
        if not isinstance(nombre, str) or not nombre or os.path.basename(nombre) != nombre:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'nombre' debe ser un nombre simple (sin separadores de ruta)",
            )
        destino = os.path.realpath(os.path.join(carpeta, nombre))
        base = os.path.realpath(carpeta)
        if os.path.commonpath([base, destino]) != base:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'nombre' sale de la carpeta indicada")
        os.makedirs(destino, exist_ok=True)
        marcador = os.path.join(destino, "proyecto_simulado.txt")
        with open(marcador, "w", encoding="utf-8") as fichero:
            fichero.write(f"proyecto simulado {nombre}\n")
        self._log(f"proyecto simulado creado en {destino}")
        return {"nombre": nombre, "ruta": destino}

    # --- VCI y copias maestras (escritura) ---

    def _workspace(self, nombre: str) -> dict[str, Any]:
        for ws in self.workspaces:
            if ws["nombre"] == nombre:
                return ws
        raise ErrorFake(p.PARAMETROS_INVALIDOS, f"no existe el workspace {nombre!r}")

    _TIPOS_OBJETO_VCI = ("bloque", "tabla", "udt")

    def _tipo_objeto(self, args: dict[str, Any]) -> str:
        tipo = args.get("tipo_objeto", "bloque")
        if tipo not in self._TIPOS_OBJETO_VCI:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'tipo_objeto' debe ser 'bloque', 'tabla' o 'udt'")
        return tipo

    def _objeto_vci(self, plc: str, nombre: str, tipo_objeto: str) -> dict[str, Any]:
        """Valida que el objeto existe en el PLC (bloque/tabla/UDT)."""
        self._plc(plc)  # exige conectado y PLC existente
        if tipo_objeto == "bloque":
            return self._bloque(plc, nombre)
        coleccion = (self.tablas_tags if tipo_objeto == "tabla"
                     else self.tipos_usuario).get(plc, [])
        for entrada in coleccion:
            if entrada["nombre"] == nombre:
                return entrada
        etiqueta = "la tabla de tags" if tipo_objeto == "tabla" else "el UDT"
        raise ErrorFake(p.BLOQUE_NO_ENCONTRADO,
                        f"no existe {etiqueta} {nombre!r} en {plc!r}")

    # Subcarpeta real que el workspace decide por tipo (verificado en vivo
    # contra TIA V21, 2027-01-01): el argumento carpeta_relativa no influye.
    # La ruta del objeto (grupo) se añade bajo la carpeta del tipo.
    _SUBCARPETAS_POR_TIPO = {"bloque": "Bloques de programa",
                             "tabla": "Variables PLC",
                             "udt": "Tipos de datos PLC"}

    @classmethod
    def _subcarpeta_real(cls, tipo_objeto: str, objeto: dict[str, Any]) -> str:
        base = cls._SUBCARPETAS_POR_TIPO[tipo_objeto]
        ruta = objeto.get("ruta")
        if ruta:
            return base + "\\" + str(ruta).replace("/", "\\")
        return base

    @staticmethod
    def _formatos_objeto(tipo_objeto: str) -> list[str]:
        # workspace.vci.exportFormats.config: bloques y UDT -> SimaticSD;
        # tablas de tags -> SimaticML. Los bloques aceptan ambos.
        if tipo_objeto == "tabla":
            return ["SimaticML"]
        if tipo_objeto == "udt":
            return ["SimaticSD"]
        return list(_FORMATOS_BLOQUE)

    def _buscar_mapeo(self, plc: str, nombre: str, tipo_objeto: str,
                      workspace: dict[str, Any] | None = None
                      ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """(workspace, mapeo) si el objeto esta mapeado; None si no."""
        candidatos = [workspace] if workspace is not None else self.workspaces
        for ws in candidatos:
            for mapeo in ws["mapeos"]:
                if (mapeo["plc"] == plc and mapeo["bloque"] == nombre
                        and mapeo.get("tipo_objeto", "bloque") == tipo_objeto):
                    return ws, mapeo
        return None

    def _mapeo(self, plc: str, nombre: str,
               tipo_objeto: str = "bloque"
               ) -> tuple[dict[str, Any], dict[str, Any]]:
        hallado = self._buscar_mapeo(plc, nombre, tipo_objeto)
        if hallado is None:
            raise ErrorFake(
                p.BLOQUE_NO_ENCONTRADO,
                f"el objeto {nombre!r} de {plc!r} no está asignado a ningún "
                "workspace; ejecuta antes vci_asignar para asignarlo")
        return hallado

    def op_vci_listar_mapeos(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        workspace = args["workspace"]
        if not isinstance(workspace, str) or not workspace.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS,
                            "'workspace' debe ser una cadena no vacía")
        ws = self._workspace(workspace)
        return {"workspace": ws["nombre"], "mapeos": [
            {"nombre_fichero": m["nombre_fichero"], "formato": m["formato"],
             "directorio": m["directorio"], "estado": m["estado"],
             "objeto": m["bloque"],
             "tipo_objeto": m.get("tipo_objeto", "bloque")}
            for m in ws["mapeos"]
        ]}

    def _exigir_root_accesible(self, ws: dict[str, Any]) -> None:
        root = ws.get("root")
        if not isinstance(root, str) or not root.strip():
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el workspace {ws['nombre']!r} no tiene RootPath")
        if root.startswith("\\\\"):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el RootPath del workspace {ws['nombre']!r} ({root}) no "
                "existe en disco desde esta maquina: el workspace no es "
                "accesible (p. ej. apunta a un UNC no montado); monta la "
                "ruta o ejecuta en la red donde reside")

    def op_vci_asignar(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        plc, nombre = args["plc"], args["bloque"]
        workspace, fichero, formato = (
            args["workspace"], args["nombre_fichero"], args["formato"])
        tipo_objeto = self._tipo_objeto(args)
        carpeta = args.get("carpeta_relativa", "")
        if carpeta is None:
            carpeta = ""
        if not isinstance(carpeta, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS,
                            "'carpeta_relativa' debe ser una cadena")
        for nombre_arg, valor in (("workspace", workspace),
                                  ("nombre_fichero", fichero), ("formato", formato)):
            if not isinstance(valor, str) or not valor.strip():
                raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                f"'{nombre_arg}' debe ser una cadena no vacía")
        if ".." in carpeta.replace("\\", "/").split("/"):
            raise ErrorFake(p.PARAMETROS_INVALIDOS,
                            f"'carpeta_relativa' no puede contener '..': {carpeta}")
        objeto = self._objeto_vci(plc, nombre, tipo_objeto)
        ws = self._workspace(workspace)
        existente = self._buscar_mapeo(plc, nombre, tipo_objeto, workspace=ws)
        if existente is not None:
            _, mapeo = existente
            if mapeo["estado"] == "Equal":
                # Reconectar a la misma ruta, sin error "Files are already mapped.".
                return {"plc": plc, "bloque": nombre, "tipo_objeto": tipo_objeto,
                        "workspace": ws["nombre"],
                        "archivo": mapeo["nombre_fichero"],
                        "carpeta_relativa": mapeo["carpeta_relativa"],
                        "api": "connect", "estado": "Equal"}
            if mapeo["estado"] == "Unequal":
                modo = args.get("modo", "workspace_a_proyecto")
                if modo not in ("proyecto_a_workspace", "workspace_a_proyecto"):
                    raise ErrorFake(
                        p.PARAMETROS_INVALIDOS,
                        "'modo' debe ser 'proyecto_a_workspace' o 'workspace_a_proyecto'")
                mapeo["estado"] = "Equal"
                return {"plc": plc, "bloque": nombre, "tipo_objeto": tipo_objeto,
                        "workspace": ws["nombre"],
                        "archivo": mapeo["nombre_fichero"],
                        "carpeta_relativa": mapeo["carpeta_relativa"],
                        "api": "synchronize", "estado": "Equal"}
            # WorkspaceFileMissing (o desconocido): exportar de nuevo.
            ws["mapeos"].remove(mapeo)
        elif self._buscar_mapeo(plc, nombre, tipo_objeto) is not None:
            # Mapeado en OTRO workspace: no se asigna a dos a la vez.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el objeto {plc!r}/{nombre!r} ya esta asignado a un "
                "workspace (error literal de TIA: 'Files are already "
                "mapped.'); desasigna primero con vci_desasignar")
        self._exigir_root_accesible(ws)
        if formato not in self._formatos_objeto(tipo_objeto):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el formato {formato!r} no es soportado por el objeto "
                f"{plc!r}/{nombre!r}")
        # El worker real exporta SIEMPRE con el RootPath exacto del
        # workspace (TIA V21 rechaza cualquier DirectoryInfo de
        # subcarpeta): 'carpeta' se valida pero no se pasa a la API; la
        # subcarpeta la decide el workspace por tipo de objeto y la
        # respuesta devuelve esa carpeta REAL (conservada en el mapeo
        # para que un connect posterior devuelva la misma).
        ruta = self._subcarpeta_real(tipo_objeto, objeto)
        ws["mapeos"].append({"plc": plc, "bloque": nombre,
                             "tipo_objeto": tipo_objeto,
                             "carpeta_relativa": ruta,
                             "directorio": ws["root"],
                             "nombre_fichero": fichero, "formato": formato,
                             "estado": "Equal"})
        return {"plc": plc, "bloque": nombre, "tipo_objeto": tipo_objeto,
                "workspace": ws["nombre"], "archivo": fichero,
                "carpeta_relativa": ruta, "api": "export", "estado": "Equal"}

    def op_vci_sincronizar(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        plc, nombre, modo = args["plc"], args["bloque"], args["modo"]
        tipo_objeto = self._tipo_objeto(args)
        if modo not in ("proyecto_a_workspace", "workspace_a_proyecto"):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'modo' debe ser 'proyecto_a_workspace' o 'workspace_a_proyecto'")
        self._objeto_vci(plc, nombre, tipo_objeto)
        _, mapeo = self._mapeo(plc, nombre, tipo_objeto)
        mapeo["estado"] = "Equal"
        return {"plc": plc, "bloque": nombre, "tipo_objeto": tipo_objeto,
                "modo": modo, "estado": "Equal"}

    def op_vci_desasignar(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        plc, nombre = args["plc"], args["bloque"]
        tipo_objeto = self._tipo_objeto(args)
        self._objeto_vci(plc, nombre, tipo_objeto)
        ws, mapeo = self._mapeo(plc, nombre, tipo_objeto)
        ws["mapeos"].remove(mapeo)
        return {"plc": plc, "bloque": nombre, "tipo_objeto": tipo_objeto,
                "workspace": ws["nombre"], "desasignado": True}

    def op_insertar_copia_maestra(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        biblioteca, copia, modo = args["biblioteca"], args["copia"], args["modo"]
        destino = args.get("destino", "bloque")
        plc = args.get("plc")
        grupo = args.get("grupo", "")
        # 'nombre' opcional: tras el CreateFrom el real renombra con
        # SetAttribute("Name", nombre); el fake devuelve ese nombre.
        nombre_pedido = args.get("nombre")
        if nombre_pedido is not None:
            if not isinstance(nombre_pedido, str) or not nombre_pedido.strip():
                raise ErrorFake(
                    p.PARAMETROS_INVALIDOS,
                    "'nombre' debe ser una cadena no vacía")
            nombre_pedido = nombre_pedido.strip()
        if destino not in DESTINOS_COPIA:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"'destino' debe ser uno de {DESTINOS_COPIA!r}")
        if modo not in ("throw_if_exists", "rename", "replace"):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'modo' debe ser 'throw_if_exists', 'rename' o 'replace'")
        if not isinstance(grupo, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'grupo' debe ser una cadena")
        es_hardware = destino in DESTINOS_HARDWARE
        if es_hardware and modo == "replace":
            # CreateFrom(MasterCopy) sin sobrecarga con MasterCopyMode.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el destino {destino!r} usa CreateFrom(MasterCopy) sin "
                "sobrecarga con MasterCopyMode; 'replace' no aplica aqui: "
                "usa 'throw_if_exists' o 'rename' (con 'nombre' opcional)")
        if not es_hardware and (not isinstance(plc, str) or not plc):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"'plc' es obligatorio para el destino {destino!r}")
        if es_hardware:
            self._exigir_conectado()
        else:
            self._plc(plc)  # exige conectado y PLC existente
        copias = self._copias_de_biblioteca(biblioteca)
        encontrada = next((c for c in copias if c["nombre"] == copia), None)
        if encontrada is None:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"no existe la copia maestra {copia!r} en {biblioteca!r}")
        # Validacion de tipo ANTES de insertar (mismo contrato que el real).
        validar_tipo_para_destino(encontrada, destino)
        if destino == "bloque":
            bloques = self._plc(plc)
            nombres = {b["nombre"] for b in bloques}
            if nombre_pedido is not None:
                # SetAttribute("Name") del real falla si ya existe: tipado.
                if nombre_pedido in nombres:
                    raise ErrorFake(
                        p.PARAMETROS_INVALIDOS,
                        f"ya existe un objeto llamado {nombre_pedido!r} en "
                        f"el destino 'bloque'; elige otro 'nombre'")
                nombre = nombre_pedido
            else:
                nombre = copia
                if nombre in nombres and modo == "throw_if_exists":
                    raise ErrorFake(
                        p.PARAMETROS_INVALIDOS,
                        f"ya existe el bloque {nombre!r} en {plc!r} (throw_if_exists)")
                if nombre in nombres and modo == "replace":
                    bloques[:] = [b for b in bloques if b["nombre"] != nombre]
                    nombres.discard(nombre)
                if nombre in nombres:  # rename
                    base, i = nombre, 1
                    while nombre in nombres:
                        i += 1
                        nombre = f"{base}_{i}"
            numero = max((b["numero"] for b in bloques), default=0) + 1
            bloques.append({"nombre": nombre, "numero": numero, "lenguaje": "SCL"})
            return {"plc": plc, "destino": destino, "nombre": nombre,
                    "numero": numero, "grupo": grupo}
        if destino in ("tag", "constante") and not grupo:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'grupo' debe ser el nombre de la tabla de tags destino")
        if destino == "item_dispositivo" and not grupo:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'grupo' debe ser el nombre del dispositivo destino de "
                "un item_dispositivo")
        if destino in ("dispositivo", "grupo_dispositivos", "subred"):
            existentes = set(self.dispositivos)
        else:
            existentes = {o["nombre"] for o in self.otros_insertados
                          if o["destino"] == destino and o["grupo"] == grupo}
        if nombre_pedido is not None:
            if nombre_pedido in existentes:
                raise ErrorFake(
                    p.PARAMETROS_INVALIDOS,
                    f"ya existe un objeto llamado {nombre_pedido!r} en el "
                    f"destino {destino!r}; elige otro 'nombre'")
            nombre_final = nombre_pedido
        elif es_hardware and copia in existentes:
            # CreateFrom(MasterCopy) de HW no admite modo: TIA renombra
            # con sufijo automatico ante un conflicto (SCADA_PROF_1).
            i = 1
            while f"{copia}_{i}" in existentes:
                i += 1
            nombre_final = f"{copia}_{i}"
        else:
            nombre_final = copia
        if destino in ("dispositivo", "grupo_dispositivos", "subred"):
            self.dispositivos.append(nombre_final)
        else:
            self.otros_insertados.append(
                {"destino": destino, "nombre": nombre_final, "grupo": grupo})
        resultado: dict[str, Any] = {"destino": destino, "nombre": nombre_final,
                                     "grupo": grupo}
        if plc:
            resultado["plc"] = plc
        return resultado

    # --- Fase 2: operaciones nuevas (mismo contrato que el worker real) ---

    def _emitir_progreso(self, actual: int, total: int, texto: str) -> None:
        with self._bloqueo_salida:
            sys.stdout.write(json.dumps(
                {"evento": "progreso", "id": self._id_actual,
                 "actual": actual, "total": total, "texto": texto},
                ensure_ascii=False) + "\n")
            sys.stdout.flush()

    def _comprobar_cancelacion(self) -> None:
        if self.cancelado:
            self.cancelado = False
            raise ErrorFake(p.CANCELADO, "El trabajo fue cancelado.")

    def op_cancelar(self, _args: dict[str, Any]) -> dict[str, Any]:
        self.cancelado = True
        return {"cancelado": True}

    def op_leer_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc bloques.py:133 leer_bloques: orden pedido, inexistentes saltados.
        plc = args["plc"]
        nombres = args["nombres"]
        if not isinstance(nombres, list):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'nombres' debe ser una lista")
        bloques = self._plc(plc)
        por_nombre = {b["nombre"]: b for b in bloques}
        resultado = []
        for actual, nombre in enumerate(nombres, 1):
            time.sleep(0.02)  # ventana para que 'cancelar' llegue entre elementos
            self._comprobar_cancelacion()
            if nombre in por_nombre:
                resultado.append(self._dto_escanear(por_nombre[nombre]))
            self._emitir_progreso(actual, len(nombres), f"leer_bloques: {nombre}")
        return {"bloques": resultado}

    def op_aplicar_cambios(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc bloques.py:317 aplicar_cambios, ORDEN_CAMBIO=("Number","Name").
        self._exigir_escritura()
        self._exigir_conectado()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")
        plc, bloque, cambios = args["plc"], args["bloque"], args["cambios"]
        if not isinstance(cambios, dict):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'cambios' debe ser un objeto")
        desconocidas = sorted(k for k in cambios if k not in ("Name", "Number"))
        if desconocidas:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"Propiedades de bloque no editables: {desconocidas}. "
                "Editables: ['Name', 'Number'].")
        aplicados = []
        nombre_actual = bloque
        for propiedad in ("Number", "Name"):
            if propiedad not in cambios:
                continue
            time.sleep(0.1)  # ventana para que 'cancelar' llegue entre elementos
            self._comprobar_cancelacion()
            valor = cambios[propiedad]
            if propiedad == "Name":
                if not isinstance(valor, str) or not valor.strip():
                    raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                    "'valor' de Name debe ser una cadena no vacía")
                valor = valor.strip()
            else:
                if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
                    raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                    "'valor' de Number debe ser un entero no negativo "
                                    "(0, 1, 2, ...)")
            objetivo = self._bloque(plc, nombre_actual)
            clave = _ATRIBUTOS_A_CLAVES[propiedad]
            anterior = objetivo.get(clave)
            if not self.simular_fallo_silencioso:
                objetivo[clave] = valor
            if objetivo.get(clave) != valor:
                raise ErrorFake(
                    p.FALLO_SILENCIOSO,
                    f"la propiedad {propiedad!r} de {plc!r}/{nombre_actual!r} no cambió "
                    f"(valor anterior {anterior!r}, releído {objetivo.get(clave)!r})")
            aplicados.append({"propiedad": propiedad, "valor": valor})
            if propiedad == "Name":
                nombre_actual = valor
            self._emitir_progreso(len(aplicados), len(cambios), f"aplicar_cambios: {propiedad}")
        return {"bloque": bloque, "cambios": aplicados}

    def op_compilar_plc(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc compilar.py:111 compilar_plc: fuera de transacción.
        self._plc(args["plc"])
        self._emitir_progreso(1, 1, "compilar_plc")
        return {"tiene_errores": False, "errores": [], "avisos": [],
                "resumen": "Compiling finished"}

    def op_compilar_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc compilar.py:156 compilar_bloques.
        plc, nombres = args["plc"], args["nombres"]
        if not isinstance(nombres, list) or not nombres:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "Se requiere la lista de bloques a compilar. Para compilar todo "
                "el PLC, usa compilar_plc().")
        bloques = self._plc(plc)
        conocidos = {b["nombre"] for b in bloques}
        compilados, sin_cambios, no_encontrados, errores, con_errores = [], [], [], [], []
        for actual, nombre in enumerate(nombres, 1):
            if nombre not in conocidos:
                no_encontrados.append(nombre)
            else:
                compilados.append({"nombre": nombre, "tiene_errores": False,
                                   "mensajes": [], "avisos": [],
                                   "era_inconsistente": True})
            self._emitir_progreso(actual, len(nombres), f"compilar_bloques: {nombre}")
        return {
            "compilados": compilados, "sin_cambios": sin_cambios,
            "no_encontrados": no_encontrados, "errores": errores,
            "con_errores": con_errores,
            "n_compilados_ok": len(compilados), "n_compilados_error": 0,
            "n_sin_cambios": 0, "n_no_encontrados": len(no_encontrados),
            "n_errores": 0,
        }

    def _constantes_de(self, plc: str, tabla: str) -> list[dict[str, Any]]:
        self._plc(plc)
        tablas = self.constantes.get(plc, {})
        if tabla not in tablas:
            raise ErrorFake(p.TABLA_NO_ENCONTRADA,
                            f"Tabla '{tabla}' no encontrada en el PLC.")
        return tablas[tabla]

    def op_leer_constantes(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc constantes.py:32 leer_constantes.
        return {"constantes": copy.deepcopy(self._constantes_de(args["plc"], args["tabla"]))}

    def _buscar_constante(self, plc: str, tabla: str, nombre: str) -> dict[str, Any]:
        for constante in self._constantes_de(plc, tabla):
            if constante["nombre"] == nombre:
                return constante
        raise ErrorFake(p.CONSTANTE_NO_ENCONTRADA,
                        f"Constante '{nombre}' no encontrada en la tabla '{tabla}'.")

    def _exigir_transaccion(self) -> None:
        self._exigir_escritura()
        self._exigir_conectado()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")

    def op_cambiar_valor(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc constantes.py:65 cambiar_valor.
        self._exigir_transaccion()
        constante = self._buscar_constante(args["plc"], args["tabla"], args["nombre"])
        anterior = constante["valor"]
        if not self.simular_fallo_silencioso:
            constante["valor"] = args["valor"]
        if constante["valor"] != args["valor"]:
            raise ErrorFake(
                p.FALLO_SILENCIOSO,
                f"la constante {args['nombre']!r} en la tabla {args['tabla']!r} no cambió "
                f"(valor anterior {anterior!r}, releído {constante['valor']!r})")
        return {"nombre": args["nombre"], "valor": args["valor"]}

    def op_renombrar_constante(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc constantes.py:109 renombrar.
        self._exigir_transaccion()
        constante = self._buscar_constante(args["plc"], args["tabla"], args["nombre"])
        anterior = constante["nombre"]
        if not self.simular_fallo_silencioso:
            constante["nombre"] = args["nuevo_nombre"]
        if constante["nombre"] != args["nuevo_nombre"]:
            raise ErrorFake(
                p.FALLO_SILENCIOSO,
                f"la constante {args['nombre']!r} en la tabla {args['tabla']!r} no cambió "
                f"(valor anterior {anterior!r}, releído {constante['nombre']!r})")
        return {"nombre": args["nombre"], "nuevo_nombre": args["nuevo_nombre"]}

    def _filtro_nombres(self, args: dict[str, Any]) -> list[str] | None:
        nombres = args.get("nombres")
        if nombres is None:
            return None
        if not isinstance(nombres, list) or not nombres:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "Se requiere la lista de nombres a exportar: la lista esta vacia. "
                "Usa None para exportar todos.")
        return list(nombres)

    def op_exportar_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc exportar.py:84 exportar_bloques (SimaticSD).
        plc, destino = args["plc"], args["destino"]
        bloques = self._plc(plc)
        if not isinstance(destino, str) or not destino.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "Se requiere el directorio destino.")
        os.makedirs(destino, exist_ok=True)
        filtro = self._filtro_nombres(args)
        nombres, omitidos = [], []
        for actual, bloque in enumerate(bloques, 1):
            self._comprobar_cancelacion()
            if filtro is not None and bloque["nombre"] not in filtro:
                continue
            with open(os.path.join(destino, bloque["nombre"] + ".s7dcl"),
                      "w", encoding="utf-8") as fichero:
                fichero.write(f"<bloque nombre={bloque['nombre']!r} formato='SimaticSD' />\n")
            nombres.append(bloque["nombre"])
            self._emitir_progreso(actual, len(bloques), f"exportar_bloques: {bloque['nombre']}")
        if filtro:
            omitidos = sorted(n for n in filtro if n not in nombres)
        return {"exportado_a": destino, "cantidad": len(nombres),
                "nombres": nombres, "omitidos": omitidos}

    def op_exportar_tablas(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc exportar.py:150 exportar_tablas: mantener_estructura obligatorio.
        plc, destino = args["plc"], args["destino"]
        self._plc(plc)
        if "mantener_estructura" not in args:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'mantener_estructura' es obligatorio")
        if not isinstance(destino, str) or not destino.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "Se requiere el directorio destino.")
        os.makedirs(destino, exist_ok=True)
        filtro = self._filtro_nombres(args)
        tablas = self.tablas_tags.get(plc, [])
        nombres, omitidos = [], []
        for actual, tabla in enumerate(tablas, 1):
            self._comprobar_cancelacion()
            if filtro is not None and tabla["nombre"] not in filtro:
                continue
            with open(os.path.join(destino, tabla["nombre"] + ".xml"),
                      "w", encoding="utf-8") as fichero:
                fichero.write(f"<tabla nombre={tabla['nombre']!r} />\n")
            nombres.append(tabla["nombre"])
            self._emitir_progreso(actual, len(tablas), f"exportar_tablas: {tabla['nombre']}")
        if filtro:
            omitidos = sorted(n for n in filtro if n not in nombres)
        return {"exportado_a": destino, "cantidad": len(nombres),
                "nombres": nombres, "omitidos": omitidos}

    def _preparar_origen(self, origen: str) -> list[str]:
        if not isinstance(origen, str) or not origen.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "Se requiere la carpeta de origen.")
        if not os.path.isdir(origen):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"El directorio de importacion no existe o no es accesible: '{origen}'.")
        ficheros = sorted(
            os.path.relpath(os.path.join(r, f), origen).replace(os.sep, "/")
            for r, _, fs in os.walk(origen) for f in fs)
        if not ficheros:
            raise ErrorFake(p.PARAMETROS_INVALIDOS,
                            f"El directorio de importacion esta vacio: '{origen}'.")
        return ficheros

    def _importar(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc importar.py:31/90. Sin target_folder_path si carpeta_destino
        # vacia (regla critica V21); aqui el fake solo valida y enumera.
        self._plc(args["plc"])
        ficheros = self._preparar_origen(args["origen"])
        self._emitir_progreso(1, 1, "importar")
        return {"importado_de": args["origen"],
                "carpeta_destino": args.get("carpeta_destino", ""),
                "num_ficheros": len(ficheros), "ficheros": ficheros}

    def op_importar_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        return self._importar(args)

    def op_importar_tablas(self, args: dict[str, Any]) -> dict[str, Any]:
        resultado = self._importar(args)
        resultado["fallos"] = []
        return resultado

    def op_abrir_proyecto(self, args: dict[str, Any]) -> dict[str, Any]:
        # zc proyecto.py:22 abrir_proyecto: fichero en disco ANTES.
        self._exigir_conectado()
        ruta = args["ruta"]
        if not isinstance(ruta, str) or not ruta.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "Se requiere la ruta del proyecto.")
        if not os.path.isfile(ruta):
            raise ErrorFake(p.PARAMETROS_INVALIDOS,
                            f"El archivo de proyecto no existe: '{ruta}'.")
        return {"abierto": True, "ruta": ruta}

    # --- bucle principal ---

    def procesar_linea(self, linea: str) -> None:
        try:
            peticion = p.parsear_peticion(linea)
        except p.ParametrosInvalidos as exc:
            self._escribir(p.respuesta_error(None, p.PARAMETROS_INVALIDOS, str(exc)))
            return
        except p.OperacionDesconocida as exc:
            self._escribir(p.respuesta_error(None, p.OPERACION_DESCONOCIDA, str(exc)))
            return
        except p.ErrorProtocolo as exc:
            self._escribir(p.respuesta_error(None, p.MENSAJE_INVALIDO, str(exc)))
            return
        handler = self._handlers.get(peticion.op)
        if handler is None:
            self._escribir(
                p.respuesta_error(peticion.id, p.OPERACION_DESCONOCIDA, f"op {peticion.op!r}")
            )
            return
        self._id_actual = peticion.id
        try:
            data = handler(peticion.args)
        except ErrorFake as exc:
            self._escribir(p.respuesta_error(peticion.id, exc.tipo, exc.mensaje))
            return
        self._escribir(p.respuesta_ok(peticion.id, data))

    def _escribir(self, respuesta: p.Respuesta) -> None:
        with self._bloqueo_salida:
            sys.stdout.write(p.serializar_respuesta(respuesta) + "\n")
            sys.stdout.flush()

    def _atender_cancelar(self, peticion: p.Peticion) -> None:
        """Hilo lector: pone la bandera y responde sin esperar al lote."""
        self.cancelado = True
        self._escribir(p.respuesta_ok(peticion.id, {"cancelado": True}))

    def _leer_entradas(self, cola: queue.Queue[str]) -> None:
        """Lee stdin; 'cancelar' se atiende aqui, el resto se encola."""
        while True:
            linea = sys.stdin.readline()
            if linea == "":
                cola.put(None)  # type: ignore[arg-type]
                return
            linea = linea.lstrip("\ufeff")
            if not linea.strip():
                continue
            try:
                peticion = p.parsear_peticion(linea)
            except p.ErrorProtocolo:
                cola.put(linea)
                continue
            if peticion.op == p.CANCELAR:
                self._atender_cancelar(peticion)
            else:
                cola.put(linea)


def _parsear_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="demo_app.fake_worker", description=__doc__)
    parser.add_argument("--journal", default=None, help="fichero donde registrar reversiones")
    parser.add_argument("--permitir-escritura", action="store_true")
    parser.add_argument("--permitir-crear", action="store_true")
    parser.add_argument("--morir-despues", action="store_true",
                        help="el proceso muere al recibir la primera petición")
    parser.add_argument("--linea-invalida", action="store_true",
                        help="la primera respuesta es una línea JSON mal formada")
    parser.add_argument("--simular-fallo-silencioso", action="store_true",
                        help="cambiar_propiedad acepta la escritura pero no la aplica "
                             "(el releer detecta fallo_silencioso, como en TIA real)")
    parser.add_argument("--colgar-conectar", type=int, default=0,
                        help="cuantas primeras 'conectar' cuelgan 5 s "
                             "(contador persistente en --estado-colgar)")
    parser.add_argument("--estado-colgar", default=None,
                        help="fichero contador para --colgar-conectar")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parsear_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    # Sin esto, en Windows sys.stdin decodifica con cp1252 y el BOM
    # UTF-8 (EF BB BF) no llega como \ufeff sino como caracteres
    # distintos; con utf-8 sí, y el strip del bucle lo quita.
    with contextlib.suppress(AttributeError, ValueError):
        sys.stdin.reconfigure(encoding="utf-8")
    worker = FakeWorker(args)
    signal.signal(signal.SIGTERM, worker._manejador_sigterm)

    # Mismo mecanismo que worker/Program.cs: hilo lector solo para
    # 'cancelar' (flag + respuesta inmediata); el hilo principal procesa
    # el resto en orden. Asi cancelar llega durante un lote.
    cola: queue.Queue[str | None] = queue.Queue()
    lector = threading.Thread(target=worker._leer_entradas, args=(cola,),
                              daemon=True)
    lector.start()
    contador = 0
    while True:
        linea = cola.get()
        if linea is None:  # EOF: el cliente cerró stdin
            break
        contador += 1
        if worker.morir_despues and contador == 1:
            os._exit(3)
        if worker.linea_invalida and contador == 1:
            with worker._bloqueo_salida:
                sys.stdout.write("esto-no-es-json\n")
                sys.stdout.flush()
            continue
        worker.procesar_linea(linea)

    worker._revertir("stdin_cerrado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
