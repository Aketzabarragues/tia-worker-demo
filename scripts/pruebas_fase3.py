"""Harness de la Fase 3: un escenario por invocacion contra el worker real.

Uso (desde la raiz del repo, con TIA V21 ya abierto y un proyecto COPIA):
    python scripts/pruebas_fase3.py --pid 1234 exportar_bloques PLC_1 C:\\tmp\\exp FB1
    python scripts/pruebas_fase3.py --pid 1234 exportar_bloques PLC_1 C:\\tmp\\exp --todos
    python scripts/pruebas_fase3.py --pid 1234 compilar_plc PLC_1
    python scripts/pruebas_fase3.py --pid 1234 cancelar_en_lote PLC_1 FB1 FB2

Solo usa la capa demo_app/tia_ops_worker (conectar es la unica llamada
directa a Cliente, porque tia_ops_worker no expone conectar). Cada
escenario imprime la respuesta literal (JSON pretty), el tiempo y el hueco
"DIALOGO: SIN CONFIRMAR POR EL USUARIO" (el worker no puede detectar
dialogos: el usuario los confirma en la pantalla de TIA).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from demo_app import protocolo as p  # noqa: E402
from demo_app.cliente import Cliente  # noqa: E402
from demo_app.tia_ops_worker import (  # noqa: E402
    AVISO_TIA_CERRADO,
    OperacionError,
    OcupadoError,
    cancelar,
    transaccion,
)
from demo_app import tia_ops_worker as tw  # noqa: E402


def _imprimir(escenario: str, resultado: object, ms: float) -> None:
    print(json.dumps(
        {"escenario": escenario, "resultado": resultado, "tiempo_ms": round(ms, 1),
         "dialogo": "DIALOGO: SIN CONFIRMAR POR EL USUARIO",
         "nota": "RESTAURAR: este escenario puede haber modificado el proyecto "
                 "copia; la Fase 3 lo verifica con el usuario."},
        ensure_ascii=False, indent=2, default=str))


def _ejecutar(escenario: str, funcion):
    inicio = time.monotonic()
    try:
        resultado = funcion()
    except Exception as exc:  # noqa: BLE001 - se reporta literal
        _imprimir(escenario, {"error": type(exc).__name__, "mensaje": str(exc)},
                  (time.monotonic() - inicio) * 1000)
        return 1
    _imprimir(escenario, resultado, (time.monotonic() - inicio) * 1000)
    return 0


def _conectar(cliente: Cliente, pid: int) -> None:
    respuesta = cliente.enviar(p.CONECTAR, {"pid": pid})
    if not respuesta.ok:
        raise OperacionError(f"conectar pid {pid}: {respuesta.error}")


def _lote_en_hilo(cliente: Cliente, plc: str, nombres: list[str]):
    captura: dict[str, object] = {}

    def correr():
        try:
            captura["resultado"] = tw.leer_bloques(cliente, plc, nombres)
        except Exception as exc:  # noqa: BLE001
            captura["error"] = f"{type(exc).__name__}: {exc}"

    hilo = threading.Thread(target=correr)
    hilo.start()
    return hilo, captura


def _parsear_nombres(textos: list[str]) -> list[str]:
    """Acepta nombres sueltos (FB1 FB2) o una unica cadena JSON (["FB1"])."""
    if len(textos) == 1 and textos[0].strip().startswith("["):
        return json.loads(textos[0])
    return list(textos)


def _nombres_exportacion(a: argparse.Namespace) -> list[str] | None:
    """--todos o ausencia de nombres -> None (exportar todo el PLC)."""
    if a.todos or not a.nombres:
        return None
    return list(a.nombres)


def esc_cancelar_en_lote(cliente: Cliente, a: argparse.Namespace):
    hilo, captura = _lote_en_hilo(cliente, a.plc, _parsear_nombres(a.nombres))
    time.sleep(0.3)
    cancelado = cancelar(cliente)
    hilo.join(timeout=30)
    return {"cancelar": cancelado, "lote": captura}


def esc_ocupado(cliente: Cliente, a: argparse.Namespace):
    hilo, captura = _lote_en_hilo(cliente, a.plc, ["FB1"] * 50)
    while not cliente.ocupado():
        time.sleep(0.01)
    try:
        tw.listar_plcs(cliente)
        segunda = "sin error ocupado (la primera termino demasiado rapido)"
    except OcupadoError as exc:
        segunda = f"OcupadoError: {exc}"
    hilo.join(timeout=30)
    return {"segunda_peticion": segunda, "primera": captura}


def esc_matar_python(cliente: Cliente, a: argparse.Namespace):
    # Mata el proceso PYTHON (no el worker) con la transaccion abierta:
    # al cerrarse stdin el worker debe cerrarse solo y hacer rollback.
    with transaccion(cliente, "matar_python"):
        resultado = tw.cambiar_propiedad(cliente, a.plc, a.bloque, "Number", 999)
        print(json.dumps({"escenario": "matar_python", "escritura": resultado,
                          "nota": "se mata el proceso python con la transaccion "
                                  "abierta; el worker debe cerrarse solo al "
                                  "cerrarse stdin y hacer rollback"},
                         ensure_ascii=False, indent=2), flush=True)
        os._exit(0)  # noqa: PLC0415 - intencional: sin __exit__ de transaccion
    return None


def esc_tia_cerrado(cliente: Cliente, a: argparse.Namespace):
    # No mata TIA: el usuario cierra TIA manualmente antes de lanzar esto.
    try:
        tw.escanear_bloques(cliente, a.plc)
        return {"aviso_detectado": False,
                "nota": "TIA parece responder; cierra TIA y repite el escenario"}
    except OperacionError as exc:
        return {"aviso_detectado": str(exc) == AVISO_TIA_CERRADO,
                "mensaje": str(exc), "pid_recordado": cliente.pid_conectado}


def _con_transaccion(cliente: Cliente, texto: str, funcion):
    with transaccion(cliente, texto):
        return funcion()


def _json_lista(texto: str | None) -> list[str] | None:
    return json.loads(texto) if texto else None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", default=str(Path(__file__).resolve().parents[1]
                                                / "worker" / "bin" / "Release" / "net48"
                                                / "TiaWorker.exe"))
    parser.add_argument("--pid", type=int, default=None,
                        help="pid del TIA ya abierto (obligatorio salvo tia_cerrado)")
    parser.add_argument("--resolver", default="propio")
    parser.add_argument("--timeout", type=float, default=60.0)
    sub = parser.add_subparsers(dest="escenario", required=True)
    def _sub(nombre: str, *argumentos):
        parser_esc = sub.add_parser(nombre)
        for argumento in argumentos:
            parser_esc.add_argument(*argumento[0], **argumento[1])
        return parser_esc

    _sub("exportar_bloques", (("plc",), {}), (("destino",), {}),
         (("nombres",), {"nargs": "*", "default": None,
                         "help": "nombres a exportar; sin nombres o con --todos "
                                 "se exporta todo el PLC (None)"}),
         (("--todos",), {"action": "store_true",
                         "help": "exportar todo el PLC (nombres=None)"}))
    _sub("exportar_tablas", (("plc",), {}), (("destino",), {}),
         (("nombres",), {"nargs": "*", "default": None,
                         "help": "nombres a exportar; sin nombres o con --todos "
                                 "se exporta todo el PLC (None)"}),
         (("mantener_estructura",), {"type": int}),
         (("--todos",), {"action": "store_true",
                         "help": "exportar todo el PLC (nombres=None)"}))
    _sub("importar_bloques", (("plc",), {}), (("origen",), {}),
         (("carpeta_destino",), {"nargs": "?", "default": ""}))
    _sub("importar_tablas", (("plc",), {}), (("origen",), {}),
         (("carpeta_destino",), {"nargs": "?", "default": ""}))
    _sub("compilar_plc", (("plc",), {}))
    _sub("compilar_bloques", (("plc",), {}),
         (("nombres",), {"nargs": "+",
                         "help": "nombres sueltos (FB1 OB1) o JSON ([\"FB1\"])"}))
    _sub("listar_plcs")
    _sub("info_proyecto")
    _sub("leer_constantes", (("plc",), {}), (("tabla",), {}))
    _sub("cambiar_valor", (("plc",), {}), (("tabla",), {}),
         (("nombre",), {}), (("valor",), {}))
    _sub("renombrar_constante", (("plc",), {}), (("tabla",), {}),
         (("nombre",), {}), (("nuevo_nombre",), {}))
    _sub("aplicar_cambios", (("plc",), {}), (("bloque",), {}),
         (("cambios_json",), {}))
    _sub("leer_bloques", (("plc",), {}),
         (("nombres",), {"nargs": "+",
                         "help": "nombres sueltos (FB1 DB1) o JSON ([\"FB1\"])"}))
    _sub("abrir_proyecto", (("ruta",), {}))
    _sub("cancelar_en_lote", (("plc",), {}),
         (("nombres",), {"nargs": "+",
                         "help": "nombres sueltos (FB1 FB2) o JSON ([\"FB1\"])"}))
    _sub("ocupado", (("plc",), {}))
    _sub("matar_python", (("plc",), {}), (("bloque",), {}))
    _sub("tia_cerrado", (("plc",), {}))
    a = parser.parse_args(argv)

    if a.pid is None and a.escenario != "tia_cerrado":
        parser.error("--pid es obligatorio (salvo tia_cerrado)")

    comando = [a.worker, "--permitir-escritura", "--permitir-crear",
               f"--resolver={a.resolver}"]
    with Cliente(comando, timeout_default=a.timeout) as cliente:
        if a.pid is not None:
            try:
                _conectar(cliente, a.pid)
            except Exception as exc:  # noqa: BLE001 - se reporta literal
                _imprimir(a.escenario, {"error": type(exc).__name__,
                                        "mensaje": str(exc)}, 0.0)
                return 1
        despachos = {
            "exportar_bloques": lambda: tw.exportar_bloques(
                cliente, a.plc, a.destino, _nombres_exportacion(a)),
            "exportar_tablas": lambda: tw.exportar_tablas(
                cliente, a.plc, a.destino, _nombres_exportacion(a),
                mantener_estructura=bool(a.mantener_estructura)),
            "importar_bloques": lambda: tw.importar_bloques(cliente, a.plc, a.origen, a.carpeta_destino),
            "importar_tablas": lambda: tw.importar_tablas(cliente, a.plc, a.origen, a.carpeta_destino),
            "compilar_plc": lambda: tw.compilar_plc(cliente, a.plc),
            "compilar_bloques": lambda: tw.compilar_bloques(
                cliente, a.plc, _parsear_nombres(a.nombres)),
            "listar_plcs": lambda: tw.listar_plcs(cliente),
            "info_proyecto": lambda: tw.info_proyecto(cliente),
            "leer_constantes": lambda: tw.leer_constantes(cliente, a.plc, a.tabla),
            "cambiar_valor": lambda: _con_transaccion(
                cliente, "cambiar_valor",
                lambda: tw.cambiar_valor(cliente, a.plc, a.tabla, a.nombre, a.valor)),
            "renombrar_constante": lambda: _con_transaccion(
                cliente, "renombrar",
                lambda: tw.renombrar(cliente, a.plc, a.tabla, a.nombre, a.nuevo_nombre)),
            "aplicar_cambios": lambda: _con_transaccion(
                cliente, "aplicar_cambios",
                lambda: tw.aplicar_cambios(cliente, a.plc, a.bloque, json.loads(a.cambios_json))),
            "leer_bloques": lambda: tw.leer_bloques(
                cliente, a.plc, _parsear_nombres(a.nombres)),
            "abrir_proyecto": lambda: tw.abrir_proyecto(cliente, a.ruta),
            "cancelar_en_lote": lambda: esc_cancelar_en_lote(cliente, a),
            "ocupado": lambda: esc_ocupado(cliente, a),
            "matar_python": lambda: esc_matar_python(cliente, a),
            "tia_cerrado": lambda: esc_tia_cerrado(cliente, a),
        }
        return _ejecutar(a.escenario, despachos[a.escenario])


if __name__ == "__main__":
    sys.exit(main())
