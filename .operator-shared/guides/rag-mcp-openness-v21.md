---
description: Contrato del RAG/MCP local de OpenCode para documentación oficial Openness V21, fuentes, citas y límites de verificación.
read_if: Antes de modificar el servidor MCP, el índice documental o la configuración OpenCode de este repo.
---

# RAG/MCP de Openness V21

## Contrato

- `opencode.jsonc` registra `siemens-v21` como servidor local MCP stdio de
  OpenCode V2, con `protocol: legacy` y herramientas directas.
- Herramientas: `buscar_documentacion(query, version="V21", top_k=5)` y
  `leer_fragmento(fragmento_id)`.
- `V21` incluye V21.1; V19/V20 quedan fuera. La búsqueda es lexical, no un
  modelo de embeddings. Los IDs de fragmentos son válidos mientras vive el
  proceso del servidor; no hay índice persistente.
- La carpeta `PublicAPI\V21` se lee sin modificarla. No hace falta TIA Portal
  ni el worker C# para consultar la documentación.

## Fuentes y citas

- `net48/*.xml`: miembros .NET con `archivo` y `miembro`.
- `Schemas/*.xsd`: elementos con `archivo` y `elemento`.
- `HW Parameter description/TIA Portal Openness Hardware parameters.pdf`:
  manual V21 de 11/2025, con `pagina`; requiere la dependencia opcional
  `pypdf` (`python -m pip install -e '.[mcp]'` desde `python/`).
- API pública Fluid Topics de `docs.tia.siemens.cloud`: filtra por categoría
  Openness y versión, descarga Markdown y guarda la URL canónica V21/V21.1.
  Si la red falla, el índice local continúa y devuelve la advertencia.

## Verificación

- `python -m pytest -q` y `ruff check .` desde `python/`.
- Comprobar con los XML reales que `CompileProvider.Compile` se recupera;
  con el PDF real que una propiedad de hardware cita su página; y con cloud
  que los resultados conservan versión y URL V21/V21.1.
- No ejecutar escrituras de TIA para verificar este componente: es sólo
  lectura documental.
