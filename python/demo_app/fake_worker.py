"""Worker falso en Python: mismo protocolo y mismo transporte que el worker C#.

Simula portales, PLCs, bloques, bibliotecas, transacciones y escrituras sin
tocar TIA Portal. Pensado para probar el cliente y la TUI en Linux.

Uso: python3 -m demo_app.fake_worker [--journal RUTA] [--permitir-escritura]
        [--permitir-crear] [--morir-despues] [--linea-invalida]
        [--simular-fallo-silencioso]
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import signal
import sys
import time
from collections.abc import Callable
from typing import Any

from demo_app import protocolo as p

VERSION_WORKER = "fake-0.1.0"

_BLOQUES_INICIALES: dict[str, list[dict[str, Any]]] = {
    "PLC_1": [
        {"nombre": "OB1", "numero": 1, "lenguaje": "KOP"},
        {"nombre": "FB1", "numero": 1, "lenguaje": "SCL"},
        {"nombre": "DB1", "numero": 1, "lenguaje": "DB"},
    ],
    "PLC_2": [
        {"nombre": "OB1", "numero": 1, "lenguaje": "KOP"},
    ],
}

# PLCs simulados con su posición en los grupos de dispositivos: mismo contrato
# que el worker C# (nombre, grupo del padre directo y ruta de grupos; sin
# grupo → None y lista vacía).
_PLCS_INICIALES: list[dict[str, Any]] = [
    {"nombre": "PLC_1", "grupo": None, "ruta": []},
    {"nombre": "PLC_2", "grupo": "GrupoPrueba", "ruta": ["GrupoPrueba"]},
]

# Propiedades que el simulador deja escribir: whitelist verificada en zc
# (PROPIEDADES_EDITABLES = {"Name", "Number"}, backend/zc_suite/tia_ops/
# bloques.py:58). IGUAL que el worker real: cualquier otra propiedad
# responde "parametros_invalidos" (EscrituraOperaciones.TipoDePropiedadEscriturable).
# El fallo silencioso se simula con --simular-fallo-silencioso (la escritura
# se acepta pero NO se aplica; el releer lo detecta, como en TIA real).
PROPIEDADES_ESCRITIBLES = {"Name", "Number"}

# Mapa de atributos Openness reales a las claves del bloque simulado: el
# worker falso guarda los bloques con claves de protocolo (nombre/numero) y
# traduce Name/Number a ellas.
_ATRIBUTOS_A_CLAVES = {"Name": "nombre", "Number": "numero"}


class ErrorFake(Exception):
    """Fallo esperado del worker falso; se traduce a respuesta de error."""

    def __init__(self, tipo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.tipo = tipo
        self.mensaje = mensaje


class FakeWorker:
    def __init__(self, args: argparse.Namespace) -> None:
        self.journal: str | None = args.journal
        self.permitir_escritura: bool = args.permitir_escritura
        self.permitir_crear: bool = args.permitir_crear
        self.linea_invalida: bool = args.linea_invalida
        self.morir_despues: bool = args.morir_despues
        self.simular_fallo_silencioso: bool = args.simular_fallo_silencioso
        self.conectado_pid: int | None = None
        self.transaccion: dict[str, Any] | None = None
        self.bloques = copy.deepcopy(_BLOQUES_INICIALES)
        self.portales = [
            {"pid": 4321, "proyecto": r"C:\Proyectos\PruebaCopiado\PruebaCopiado.ap21",
             "modo": "WithUserInterface"},
            {"pid": 8765, "proyecto": None, "modo": "WithoutUserInterface"},
        ]
        # Forma alineada con el worker C#: objetos {"nombre", "tipo"}
        # (globales vía TiaPortal.GlobalLibraries + biblioteca del proyecto).
        self.bibliotecas = [
            {"nombre": "LibreriaGlobal", "tipo": "global"},
            {"nombre": "PruebaCopiado", "tipo": "proyecto"},
        ]
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
            op: getattr(self, f"op_{op}") for op in p.TODAS_LAS_OPS
        }

    # --- journal y rollback ---

    def _registrar_journal(self, evento: dict[str, Any]) -> None:
        if self.journal is None:
            return
        with open(self.journal, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(evento, ensure_ascii=False) + "\n")
            fichero.flush()

    def _revertir(self, motivo: str) -> None:
        """Revirtiendo la transacción abierta (si hay) y lo registra."""
        if self.transaccion is None:
            return
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._registrar_journal({"evento": "reversion", "texto": texto, "motivo": motivo})
        self._log(f"transacción {texto!r} revertida ({motivo})")

    def _manejador_sigterm(self, _signum: int, _frame: Any) -> None:
        self._revertir("sigterm")
        os._exit(0)

    @staticmethod
    def _log(mensaje: str) -> None:
        print(mensaje, file=sys.stderr, flush=True)

    # --- guardas ---

    def _exigir_conectado(self) -> None:
        if self.conectado_pid is None:
            raise ErrorFake(p.NO_CONECTADO, "no hay portal conectado; usa 'conectar' primero")

    def _exigir_escritura(self) -> None:
        if not self.permitir_escritura:
            raise ErrorFake(
                p.ESCRITURA_NO_PERMITIDA,
                "escritura_no_permitida: relanza el worker con --permitir-escritura "
                "(solo contra un proyecto de prueba copiado)",
            )

    def _plc(self, nombre: str) -> list[dict[str, Any]]:
        self._exigir_conectado()
        bloques = self.bloques.get(nombre)
        if bloques is None:
            raise ErrorFake(p.PLC_NO_ENCONTRADO, f"no existe el PLC {nombre!r}")
        return bloques

    def _bloque(self, plc: str, nombre: str) -> dict[str, Any]:
        for bloque in self._plc(plc):
            if bloque["nombre"] == nombre:
                return bloque
        raise ErrorFake(p.BLOQUE_NO_ENCONTRADO, f"no existe el bloque {nombre!r} en {plc!r}")

    # --- operaciones de lectura ---

    def op_ping(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {
            "version": VERSION_WORKER,
            "entorno": f"python {sys.version.split()[0]}",
            "resolvedor": "falso (sin Openness)",
            "pid": os.getpid(),
            "ruta_instalacion_tia": None,
        }

    def op_portales(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {"procesos": copy.deepcopy(self.portales)}

    def op_conectar(self, args: dict[str, Any]) -> dict[str, Any]:
        pid = args["pid"]
        if not isinstance(pid, int) or isinstance(pid, bool):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'pid' debe ser un entero")
        proceso = next((pr for pr in self.portales if pr["pid"] == pid), None)
        if proceso is None:
            raise ErrorFake(p.PID_NO_ENCONTRADO, f"no hay proceso TIA con pid {pid}")
        self.conectado_pid = pid
        return {"pid": pid, "proyecto": proceso["proyecto"], "modo": proceso["modo"]}

    def op_proyecto_info(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        proceso = next(pr for pr in self.portales if pr["pid"] == self.conectado_pid)
        ruta = proceso["proyecto"]
        # La ruta simulada es Windows; en Linux basename no parte backslashes.
        nombre = os.path.splitext(ruta.replace("\\", "/").rsplit("/", 1)[-1])[0] if ruta else None
        return {"nombre": nombre, "ruta": ruta}

    def op_listar_plcs(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"plcs": copy.deepcopy(_PLCS_INICIALES)}

    def op_listar_bloques(self, args: dict[str, Any]) -> dict[str, Any]:
        plc = args["plc"]
        if not isinstance(plc, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' debe ser una cadena")
        return {"bloques": copy.deepcopy(self._plc(plc))}

    def op_listar_atributos(self, args: dict[str, Any]) -> dict[str, Any]:
        plc = args["plc"]
        bloque = args["bloque"]
        if not isinstance(plc, str) or not isinstance(bloque, str):
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'plc' y 'bloque' deben ser cadenas")
        self._bloque(plc, bloque)
        # Nombres de atributo ESTILO OPENNESS (los reales los da
        # GetAttributeInfos; Core.cs:91), no las claves internas del bloque:
        # Name/Number son los escribibles de la whitelist zc
        # (bloques.py:58, lectura_y_escritura); Title/Comment/Author/Version
        # son la ruta offline del simulador SD (simatic/sd/propiedades.py:46)
        # y se simulan solo_lectura.
        return {"atributos": [
            {"nombre": "Name", "acceso": "lectura_y_escritura"},
            {"nombre": "Number", "acceso": "lectura_y_escritura"},
            {"nombre": "Title", "acceso": "solo_lectura"},
            {"nombre": "Comment", "acceso": "solo_lectura"},
            {"nombre": "Author", "acceso": "solo_lectura"},
            {"nombre": "Version", "acceso": "solo_lectura"},
        ]}

    def op_listar_bibliotecas(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_conectado()
        return {"bibliotecas": copy.deepcopy(self.bibliotecas)}

    def op_exportar_bloque(self, args: dict[str, Any]) -> dict[str, Any]:
        plc, bloque, carpeta = args["plc"], args["bloque"], args["carpeta"]
        if not isinstance(carpeta, str) or not carpeta.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'carpeta' debe ser una ruta no vacía")
        bloque_dict = self._bloque(plc, bloque)
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, f"{plc}_{bloque}.xml")
        if os.path.exists(ruta):
            # Igual que el worker C#: no sobrescribir en silencio.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"el destino ya existe: {ruta} (exportar_bloque no sobrescribe; "
                "usa otra carpeta o borra el fichero)",
            )
        contenido = (
            f"<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            f"<BloqueSimulado plc={plc!r} nombre={bloque!r} "
            f"numero={bloque_dict['numero']} lenguaje={bloque_dict['lenguaje']} />\n"
        )
        with open(ruta, "w", encoding="utf-8") as fichero:
            fichero.write(contenido)
        return {"ruta": ruta, "bytes": len(contenido.encode("utf-8"))}

    def op_dormir(self, args: dict[str, Any]) -> dict[str, Any]:
        segundos = args["segundos"]
        if (
            not isinstance(segundos, (int, float))
            or isinstance(segundos, bool)
            or segundos < 0
            or segundos > 3600
        ):
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS, "'segundos' debe ser un número entre 0 y 3600"
            )
        time.sleep(float(segundos))
        return {"durmio": segundos}

    # --- operaciones de escritura ---

    def op_transaccion_iniciar(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        self._exigir_conectado()
        texto = args["texto"]
        if not isinstance(texto, str) or not texto:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'texto' debe ser una cadena no vacía")
        if self.transaccion is not None:
            raise ErrorFake(
                p.TRANSACCION_YA_ACTIVA,
                f"ya hay una transacción activa: {self.transaccion['texto']!r}",
            )
        self.transaccion = {"texto": texto}
        self._log(f"transacción iniciada: {texto!r}")
        return {"texto": texto}

    def op_transaccion_confirmar(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._log(f"transacción confirmada: {texto!r}")
        return {"confirmada": True, "texto": texto}

    def op_transaccion_revertir(self, _args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if self.transaccion is None:
            raise ErrorFake(p.TRANSACCION_NO_ACTIVA, "no hay transacción activa")
        texto = self.transaccion["texto"]
        self.transaccion = None
        self._registrar_journal({"evento": "reversion", "texto": texto, "motivo": "explicita"})
        self._log(f"transacción revertida: {texto!r}")
        return {"revertida": True, "texto": texto}

    def op_cambiar_propiedad(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        self._exigir_conectado()
        if self.transaccion is None:
            raise ErrorFake(
                p.TRANSACCION_NO_ACTIVA,
                "cambiar_propiedad requiere una transacción activa (transaccion_iniciar)",
            )
        plc, nombre, propiedad, valor = (
            args["plc"], args["bloque"], args["propiedad"], args["valor"]
        )
        if not isinstance(propiedad, str) or not propiedad:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'propiedad' debe ser una cadena no vacía")
        if propiedad not in PROPIEDADES_ESCRITIBLES:
            # Whitelist Name/Number (zc bloques.py:58): IGUAL que el worker
            # real (EscrituraOperaciones.TipoDePropiedadEscriturable): una
            # propiedad fuera de la whitelist es parametros_invalidos, NO
            # fallos silencioso. El fallo silencioso simulable vive en
            # --simular-fallo-silencioso.
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"la propiedad {propiedad!r} no es escribible; las propiedades "
                "escribibles de un bloque son Name (cadena) y Number (entero)")
        # Validación ANTES de tocar el bloque simulado (misma lección que zc:
        # con un valor inválido no se toca TIA en absoluto).
        if propiedad == "Name":
            if not isinstance(valor, str) or not valor.strip():
                raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                "'valor' de Name debe ser una cadena no vacía")
            valor = valor.strip()
        else:  # Number
            # Regla de zc (bloques.py:201-234, validar_numero): entero NO
            # negativo incluido 0; bool rechazado pese a isinstance(True, int);
            # los negativos se rechazan igual que en el worker real.
            if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
                raise ErrorFake(p.PARAMETROS_INVALIDOS,
                                "'valor' de Number debe ser un entero no negativo "
                                "(0, 1, 2, ...)")
        bloque = self._bloque(plc, nombre)
        clave = _ATRIBUTOS_A_CLAVES[propiedad]
        anterior = bloque.get(clave)
        if not self.simular_fallo_silencioso:
            bloque[clave] = valor
        # Releer y comparar: igual que el worker real (SetAttribute +
        # GetAttribute). Con --simular-fallo-silencioso la escritura se
        # acepta pero NO se aplica: el releer detecta el fallo silencioso,
        # como en un TIA que acepta la escritura y no cambia el valor.
        releido = bloque.get(clave)
        if releido != valor:
            raise ErrorFake(
                p.FALLO_SILENCIOSO,
                f"la propiedad {propiedad!r} de {plc!r}/{nombre!r} no cambió "
                f"(valor anterior {anterior!r}, releído {releido!r})",
            )
        return {"plc": plc, "bloque": nombre, "propiedad": propiedad,
                "valor_anterior": anterior, "valor": releido}

    def op_crear_proyecto(self, args: dict[str, Any]) -> dict[str, Any]:
        self._exigir_escritura()
        if not self.permitir_crear:
            raise ErrorFake(
                p.CREAR_PROYECTO_NO_PERMITIDO,
                "crear_proyecto_no_permitido: relanza el worker con --permitir-crear "
                "y --permitir-escritura",
            )
        if self.transaccion is not None:
            # Igual que el worker C#: prohibido dentro de transacción
            # (SKILL.md:236-239, citado en 01_patrones_openness.md:138).
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                f"no se puede crear un proyecto con una transacción activa "
                f"({self.transaccion['texto']!r}); confirma o revierte primero",
            )
        carpeta, nombre = args["carpeta"], args["nombre"]
        if not isinstance(carpeta, str) or not carpeta.strip():
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'carpeta' debe ser una ruta no vacía")
        if not isinstance(nombre, str) or not nombre or os.path.basename(nombre) != nombre:
            raise ErrorFake(
                p.PARAMETROS_INVALIDOS,
                "'nombre' debe ser un nombre simple (sin separadores de ruta)",
            )
        destino = os.path.realpath(os.path.join(carpeta, nombre))
        base = os.path.realpath(carpeta)
        if os.path.commonpath([base, destino]) != base:
            raise ErrorFake(p.PARAMETROS_INVALIDOS, "'nombre' sale de la carpeta indicada")
        os.makedirs(destino, exist_ok=True)
        marcador = os.path.join(destino, "proyecto_simulado.txt")
        with open(marcador, "w", encoding="utf-8") as fichero:
            fichero.write(f"proyecto simulado {nombre}\n")
        self._log(f"proyecto simulado creado en {destino}")
        return {"nombre": nombre, "ruta": destino}

    # --- bucle principal ---

    def procesar_linea(self, linea: str) -> None:
        try:
            peticion = p.parsear_peticion(linea)
        except p.ParametrosInvalidos as exc:
            self._escribir(p.respuesta_error(None, p.PARAMETROS_INVALIDOS, str(exc)))
            return
        except p.OperacionDesconocida as exc:
            self._escribir(p.respuesta_error(None, p.OPERACION_DESCONOCIDA, str(exc)))
            return
        except p.ErrorProtocolo as exc:
            self._escribir(p.respuesta_error(None, p.MENSAJE_INVALIDO, str(exc)))
            return
        handler = self._handlers.get(peticion.op)
        if handler is None:
            self._escribir(
                p.respuesta_error(peticion.id, p.OPERACION_DESCONOCIDA, f"op {peticion.op!r}")
            )
            return
        try:
            data = handler(peticion.args)
        except ErrorFake as exc:
            self._escribir(p.respuesta_error(peticion.id, exc.tipo, exc.mensaje))
            return
        self._escribir(p.respuesta_ok(peticion.id, data))

    def _escribir(self, respuesta: p.Respuesta) -> None:
        sys.stdout.write(p.serializar_respuesta(respuesta) + "\n")
        sys.stdout.flush()


def _parsear_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="demo_app.fake_worker", description=__doc__)
    parser.add_argument("--journal", default=None, help="fichero donde registrar reversiones")
    parser.add_argument("--permitir-escritura", action="store_true")
    parser.add_argument("--permitir-crear", action="store_true")
    parser.add_argument("--morir-despues", action="store_true",
                        help="el proceso muere al recibir la primera petición")
    parser.add_argument("--linea-invalida", action="store_true",
                        help="la primera respuesta es una línea JSON mal formada")
    parser.add_argument("--simular-fallo-silencioso", action="store_true",
                        help="cambiar_propiedad acepta la escritura pero no la aplica "
                             "(el releer detecta fallo_silencioso, como en TIA real)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parsear_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    worker = FakeWorker(args)
    signal.signal(signal.SIGTERM, worker._manejador_sigterm)

    contador = 0
    while True:
        linea = sys.stdin.readline()
        if linea == "":  # EOF: el cliente cerró stdin
            break
        contador += 1
        if worker.morir_despues and contador == 1:
            os._exit(3)
        if worker.linea_invalida and contador == 1:
            sys.stdout.write("esto-no-es-json\n")
            sys.stdout.flush()
            continue
        worker.procesar_linea(linea)

    worker._revertir("stdin_cerrado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
