"""Errores de la capa tia_ops_worker: excepciones, nunca {"ok": False}.

Espejo de zc_suite/nucleo/tia/errores.py y zc_suite/errores.OperacionError.
"""
from __future__ import annotations


class ZCError(Exception):
    """Base neutra de la app (zc_suite/errores.py)."""


class OperacionError(ZCError):
    """Error de una operacion de tia_ops con mensaje para el operario."""


class TIAError(ZCError):
    """Fallo del subsistema TIA."""


class OcupadoError(TIAError):
    """Hay un trabajo en curso: no se puede encolar otro."""


class SinPortalError(TIAError):
    """No hay conexion con TIA Portal."""


class SinProyectoError(TIAError):
    """No hay ningun proyecto abierto en TIA Portal."""


class CanceladoError(TIAError):
    """El trabajo fue cancelado por el operario."""


class TransaccionError(TIAError):
    """Fallo en una transaccion de TIA (operacion o commit)."""


class FueraDelHiloError(TIAError):
    """El portal se ha usado desde un hilo que no es el de TIA."""


def texto_error(exc: BaseException) -> str:
    """nucleo/tia/errores.py:51-61 texto_error."""
    texto = f"{type(exc).__name__}: {exc}"
    notas = getattr(exc, "__notes__", None)
    if notas:
        texto += f" [{' | '.join(notas)}]"
    return texto
