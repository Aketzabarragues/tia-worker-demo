"""Funciones publicas espejo de zc_suite.tia_ops, sobre el worker.

El primer parametro `portal` de la app se reemplaza por `cliente`
(demo_app.cliente.Cliente): devuelve las MISMAS formas primitivas
(listas/dicts planos, sin la envoltura {"plcs": ...} del worker).
Las escrituras exigen transaccion activa (with transaccion(...)).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from demo_app import protocolo as p
from demo_app.tia_ops_worker.errores import (
    CanceladoError,
    OcupadoError,
    OperacionError,
    SinProyectoError,
)

_log = logging.getLogger(__name__)

# nucleo/tia/servicio.py:87-98 TRADUCCIONES_SDK (2 entradas, literales).
TRADUCCIONES_SDK: tuple[tuple[str, str], ...] = (
    (
        "no matching tia portal version",
        "No hay ningún TIA Portal abierto (o su versión no es compatible). "
        "Abre TIA Portal con el proyecto y vuelve a conectar.",
    ),
    (
        "opennessaccessexception",
        "TIA Portal ha rechazado la conexión. Comprueba que el usuario "
        "pertenece al grupo de Openness y que el proyecto está abierto.",
    ),
)

AVISO_TIA_CERRADO = "TIA Portal se ha cerrado o no responde"

# Tipos de error con mensaje de negocio ya redactado (tia_ops): llegan
# al operario EXACTOS, sin prefijo de clase ni traduccion del SDK.
_TIPOS_DE_NEGOCIO = frozenset({
    p.PARAMETROS_INVALIDOS, p.PLC_NO_ENCONTRADO, p.BLOQUE_NO_ENCONTRADO,
    p.TABLA_NO_ENCONTRADA, p.CONSTANTE_NO_ENCONTRADA, p.SIN_PROYECTO,
    p.FALLO_SILENCIOSO, p.TRANSACCION_NO_ACTIVA, p.TRANSACCION_YA_ACTIVA,
    p.TRANSACCION_NO_CONFIRMABLE, p.API_NO_VERIFICADA, p.CANCELADO,
    p.ESCRITURA_NO_PERMITIDA, p.CREAR_PROYECTO_NO_PERMITIDO,
    p.PROYECTO_NO_DISPONIBLE, p.PID_NO_ENCONTRADO,
    p.OPERACION_DESCONOCIDA, p.MENSAJE_INVALIDO,
    p.RESOLVEDOR_NO_DISPONIBLE, p.NO_CONECTADO,
})


def mensaje_operador(exc: BaseException) -> str:
    """nucleo/tia/servicio.py:101-111: solo para fallos del SDK.

    Marca contenida -> texto accionable. Sin marca -> el literal tal
    cual (sin prefijo de clase): los errores de negocio de tia_ops ya
    son mensajes redactados para el operario.
    """
    texto = str(exc).lower()
    for marca, mensaje in TRADUCCIONES_SDK:
        if marca in texto:
            return mensaje
    return str(exc)


def _enviar(cliente: Any, op: str, args: dict[str, Any] | None = None) -> Any:
    """Envia y traduce errores a excepciones tipadas (nunca {"ok": False})."""
    respuesta = cliente.enviar(op, args or {})
    if respuesta.ok:
        return respuesta.data
    error = respuesta.error
    if error is None:
        raise OperacionError("respuesta sin error")
    if error.tipo == p.OCUPADO:
        raise OcupadoError("Hay un trabajo en curso: Espera a que termine.")
    if error.tipo == p.CANCELADO:
        raise CanceladoError("El trabajo fue cancelado.")
    if error.tipo in (p.TIMEOUT, p.WORKER_MUERTO):
        _log.warning("%s (detalle: %s: %s)", AVISO_TIA_CERRADO,
                     error.tipo, error.mensaje)
        raise OperacionError(AVISO_TIA_CERRADO)
    if error.tipo == p.NO_CONECTADO:
        raise OperacionError(error.mensaje)
    if error.tipo == p.SIN_PROYECTO or "No hay ningun proyecto abierto" in error.mensaje:
        raise SinProyectoError(error.mensaje)
    # Errores de negocio ya redactados (tia_ops): mensaje EXACTO del
    # worker, sin prefijo de clase ni traduccion del SDK.
    if error.tipo in _TIPOS_DE_NEGOCIO:
        _log.warning("error del worker %s: %s", error.tipo, error.mensaje)
        raise OperacionError(error.mensaje)
    # El literal de Openness va al LOG; al operario, solo si hay marca
    # de TRADUCCIONES_SDK se traduce, si no, el literal tal cual.
    _log.warning("error del worker %s: %s", error.tipo, error.mensaje)
    raise OperacionError(mensaje_operador(Exception(error.mensaje)))


def cancelar(cliente: Any) -> bool:
    """Envia 'cancelar' mientras otra operacion esta en curso.

    El cliente lo hace saltando el bloqueo de ocupado: el worker pone la
    bandera y el lote en curso termina entre elementos con error
    'cancelado' (ver docs/PROTOCOLO.md, Cancelacion).
    """
    respuesta = cliente.cancelar() if hasattr(cliente, "cancelar") else cliente.enviar(p.CANCELAR)
    if not respuesta.ok:
        raise OperacionError(respuesta.error.mensaje if respuesta.error else "cancelar fallo")
    return bool((respuesta.data or {}).get("cancelado", True))


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor).strip()


def abrir_proyecto(cliente: Any, ruta: str) -> dict[str, Any]:
    """Replica tia_ops/proyecto.py:22 abrir_proyecto."""
    if not isinstance(ruta, str) or not ruta.strip():
        raise OperacionError("Se requiere la ruta del proyecto.")
    if not Path(ruta).is_file():
        raise OperacionError(f"El archivo de proyecto no existe: '{ruta}'.")
    return _enviar(cliente, p.ABRIR_PROYECTO, {"ruta": ruta})


def listar_plcs(cliente: Any) -> list[dict[str, Any]]:
    """Replica tia_ops/proyecto.py:49 listar_plcs."""
    datos = _enviar(cliente, p.LISTAR_PLCS)
    return [{"nombre": plc["nombre"], "designacion": _texto(plc.get("designacion"))}
            for plc in datos.get("plcs", [])]


def info_proyecto(cliente: Any) -> dict[str, Any]:
    """Replica tia_ops/proyecto.py:72 info_proyecto."""
    datos = _enviar(cliente, p.PROYECTO_INFO)
    return {"nombre": _texto(datos.get("nombre")), "ruta": _texto(datos.get("ruta"))}


def escanear_tablas_tags(cliente: Any, plc: str) -> list[dict[str, Any]]:
    """Replica tia_ops/tablas.py:16 escanear_tablas_tags."""
    datos = _enviar(cliente, p.ESCANEAR_TABLAS_TAGS, {"plc": plc})
    return datos.get("tablas", [])


def escanear_bloques(cliente: Any, plc: str) -> list[dict[str, Any]]:
    """Replica tia_ops/bloques.py:92 escanear_bloques."""
    datos = _enviar(cliente, p.ESCANEAR_BLOQUES, {"plc": plc})
    return datos.get("bloques", [])


def leer_bloques(cliente: Any, plc: str, nombres: list[str]) -> list[dict[str, Any]]:
    """Replica tia_ops/bloques.py:133 leer_bloques."""
    datos = _enviar(cliente, p.LEER_BLOQUES, {"plc": plc, "nombres": list(nombres)})
    return datos.get("bloques", [])


def escanear_tipos_de_usuario(cliente: Any, plc: str) -> list[dict[str, Any]]:
    """Replica tia_ops/bloques.py:164 escanear_tipos_de_usuario."""
    datos = _enviar(cliente, p.ESCANEAR_TIPOS_USUARIO, {"plc": plc})
    return datos.get("tipos", [])


def cambiar_propiedad(cliente: Any, plc: str, bloque: str, propiedad: str,
                      valor: str | int) -> dict[str, Any]:
    """Replica tia_ops/bloques.py:257 cambiar_propiedad (dentro de transaccion)."""
    if propiedad not in ("Name", "Number"):
        raise OperacionError(
            f"La propiedad '{propiedad}' de un bloque no se puede cambiar. "
            "Editables: ['Name', 'Number'].")
    datos = _enviar(cliente, p.CAMBIAR_PROPIEDAD,
                    {"plc": plc, "bloque": bloque, "propiedad": propiedad, "valor": valor})
    return {"bloque": datos["bloque"], "propiedad": datos["propiedad"], "valor": datos["valor"]}


def aplicar_cambios(cliente: Any, plc: str, bloque: str,
                    cambios: dict[str, str | int]) -> dict[str, Any]:
    """Replica tia_ops/bloques.py:317 aplicar_cambios."""
    desconocidas = sorted(k for k in cambios if k not in ("Name", "Number"))
    if desconocidas:
        raise OperacionError(
            f"Propiedades de bloque no editables: {desconocidas}. "
            "Editables: ['Name', 'Number'].")
    return _enviar(cliente, p.APLICAR_CAMBIOS,
                   {"plc": plc, "bloque": bloque, "cambios": dict(cambios)})


def leer_constantes(cliente: Any, plc: str, tabla: str) -> list[dict[str, Any]]:
    """Replica tia_ops/constantes.py:32 leer_constantes."""
    datos = _enviar(cliente, p.LEER_CONSTANTES, {"plc": plc, "tabla": tabla})
    return datos.get("constantes", [])


def cambiar_valor(cliente: Any, plc: str, tabla: str, nombre: str,
                  valor: str | int) -> dict[str, Any]:
    """Replica tia_ops/constantes.py:65 cambiar_valor (dentro de transaccion)."""
    return _enviar(cliente, p.CAMBIAR_VALOR,
                   {"plc": plc, "tabla": tabla, "nombre": nombre, "valor": valor})


def renombrar(cliente: Any, plc: str, tabla: str, nombre: str,
              nuevo_nombre: str) -> dict[str, Any]:
    """Replica tia_ops/constantes.py:109 renombrar (protocolo: renombrar_constante)."""
    return _enviar(cliente, p.RENOMBRAR_CONSTANTE,
                   {"plc": plc, "tabla": tabla, "nombre": nombre,
                    "nuevo_nombre": nuevo_nombre})


def compilar_plc(cliente: Any, plc: str) -> dict[str, Any]:
    """Replica tia_ops/compilar.py:111 compilar_plc (fuera de transaccion)."""
    return _enviar(cliente, p.COMPILAR_PLC, {"plc": plc})


def compilar_bloques(cliente: Any, plc: str, nombres: list[str]) -> dict[str, Any]:
    """Replica tia_ops/compilar.py:156 compilar_bloques."""
    if not nombres:
        raise OperacionError(
            "Se requiere la lista de bloques a compilar. Para compilar todo "
            "el PLC, usa compilar_plc().")
    return _enviar(cliente, p.COMPILAR_BLOQUES, {"plc": plc, "nombres": list(nombres)})


def exportar_bloques(cliente: Any, plc: str, destino: str | Path,
                     nombres: list[str] | None = None, *,
                     mantener_estructura: bool = False,
                     version_tia: str = "") -> dict[str, Any]:
    """Replica tia_ops/exportar.py:84 exportar_bloques (SimaticSD)."""
    if not isinstance(destino, (str, Path)) or not str(destino).strip():
        raise OperacionError("Se requiere el directorio destino.")
    if nombres is not None and not nombres:
        raise OperacionError(
            "Se requiere la lista de nombres a exportar: la lista esta vacia. "
            "Usa None para exportar todos.")
    return _enviar(cliente, p.EXPORTAR_BLOQUES,
                   {"plc": plc, "destino": str(destino), "nombres": nombres,
                    "mantener_estructura": mantener_estructura})


def exportar_tablas(cliente: Any, plc: str, destino: str | Path,
                    nombres: list[str] | None = None, *,
                    mantener_estructura: bool) -> dict[str, Any]:
    """Replica tia_ops/exportar.py:150 exportar_tablas (mantener_estructura
    obligatorio: con False la transaccion muere al reimportar)."""
    if not isinstance(destino, (str, Path)) or not str(destino).strip():
        raise OperacionError("Se requiere el directorio destino.")
    if nombres is not None and not nombres:
        raise OperacionError(
            "Se requiere la lista de nombres a exportar: la lista esta vacia. "
            "Usa None para exportar todos.")
    return _enviar(cliente, p.EXPORTAR_TABLAS,
                   {"plc": plc, "destino": str(destino), "nombres": nombres,
                    "mantener_estructura": mantener_estructura})


def importar_bloques(cliente: Any, plc: str, origen: str | Path,
                     carpeta_destino: str = "") -> dict[str, Any]:
    """Replica tia_ops/importar.py:31 importar_bloques."""
    return _enviar(cliente, p.IMPORTAR_BLOQUES,
                   {"plc": plc, "origen": str(origen), "carpeta_destino": carpeta_destino})


def importar_tablas(cliente: Any, plc: str, origen: str | Path,
                    carpeta_destino: str = "") -> dict[str, Any]:
    """Replica tia_ops/importar.py:90 importar_tablas."""
    return _enviar(cliente, p.IMPORTAR_TABLAS,
                   {"plc": plc, "origen": str(origen), "carpeta_destino": carpeta_destino})
