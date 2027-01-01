"""Validaciones puras de bloques.py:201 y :237 (mensajes literales)."""
from __future__ import annotations

from typing import Any

from demo_app.tia_ops_worker.errores import OperacionError


def validar_numero(valor: Any) -> int:
    """Replica zc_suite/tia_ops/bloques.py:201 validar_numero."""
    if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
        return valor
    if isinstance(valor, str):
        try:
            numero = int(valor.strip())
        except ValueError:
            pass
        else:
            if numero >= 0:
                return numero
    raise OperacionError(
        f"El numero de bloque no es valido: se recibio {valor!r}. "
        "Debe ser un numero entero (0, 1, 2, ...)."
    )


def validar_nombre(valor: Any) -> str:
    """Replica zc_suite/tia_ops/bloques.py:237 validar_nombre."""
    if isinstance(valor, str) and valor.strip():
        return valor.strip()
    raise OperacionError(
        f"El nombre del bloque no es valido: se recibio {valor!r}. "
        "Debe ser una cadena no vacia."
    )
