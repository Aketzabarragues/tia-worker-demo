# Paridad con zc-automation-suite

Fuente: `backend/zc_suite/tia_ops/` y `backend/zc_suite/nucleo/tia/`
(solo lectura). La capa `python/demo_app/tia_ops_worker/` expone las
mismas funciones publicas que `zc_suite.tia_ops`, con `cliente` en lugar
de `portal` y devolviendo las MISMAS formas primitivas (listas/dicts
planos; el cliente desenvuelve `{"plcs": ...}` del worker).

Convencion: `OK` = ya existia en el worker; `NUEVO` = operacion nueva de
la Fase 2; `CLIENTE` = solo en `tia_ops_worker` (validaciones puras).

## Funciones publicas de tia_ops

| Funcion (app) | Linea | Parametros | Resultado exacto | Errores (mensaje literal) | Worker |
|---|---|---|---|---|---|
| `abrir_proyecto` | proyecto.py:22 | `(portal, ruta)` | `{"abierto": true, "ruta": str}` | `Se requiere la ruta del proyecto.` / `El archivo de proyecto no existe: '{ruta}'.` / `No se pudo abrir el proyecto '{ruta}': {exc}` | NUEVO `abrir_proyecto` (Proyecto.cs) |
| `listar_plcs` | proyecto.py:49 | `(portal)` | `list[{"nombre": str, "designacion": str}]` | `No hay ningun proyecto abierto en TIA Portal. Abre el proyecto y repite.` | OK `listar_plcs` (designacion via GetAttribute tolerante) |
| `info_proyecto` | proyecto.py:72 | `(portal)` | `{"nombre": str, "ruta": str}` ("" si falta) | — | OK `proyecto_info` |
| `escanear_tablas_tags` | tablas.py:16 | `(portal, plc)` | `list[{"nombre": str, "ruta": str}]` | PLC no encontrado (ver resolvers) | OK `escanear_tablas_tags` |
| `escanear_bloques` | bloques.py:92 | `(portal, plc)` | `list[{"nombre", "numero": int\|None, "tipo", "ruta", "extended": {title, author, version, programming_language, memory_layout}}]` | PLC no encontrado | OK `escanear_bloques` |
| `leer_bloques` | bloques.py:133 | `(portal, plc, nombres)` | misma forma; orden pedido; inexistentes saltados en silencio | PLC no encontrado | NUEVO `leer_bloques` (Bloques.cs) |
| `escanear_tipos_de_usuario` | bloques.py:164 | `(portal, plc)` | misma forma; `tipo` siempre "UDT", `numero` siempre None | PLC no encontrado | OK `escanear_tipos_usuario` (canonico unico; la funcion Python llama a esa op) |
| `validar_numero` | bloques.py:201 | `(valor)` | `int` | `El numero de bloque no es valido: se recibio {valor!r}. Debe ser un numero entero (0, 1, 2, ...).` | CLIENTE |
| `validar_nombre` | bloques.py:237 | `(valor)` | `str` strippeada | `El nombre del bloque no es valido: se recibio {valor!r}. Debe ser una cadena no vacia.` | CLIENTE |
| `cambiar_propiedad` | bloques.py:257 | `(portal, plc, bloque, propiedad, valor)` | `{"bloque", "propiedad", "valor"}` | propiedad no editable: `La propiedad '{propiedad}' de un bloque no se puede cambiar. Editables: ['Name', 'Number'].`; fallo silencioso con valor anterior y releido | OK `cambiar_propiedad` |
| `aplicar_cambios` | bloques.py:317 | `(portal, plc, bloque, cambios)` | `{"bloque": <original>, "cambios": [{"propiedad", "valor"}]}` en ORDEN_CAMBIO=("Number","Name") | `Propiedades de bloque no editables: {desconocidas}. Editables: ['Name', 'Number'].` | NUEVO `aplicar_cambios` (Bloques.cs) |
| `leer_constantes` | constantes.py:32 | `(portal, plc, tabla)` | `list[{"nombre": str, "valor": str}]` | PLC/tabla no encontrados | NUEVO `leer_constantes` (Constantes.cs) |
| `cambiar_valor` | constantes.py:65 | `(portal, plc, tabla, nombre, valor)` | `{"nombre", "valor"}` | `Constante '{nombre}' no encontrada en la tabla '{tabla}'.` + fallo silencioso | NUEVO `cambiar_valor` |
| `renombrar` | constantes.py:109 | `(portal, plc, tabla, nombre, nuevo_nombre)` | `{"nombre", "nuevo_nombre"}` | igual que cambiar_valor | NUEVO `renombrar_constante` (protocolo inequívoco) |
| `compilar_plc` | compilar.py:111 | `(portal, plc)` | `{"tiene_errores": bool, "errores": [str], "avisos": [str], "resumen": str}` | `No se pudo compilar el software del PLC '{plc}': ...` | NUEVO `compilar_plc` (Compilar.cs; FUERA de transaccion) |
| `compilar_bloques` | compilar.py:156 | `(portal, plc, nombres)` | `{"compilados": [{"nombre", "tiene_errores", "mensajes", "avisos", "era_inconsistente"}], "sin_cambios", "no_encontrados", "errores": [{"nombre", "error"}], "con_errores", "n_compilados_ok", "n_compilados_error", "n_sin_cambios", "n_no_encontrados", "n_errores"}` | lista vacia: `Se requiere la lista de bloques a compilar. Para compilar todo el PLC, usa compilar_plc().` | NUEVO `compilar_bloques` |
| `exportar_bloques` | exportar.py:84 | `(portal, plc, destino, nombres=None, *, mantener_estructura=False, version_tia="")` | `{"exportado_a", "cantidad", "nombres", "omitidos"}` | `Se requiere el directorio destino.` / lista vacia: `Se requiere la lista de nombres a exportar: la lista esta vacia. Usa None para exportar todos.` | NUEVO `exportar_bloques` (ExportAsDocuments, ver "Diferencias de exportacion/importacion") |
| `exportar_tablas` | exportar.py:150 | `(portal, plc, destino, nombres=None, *, mantener_estructura)` | mismo shape | igual; `mantener_estructura` OBLIGATORIO (con False la transaccion muere al reimportar) | NUEVO `exportar_tablas` (PlcTagTable.Export a fichero .xml) |
| `importar_bloques` | importar.py:31 | `(portal, plc, origen, carpeta_destino="")` | `{"importado_de", "carpeta_destino", "num_ficheros", "ficheros": [relativas con "/"]}` | `Se requiere la carpeta de origen.` / no existe / vacio | NUEVO `importar_bloques` (Blocks.Import / ImportFromDocuments; sin carpeta destino en Openness) |
| `importar_tablas` | importar.py:90 | `(portal, plc, origen, carpeta_destino="")` | mismo shape + `fallos: [{"fichero", "error"}]` | igual; un fallo por fichero se registra en `fallos` sin abortar el resto | NUEVO `importar_tablas` (TagTables.Import(FileInfo, Override) por fichero .xml, Step7.xml:13872) |
| `leer_resultado` | compilar.py:57 | `(resultado)` | `{"estado", "errores", "avisos", "resumen", "legible"}` | — | interno: Compilar.LeerResultado |

