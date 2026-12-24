"""Prueba opcional de coexistencia: rueda siemens_tia_scripting + este worker.

SOLO Windows (requiere TIA Portal V21). Degradar con mensaje claro si la
rueda no está instalada.

La API de la rueda NO está en las referencias (informe
01_patrones_openness.md), así que este script NO inventa llamadas: ejecuta el
lado del worker (lecturas y una escritura segura de rollback) y reporta
comportamientos y tiempos; las operaciones de la rueda se hacen a mano en
paralelo (ver docs/PRUEBAS_WINDOWS.md punto 7 y anotar en RESULTADOS.md).

Uso:
    python scripts/coexistencia.py --worker RUTA_TiaWorker.exe [--pid N]
        [--permitir-escritura]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from demo_app import protocolo as p  # noqa: E402
from demo_app.cliente import Cliente  # noqa: E402

# Nombres plausibles del módulo de la rueda; si ninguno existe, degradar.
MODULOS_RUEDA = ("siemens_tia_scripting", "tia_scripting", "siemens_tia")


def rueda_instalada() -> str | None:
    for nombre in MODULOS_RUEDA:
        try:
            if importlib.util.find_spec(nombre) is not None:
                return nombre
        except (ImportError, ValueError):
            continue
    return None


def reportar(cliente: Cliente, op: str, args: dict | None = None) -> bool:
    """Envía una operación, muestra tiempo y resultado literal. True si ok."""
    inicio = time.monotonic()
    respuesta = cliente.enviar(op, args)
    transcurrido = time.monotonic() - inicio
    literal = json.dumps(
        {
            "ok": respuesta.ok,
            "data": respuesta.data,
            "error": (
                {"tipo": respuesta.error.tipo, "mensaje": respuesta.error.mensaje}
                if respuesta.error
                else None
            ),
        },
        ensure_ascii=False,
    )
    print(f"  {op:<22} {transcurrido * 1000:8.1f} ms  {literal}")
    return respuesta.ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", required=True, help="ruta a TiaWorker.exe")
    parser.add_argument("--pid", type=int, default=None,
                        help="pid del proceso TIA al que conectarse (por defecto, el primero)")
    parser.add_argument("--permitir-escritura", action="store_true",
                        help="además de lecturas, hace una escritura con rollback")
    args = parser.parse_args()

    if not Path(args.worker).exists():
        print(f"ERROR: no existe el worker indicado: {args.worker}", file=sys.stderr)
        return 2

    rueda = rueda_instalada()
    if rueda is None:
        print("AVISO: siemens_tia_scripting NO está instalado "
              f"(probados los módulos: {', '.join(MODULOS_RUEDA)}).")
        print("Coexistencia OMITIDA: instala la rueda y vuelve a ejecutar este script.")
        return 0

    print(f"Rueda detectada: {rueda}.")
    print("Su API no está en las referencias: haz TAMBIÉN las operaciones de la "
          "rueda a mano en paralelo y anota diálogos/fallos en docs/RESULTADOS.md.")

    comando = [args.worker]
    if args.permitir_escritura:
        comando.append("--permitir-escritura")

    fallos: list[str] = []
    plc: str | None = None
    with Cliente(comando, timeout_default=60) as cliente:
        print("Lado worker (lecturas):")
        if not reportar(cliente, p.PING):
            fallos.append("ping")
        if not reportar(cliente, p.PORTALES):
            fallos.append("portales")

        pid = args.pid
        if pid is None:
            respuesta = cliente.enviar(p.PORTALES)
            procesos = (respuesta.data or {}).get("procesos", [])
            procesos = [pr for pr in procesos if pr.get("modo") == "WithUserInterface"]
            if not procesos:
                print("ERROR: no hay proceso TIA con interfaz; abre TIA con el "
                      "proyecto de prueba y reintenta (o pasa --pid).", file=sys.stderr)
                return 1
            pid = procesos[0]["pid"]
        if not reportar(cliente, p.CONECTAR, {"pid": pid}):
            fallos.append("conectar")
        else:
            for op in (p.PROYECTO_INFO, p.LISTAR_PLCS):
                if not reportar(cliente, op):
                    fallos.append(op)
            plc = None
            respuesta = cliente.enviar(p.LISTAR_PLCS)
            plcs = (respuesta.data or {}).get("plcs") or []
            if plcs:
                plc = plcs[0]
                if not reportar(cliente, p.LISTAR_BLOQUES, {"plc": plc}):
                    fallos.append("listar_bloques")

        if args.permitir_escritura and plc is not None:
            print("Lado worker (una escritura segura, con rollback):")
            ok_iniciar = reportar(cliente, p.TRANSACCION_INICIAR,
                                  {"texto": "coexistencia"})
            if ok_iniciar:
                # Escritura reversible: iniciar + revertir no deja cambio.
                if not reportar(cliente, p.TRANSACCION_REVERTIR):
                    fallos.append("transaccion_revertir")
        elif args.permitir_escritura:
            print("AVISO: sin PLC disponible, la escritura de coexistencia se omite.")

    print()
    if fallos:
        print(f"Coexistencia TERMINADA CON FALLOS del lado worker: {', '.join(fallos)}")
        print("Anota además los comportamientos de la rueda y los diálogos.")
        return 1
    print("Coexistencia (lado worker) OK. Revisa arriba los tiempos y los "
          "resultados literales; anótalos en docs/RESULTADOS.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())