"""Benchmark de escaneo: worker C# frente a zc-automation-suite.

SOLO Windows con TIA Portal V21 y un proyecto abierto. NO se ejecuta en
Linux: el autor lo ejecuta despues (este script solo se escribe y se
comprueba con ``python -m py_compile``).

Mide, sobre el MISMO PLC y el MISMO proyecto:
  (a) el worker: conectar por pid y cada operacion de ``--ops``
      (``escanear_bloques``, ``escanear_tablas_tags``,
      ``escanear_tipos_usuario``; por defecto las tres), con
      ``--repeticiones`` repeticiones por operacion y resumen
      mediana/min/max;
  (b) la suite: ``zc_suite.tia_ops.bloques.escanear_bloques(portal, plc)``
      con ``siemens_tia_scripting`` (solo si ``escanear_bloques`` esta
      en ``--ops``: la suite solo expone ese escaneo).
NUNCA se mezclan las dos conexiones: se mide (a) entero, se cierra el
worker, y despues se mide (b) entero y se cierra la conexion de la suite.

Uso:
    python scripts/benchmark_escaneo.py --worker RUTA_TiaWorker.exe \\
        --pid 4632 --plc ZC_PLC_STD [--repeticiones 5] [--saltar-suite]
        [--resolver propio] [--ruta-suite RUTA_backend_de_zc]
        [--ops escanear_bloques,escanear_tablas_tags,escanear_tipos_usuario]
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from demo_app import protocolo as p
from demo_app.cliente import Cliente


def resumir(nombre: str, tiempos: list[float]) -> None:
    print(
        f"{nombre}: n={len(tiempos)} mediana={statistics.median(tiempos):.1f} ms "
        f"min={min(tiempos):.1f} ms max={max(tiempos):.1f} ms"
    )


# Operaciones de escaneo medibles con el worker y su clave de resultado.
# La clave singular solo se usa para el texto de cada repeticion.
_OPS_ESCANEO: dict[str, tuple[str, str]] = {
    p.ESCANEAR_BLOQUES: ("bloques", "bloque"),
    p.ESCANEAR_TABLAS_TAGS: ("tablas", "tabla"),
    p.ESCANEAR_TIPOS_USUARIO: ("tipos", "tipo"),
}


def medir_worker(
    worker: str,
    pid: int,
    plc: str,
    repeticiones: int,
    resolver: str,
    timeout: float,
    ops: list[str],
) -> dict[str, list[float]]:
    """(a) Escaneo con el worker. El Cliente se cierra al salir: sin mezcla.

    Mide cada op de ``ops`` con ``repeticiones`` repeticiones y devuelve
    {op: tiempos} en el orden pedido.
    """
    tiempos_por_op: dict[str, list[float]] = {}
    with Cliente(
        [worker, f"--resolver={resolver}"], timeout_default=timeout
    ) as cliente:
        conectado = cliente.enviar(p.CONECTAR, {"pid": pid})
        if not conectado.ok:
            raise RuntimeError(f"conectar al pid {pid} fallo: {conectado.error}")
        print(
            f"(a) worker conectado: pid={conectado.data.get('pid')} "
            f"proyecto={conectado.data.get('proyecto')} modo={conectado.data.get('modo')}"
        )
        for op in ops:
            clave, singular = _OPS_ESCANEO[op]
            tiempos: list[float] = []
            for _ in range(repeticiones):
                inicio = time.perf_counter()
                respuesta = cliente.enviar(op, {"plc": plc})
                transcurrido = (time.perf_counter() - inicio) * 1000
                if not respuesta.ok:
                    raise RuntimeError(f"{op} fallo: {respuesta.error}")
                print(
                    f"  (a) {op}: {transcurrido:.1f} ms (worker: "
                    f"duracion_ms={respuesta.data.get('duracion_ms')}, "
                    f"{len(respuesta.data.get(clave, []))} {singular}s)"
                )
                tiempos.append(transcurrido)
            tiempos_por_op[op] = tiempos
    return tiempos_por_op


def medir_suite(
    plc: str, repeticiones: int, pid: int, ruta_suite: str | None
) -> list[float] | None:
    """(b) Escaneo con la suite. None si no se puede importar (degrada)."""
    if importlib.util.find_spec("siemens_tia_scripting") is None:
        print(
            "AVISO: siemens_tia_scripting NO esta instalado: la parte (b) "
            "se omite. Instala la rueda oficial de Siemens y vuelve a "
            "ejecutar para medir la suite."
        )
        return None
    if ruta_suite:
        sys.path.insert(0, ruta_suite)
    try:
        import siemens_tia_scripting as ts
        from zc_suite.tia_ops.bloques import escanear_bloques
    except ImportError as exc:
        print(
            f"AVISO: no se pudo importar la parte (b) ({exc}): se omite. "
            "Comprueba que zc_suite esta en el path (usa --ruta-suite "
            "con el backend de zc-automation-suite si hace falta)."
        )
        return None
    # Mismo enganche que la suite (zc_suite/nucleo/tia/servicio.py:
    # abrir_portal "attach": ts.attach_portal(portal_mode=
    # Enums.PortalMode.WithGraphicalUserInterface)). El enganche no lleva
    # pid: despues se comprueba portal.get_process_id() == pid y, si no
    # coincide, se aborta (b) sin mezclar conexiones.
    portal = ts.attach_portal(
        portal_mode=ts.Enums.PortalMode.WithGraphicalUserInterface
    )
    try:
        pid_real = int(portal.get_process_id())
        print(f"(b) suite conectada: pid={pid_real} (pedido: {pid})")
        if pid_real != pid:
            print(
                f"AVISO: la suite se engancho a pid {pid_real}, no al "
                f"pid pedido {pid}: la parte (b) se omite."
            )
            return None
        tiempos: list[float] = []
        for _ in range(repeticiones):
            inicio = time.perf_counter()
            bloques = escanear_bloques(portal, plc)
            transcurrido = (time.perf_counter() - inicio) * 1000
            print(f"  (b) {transcurrido:.1f} ms ({len(bloques)} bloques)")
            tiempos.append(transcurrido)
        return tiempos
    finally:
        # Cerrar la conexion de la suite (servicio.py:cerrar_portal:
        # detach para "attach", close_portal para "open").
        cerrado = False
        with contextlib.suppress(Exception):
            portal.detach()
            cerrado = True
        if not cerrado:
            with contextlib.suppress(Exception):
                portal.close_portal()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", required=True, help="ruta a TiaWorker.exe")
    parser.add_argument(
        "--pid", type=int, required=True, help="pid del proceso TIA abierto"
    )
    parser.add_argument("--plc", required=True, help="nombre del PLC")
    parser.add_argument(
        "--repeticiones",
        type=int,
        default=5,
        help="veces que se mide cada parte (por defecto 5)",
    )
    parser.add_argument(
        "--saltar-suite",
        action="store_true",
        help="salta la parte (b) (zc-automation-suite)",
    )
    parser.add_argument(
        "--resolver",
        default="propio",
        help="resolvedor del worker: propio (por defecto) o siemens",
    )
    parser.add_argument(
        "--ruta-suite",
        default=None,
        help="backend de zc-automation-suite, si zc_suite no esta instalado en el path",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="tiempo maximo por operacion del worker, en segundos",
    )
    parser.add_argument(
        "--ops",
        default=",".join(_OPS_ESCANEO),
        help="operaciones de escaneo separadas por comas: escanear_bloques, "
        "escanear_tablas_tags, escanear_tipos_usuario (por defecto las tres)",
    )
    args = parser.parse_args(argv)

    ops = [op.strip() for op in args.ops.split(",") if op.strip()]
    desconocidas = [op for op in ops if op not in _OPS_ESCANEO]
    if not ops:
        print("ERROR: --ops no indica ninguna operacion", file=sys.stderr)
        return 2
    if desconocidas:
        print(
            f"ERROR: operaciones desconocidas en --ops: {', '.join(desconocidas)} "
            f"(validas: {', '.join(_OPS_ESCANEO)})",
            file=sys.stderr,
        )
        return 2

    if not Path(args.worker).exists():
        print(f"ERROR: no existe el worker indicado: {args.worker}", file=sys.stderr)
        return 2
    if args.repeticiones < 1:
        print("ERROR: --repeticiones debe ser >= 1", file=sys.stderr)
        return 2

    print(
        f"Benchmark de escaneo: plc={args.plc} pid={args.pid} "
        f"repeticiones={args.repeticiones} ops={','.join(ops)}"
    )
    try:
        tiempos_worker = medir_worker(
            args.worker,
            args.pid,
            args.plc,
            args.repeticiones,
            args.resolver,
            args.timeout,
            ops,
        )
    except RuntimeError as exc:
        print(f"ERROR en la parte (a): {exc}", file=sys.stderr)
        return 1
    for op in ops:
        resumir(f"(a) worker {op}", tiempos_worker[op])

    if not args.saltar_suite:
        if p.ESCANEAR_BLOQUES not in ops:
            print(
                "AVISO: la parte (b) solo mide escanear_bloques y no esta "
                "en --ops: se omite."
            )
        else:
            tiempos_suite = medir_suite(
                args.plc, args.repeticiones, args.pid, args.ruta_suite
            )
            if tiempos_suite is not None:
                resumir("(b) zc-automation-suite", tiempos_suite)
                if (
                    statistics.median(tiempos_worker[p.ESCANEAR_BLOQUES])
                    <= statistics.median(tiempos_suite)
                ):
                    print("Resultado: el worker fue mas rapido en mediana.")
                else:
                    print("Resultado: la suite fue mas rapida en mediana.")
    print("Benchmark terminado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