## Diferencias de exportacion/importacion: wrapper vs Openness directo

El SimaticSD (.s7dcl/.s7res) del wrapper NO es una API de Openness:
`export_format`, `keep_folder_structure` y `target_folder_path` no
existen en los XML de V21. Equivalencias reales (verificadas en
`Siemens.Engineering.Step7.xml` / `Base.xml`):

| Wrapper (app) | Openness directo (worker) |
|---|---|
| `bloque.export(target_directory_path, export_format="SimaticSD", keep_folder_structure)` | `PlcBlock.ExportAsDocuments(DirectoryInfo, nombre)` (Step7.xml:4696): directorio + nombre, produce documentos .s7dcl/.s7res |
| `tabla.export(target_directory_path, keep_folder_structure)` | `PlcTagTable.Export(FileInfo <nombre>.xml, ExportOptions.WithDefaults)` (Step7.xml:13741): fichero, no directorio |
| `import_blocks(import_root_directory, target_folder_path)` | `PlcBlockComposition.Import(FileInfo, ImportOptions.Override)` (Step7.xml:4927) para .xml y `ImportFromDocuments(DirectoryInfo, nombre, ImportDocumentOptions.Override)` (Step7.xml:4946) para .s7dcl; sin overload de carpeta destino |
| `import_plc_tags(import_root_directory, target_folder_path)` | `PlcTagTableComposition.Import(FileInfo, ImportOptions.Override)` (Step7.xml:13872) por fichero .xml, sobre la composicion `TagTables` del grupo donde vive la tabla (ver "Importacion de tablas: limite real de Openness V21") |

