# Shared Partition Catalog

## Tree

- `operator.md`
  - Description: Operator Instructions de esta partición: propósito, arquitectura esencial, convenciones, reparto compartido/privado y requisitos de despliegue en Windows.
  - Read If: Auto-injected.
- `catalog.md`
  - Description: Este catálogo.
  - Read If: Auto-injected.
- `index/index.md`
  - Description: Mapa publicable del repo tia-worker-demo (todos los paths commiteados).
  - Read If: Antes de explorar el repo o buscar un fichero.
- `guides/rendimiento-openness-v21.md`
  - Description: Costes reales medidos de la API Openness V21 (GetAttribute, GetAttributeInfos, enumerar grupos), semántica VCI (ConnectObject/ExportObject/Synchronize, estados de mapeo) y la trampa de matar un cliente Openness (deja el TIA huérfano).
  - Read If: Antes de tocar o medir las operaciones de escaneo, cualquier bucle que llame a la API de Openness, las operaciones VCI, o antes de lanzar un cliente Openness contra un TIA vivo.
- `guides/api-compilacion-export-v21.md`
  - Description: La API real de compilación (`GetService<CompileProvider>().Compile()` -> `CompilerResult`), exportacion (`PlcBlock.ExportAsDocuments` produce SimaticSD real) e importacion de TIA V21, el limite del `ID="0"` del SimaticML y la estrategia de composicion por grupo que hace posible el UPDATE por nombre; que parametros del wrapper no existen en Openness.
  - Read If: Antes de tocar o medir compilar_plc, compilar_bloques, exportar_bloques, exportar_tablas, importar_bloques o importar_tablas del worker, o antes de compararlo con la app zc-automation-suite.
- `guides/rag-mcp-openness-v21.md`
  - Description: Contrato del RAG/MCP local de OpenCode V2, herramientas, fuentes V21, citas y límites de verificación.
  - Read If: Antes de modificar el servidor MCP, el índice documental o la configuración OpenCode.