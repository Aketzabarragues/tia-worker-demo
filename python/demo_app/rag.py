"""Índice lexical de documentación Openness V21 para el servidor MCP local."""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VERSIONES = ("V21", "V21.1")
URL_NUBE = "https://siemens-tiaportal.fluidtopics.net"
URL_NUBE_CANONICA = "https://docs.tia.siemens.cloud"
TAMANO_FRAGMENTO = 6000

# Palabras demasiado frecuentes para ordenar una búsqueda por coincidencias.
PALABRAS_VACIAS = frozenset(
    {
        "a",
        "al",
        "de",
        "el",
        "en",
        "la",
        "las",
        "los",
        "para",
        "por",
        "que",
        "the",
        "and",
        "of",
        "to",
        "in",
        "for",
        "with",
    }
)


def normalizar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def terminos(texto: str) -> frozenset[str]:
    encontrados = frozenset(re.findall(r"[a-z0-9_]+", texto.lower()))
    return encontrados - PALABRAS_VACIAS or encontrados


def dividir_texto(texto: str) -> list[str]:
    texto = normalizar(texto)
    if not texto:
        return []
    if len(texto) <= TAMANO_FRAGMENTO:
        return [texto]
    partes = []
    while len(texto) > TAMANO_FRAGMENTO:
        corte = texto.rfind(" ", 0, TAMANO_FRAGMENTO)
        if corte < TAMANO_FRAGMENTO // 2:
            corte = TAMANO_FRAGMENTO
        partes.append(texto[:corte].strip())
        texto = texto[corte:].strip()
    if texto:
        partes.append(texto)
    return partes


@dataclass
class Fragmento:
    id: str
    texto: str
    metadatos: dict[str, Any]
    terminos: frozenset[str] = field(repr=False)

    def resultado(self, puntuacion: float) -> dict[str, Any]:
        return {
            "id": self.id,
            "puntuacion": round(puntuacion, 4),
            "texto": self.texto,
            "metadatos": self.metadatos,
        }


