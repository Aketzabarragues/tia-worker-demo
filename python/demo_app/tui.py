"""TUI de la demo: menú numerado con input(), sin dependencias.

Funciona con el worker real (--worker RUTA, solo Windows con TIA V21) y con
el worker falso (--fake). Muestra en cada acción el tiempo y el resultado
literal del worker.

AVISO: las escrituras de este menú son solo para un PROYECTO DE PRUEBA
COPIADO, nunca para un proyecto de producción.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from demo_app import protocolo as p
from demo_app.cliente import Cliente

AVISO_ESCRITURAS = (
    "AVISO: las escrituras son solo para un PROYECTO DE PRUEBA COPIADO.\n"
    "Nunca ejecutes cambios contra un proyecto de producción."
)

MENU = """
=== Demo TIA worker ===
 1. Conectar (adjuntarse a un proceso TIA)
 2. Ver estado (ping + portales + proyecto)
 3. Listar PLC
 4. Listar bloques
 5. Listar atributos de un bloque
 6. Exportar bloque
 7. Aplicar cambio de propiedad con transacción (escribir)
 8. Prueba de tiempo máximo (dormir más que el límite)
 9. Reiniciar worker
 10. Salir
"""


def comando_worker(args: argparse.Namespace) -> list[str]:
    # El menú demuestra el flujo completo de escritura, así que ambas variantes
    # (falsa y real) se lanzan con las flags activadas. El aviso de proyecto de
    # prueba copiado sigue aplicando y la TUI pide confirmación antes de escribir.
    if args.worker:
        return [args.worker, "--permitir-escritura", "--permitir-crear"]
    if getattr(sys, "frozen", False):
        # Empaquetado con PyInstaller: no hay interprete para "-m"; se usa el
        # fake_worker que queda JUNTO al ejecutable (fake_worker.exe en
        # Windows; en Linux el binario se llama fake_worker, sin extensión).
        nombre = "fake_worker.exe" if sys.platform == "win32" else "fake_worker"
        falso = Path(sys.executable).parent / nombre
        if not falso.exists():
            print(f"ERROR: no se encontró {falso}", file=sys.stderr)
            sys.exit(2)
        return [str(falso), "--permitir-escritura", "--permitir-crear"]
    return [sys.executable, "-m", "demo_app.fake_worker",
            "--permitir-escritura", "--permitir-crear"]


def enviar_y_mostrar(
    cliente: Cliente,
    op: str,
    args: dict | None = None,
    timeout: float | None = None,
) -> p.Respuesta:
    """Envía una operación e imprime tiempo transcurrido y resultado literal."""
    inicio = time.monotonic()
    respuesta = cliente.enviar(op, args, timeout=timeout)
    transcurrido = (time.monotonic() - inicio) * 1000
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
    print(f"[{op}] {transcurrido:.1f} ms -> {literal}")
    return respuesta


def pedir(texto: str, por_defecto: str = "") -> str:
    sufijo = f" [{por_defecto}]" if por_defecto else ""
    valor = input(f"{texto}{sufijo}: ").strip()
    return valor or por_defecto


def accion_conectar(cliente: Cliente) -> None:
    portales = cliente.enviar(p.PORTALES)
    procesos = (portales.data or {}).get("procesos", []) if portales.ok else []
    if procesos:
        for proceso in procesos:
            print(f"  proceso pid={proceso.get('pid')} modo={proceso.get('modo')} "
                  f"proyecto={proceso.get('proyecto')}")
    pid = pedir("Pid al que conectar (Enter = primero con interfaz)")
    if not pid:
        con_interfaz = [pr for pr in procesos if pr.get("modo") == "WithUserInterface"]
        if not con_interfaz:
            print("No hay procesos TIA con interfaz; conecta TIA y reintenta.")
            return
        pid = str(con_interfaz[0]["pid"])
    try:
        enviar_y_mostrar(cliente, p.CONECTAR, {"pid": int(pid)})
    except ValueError:
        print("El pid debe ser un entero.")


def accion_estado(cliente: Cliente) -> None:
    enviar_y_mostrar(cliente, p.PING)
    enviar_y_mostrar(cliente, p.PORTALES)
    enviar_y_mostrar(cliente, p.PROYECTO_INFO)


def accion_listar_plcs(cliente: Cliente) -> None:
    respuesta = enviar_y_mostrar(cliente, p.LISTAR_PLCS)
    if respuesta.ok:
        for plc in (respuesta.data or {}).get("plcs", []):
            ruta = "/".join(plc.get("ruta") or []) or "(sin grupo)"
            print(f"  {plc.get('nombre')}: ruta = {ruta}")


def accion_listar_bloques(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    enviar_y_mostrar(cliente, p.LISTAR_BLOQUES, {"plc": plc})


def accion_listar_atributos(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    bloque = pedir("Bloque", "FB1")
    enviar_y_mostrar(cliente, p.LISTAR_ATRIBUTOS, {"plc": plc, "bloque": bloque})


def accion_exportar_bloque(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    bloque = pedir("Bloque", "FB1")
    carpeta = pedir("Carpeta de destino", "exportaciones")
    enviar_y_mostrar(cliente, p.EXPORTAR_BLOQUE,
                     {"plc": plc, "bloque": bloque, "carpeta": carpeta})


def accion_transaccion(cliente: Cliente) -> None:
    print(AVISO_ESCRITURAS)
    if pedir("Seguro que el proyecto es una COPIA DE PRUEBA? (s/n)", "n").lower() != "s":
        print("Cancelado.")
        return
    texto = pedir("Texto de la transacción", "cambio TUI")
    if not enviar_y_mostrar(cliente, p.TRANSACCION_INICIAR, {"texto": texto}).ok:
        return
    plc = pedir("Plc", "PLC_1")
    bloque = pedir("Bloque", "FB1")
    propiedad = pedir("Propiedad (Name o Number)", "Name")
    valor: object = pedir("Valor", "valor TUI")
    if propiedad == "Number":
        # Number exige un entero JSON y la TUI solo lee cadenas: se convierte.
        # Si no es entero, se envía tal cual y el worker lo rechaza con
        # parametros_invalidos (la conversión no se simula).
        try:
            valor = int(valor)
        except ValueError:
            print("Aviso: 'Number' requiere un entero; se enviará la cadena recibida")
    cambio = enviar_y_mostrar(cliente, p.CAMBIAR_PROPIEDAD,
                              {"plc": plc, "bloque": bloque,
                               "propiedad": propiedad, "valor": valor})
    decision = "r"
    if cambio.ok:
        decision = pedir("Confirmar (c) o revertir (r)", "r").lower()
    if decision == "c":
        enviar_y_mostrar(cliente, p.TRANSACCION_CONFIRMAR)
    else:
        enviar_y_mostrar(cliente, p.TRANSACCION_REVERTIR)


def accion_timeout(cliente: Cliente, timeout_default: float) -> None:
    segundos = float(pedir("Segundos a dormir", "10"))
    limite = float(pedir("Límite del cliente en segundos", "2"))
    print(f"Durmiendo {segundos:g}s con límite de {limite:g}s "
          f"(límite por defecto de la sesión: {timeout_default:g}s)...")
    respuesta = enviar_y_mostrar(cliente, p.DORMIR, {"segundos": segundos},
                                 timeout=limite)
    tipo = respuesta.error.tipo if respuesta.error else None
    if tipo == p.TIMEOUT:
        print("Timeout como se esperaba: el worker ha sido relanzado.")
    enviar_y_mostrar(cliente, p.PING)


def accion_reiniciar(cliente: Cliente) -> None:
    cliente.reiniciar()
    print("Worker reiniciado.")
    enviar_y_mostrar(cliente, p.PING)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="demo_app.tui", description=__doc__)
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--fake", action="store_true",
                       help="usa el worker falso (mismo protocolo, sin TIA)")
    grupo.add_argument("--worker", metavar="RUTA",
                       help="ruta a TiaWorker.exe (solo Windows con TIA V21)")
    parser.add_argument("--timeout", type=float, default=30.0,
                        help="tiempo máximo por defecto por operación, en segundos")
    parser.add_argument("--journal", default=None,
                        help="journal del worker falso (registra reversiones)")
    args = parser.parse_args(argv)

    print(AVISO_ESCRITURAS)
    comando = comando_worker(args)
    if args.journal:
        comando += ["--journal", args.journal]
    print(f"Worker: {' '.join(comando)}")

    with Cliente(comando, timeout_default=args.timeout) as cliente:
        while True:
            print(MENU)
            try:
                opcion = input("Opción> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            inicio = time.monotonic()
            try:
                if opcion == "1":
                    accion_conectar(cliente)
                elif opcion == "2":
                    accion_estado(cliente)
                elif opcion == "3":
                    accion_listar_plcs(cliente)
                elif opcion == "4":
                    accion_listar_bloques(cliente)
                elif opcion == "5":
                    accion_listar_atributos(cliente)
                elif opcion == "6":
                    accion_exportar_bloque(cliente)
                elif opcion == "7":
                    accion_transaccion(cliente)
                elif opcion == "8":
                    accion_timeout(cliente, args.timeout)
                elif opcion == "9":
                    accion_reiniciar(cliente)
                elif opcion == "10":
                    break
                else:
                    print("Opción no reconocida.")
            except (EOFError, KeyboardInterrupt, ValueError):
                print()
                break
            print(f"(acción terminada en {(time.monotonic() - inicio) * 1000:.1f} ms)")
    print("Adiós.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
