"""Context manager transaccion(cliente, texto) sobre las ops del worker.

Replica nucleo/tia/transaccion.py:50-107: inicia; si el cuerpo falla con
CUALQUIER excepcion (incluidas BaseException) hace rollback y RELANZA la
excepcion ORIGINAL sin envolverla (con nota); si falla el commit, rollback
y TransaccionError distinguiendo fallo de la operacion del fallo del
commit. Con cancelacion, el rollback tambien se ejecuta.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any

from demo_app import protocolo as p
from demo_app.tia_ops_worker.errores import TransaccionError

# nucleo/tia/servicio.py:60 AVISO_TIA_CERRADO (literal).
AVISO_TIA_CERRADO = "TIA Portal se ha cerrado o no responde"


def _revertir(cliente: Any, texto: str) -> tuple[bool, str]:
    """Rollback (transaccion_revertir); devuelve (ok, detalle)."""
    respuesta = cliente.enviar(p.TRANSACCION_REVERTIR)
    if respuesta.ok:
        return True, ""
    detalle = respuesta.error.mensaje if respuesta.error else "sin detalle"
    return False, f"{respuesta.error.tipo}: {detalle}" if respuesta.error else detalle


@contextmanager
def transaccion(cliente: Any, texto: str) -> Iterator[None]:
    """Context manager de transaccion con la semantica de la app."""
    respuesta = cliente.enviar(p.TRANSACCION_INICIAR, {"texto": texto})
    if not respuesta.ok:
        raise TransaccionError(
            respuesta.error.mensaje if respuesta.error else "no se pudo iniciar")
    try:
        yield
    except BaseException as exc:
        ok, detalle = _revertir(cliente, texto)
        if ok:
            with suppress(AttributeError):
                exc.add_note(f"Transaccion '{texto}': fallo de la operacion. "
                             "Rollback ejecutado.")
            raise
        raise TransaccionError(
            f"Fallo de la operacion en la transaccion '{texto}': "
            f"{type(exc).__name__}: {exc}. Rollback NO completado ({detalle}): "
            "el proyecto puede haber quedado a medias.") from exc
    respuesta = cliente.enviar(p.TRANSACCION_CONFIRMAR)
    if respuesta.ok:
        return
    exc_commit = respuesta.error
    ok, detalle = _revertir(cliente, texto)
    if ok:
        raise TransaccionError(
            f"Fallo del commit de la transaccion '{texto}': "
            f"{exc_commit.tipo if exc_commit else 'error'}: "
            f"{exc_commit.mensaje if exc_commit else ''}. "
            "No se confirmo nada: el rollback dejo el proyecto como estaba.")
    raise TransaccionError(
        f"Fallo del commit de la transaccion '{texto}': "
        f"{exc_commit.tipo if exc_commit else 'error'}: "
        f"{exc_commit.mensaje if exc_commit else ''}. "
        f"Rollback NO completado ({detalle}): el proyecto puede haber "
        "quedado a medias.")
