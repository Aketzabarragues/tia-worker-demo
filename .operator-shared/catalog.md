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