- `mantener_estructura` no es replicable: el worker lo acepta (el
  protocolo lo exige) y no hace nada con el.
- `carpeta_destino` se acepta y se devuelve en la respuesta, pero no
  se pasa a TIA: Openness no tiene overload con carpeta destino; la
  importacion es fichero a fichero con `Override` (match UPDATE).
- El worker produce SimaticML (.xml) para tablas y documentos para
  bloques; no hay parametro de formato en Openness.
- **SimaticSD vs SimaticML**: bloques via `ExportAsDocuments` /
  `ImportFromDocuments` (.s7dcl/.s7res, Step7.xml:4696/4946) y tablas
  via `PlcTagTable.Export` / `PlcTagTableComposition.Import`
  (.xml, Step7.xml:13741/13872). No existe `PlcTagTableGroup.Export`
  ni `PlcTagTableComposition.Export` en V21 (verificado con `rg` en
  Step7.xml): la tabla se exporta/importa un fichero por tabla.
- **ID="0" en el XML de tablas**: el export SimaticML escribe
  `<SW.Tags.PlcTagTable ID="0">` (el ID interno no se preserva) y el
  XML no trae el grupo de la tabla, solo `<Name>`. Como `Override`
  solo hace match si el objeto existente esta en la MISMA
  composicion, el worker localiza por nombre la composicion
  `TagTables` del grupo donde vive la tabla (recorriendo
  `software.TagTableGroup` -> `Groups` recursivo, Step7.xml:8456,
  14032, 14044) y importa AHI con `ImportOptions.Override`
  (Base.xml:6275); una tabla nueva va a la raiz con `None`. El
  `DocumentInfoOptions` del overload de export (Step7.xml:13748,
  Base.xml:5200-5220) solo anade metadatos del documento y no cambia
  el ID. Si un fichero devuelve 0 tablas, lanza o no trae `<Name>`,
  se registra en `fallos` y se continua con los demas; si TODOS los
  `.xml` fallan, error tipado con el literal de la app.
- **Estructura de grupos de bloques NO preservada**: `ExportAsDocuments`
  escribe un `.s7dcl` por bloque en un directorio plano, sin la ruta
  de grupo; al importar, TIA adivina el grupo de destino y el DTO
  `ruta` del bloque (p. ej. `"6_Entidades"`) puede no coincidir con
  el grupo original (el proyecto de prueba tiene 56 grupos). Es una
  diferencia real frente a la app (`keep_folder_structure` del
  wrapper, inexistente en Openness), no un bug del import: el
  round-trip de bloques es idempotente por nombre, pero no promete
  conservar la jerarquia de grupos.

## Importacion de tablas: limite real de Openness V21

El round-trip export -> import de tablas NO es replicable con
Openness V21 puro si se confia en el match por ID: el SimaticML
exportado lleva `ID="0"` y TIA no matchea por nombre desde la
composicion raiz (intenta `Create` y falla con "already exists").
La app lo consigue por el wrapper `siemens_tia_scripting`
(`import_plc_tags` sin `target_folder_path` = escaneo recursivo +
UPDATE por nombre), match que hace el wrapper cerrado, no Openness.

