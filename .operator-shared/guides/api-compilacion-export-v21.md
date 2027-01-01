---
description: La API real de compilacion, exportacion e importacion de TIA V21 (Openness directo) frente a lo que hace el wrapper siemens_tia_scripting, con las firmas exactas y los limites medidos en la maquina.
read_if: Antes de tocar o medir compilar_plc, compilar_bloques, exportar_bloques, exportar_tablas, importar_bloques o importar_tablas del worker, o antes de comparar el worker con la app zc-automation-suite.
---

# Compilacion, exportacion e importacion con Openness V21

Todo lo de aqui esta MEDIDO contra TIA Portal V21 real (proyecto COPIA
`zc-automation-suite-copia`, PLC `ZC_PLC_STD` con 173 bloques y 25 tablas de
tags) con el worker de `tia-worker-demo`. Las firmas estan verificadas en el
XML oficial instalado:
`C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48\`.

## Compilacion: NO es `PlcSoftware.Compile`

En V21 **no existe** ningun miembro `Compile` en `Siemens.Engineering.SW.*`
(comprobado: 3207 miembros en `Siemens.Engineering.Step7.xml`, ninguno
`Compile`). El metodo existe, pero en otra clase:

| Que llama la app (wrapper) | API real de Openness V21 |
|---|---|
| `compile_software()` | `GetService<Siemens.Engineering.Compiler.CompileProvider>().Compile()` |
| `compile()` (bloque) | `CompileProvider.Compile()` del bloque |
| `is_consistent()` | `PlcBlock.IsConsistent` — es PROPIEDAD, no metodo (`Step7.xml:4607`) |
| `get_result_state()` | `CompilerResult.State` (`Base.xml:870`) |
| `get_errors()` | `CompilerResult.ErrorCount` (`:864`) + `CompilerResult.Messages` (`:852`) |
| `get_warnings()` | `CompilerResult.WarningCount` (`:876`) + `Messages` |

`Siemens.Engineering.Compiler.CompileProvider` esta en `Base.xml:640` y su
`Compile` en `Base.xml:746`; `CompilerResult` en `Base.xml:752`.

La API es PUBLICA y tipable: **no hace falta reflexion** (que es como se
empezo y como fallaba).

Compilar va FUERA de transaccion: TIA no admite `compile` dentro de ella
(`tia_ops/compilar.py:38-39`).

Medido: `compilar_plc` de `ZC_PLC_STD` -> `tiene_errores=false`,
`resumen="Compiling finished (errors: 0; warnings: 1)"`, ~1 s.

## Exportacion: SimaticSD y SimaticML

| Objeto | API | Resultado |
|---|---|---|
| Bloque | `PlcBlock.ExportAsDocuments(DirectoryInfo, string)` (`Step7.xml:4696`) | `.s7dcl` + `.s7res` (**SimaticSD real**) |
| Bloque | `PlcBlock.Export(FileInfo, ExportOptions)` (`:4679`) | un `.xml` (SimaticML) |
| Tabla de tags | `PlcTagTable.Export(FileInfo, ExportOptions)` (`:13741`) | un `.xml` (SimaticML) |

**Asimetria importante**: `ExportAsDocuments` existe para `PlcBlock`
(`:4696`), `PlcDocument` (`:8022`, que es de Nvt docs, no de tablas) y
`PlcType` (`:18889`). **NO existe para `PlcTagTable`**: las tablas solo se
exportan a fichero, una por tabla, y en SimaticML.

`ExportOptions` = `WithDefaults` / `None` / `WithReadOnly`
(`Base.xml:5850/5855/5860`). `DocumentInfoOptions` = `None` / `ExportSetting` /
`InstalledProducts` / `CreatedTimeStamp` / `All` (`Base.xml:5200..5220`).

## Lo que NO existe en Openness (es extension del wrapper)

`export_format`, `keep_folder_structure` y `target_folder_path` **no existen**
en el API publico de V21 (cero coincidencias en los XML). Son parametros del
wrapper `siemens_tia_scripting`. Consecuencias:

- El SimaticSD (`.s7dcl`/`.s7res`) del wrapper se obtiene en Openness con
  `ExportAsDocuments`, pero **sin** control de la estructura de carpetas.
- La importacion de bloques **no preserva la estructura de grupos**: el
  proyecto de prueba tiene 56 grupos y Openness no puede escribir la ruta de
  destino. La app si puede (su wrapper si).
- La app importa SimaticSD; Openness importa SimaticML (`.xml`).

## El problema del ID="0" al reimportar tablas

Exportar una tabla con Openness produce:

```xml
<SW.Tags.PlcTagTable ID="0">
  <AttributeList><Name>2000_Disp_EA</Name></AttributeList>
  <ObjectList><SW.Tags.PlcUserConstant ID="1" ...>
