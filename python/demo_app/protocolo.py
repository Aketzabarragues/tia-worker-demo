"""Protocolo JSON del worker: una línea por mensaje, UTF-8.

Petición:  {"id": 7, "op": "listar_bloques", "args": {"plc": "PLC_1"}}
Ok:        {"id": 7, "ok": true, "data": {...}}
Error:     {"id": 7, "ok": false, "error": {"tipo": "...", "mensaje": "..."}}

Sin eventos de progreso; una petición a la vez.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

VERSION = "1.0"

# --- Operaciones de lectura (por defecto) ---
PING = "ping"
PORTALES = "portales"
CONECTAR = "conectar"
PROYECTO_INFO = "proyecto_info"
LISTAR_PLCS = "listar_plcs"
LISTAR_DISPOSITIVOS = "listar_dispositivos"
LISTAR_BLOQUES = "listar_bloques"
ESCANEAR_BLOQUES = "escanear_bloques"
LISTAR_ATRIBUTOS = "listar_atributos"
LISTAR_BIBLIOTECAS = "listar_bibliotecas"
EXPORTAR_BLOQUE = "exportar_bloque"
DORMIR = "dormir"
VCI_LISTAR_WORKSPACES = "vci_listar_workspaces"
VCI_FORMATOS = "vci_formatos"
LISTAR_COPIAS_MAESTRAS = "listar_copias_maestras"
ABRIR_BIBLIOTECA = "abrir_biblioteca"
ESCANEAR_TABLAS_TAGS = "escanear_tablas_tags"
ESCANEAR_TIPOS_USUARIO = "escanear_tipos_usuario"
# --- Fase 2: replica de zc_suite/tia_ops ---
LEER_BLOQUES = "leer_bloques"
APLICAR_CAMBIOS = "aplicar_cambios"
COMPILAR_PLC = "compilar_plc"
COMPILAR_BLOQUES = "compilar_bloques"
LEER_CONSTANTES = "leer_constantes"
CAMBIAR_VALOR = "cambiar_valor"
RENOMBRAR_CONSTANTE = "renombrar_constante"
EXPORTAR_BLOQUES = "exportar_bloques"
EXPORTAR_TABLAS = "exportar_tablas"
IMPORTAR_BLOQUES = "importar_bloques"
IMPORTAR_TABLAS = "importar_tablas"
ABRIR_PROYECTO = "abrir_proyecto"
CANCELAR = "cancelar"
# Canonico unico: ESCANEAR_TIPOS_USUARIO. El nombre de la app
# (bloques.py:164 escanear_tipos_de_usuario) vive solo en tia_ops_worker.

# --- Operaciones de escritura (solo con --permitir-escritura) ---
TRANSACCION_INICIAR = "transaccion_iniciar"
TRANSACCION_CONFIRMAR = "transaccion_confirmar"
TRANSACCION_REVERTIR = "transaccion_revertir"
CAMBIAR_PROPIEDAD = "cambiar_propiedad"
CREAR_PROYECTO = "crear_proyecto"
VCI_ASIGNAR = "vci_asignar"
VCI_LISTAR_MAPEOS = "vci_listar_mapeos"
VCI_SINCRONIZAR = "vci_sincronizar"
VCI_DESASIGNAR = "vci_desasignar"
INSERTAR_COPIA_MAESTRA = "insertar_copia_maestra"

OPS_LECTURA = (
    PING,
    PORTALES,
    CONECTAR,
    PROYECTO_INFO,
    LISTAR_PLCS,
    LISTAR_DISPOSITIVOS,
    LISTAR_BLOQUES,
    ESCANEAR_BLOQUES,
    LISTAR_ATRIBUTOS,
    LISTAR_BIBLIOTECAS,
    EXPORTAR_BLOQUE,
    DORMIR,
    VCI_LISTAR_WORKSPACES,
    VCI_FORMATOS,
    VCI_LISTAR_MAPEOS,
    LISTAR_COPIAS_MAESTRAS,
    ABRIR_BIBLIOTECA,
    ESCANEAR_TABLAS_TAGS,
    ESCANEAR_TIPOS_USUARIO,
    LEER_BLOQUES,
    COMPILAR_PLC,
    COMPILAR_BLOQUES,
    LEER_CONSTANTES,
    EXPORTAR_BLOQUES,
    EXPORTAR_TABLAS,
    IMPORTAR_BLOQUES,
    IMPORTAR_TABLAS,
    ABRIR_PROYECTO,
    CANCELAR,
)

OPS_ESCRITURA = (
    TRANSACCION_INICIAR,
    TRANSACCION_CONFIRMAR,
    TRANSACCION_REVERTIR,
    CAMBIAR_PROPIEDAD,
    CREAR_PROYECTO,
    VCI_ASIGNAR,
    VCI_SINCRONIZAR,
    VCI_DESASIGNAR,
    INSERTAR_COPIA_MAESTRA,
    APLICAR_CAMBIOS,
    CAMBIAR_VALOR,
    RENOMBRAR_CONSTANTE,
)

TODAS_LAS_OPS = OPS_LECTURA + OPS_ESCRITURA

# Argumentos requeridos por operación (los opcionales no se validan aquí).
ARGS_REQUERIDOS: dict[str, tuple[str, ...]] = {
    PING: (),
    PORTALES: (),
    CONECTAR: ("pid",),
    PROYECTO_INFO: (),
    LISTAR_PLCS: (),
    LISTAR_DISPOSITIVOS: (),
    LISTAR_BLOQUES: ("plc",),
    ESCANEAR_BLOQUES: ("plc",),
    LISTAR_ATRIBUTOS: ("plc", "bloque"),
    LISTAR_BIBLIOTECAS: (),
    EXPORTAR_BLOQUE: ("plc", "bloque", "carpeta"),
    DORMIR: ("segundos",),
    TRANSACCION_INICIAR: ("texto",),
    TRANSACCION_CONFIRMAR: (),
    TRANSACCION_REVERTIR: (),
    CAMBIAR_PROPIEDAD: ("plc", "bloque", "propiedad", "valor"),
    CREAR_PROYECTO: ("carpeta", "nombre"),
    VCI_LISTAR_WORKSPACES: (),
    VCI_FORMATOS: ("plc", "bloque"),
    LISTAR_COPIAS_MAESTRAS: ("biblioteca",),
    ABRIR_BIBLIOTECA: ("ruta",),
    ESCANEAR_TABLAS_TAGS: ("plc",),
    ESCANEAR_TIPOS_USUARIO: ("plc",),
    LEER_BLOQUES: ("plc", "nombres"),
    APLICAR_CAMBIOS: ("plc", "bloque", "cambios"),
    COMPILAR_PLC: ("plc",),
    COMPILAR_BLOQUES: ("plc", "nombres"),
    LEER_CONSTANTES: ("plc", "tabla"),
    CAMBIAR_VALOR: ("plc", "tabla", "nombre", "valor"),
    RENOMBRAR_CONSTANTE: ("plc", "tabla", "nombre", "nuevo_nombre"),
    EXPORTAR_BLOQUES: ("plc", "destino"),
    EXPORTAR_TABLAS: ("plc", "destino", "mantener_estructura"),
    IMPORTAR_BLOQUES: ("plc", "origen"),
    IMPORTAR_TABLAS: ("plc", "origen"),
    ABRIR_PROYECTO: ("ruta",),
    CANCELAR: (),
    # carpeta_relativa y tipo_objeto opcionales: carpeta_relativa es la
    # ruta relativa REAL dentro del workspace; tipo_objeto es "bloque"
    # (por defecto), "tabla" o "udt" y 'bloque' es el nombre del objeto.
    VCI_ASIGNAR: ("plc", "bloque", "workspace", "nombre_fichero", "formato"),
    VCI_LISTAR_MAPEOS: ("workspace",),
    VCI_SINCRONIZAR: ("plc", "bloque", "modo"),
    VCI_DESASIGNAR: ("plc", "bloque"),
    # plc/grupo/destino opcionales: 'destino' ausente = "bloque"; para
    # destinos de hardware (dispositivo, ...) 'plc' no se exige.
    INSERTAR_COPIA_MAESTRA: ("biblioteca", "copia", "modo"),
}

# Tipos de error del worker (los que devuelve el propio worker).
ESCRITURA_NO_PERMITIDA = "escritura_no_permitida"
CREAR_PROYECTO_NO_PERMITIDO = "crear_proyecto_no_permitido"
TRANSACCION_NO_ACTIVA = "transaccion_no_activa"
TRANSACCION_YA_ACTIVA = "transaccion_ya_activa"
TRANSACCION_NO_CONFIRMABLE = "transaccion_no_confirmable"
FALLO_SILENCIOSO = "fallo_silencioso"
NO_CONECTADO = "no_conectado"
PROYECTO_NO_DISPONIBLE = "proyecto_no_disponible"
PID_NO_ENCONTRADO = "pid_no_encontrado"
PLC_NO_ENCONTRADO = "plc_no_encontrado"
BLOQUE_NO_ENCONTRADO = "bloque_no_encontrado"
PARAMETROS_INVALIDOS = "parametros_invalidos"
OPERACION_DESCONOCIDA = "operacion_desconocida"
MENSAJE_INVALIDO = "mensaje_invalido"
RESOLVEDOR_NO_DISPONIBLE = "resolvedor_no_disponible"
API_NO_VERIFICADA = "api_no_verificada"
ERROR_INTERNO = "error_interno"
OCUPADO = "ocupado"
CANCELADO = "cancelado"
TABLA_NO_ENCONTRADA = "tabla_no_encontrada"
CONSTANTE_NO_ENCONTRADA = "constante_no_encontrada"
SIN_PROYECTO = "sin_proyecto"

# Todos los tipos de error que puede devolver el WORKER: mismo conjunto que
# worker/Protocolo.cs:TiposError. tests/test_protocolo.py compara ambos
# leyendo el .cs: el contrato queda atado a las dos implementaciones.
TIPOS_ERROR_WORKER = (
    ESCRITURA_NO_PERMITIDA,
    CREAR_PROYECTO_NO_PERMITIDO,
    TRANSACCION_NO_ACTIVA,
    TRANSACCION_YA_ACTIVA,
    TRANSACCION_NO_CONFIRMABLE,
    FALLO_SILENCIOSO,
    NO_CONECTADO,
    PROYECTO_NO_DISPONIBLE,
    PID_NO_ENCONTRADO,
    PLC_NO_ENCONTRADO,
    BLOQUE_NO_ENCONTRADO,
    PARAMETROS_INVALIDOS,
    RESOLVEDOR_NO_DISPONIBLE,
    API_NO_VERIFICADA,
    MENSAJE_INVALIDO,
    OPERACION_DESCONOCIDA,
    ERROR_INTERNO,
    OCUPADO,
    CANCELADO,
    TABLA_NO_ENCONTRADA,
    CONSTANTE_NO_ENCONTRADA,
    SIN_PROYECTO,
)

# Tipos de error que genera el CLIENTE (no el worker).
TIMEOUT = "timeout"
WORKER_MUERTO = "worker_muerto"
RESPUESTA_INVALIDA = "respuesta_invalida"


class ErrorProtocolo(Exception):
    """Base de los errores de protocolo."""


class MensajeInvalido(ErrorProtocolo):
    """La línea no es JSON válido o no tiene la forma esperada."""


class OperacionDesconocida(ErrorProtocolo):
    """La operación no existe en el protocolo."""


class ParametrosInvalidos(ErrorProtocolo):
    """Faltan argumentos requeridos o tienen un tipo equivocado."""


@dataclass(frozen=True)
class Peticion:
    id: int
    op: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ErrorWorker:
    tipo: str
    mensaje: str


@dataclass(frozen=True)
class Respuesta:
    id: int | None
    ok: bool
    data: Any = None
    error: ErrorWorker | None = None


def validar_peticion(data: Any) -> Peticion:
    """Valida el diccionario descodificado de una petición."""
    if not isinstance(data, dict):
        raise MensajeInvalido("la petición debe ser un objeto JSON")
    id_ = data.get("id")
    if not isinstance(id_, int) or isinstance(id_, bool):
        raise MensajeInvalido("el campo 'id' debe ser un entero")
    op = data.get("op")
    if not isinstance(op, str):
        raise MensajeInvalido("el campo 'op' debe ser una cadena")
    if op not in ARGS_REQUERIDOS:
        raise OperacionDesconocida(f"operación desconocida: {op!r}")
    args = data.get("args", {})
    if not isinstance(args, dict):
        raise MensajeInvalido("el campo 'args' debe ser un objeto JSON")
    for nombre in ARGS_REQUERIDOS[op]:
        if nombre not in args:
            raise ParametrosInvalidos(f"falta el argumento requerido {nombre!r} en {op!r}")
    return Peticion(id=id_, op=op, args=args)


def serializar_peticion(peticion: Peticion) -> str:
    return json.dumps(
        {"id": peticion.id, "op": peticion.op, "args": peticion.args}, ensure_ascii=False
    )


def parsear_peticion(linea: str) -> Peticion:
    """Convierte una línea del protocolo en una Peticion validada."""
    try:
        data = json.loads(linea)
    except json.JSONDecodeError as exc:
        raise MensajeInvalido(f"JSON mal formado: {exc}") from exc
    return validar_peticion(data)


def respuesta_ok(id_: int | None, data: Any = None) -> Respuesta:
    return Respuesta(id=id_, ok=True, data=data)


def respuesta_error(id_: int | None, tipo: str, mensaje: str) -> Respuesta:
    return Respuesta(id=id_, ok=False, error=ErrorWorker(tipo=tipo, mensaje=mensaje))


def serializar_respuesta(respuesta: Respuesta) -> str:
    if respuesta.ok:
        cuerpo: dict[str, Any] = {"id": respuesta.id, "ok": True, "data": respuesta.data}
    else:
        error = respuesta.error or ErrorWorker(tipo=ERROR_INTERNO, mensaje="error sin tipo")
        cuerpo = {
            "id": respuesta.id,
            "ok": False,
            "error": {"tipo": error.tipo, "mensaje": error.mensaje},
        }
    return json.dumps(cuerpo, ensure_ascii=False)


def es_evento_progreso(data: Any) -> bool:
    """True si el dict descodificado es un evento de progreso, no respuesta."""
    return isinstance(data, dict) and data.get("evento") == "progreso"


def parsear_respuesta(linea: str) -> Respuesta:
    """Convierte una línea del protocolo en una Respuesta validada."""
    try:
        data = json.loads(linea)
    except json.JSONDecodeError as exc:
        raise MensajeInvalido(f"JSON mal formado: {exc}") from exc
    if not isinstance(data, dict):
        raise MensajeInvalido("la respuesta debe ser un objeto JSON")
    id_ = data.get("id")
    if id_ is not None and (not isinstance(id_, int) or isinstance(id_, bool)):
        raise MensajeInvalido("el campo 'id' de la respuesta debe ser un entero o nulo")
    ok = data.get("ok")
    if not isinstance(ok, bool):
        raise MensajeInvalido("el campo 'ok' debe ser un booleano")
    if ok:
        return Respuesta(id=id_, ok=True, data=data.get("data"))
    error = data.get("error")
    if not isinstance(error, dict) or not isinstance(error.get("tipo"), str):
        raise MensajeInvalido("la respuesta de error debe llevar 'error.tipo'")
    mensaje = error.get("mensaje")
    if not isinstance(mensaje, str):
        raise MensajeInvalido("la respuesta de error debe llevar 'error.mensaje'")
    return Respuesta(id=id_, ok=False, error=ErrorWorker(tipo=error["tipo"], mensaje=mensaje))
