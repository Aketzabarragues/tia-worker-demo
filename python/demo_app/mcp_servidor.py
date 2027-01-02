"""Servidor MCP stdio local para consultar documentación Openness V21."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, TextIO

from demo_app.rag import IndiceDocumentos

PROTOCOLO = "2025-11-25"
NOMBRE_SERVIDOR = "siemens-openness-v21"
VERSION_SERVIDOR = "0.1.0"
ORIGEN_POR_DEFECTO = r"C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21"

HERRAMIENTAS = [
    {
        "name": "buscar_documentacion",
        "description": (
            "Busca en la API XML, los esquemas XSD, el PDF de hardware y la "
            "documentación cloud oficial de Openness V21."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Términos de búsqueda."},
                "version": {
                    "type": "string",
                    "enum": ["V21", "V21.1"],
                    "default": "V21",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "default": 5,
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "leer_fragmento",
        "description": "Lee un fragmento completo y sus metadatos de cita.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fragmento_id": {"type": "string"},
            },
            "required": ["fragmento_id"],
            "additionalProperties": False,
        },
    },
]


def _error(id_mensaje: Any, codigo: int, mensaje: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": id_mensaje,
        "error": {"code": codigo, "message": mensaje},
    }


def _resultado_herramienta(datos: dict[str, Any], error: bool = False) -> dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(datos, ensure_ascii=False),
            }
        ],
        "structuredContent": datos,
        "isError": error,
    }


def manejar(mensaje: dict[str, Any], indice: IndiceDocumentos) -> dict[str, Any] | None:
    if not isinstance(mensaje, dict) or mensaje.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Petición JSON-RPC inválida")
    id_mensaje = mensaje.get("id")
    metodo = mensaje.get("method")
    if not isinstance(metodo, str):
        return _error(id_mensaje, -32600, "Falta el método")
    if metodo.startswith("notifications/"):
        return None
    try:
        if metodo == "initialize":
            resultado = {
                "protocolVersion": PROTOCOLO,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": NOMBRE_SERVIDOR, "version": VERSION_SERVIDOR},
                "instructions": (
                    "Usa buscar_documentacion para localizar fuentes V21 y "
                    "leer_fragmento para obtener el texto completo con su cita."
                ),
            }
        elif metodo == "ping":
            resultado = {}
        elif metodo == "tools/list":
            resultado = {"tools": HERRAMIENTAS}
        elif metodo == "tools/call":
            params = mensaje.get("params") or {}
            if not isinstance(params, dict):
                raise ValueError("params debe ser un objeto")
            nombre = params.get("name")
            argumentos = params.get("arguments") or {}
            if not isinstance(argumentos, dict):
                raise ValueError("arguments debe ser un objeto")
            if nombre == "buscar_documentacion":
                datos = indice.buscar(
                    argumentos.get("query"),
                    argumentos.get("version", "V21"),
                    argumentos.get("top_k", 5),
                )
            elif nombre == "leer_fragmento":
                datos = indice.leer_fragmento(argumentos.get("fragmento_id"))
            else:
                raise ValueError(f"Herramienta desconocida: {nombre}")
            resultado = _resultado_herramienta(datos)
        else:
            return _error(id_mensaje, -32601, f"Método no soportado: {metodo}")
    except (KeyError, ValueError, TypeError) as error:
        if metodo == "tools/call":
            resultado = _resultado_herramienta({"error": str(error)}, error=True)
        else:
            return _error(id_mensaje, -32602, str(error))
    return {"jsonrpc": "2.0", "id": id_mensaje, "result": resultado}


def ejecutar(
    indice: IndiceDocumentos, entrada: TextIO = sys.stdin, salida: TextIO = sys.stdout
) -> None:
    for linea in entrada:
        if not linea.strip():
            continue
        try:
            mensaje = json.loads(linea)
        except json.JSONDecodeError as error:
            respuesta = _error(None, -32700, f"JSON inválido: {error.msg}")
        else:
            respuesta = manejar(mensaje, indice)
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=False) + "\n")
            salida.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--origen",
        default=os.environ.get("TIA_OPENNESS_V21_DIR", ORIGEN_POR_DEFECTO),
        help="Carpeta PublicAPI\\V21 de Siemens; también TIA_OPENNESS_V21_DIR.",
    )
    args = parser.parse_args()
    ejecutar(IndiceDocumentos(Path(args.origen)))


if __name__ == "__main__":
    main()