Estrategia del worker, **verificada el 2027-01-01 contra TIA V21 real**
(25 ficheros, `fallos: []`, 16618 ms, re-escaneo identico): localizar
por nombre la composicion `TagTables` del grupo donde vive la tabla y
llamar a `Import(FileInfo, ImportOptions.Override)` sobre ESA
composicion (delete + recreate en el mismo grupo = UPDATE por
nombre equivalente). El nombre se lee del propio XML
(`<AttributeList><Name>`); una tabla nueva va a la raiz con
`ImportOptions.None`. La forma del resultado mantiene las cuatro
claves de la app y anade `fallos: [{"fichero", "error"}]` (la app
abortaria entera; aqui se continua y se listan los fallos).

## Compilar: wrapper vs Openness directo (V21)

La app usa el wrapper `siemens_tia_scripting`; el worker usa Openness
directo (verificado en `Siemens.Engineering.Base.xml` /
`Siemens.Engineering.Step7.xml` de V21). Correspondencia campo a campo:

| Wrapper (app) | Openness directo (worker) |
|---|---|
| `plc.compile_software()` | `plcSoftware.GetService<ICompilable>().Compile()` (Step7.xml:8425) |
| `bloque.compile()` | `bloque.GetService<ICompilable>().Compile()` (Step7.xml:4516) |
| `bloque.is_consistent()` | propiedad `PlcBlock.IsConsistent` (Step7.xml:4607) |
| `get_result_state()` (int 0/20) | `CompilerResult.State` (`CompilerResultState`: Success/Information/Warning/Error; Base.xml:870-875) |
| `get_errors()` | recorrido del árbol `CompilerResult.Messages` con `State == Error` (Base.xml:852-857, 1007-1012) |
| `get_warnings()` | recorrido con `State == Warning` |
| `get_all_messages()` | recorrido completo del árbol `Messages`/`Description` (Base.xml:1025-1030); la última `Description` que empieza por `Compiling finished` es el resumen |
| `ErrorCount`/`WarningCount` | propiedades `CompilerResult.ErrorCount`/`WarningCount` (Base.xml:864-881) |

`PlcSoftware.Compile` NO existe en V21: la compilación es el servicio
`ICompilable` (runtime: `CompileProvider`, Base.xml:640-643, 746-751).

No se portan `save_project`/`close_project` (proyecto.py:7-8).

## Helpers de _resolver.py

| Helper | Linea | Comportamiento |
|---|---|---|
| `proyecto_activo` | _resolver.py:19 | `portal.get_project()`; falsy -> `No hay ningun proyecto abierto en TIA Portal. Abre el proyecto y repite.` |
| `buscar_plc` | _resolver.py:37 | vacio -> `Se requiere el nombre del PLC.`; no encontrado -> `No se encontro ningun PLC con el nombre '{nombre}' en el proyecto activo.` |
| `buscar_tabla_tags` | _resolver.py:55 | vacio -> `Se requiere el nombre de la tabla de tags.`; no encontrado -> `Tabla '{nombre}' no encontrada en el PLC.` |
| `buscar_bloque` | _resolver.py:111 | vacio -> `Se requiere el nombre del bloque.`; no encontrado -> `No se encontro el bloque '{nombre}' en el PLC.` |
| `nombre_plc`/`nombre_tabla`/`nombre_bloque` | _resolver.py:69-103 | toleran fallos devolviendo None (el escaneo salta el objeto) |
| `propiedad_de`/`ruta_de` | _resolver.py:148-172 | lectura tolerante: cualquier excepcion -> None / "" |

En el worker estos resolvers viven en `OperacionBase` (PlcRequerido,
BloquesDelPlc, TablasConRutaDelPlc) con los mismos mensajes donde la
API lo permite; la API .NET da excepciones en vez de codigos de retorno.

## nucleo/tia