```

El `ID="0"` del objeto raiz es una **referencia local del documento**, no el
InternalID de TIA (las daughters si llevan 1, 2, 3...). Al reimportarlo,
TIA **no hace match por nombre** e intenta CREAR:

```
Cannot create the 'SW.Tags.PlcTagTable' object with Simatic ML ID '0' ...
An attempt was made to create an object that already exists.
```

`ImportOptions.Override` **no lo arregla** si se importa en la composicion
RAIZ: `Override` solo borra y recrea si el objeto existente esta en la
**misma composicion** a la que se importa.

### LA SOLUCION (medida, funciona)

Indexar **nombre -> composicion** de grupo antes de importar, e importar
sobre la composicion donde vive la tabla:

1. `software.TagTableGroup` (`Step7.xml:8456`) = grupo sistema.
2. De cada `PlcTagTableGroup`: `.TagTables` (`:14044`) = composicion de
   tablas; `.Groups` (`:14032`) = subgrupos (recursivo); `.Name` (`:14050`).
3. Para cada `.xml` a importar, leer el `<Name>` de su
   `<AttributeList><Name>` (no del parametro).
4. Si el nombre esta en el indice: `Import(FileInfo, ImportOptions.Override)`
   sobre **esa** composicion -> borra y recrea = UPDATE por nombre.
5. Si no existe (tabla nueva): `Import(FileInfo, ImportOptions.None)` en la
   raiz.

Medido: 25 tablas importadas, `fallos: []`, y el re-escaneo posterior da 173
bloques y 25 tablas (identico al estado previo).

## La app (wrapper) y este worker

La app usa `import_plc_tags(import_root_directory=..., target_folder_path=...)`
del wrapper. Sin `target_folder_path`, el wrapper hace **escaneo recursivo +
UPDATE por nombre** (`tia_ops/importar.py:6-12`): ese match lo hace el
wrapper cerrado, no Openness. Por eso la app consigue el round-trip y
Openness necesita la estrategia de composicion por grupo.

### Que es el wrapper `siemens_tia_scripting` (analisis estatico del exe)

El exe de la app (`C:\ZC_Proyectos\Github\app\zc_automation_suite.exe`,
PyInstaller onefile) embebe el wrapper como `.pyd` (**cp312**, V1.4.3). El
wrapper **hospeda el CLR dentro de la extension nativa** y llama al assembly
`Siemens.TiaPortal.OpennessAdapter.dll`, que a su vez invoca la API oficial
`Siemens.TiaPortal.OpennessApi*.dll`. No usa pythonnet. **No hay nada de VCI**
en el: la via es la misma API de Openness que usa el worker C#.

Firmas que expone el wrapper (de los docstrings embebidos en el `.pyd`):

```
import_plc_tags(import_root_directory, target_folder_path=None, import_options=None)
export(target_directory_path, keep_folder_structure=None)                      # tabla de tags
export(target_directory_path, export_options, export_format=None, keep_folder_structure=None)
```

`export_format` solo existe para bloques/proyecto/bibliotecas (`SimaticML`,
`ExternalSource`, `SimaticSD`). **`PlcTagTable.export` no lo tiene**: el
wrapper **serializa el XML de la tabla el mismo** (referencias a
`System.Xml`/`System.Xml.Linq` en el `.pyd`). De ahi el `ID="0"`: puede
que el wrapper escriba un ID distinto al de la exportacion nativa.

El `.exe` arranca un **Flask en `127.0.0.1:9484`** (`--web HOST:PUERTO`,
`--abrir`, `--bandeja`, `--desarrollo`); las POST exigen `Origin:
http://127.0.0.1:<puerto>` y el `Host` loopback. Su API web **no expone
export/import de tablas sueltos**: mide el workflow del area, no la
operacion cruda. Ademas el `.exe` **no trae `python.exe`**: solo
`python312.dll`, asi que no hay interprete headless embebido.

DECISION (2027-01-01): el **A/B contra el wrapper queda DESCARTADO** (no se
instala la rueda oficial ni se extrae el `_MEIxxxxx`). La comparacion
medible es worker-propio vs la especificacion de la app (`docs/PARIDAD.md`).
La version empaquetada de la app es **identica al repo**
(zc-automation-suite): 93 ficheros comparados uno a uno, sin funciones extra.

## Salida LITERAL medida (TIA V21 real, copia)

| Operacion | Resultado | Tiempo |
|---|---|---|
| `exportar_bloques` (173 bloques) | 173 `.s7dcl` + 155 `.s7res` = 328 ficheros, `omitidos: []` | ~52 s |
| `exportar_tablas` (25 tablas) | 25 `.xml` SimaticML | ~3,3 s |
| `importar_bloques` | 328 ficheros; re-escaneo identico (idempotente) | ~40 s |
| `importar_tablas` | 25 tablas, `fallos: []`; re-escaneo identico | ~17 s |
| `compilar_plc` | `tiene_errores=false`, `warnings: 1` | ~1 s |
| `compilar_bloques` | `sin_cambios` + `no_encontrados`, 5 contadores | ~1,2 s |

## Trampa: matar el worker a la fuerza deja TIA zombi

Si el worker se mata con `Stop-Process` (en vez de cerrar stdin), la sesion
Openness de TIA queda **zombi**: TIA responde a la UI con `Responding=True`
pero `TiaPortal.GetProcesses()` + `Attach()` se queda colgado **para
siempre** (medido: 300 s sin respuesta). Recuperacion: reiniciar TIA (ver
`.operator-shared/guides/rendimiento-openness-v21.md`).

El worker ya hace rollback al cerrarse stdin (verificado: el dato releido
confirma que NO se aplico el cambio).

## Enlaces

- `docs/PARIDAD.md` — tabla de paridad funcion a funcion.
- `docs/RESULTADOS.md` — cifras de esta ronda contra TIA real.
- `docs/NO_VERIFICADO.md` — lo que queda pendiente.
- `.operator-shared/guides/rendimiento-openness-v21.md` — costes de escaneo y
  trampas de cuelgue.
