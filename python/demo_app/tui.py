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
 10. Escanear bloques (detalle)
 11. Listar workspaces VCI
 12. Ver formatos de un bloque (VCI)
 13. Listar copias maestras
 14. Abrir biblioteca global
 15. Asignar bloque a workspace (escribir)
 16. Sincronizar bloque (escribir)
 17. Desasignar bloque (escribir)
 18. Insertar copia maestra (escribir)
 19. Listar mapeos VCI de un workspace
 20. Escanear tablas de tags
 21. Escanear tipos de usuario (UDT)
 22. Listar dispositivos
 23. Salir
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


def accion_listar_dispositivos(cliente: Cliente) -> None:
    respuesta = enviar_y_mostrar(cliente, p.LISTAR_DISPOSITIVOS)
    if respuesta.ok:
        for dispositivo in (respuesta.data or {}).get("dispositivos", []):
            print(f"  {dispositivo.get('nombre')}: tipo={dispositivo.get('tipo')} "
                  f"numero_items={dispositivo.get('numero_items')}")


def accion_listar_bloques(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    enviar_y_mostrar(cliente, p.LISTAR_BLOQUES, {"plc": plc})


def accion_escanear_bloques(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    respuesta = enviar_y_mostrar(cliente, p.ESCANEAR_BLOQUES, {"plc": plc})
    if respuesta.ok:
        for bloque in (respuesta.data or {}).get("bloques", []):
            print(f"  {bloque.get('nombre')}: tipo={bloque.get('tipo')} "
                  f"numero={bloque.get('numero')} ruta={bloque.get('ruta') or '(raíz)'}")
        print(f"  duracion_ms: {(respuesta.data or {}).get('duracion_ms')}")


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


def accion_vci_listar_workspaces(cliente: Cliente) -> None:
    respuesta = enviar_y_mostrar(cliente, p.VCI_LISTAR_WORKSPACES)
    if respuesta.ok:
        for ws in (respuesta.data or {}).get("workspaces", []):
            print(f"  {ws.get('nombre')}: root={ws.get('root')} "
                  f"idioma={ws.get('idioma')} "
                  f"objetos_mapeados={ws.get('objetos_mapeados')}")


def accion_vci_formatos(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    bloque = pedir("Bloque", "FB1")
    enviar_y_mostrar(cliente, p.VCI_FORMATOS, {"plc": plc, "bloque": bloque})


def accion_listar_copias_maestras(cliente: Cliente) -> None:
    biblioteca = pedir("Biblioteca (proyecto o global:<ruta .al21>)", "proyecto")
    enviar_y_mostrar(cliente, p.LISTAR_COPIAS_MAESTRAS, {"biblioteca": biblioteca})


def accion_abrir_biblioteca(cliente: Cliente) -> None:
    ruta = pedir("Ruta de la biblioteca .al21", r"C:\Librerias\Global.al21")
    enviar_y_mostrar(cliente, p.ABRIR_BIBLIOTECA, {"ruta": ruta})


def confirmar_copia() -> bool:
    print(AVISO_ESCRITURAS)
    return pedir("Seguro que el proyecto es una COPIA DE PRUEBA? (s/n)", "n").lower() == "s"


def accion_vci_asignar(cliente: Cliente) -> None:
    if not confirmar_copia():
        print("Cancelado.")
        return
    plc = pedir("Plc", "PLC_1")
    tipo_objeto = pedir("Tipo de objeto (bloque, tabla o udt)", "bloque")
    bloque = pedir("Objeto", "FB1")
    workspace = pedir("Workspace", "Workspace_1")
    print("La carpeta relativa es la ruta REAL dentro del workspace "
          "(subcarpetas anidadas permitidas); vacía = raíz del workspace.")
    carpeta = pedir("Carpeta relativa (vacío = raíz)", "")
    fichero = pedir("Nombre de fichero (sin extensión)", bloque)
    formato = pedir("Formato (SimaticML o SimaticSD)", "SimaticML")
    enviar_y_mostrar(cliente, p.VCI_ASIGNAR,
                     {"plc": plc, "bloque": bloque, "tipo_objeto": tipo_objeto,
                      "workspace": workspace, "nombre_fichero": fichero,
                      "formato": formato, "carpeta_relativa": carpeta})


def accion_vci_listar_mapeos(cliente: Cliente) -> None:
    workspace = pedir("Workspace", "Workspace_1")
    respuesta = enviar_y_mostrar(cliente, p.VCI_LISTAR_MAPEOS,
                                 {"workspace": workspace})
    if respuesta.ok:
        for mapeo in (respuesta.data or {}).get("mapeos", []):
            print(f"  {mapeo.get('nombre_fichero')}: formato={mapeo.get('formato')} "
                  f"directorio={mapeo.get('directorio')} "
                  f"estado={mapeo.get('estado')} objeto={mapeo.get('objeto')}")


def accion_vci_sincronizar(cliente: Cliente) -> None:
    if not confirmar_copia():
        print("Cancelado.")
        return
    plc = pedir("Plc", "PLC_1")
    tipo_objeto = pedir("Tipo de objeto (bloque, tabla o udt)", "bloque")
    bloque = pedir("Objeto", "FB1")
    modo = pedir("Modo (proyecto_a_workspace o workspace_a_proyecto)",
                 "proyecto_a_workspace")
    enviar_y_mostrar(cliente, p.VCI_SINCRONIZAR,
                     {"plc": plc, "bloque": bloque, "tipo_objeto": tipo_objeto,
                      "modo": modo})


def accion_vci_desasignar(cliente: Cliente) -> None:
    if not confirmar_copia():
        print("Cancelado.")
        return
    plc = pedir("Plc", "PLC_1")
    tipo_objeto = pedir("Tipo de objeto (bloque, tabla o udt)", "bloque")
    bloque = pedir("Objeto", "FB1")
    enviar_y_mostrar(cliente, p.VCI_DESASIGNAR,
                     {"plc": plc, "bloque": bloque, "tipo_objeto": tipo_objeto})


def accion_insertar_copia_maestra(cliente: Cliente) -> None:
    if not confirmar_copia():
        print("Cancelado.")
        return
    plc = pedir("Plc", "PLC_1")
    biblioteca = pedir("Biblioteca (proyecto o global:<ruta .al21>)", "proyecto")
    copia = pedir("Copia maestra", "SCADA_PROF")
    grupo = pedir("Grupo (vacio = raiz)", "")
    modo = pedir("Modo (throw_if_exists, rename o replace)", "rename")
    enviar_y_mostrar(cliente, p.INSERTAR_COPIA_MAESTRA, {
        "plc": plc, "biblioteca": biblioteca, "copia": copia,
        "grupo": grupo, "modo": modo})


def accion_escanear_tablas_tags(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    respuesta = enviar_y_mostrar(cliente, p.ESCANEAR_TABLAS_TAGS, {"plc": plc})
    if respuesta.ok:
        tablas = (respuesta.data or {}).get("tablas", [])
        for tabla in tablas:
            print(f"  {tabla.get('nombre')}: ruta={tabla.get('ruta') or '(raíz)'}")
        print(f"  {len(tablas)} tablas, duracion_ms: {(respuesta.data or {}).get('duracion_ms')}")


def accion_escanear_tipos_usuario(cliente: Cliente) -> None:
    plc = pedir("Plc", "PLC_1")
    respuesta = enviar_y_mostrar(cliente, p.ESCANEAR_TIPOS_USUARIO, {"plc": plc})
    if respuesta.ok:
        tipos = (respuesta.data or {}).get("tipos", [])
        for tipo in tipos:
            print(f"  {tipo.get('nombre')}: tipo={tipo.get('tipo')} "
                  f"numero={tipo.get('numero')} ruta={tipo.get('ruta') or '(raíz)'}")
        print(f"  {len(tipos)} tipos, duracion_ms: {(respuesta.data or {}).get('duracion_ms')}")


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
                    accion_escanear_bloques(cliente)
                elif opcion == "11":
                    accion_vci_listar_workspaces(cliente)
                elif opcion == "12":
                    accion_vci_formatos(cliente)
                elif opcion == "13":
                    accion_listar_copias_maestras(cliente)
                elif opcion == "14":
                    accion_abrir_biblioteca(cliente)
                elif opcion == "15":
                    accion_vci_asignar(cliente)
                elif opcion == "16":
                    accion_vci_sincronizar(cliente)
                elif opcion == "17":
                    accion_vci_desasignar(cliente)
                elif opcion == "18":
                    accion_insertar_copia_maestra(cliente)
                elif opcion == "19":
                    accion_vci_listar_mapeos(cliente)
                elif opcion == "20":
                    accion_escanear_tablas_tags(cliente)
                elif opcion == "21":
                    accion_escanear_tipos_usuario(cliente)
                elif opcion == "22":
                    accion_listar_dispositivos(cliente)
                elif opcion == "23":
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