| Comportamiento | Replica |
|---|---|
| `transaccion(job, texto)` (transaccion.py:50) | `tia_ops_worker.transaccion(cliente, texto)`: inicio; cuerpo falla (cualquier BaseException) -> rollback + relanza ORIGINAL con nota; commit falla -> rollback + TransaccionError distinguiendo operacion/commit |
| Progreso (job.py:304) | eventos `{"evento":"progreso","id","actual","total","texto"}` en C# (OperacionBase.EmitirProgreso) y fake; Cliente los entrega al callback y sigue esperando la respuesta final |
| Cancelacion (job.py:143, servicio.py:416) | hilo lector de stdin del worker atiende `cancelar` durante la operacion (flag + respuesta inmediata, solo el hilo principal toca Openness); el cliente salta el bloqueo de ocupado solo para `cancelar`; los lotes consultan ENTRE elementos; con transaccion abierta el cliente hace rollback. Compilar NO es cancelable |
| Ocupado (servicio.py:407) | Cliente: segunda peticion en curso -> error tipado `ocupado`: `Hay un trabajo en curso: Espera a que termine.` (excepto `cancelar`) |
| TIA cerrado (servicio.py:60) | `AVISO_TIA_CERRADO = "TIA Portal se ha cerrado o no responde"`; timeout -> relanzar + reconectar con el pid recordado; si el propio `conectar` falla por timeout/muerte, se reintenta 2 veces con el pid de la peticion; el literal de Openness va al LOG |
| `TRADUCCIONES_SDK` (servicio.py:87) | 2 entradas literales en `tia_ops_worker.funciones`; `mensaje_operador` busca marca contenida |
| Errores (errores.py) | jerarquia `TIAError`/`OcupadoError`/`SinPortalError`/`SinProyectoError`/`CanceladoError`/`TransaccionError`/`FueraDelHiloError` en `tia_ops_worker.errores` |
| `texto_error` (errores.py:51) | `f"{type(exc).__name__}: {exc}"` + notas |

## Diferencias reales encontradas al implementar

1. **Envoltura**: la app devuelve listas/dicts planos; el worker envuelve
   (`{"plcs": [...]}` + `duracion_ms`). `tia_ops_worker` desenvuelve.
   `listar_plcs` del worker no daba `designacion`: se añadió lectura
   tolerante de `ShortDesignation` (LecturaOperaciones).
2. **Escritura**: la app usa `set_property`/`get_property` del wrapper
   Python (codigo de retorno); el worker usa
   `IEngineeringObject.SetAttribute`/`GetAttribute` (excepciones). La
   verificacion anti-fallo-silencioso es la misma (releer y comparar),
   tipada como `fallo_silencioso`.
3. **Transaccion**: la app usa `start_transaction`/`end_transaction` del
   proyecto; el worker usa `ExclusiveAccess` + `Transaction` +
   `CommitOnDispose`. Semantica equivalente, API distinta.
4. **Validacion**: la app normaliza `"123"` -> 123 en `validar_numero`;
   el worker exige entero JSON en `cambiar_propiedad` (la normalizacion
   vive en la capa Python).
5. **Nombre**: app `escanear_tipos_de_usuario` vs worker
   `escanear_tipos_usuario`: canonico unico `escanear_tipos_usuario`;
   la funcion publica de `tia_ops_worker` conserva el nombre de la app
   y llama a esa op (sin alias en el protocolo).
6. **Compilar/exportar/importar**: la API Openness no esta en los stubs
   de `worker/ref/`, pero se usa la API REAL V21 tipada (sin reflexion):
   `GetService<ICompilable>().Compile()` + `CompilerResult`, `ExportAsDocuments`
   / `Export` y `Import` / `ImportFromDocuments` (verificadas el 2027-01-01
   contra TIA real). Las **constantes** siguen por reflexion
   (`UserConstants`/`Value`/`Name`), verificada en vivo en V21 (74
   constantes). El fake reproduce el contrato completo y es lo que
   cubren los tests.
7. **Ocupado**: la app encola jobs en un hilo; el worker es sincrono, asi
   que el `ocupado` lo aplica el cliente (segunda peticion concurrente).
   El test de concurrencia previo se ajusto a esta semantica.
8. `cambiar_propiedad` del worker devuelve ademas `plc` y
   `valor_anterior`; `tia_ops_worker` los descarta y devuelve la forma
   de la app.