class IndiceDocumentos:
    """Índice en memoria; nunca escribe en la carpeta de Siemens."""

    def __init__(
        self,
        origen: Path,
        *,
        incluir_nube: bool = True,
        incluir_pdf: bool = True,
    ) -> None:
        self.origen = Path(origen)
        self.incluir_nube = incluir_nube
        self.incluir_pdf = incluir_pdf
        self._fragmentos: dict[str, Fragmento] = {}
        self._locales_cargados = False
        self._pdf_cargado = False
        self.advertencias: list[str] = []

    def _advertir(self, mensaje: str) -> None:
        if mensaje not in self.advertencias:
            self.advertencias.append(mensaje)

    def _agregar(self, texto: str, metadatos: dict[str, Any], clave: str) -> None:
        partes = dividir_texto(texto)
        for numero, parte in enumerate(partes, start=1):
            meta = dict(metadatos)
            meta["fragmento"] = numero
            meta["total_fragmentos"] = len(partes)
            digest = hashlib.sha256(f"{clave}\0{numero}".encode()).hexdigest()[:24]
            identificador = f"v21-{digest}"
            self._fragmentos[identificador] = Fragmento(
                id=identificador,
                texto=parte,
                metadatos=meta,
                terminos=terminos(parte),
            )

    def cargar_locales(self) -> None:
        if self._locales_cargados:
            return
        self._locales_cargados = True
        for archivo in sorted((self.origen / "net48").glob("*.xml")):
            try:
                self._indexar_xml(archivo)
            except (OSError, ET.ParseError) as error:
                self._advertir(f"XML omitido {archivo.name}: {error}")
        for archivo in sorted((self.origen / "Schemas").glob("*.xsd")):
            try:
                self._indexar_xsd(archivo)
            except (OSError, ET.ParseError) as error:
                self._advertir(f"XSD omitido {archivo.name}: {error}")

    def _indexar_xml(self, archivo: Path) -> None:
        raiz = ET.parse(archivo).getroot()
        for miembro in raiz.findall("./members/member"):
            nombre = miembro.get("name", "")
            texto = normalizar(f"{nombre} {' '.join(miembro.itertext())}")
            self._agregar(
                texto,
                {
                    "fuente": "api-v21",
                    "version": "V21",
                    "archivo": archivo.name,
                    "miembro": nombre,
                    "titulo": nombre,
                },
                f"xml:{archivo.name}:{nombre}",
            )

    def _indexar_xsd(self, archivo: Path) -> None:
        raiz = ET.parse(archivo).getroot()
        elementos = list(raiz) or [raiz]
        for numero, elemento in enumerate(elementos, start=1):
            nombre = elemento.get("name") or elemento.tag.rsplit("}", 1)[-1]
            texto = normalizar(f"{nombre} {' '.join(elemento.itertext())}")
            if not normalizar(" ".join(elemento.itertext())):
                texto = normalizar(f"{texto} {ET.tostring(elemento, encoding='unicode')}")
            self._agregar(
                texto,
                {
                    "fuente": "esquemas-v21",
                    "version": "V21",
                    "archivo": archivo.name,
                    "elemento": nombre,
                    "titulo": f"{archivo.name}: {nombre}",
                },
                f"xsd:{archivo.name}:{numero}:{nombre}",
            )

    def _cargar_pdf(self) -> None:
        if not self.incluir_pdf or self._pdf_cargado:
            return
        self._pdf_cargado = True
        archivo = (
            self.origen
            / "HW Parameter description"
            / "TIA Portal Openness Hardware parameters.pdf"
        )
        if not archivo.is_file():
            return
        try:
            from pypdf import PdfReader
        except ImportError:
            self._advertir(
                "PDF hardware omitido: instala la dependencia opcional pypdf."
            )
            return
        try:
            lector = PdfReader(str(archivo))
            for numero, pagina in enumerate(lector.pages, start=1):
                texto = pagina.extract_text() or ""
                self._agregar(
                    texto,
                    {
                        "fuente": "hardware-v21",
                        "version": "V21",
                        "archivo": archivo.name,
                        "pagina": numero,
                        "titulo": "TIA Portal Openness Hardware parameters (11/2025)",
                    },
                    f"pdf:{numero}",
                )
        except Exception as error:  # El PDF es una fuente opcional.
            self._advertir(f"PDF hardware omitido: {error}")

    @staticmethod
    def _versiones_permitidas(version: str) -> set[str]:
        if version == "V21":
            return {"V21", "V21.1"}
        if version == "V21.1":
            return {"V21.1"}
        raise ValueError("version debe ser V21 o V21.1")

    @staticmethod
    def _metadatos_cloud(item: dict[str, Any]) -> dict[str, list[Any]]:
        entradas = item.get("metadata", [])
        if not isinstance(entradas, list):
            return {}
        metadatos = {}
        for entrada in entradas:
            if not isinstance(entrada, dict) or not entrada.get("key"):
                continue
            valores = entrada.get("values", [])
            metadatos[entrada["key"]] = valores if isinstance(valores, list) else [valores]
        return metadatos

    @classmethod
    def _es_openness_v21(
        cls, metadatos: dict[str, list[Any]], version: str
    ) -> bool:
        categorias = {
            str(valor).casefold() for valor in metadatos.get("ft:sourceCategory", [])
        }
        if "openness" not in categorias:
            return False
        versiones = {
            str(valor).upper() for valor in metadatos.get("tia:SoftwareVersionFilter", [])
        }
        return bool(versiones & cls._versiones_permitidas(version))

    @staticmethod
    def _url_canonica(item: dict[str, Any]) -> str:
        url = ""
        ocurrencias = item.get("occurrences", [])
        if not isinstance(ocurrencias, list):
            return url
        for occurrence in ocurrencias:
            if not isinstance(occurrence, dict):
                continue
            url = occurrence.get("readerUrl", "")
            if url:
                break
        return url.replace(URL_NUBE, URL_NUBE_CANONICA, 1)

    @staticmethod
    def _peticion(url: str, datos: bytes | None = None) -> bytes:
        encabezados = {
            "Ft-Calling-App": "opencode-tia-worker-demo",
            "Accept": "application/json, text/markdown",
        }
        if datos is not None:
            encabezados["Content-Type"] = "application/json"
        solicitud = urllib.request.Request(url, data=datos, headers=encabezados)
        with urllib.request.urlopen(solicitud, timeout=15) as respuesta:
            return respuesta.read()

    def _buscar_nube(self, consulta: str, version: str) -> list[dict[str, Any]]:
        if not self.incluir_nube:
            return []
        cuerpo = json.dumps(
            {"query": consulta, "page": 1, "per_page": 20, "contentLocale": "en-US"}
        ).encode()
        try:
            datos = json.loads(self._peticion(f"{URL_NUBE}/api/khub/topics/search", cuerpo))
            if not isinstance(datos, dict) or not isinstance(datos.get("results", []), list):
                raise ValueError("respuesta cloud con formato inesperado")
        except (OSError, ValueError, urllib.error.URLError) as error:
            self._advertir(f"Documentación cloud no disponible: {error}")
            return []
        resultados = []
        for item in datos.get("results", []):
            if not isinstance(item, dict):
                continue
            metadatos_cloud = self._metadatos_cloud(item)
            if not self._es_openness_v21(metadatos_cloud, version):
                continue
            url_contenido = item.get("contentUrl")
            if not url_contenido:
                continue
            try:
                texto = self._peticion(f"{url_contenido}?format=markdown").decode(
                    "utf-8", "replace"
                )
            except (OSError, urllib.error.URLError) as error:
                self._advertir(f"Tema cloud omitido: {error}")
                continue
            titulo = next(
                (
                    str(valores[0])
                    for clave in ("ft:title", "ft:topicTitle")
                    if (valores := metadatos_cloud.get(clave))
                ),
                item.get("mapTitle", "Documentación Openness V21"),
            )
            antes = set(self._fragmentos)
            self._agregar(
                texto,
                {
                    "fuente": "cloud-v21",
                    "version": next(
                        iter(
                            sorted(
                                {
                                    str(valor).upper()
                                    for valor in metadatos_cloud.get(
                                        "tia:SoftwareVersionFilter", []
                                    )
                                }
                                & self._versiones_permitidas(version)
                            )
                        )
                    ),
                    "titulo": titulo,
                    "url": self._url_canonica(item),
                    "archivo": next(
                        iter(metadatos_cloud.get("ft:sourceName", [])), ""
                    ),
                },
                f"cloud:{item.get('contentId', url_contenido)}",
            )
            for identificador in set(self._fragmentos) - antes:
                fragmento = self._fragmentos[identificador]
                resultados.append(
                    fragmento.resultado(0.5 + self._puntuacion(consulta, fragmento))
                )
        return resultados

    @staticmethod
    def _puntuacion(consulta: str, fragmento: Fragmento) -> float:
        consulta_terminos = terminos(consulta)
        coincidencias = consulta_terminos & fragmento.terminos
        if not coincidencias:
            return 0.0
        puntuacion = len(coincidencias) / len(consulta_terminos)
        if consulta.casefold() in fragmento.texto.casefold():
            puntuacion += 2.0
        return puntuacion

    def buscar(
        self, consulta: str, version: str = "V21", top_k: int = 5
    ) -> dict[str, Any]:
        if not isinstance(consulta, str) or not consulta.strip():
            raise ValueError("query debe ser un texto no vacío")
        if not isinstance(version, str) or version.upper() not in VERSIONES:
            raise ValueError("version debe ser V21 o V21.1")
        version = version.upper()
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 20:
            raise ValueError("top_k debe ser un entero entre 1 y 20")
        self.cargar_locales()
        self._cargar_pdf()
        consulta = consulta.strip()
        versiones = self._versiones_permitidas(version)
        locales = []
        for fragmento in self._fragmentos.values():
            if str(fragmento.metadatos.get("version", "")).upper() not in versiones:
                continue
            puntuacion = self._puntuacion(consulta, fragmento)
            if puntuacion > 0:
                locales.append(fragmento.resultado(puntuacion))
        resultados = locales + self._buscar_nube(consulta, version)
        resultados.sort(key=lambda resultado: resultado["puntuacion"], reverse=True)
        unicos = {resultado["id"]: resultado for resultado in resultados}
        return {
            "version": version,
            "resultados": list(unicos.values())[:top_k],
            "advertencias": self.advertencias,
        }

    def leer_fragmento(self, identificador: str) -> dict[str, Any]:
        if not isinstance(identificador, str) or not identificador:
            raise ValueError("fragmento_id debe ser un texto no vacío")
        self.cargar_locales()
        fragmento = self._fragmentos.get(identificador)
        if fragmento is None:
            self._cargar_pdf()
            fragmento = self._fragmentos.get(identificador)
        if fragmento is None:
            raise KeyError(f"fragmento no encontrado: {identificador}")
        return {
            "id": fragmento.id,
            "texto": fragmento.texto,
            "metadatos": fragmento.metadatos,
        }
