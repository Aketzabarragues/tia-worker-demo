"""Pruebas del índice documental y del transporte MCP, sin TIA ni red."""

import io
import json

import pytest

from demo_app.mcp_servidor import ejecutar, manejar
from demo_app.rag import IndiceDocumentos


def crear_origen(tmp_path):
    (tmp_path / "net48").mkdir()
    (tmp_path / "Schemas").mkdir()
    (tmp_path / "net48" / "Siemens.Engineering.Base.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
        <doc><members>
          <member name="T:Siemens.Engineering.Compiler.CompileProvider">
            <summary>The class that provides compilation of an item</summary>
          </member>
          <member name="M:Siemens.Engineering.Compiler.CompileProvider.Compile">
            <summary>Compiles the item</summary>
            <returns>The compiler result</returns>
          </member>
        </members></doc>""",
        encoding="utf-8",
    )
    (tmp_path / "Schemas" / "SW.PlcBlocks.SCL_v4.xsd").write_text(
        """<?xml version="1.0"?>
        <xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
          <xs:element name="PlcBlock">
            <xs:complexType><xs:sequence>
              <xs:element name="Name" type="xs:string"/>
            </xs:sequence></xs:complexType>
          </xs:element>
        </xs:schema>""",
        encoding="utf-8",
    )
    return tmp_path


def indice_local(tmp_path):
    return IndiceDocumentos(
        crear_origen(tmp_path), incluir_nube=False, incluir_pdf=False
    )


def test_busqueda_local_devuelve_cita_y_lectura(tmp_path):
    indice = indice_local(tmp_path)

    resultado = indice.buscar("CompileProvider Compile", top_k=1)

    assert resultado["resultados"]
    fragmento = resultado["resultados"][0]
    assert fragmento["metadatos"]["fuente"] == "api-v21"
    assert "CompileProvider" in fragmento["metadatos"]["miembro"]
    leido = indice.leer_fragmento(fragmento["id"])
    assert leido["texto"] == fragmento["texto"]
    assert leido["metadatos"]["version"] == "V21"


def test_esquemas_xsd_tambien_son_buscables(tmp_path):
    indice = indice_local(tmp_path)

    resultado = indice.buscar("PlcBlock Name")

    assert any(
        item["metadatos"]["fuente"] == "esquemas-v21"
        for item in resultado["resultados"]
    )


def test_filtra_solo_openness_v21_en_metadatos_cloud():
    metadatos = {
        "ft:sourceCategory": ["Openness"],
        "tia:SoftwareVersionFilter": ["V21.1"],
    }

    assert IndiceDocumentos._es_openness_v21(metadatos, "V21")
    assert IndiceDocumentos._es_openness_v21(metadatos, "V21.1")
    metadatos["tia:SoftwareVersionFilter"] = ["V20"]
    assert not IndiceDocumentos._es_openness_v21(metadatos, "V21")


@pytest.mark.parametrize(
    "argumentos",
    [
        {"query": ""},
        {"query": "compile", "version": "V20"},
        {"query": "compile", "top_k": 0},
    ],
)
def test_valida_entradas_de_busqueda(tmp_path, argumentos):
    with pytest.raises(ValueError):
        indice_local(tmp_path).buscar(
            consulta=argumentos["query"],
            version=argumentos.get("version", "V21"),
            top_k=argumentos.get("top_k", 5),
        )


def test_protocolo_mcp_initialize_listado_y_llamada(tmp_path):
    indice = indice_local(tmp_path)
    peticiones = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "buscar_documentacion",
                "arguments": {"query": "CompileProvider", "top_k": 1},
            },
        },
    ]
    entrada = io.StringIO("\n".join(json.dumps(peticion) for peticion in peticiones) + "\n")
    salida = io.StringIO()

    ejecutar(indice, entrada, salida)

    respuestas = [json.loads(linea) for linea in salida.getvalue().splitlines()]
    assert len(respuestas) == 3
    assert respuestas[0]["result"]["serverInfo"]["name"] == "siemens-openness-v21"
    assert {herramienta["name"] for herramienta in respuestas[1]["result"]["tools"]} == {
        "buscar_documentacion",
        "leer_fragmento",
    }
    llamada = respuestas[2]["result"]
    assert llamada["isError"] is False
    assert llamada["structuredContent"]["resultados"]


def test_error_de_herramienta_no_rompe_json_rpc(tmp_path):
    respuesta = manejar(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {"name": "buscar_documentacion", "arguments": {"query": ""}},
        },
        indice_local(tmp_path),
    )

    assert respuesta["id"] == 9
    assert respuesta["result"]["isError"] is True
    assert "error" in respuesta["result"]["structuredContent"]


def test_lectura_de_fragmento_por_mcp(tmp_path):
    indice = indice_local(tmp_path)
    fragmento = indice.buscar("CompileProvider", top_k=1)["resultados"][0]

    respuesta = manejar(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "leer_fragmento",
                "arguments": {"fragmento_id": fragmento["id"]},
            },
        },
        indice,
    )

    assert respuesta["result"]["isError"] is False
    assert respuesta["result"]["structuredContent"]["texto"] == fragmento["texto"]
