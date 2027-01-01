---
description: Costes reales de las llamadas a la API de Openness V21 y como evitar las trampas lentas al escanear un PLC (medido con sonda contra TIA V21 real).
read_if: Antes de tocar o medir `escanear_bloques`, `escanear_tablas_tags`, `escanear_tipos_usuario`, o cualquier bucle que llame a `GetAttribute`, `GetAttributeInfos` o recorra `PlcBlockGroup`.
---

# Rendimiento al escanear con Openness V21

Todo lo de aquí está MEDIDO contra TIA Portal V21 real (proyecto de prueba
COPIA, PLC `ZC_PLC_STD` con 173 bloques en 56 grupos, Windows 11 build
22631) con una sonda en C# compilada con el Roslyn net472 de
`worker/tools/roslyn_net472/` contra la API real. No son estimaciones.

## La trampa: preguntar un atributo no soportado

`IEngineeringObject.GetAttribute("X")` sobre un atributo que el objeto no
declara **LANZA** en V21. Cada excepción cuesta ~0,56 s (ida y vuelta IPC +
construcción del error dentro de TIA).

Consecuencia medida: preguntar `Title`/`Author`/`Version`/`MemoryLayout` a
`PlcStruct` (que es lo que devuelve `PlcSoftware.TypeGroup.Types`; el UDT de
la API V21 NO se llama `PlcUserDataType`, ese tipo no existe) son 4
excepciones por tipo. Con 116 tipos: **260 s en una sola llamada**.

REGLA: nunca se pregunta un atributo sin comprobar antes que el objeto lo
declara. Se consulta `GetAttributeInfos()` y se lee solo lo declarado; lo no
declarado queda a `null`.

## `GetAttributeInfos()` es caro: cachear por TIPO CONCRETO

`GetAttributeInfos()` cuesta ~3,5 ms por objeto (IPC). Preguntarlo por
bloque (173) costaba ~600 ms.

El conjunto de atributos declarados depende SOLO del **tipo concreto** del
objeto, no de su instancia. En el PLC de prueba hay 5: `FC`, `OB`,
`GlobalDB`, `InstanceDB`, `FB` (y aparte `PlcStruct` para los UDT).
`GlobalDB` e `InstanceDB` declaran conjuntos DISTINTOS (los DB no declaran
`ProgrammingLanguage`); no agruparlos.

Cacheando por `ingenieria.GetType()` (NO por la interfaz) la consulta baja
de ~600 ms a ~18 ms. **Verificado valor a valor: 865 de 865 lecturas
idénticas** entre el enfoque "infos por objeto" y "infos cacheados por
tipo".

## La propiedad CLR suele batir a `GetAttribute`

Medido en los 173 bloques:

| Lectura | Coste | Nota |
|---|---|---|
| `PlcBlock.Number` (propiedad CLR) | ~36 ms | |
| `GetAttribute("Number")` | ~43 ms | **innecesario**: mismo valor |
| `PlcBlock.Name` + `ProgrammingLanguage` (CLR) | ~113 ms | las que hacen falta |

`PlcBlock.Number` (tipo `int`) y `GetAttribute("Number")` devuelven
**exactamente el mismo valor en los 173 bloques** (`iguales=173
difieren=0`). Se usa la propiedad CLR.

## Enumerar la composition `Blocks` de un grupo es caro y no tiene arreglo

Enumerar `grupo.Blocks` cuesta ~2-5 ms **aunque el grupo esté vacío**
(medido: grupo `0_Sistema` con 0 bloques = 4,1 ms). El coste es
materializar la composition, no los bloques. Con 56 grupos son
~200-380 ms y NO se pueden evitar (es inherente a Openness).

Corolario: el número de grupos del proyecto es lo que domina, no el
número de bloques.

## Coste total medido de `escanear_bloques` (173 bloques, 56 grupos)

| Componente | ms | Reducible |
|---|---|---|
| Enumerar `Blocks` de 56 grupos | 200-380 | No |
| `GetAttribute` × 865 (5 por bloque) | ~240 | Sí (bajando a 4) |
| `Name` + `ProgrammingLanguage` (CLR) | ~113 | No |
| `GetAttributeInfos` (cacheado por tipo) | ~18 | Ya hecho |

## Bibliotecas globales comprimidas (`.zal21`)

Un `.zal21` es un ARCHIVO (ZIP) que contiene la biblioteca completa. **No
es** una biblioteca: TIA lo rechaza con `Opening the global library failed /
La ruta introducida '<ruta>' no es válida`.

La API para abrirlo es `GlobalLibraryComposition.Retrieve(FileInfo,
DirectoryInfo, OpenMode)` (`Base.xml:80122`), no `Open`. `Retrieve` extrae
el archivo a una carpeta y devuelve la `UserGlobalLibrary` ya abierta.

El detalle que no es obvio: **extraer solo el `.al21` no basta**. La
biblioteca es una CARPETA con el `.al21` Y sus carpetas sisters
(`System/`, `Vci/`, `XRef/`, `Logs/`, `UserFiles/`, `IM/`, `src/`). Con el
`.al21` suelto, `Open` falla con la ruta no válida; con la estructura
completa, abre bien.

Verificado contra TIA V21 real con
`C:\ZC_Estandar\Alimentacion\...\ZC_ESTANDAR_ALIMENTACION-0.0.1.zal21`
(biblioteca global de **WinCC Basic**, no de PLC):

```
# solo el .al21 -> falla
"La ruta introducida '<carpeta>' no es válida."
# carpeta completa -> ok
{"nombre": "ZC_ESTANDAR_ALIMENTACION-0.0.1", "ruta": "<...>.al21", "copias_maestras": 0}
```

`LibraryInfo.txt` (dentro del `.zal21`) dice `MinimumRequired: V21.0`, así
que `Retrieve` (sin upgrade) basta; `RetrieveWithUpgrade`
(`Base.xml:80131`) es para archivar de una versión anterior. El revés del
round-trip es `UserGlobalLibrary.Archive(DirectoryInfo, string,
LibraryArchivationMode)` (`Base.xml:81178`) con
`LibraryArchivationMode.Compressed` (`Base.xml:80443`).

### Orden de validación (el worker real y el fake deben coincidir)

`OperacionBase.AbrirGlobal` valida en este orden: (1) ruta vacía, (2) el
fichero **no existe**, (3) la extensión no es `.al21`/`.zal21`. O sea, la
EXISTENCIA se comprueba ANTES que la extensión: un `.txt` inexistente da
el mensaje de "no existe el fichero", no el de extensión. El fake replica
ese orden en `fake_worker._validar_ruta_global`.

### Biblioteca YA abierta por TIA: no se puede reabrir en otro modo

Si TIA tiene la global abierta, `Open(FileInfo, OpenMode.ReadOnly)` falla
con:

```
Cannot change the open mode of an already open global library.
```

La API para detectarla: `GlobalLibraryComposition.GetGlobalLibraryInfos()`
(`Base.xml:80094`) → `GlobalLibraryInfo` con `IsOpen` (`Base.xml:80279`),
`IsReadOnly` (`Base.xml:80285`), `Name` (`Base.xml:80297`), `Path`
(`Base.xml:80303`, un `FileInfo`). La instancia ya abierta se obtiene con
`Open(GlobalLibraryInfo)` (`Base.xml:80100`), que devuelve un
`UserGlobalLibrary` (hereda de `GlobalLibrary`): se usa SOLO para leer y
NO se cierra, porque es de TIA, no nuestra. Solo se cierra lo que abre el
worker (`UserGlobalLibrary.Close`, `Base.xml:81193`).

El `.zal21` NO sufre ese problema: `Retrieve` extrae a una carpeta temporal
y abre ESA copia, que TIA no tiene abierta.

Verificado con la biblioteca real de esta máquina (`STEP 7 Basic`, 1 copia
maestra `SCADA_PROF`): la `.al21` (carpeta) y el `.zal21` (archivado) dan
un JSON **idéntico** de `listar_copias_maestras`.

OJO: que TIA tenga una global abierta es un estado DINÁMICO (depende de si
el usuario la abrió en la UI). El mismo worker puede encontrarse con la
biblioteca abierta o cerrada entre llamadas, así que la detección se hace
en cada operación, no una vez al arrancar.

## VCI: `ConnectObject` vs `ExportObject` (el error "Missing Mandatory files.")

Recurso de TIA: `C:\Program Files\Siemens\Automation\Portal V21\Bin\en\
Siemens.Automation.Vci.Openness.resources.dll` (las cadenas están en UTF-8
dentro del binario; se pueden leer con `open(f,'rb').read().decode('utf-8')`).

Literales reales de la API VCI (de ese .resources.dll):

| Literal | Significado |
|---|---|
| `Missing Mandatory files.` | `ConnectObject` no encuentra los FICHEROS en el workspace |
| `ConnectObject or ExportObject Api does not support SimaticSD Format for {0}` | conectar un objeto **NUEVO** en SimaticSD (no aplica a los mapeos SimaticSD ya existentes: el workspace tiene 276) |
| `The specified file format is invalid for object {0}. FileFormat should be taken from workspace.GetSupportedFileFormats(...)` | el formato debe salir de `GetSupportedFileFormats` |
| `{0} Relative Directory Path is Invalid` | ruta inválida (cualquier subcarpeta del RootPath) |
| `Files are already mapped.` | el objeto ya está asignado |
| `Export cannot be called on a object that has a compare status of equal.` | no se exporta lo que ya está igual |
| `Synchronize cannot be called on a workspace mapping that has a compare status of equal.` | no se sincroniza lo que ya está igual |
| `No files available for mapping` | no hay ficheros que mapear |

**LA DISTINCIÓN CLAVE** (`Base.xml:96120` y `:96130`):

- `Workspace.ConnectObject(obj, dir, nombre, formato)` — "Connect object
  to file(s) in a workspace": conecta el objeto a ficheros que **ya
  existen** en el workspace. Por eso falla con "Missing Mandatory files."
  si el workspace no tiene los ficheros exportados de ese objeto.
- `Workspace.ExportObject(obj, dir, nombre, formato)` — "Export Individual
  object to a workspace": **exporta** el objeto al workspace creando los
  ficheros. Es la operación para ASIGNAR un objeto nuevo.

Ojo con el parámetro: se llama `relativeWorkspaceDirectoryPath` y la doc
dice "relative to the workspace RootPath", pero en V21 **solo se acepta el
RootPath EXACTO** (ver la tabla de variantes más abajo). Ni una ruta
relativa ("cannot be a relative path") ni una subcarpeta absoluta
("Relative Directory Path is Invalid").

El estado del VCI es DINÁMICO y depende de la máquina: el workspace
`ZC_ESTANDAR_ALIMENTACION` tenía el RootPath en un UNC no montado
(`\\192.168.0.131\...`) y sus315 mapeos en `WorkspaceFileMissing`; más
tarde el mismo workspace tenía el RootPath LOCAL
(`C:\ZC_Estandar\Alimentacion\...\PLC\`), con `.vci/workspace.vci.config`
y ficheros exportados (`.s7dcl`/`.s7res`) en SUBCARPETAS
(`Bloques de programa\`, `Tipos de datos PLC\`, `Variables PLC\`).

Estado real medido del workspace local (2027-01-01): **315 mapeos =
312 `Equal` + 3 `Unequal`**, con 276 en SimaticSD y 39 en SimaticML. Los
3 `Unequal` son `FC2001_ZC_EA` y `FC2006_ZC_SA` (bloques, SimaticSD) y
`0_GNR` (tabla de tags, SimaticML). `Equal` = el fichero del workspace
coincide con el proyecto; `Unequal` = difieren y son el caso real de
`vci_sincronizar`.

### Formato de exportación por tipo de objeto

`workspace.vci.exportFormats.config` del workspace fija la extensión:

| Tipo | Extensión | Formato |
|---|---|---|
| Bloques de programa, DB, UDT | `.s7dcl` + `.s7res` | SimaticSD |
| Tablas de tags, objetos tecnológicos | `.xml` | SimaticML |

**`ConnectObject` SÍ acepta SimaticSD**: los 276 mapeos SimaticSD del
workspace son pruebas de que la API los usa. El literal
"ConnectObject or ExportObject Api does not support SimaticSD Format for
{0}" aparece al CONECTAR un objeto NUEVO en SimaticSD (solo se puede
exportar en un formato nuevo que el objeto acepte); no impide trabajar
con los mapeos SimaticSD ya existentes.

### Qué API usar según el estado previo del objeto (VERIFICADO 2027-01-01)

| Estado previo | API | `api` en la respuesta |
|---|---|---|
| No mapeado | `ExportObject` | `export` |
| Mapeado, `Equal` | `ConnectObject` al RootPath | `connect` |
| Mapeado, `Unequal` | `Synchronize(modo)` | `synchronize` |
| Mapeado, `WorkspaceFileMissing` | `ExportObject` | `export` |

`ExportObject` sobre un objeto ya mapeado en `Equal` falla con "Export
cannot be called on a object that has a compare status of equal."

### El `DirectoryInfo` es SIEMPRE el RootPath EXACTO

Medido con las 7 variantes (2027-01-01, workspace local):

| `DirectoryInfo` pasado | Resultado |
|---|---|
| `ws.RootPath` (exacto, con barra final) | **OK** |
| `new DirectoryInfo(ws.RootPath.FullName.TrimEnd('\\'))` | "Relative Directory Path is Invalid" |
| `Path.Combine(RootPath, "Bloques de programa")` | "Relative Directory Path is Invalid" |
| `new DirectoryInfo("Bloques de programa")` (relativa) | "cannot be a relative path" |

La doc XML llama al parámetro `relativeWorkspaceDirectoryPath` ("relative
to the workspace RootPath"), pero en V21 **cualquier subcarpeta se
rechaza**. La subcarpeta donde acaba el fichero la decide el WORKSPACE
según el tipo de objeto, no el argumento:

| Tipo | Subcarpeta real en el workspace |
|---|---|
| Bloque | `Bloques de programa` |
| Tabla de tags | `Variables PLC\<grupo>` |
| UDT | `Tipos de datos PLC\<grupo>` |

Por eso `carpeta_relativa` en la petición **no influye** en el resultado;
en la respuesta es informativa (la subcarpeta real que devuelve TIA).

### Buscar el mapeo: comparar el PLC por NOMBRE, no por referencia

TIA devuelve **instancias proxy distintas** para el mismo objeto lógico:

- `mapeo.EngineeringObject == bloque` → **False**
- `PlcSoftwareDe(candidato) == software` → **False** (¡aunque ambos
 ostén el MISMO `PlcSoftware` con el mismo `Name`!)

Medido (2027-01-01) para `FC2001_ZC_EA` en `ZC_PLC_STD`:
`PlcSoftwareDe=ZC_PLC_STD` y `PlcSoftwareDe==software: False`.

La comparación que SÍ funciona: **nombre del objeto + tipo CLR + nombre
del `PlcSoftware` padre** (obtenido subiendo la cadena `Parent`).

## La cadena `Parent` para llegar al `PlcSoftware` (V21)

Para desambiguar un homónimo (mismo nombre de bloque en dos PLCs) hay que
saber de qué PLC es un objeto. Se sube por la cadena `Parent`
(reflexión sobre las DLLs de `PublicAPI\V21\net48`, verificado):

| Tipo | `Parent` declarado | Tipo de la propiedad |
|---|---|---|
| `SW.Blocks.PlcBlock` | sí | `IEngineeringObject` |
| `SW.Blocks.PlcBlockGroup` / `PlcBlockSystemGroup` / `PlcBlockUserGroup` | sí | `IEngineeringObject` |
| `SW.Blocks.PlcBlockComposition` | sí | `IEngineeringObject` |
| `SW.Tags.PlcTagTable` / `PlcTagTableGroup` / `PlcTagTableComposition` | sí | `IEngineeringObject` |
| `SW.Types.PlcType` / `PlcTypeGroup` / `PlcTypeComposition` | sí | `IEngineeringObject` |
| **`SW.PlcSoftware`** | **NO** | — (no existe `Parent`) |

Ojo: `PlcSoftware` **no** tiene `Parent`; vive en el namespace `SW`, no
`SW.Blocks`. La cadena es
`PlcBlock` → `PlcBlockGroup` → … → `PlcBlockComposition` → `PlcSoftware`.
`PlcSoftware` implementa `IEngineeringObject` (verificado por reflexión:
hereda de `HW.Software` e implementa `IEngineeringObject`,
`IEngineeringCompositionOrObject`, `IEngineeringServiceProvider`).

Los `Parent` de las composiciones son `IEngineeringObject`, así que hay
que castear a `PlcSoftware` para comparar: comparar dos `PlcSoftware`
por referencia puede fallar si TIA devuelve instancias proxy distintas
del mismo objeto; comparar por `Name` + la cadena de `Parent` es lo
robusto.

## Trampa 2: `Siemens.Automation.ObjectFrame.FileStorage.Server` bloquea el `Attach`

Si `conectar` se queda colgado **aunque TIA esté recién reiniciado y
sea idle**, el culpable NO es el cliente Openness: es el proceso
`Siemens.Automation.ObjectFrame.FileStorage.Server`, que **sobrevive a
los reinicios de TIA** (arrancó a las 10:44 y seguía vivo tras cuatro
reinicios de `Siemens.Automation.Portal`).

Síntoma: TIA abre bien el proyecto (`MainWindowTitle` con la ruta,
`Responding=True`, CPU plana) pero `TiaPortal.GetProcesses()` lo
encuentra y `proceso.Attach()` se queda bloqueado para siempre, con
cualquier resolvedor (`--resolver=propio` y `--resolver=siemens`).

Diagnóstico: buscar el proceso y mirar su CPU/fecha de inicio:

```powershell
Get-Process | Where-Object { $_.ProcessName -match "Siemens|Automation|Portal" } |
  Select-Object Id, ProcessName, CPU, StartTime
```

Si `Siemens.Automation.ObjectFrame.FileStorage.Server` tiene mucho más
`StartTime` que los procesos `Siemens.Automation.Portal` (los procesos
de TIA son recientes), es el culpable: **mátalo y reinicia TIA**.

```powershell
Stop-Process -Name "Siemens.Automation.Portal" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 10
Get-Process -Name "Siemens.Automation.ObjectFrame.FileStorage.Server" |
  Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 8
Start-Process -FilePath "<copia>.ap21"
Start-Sleep -Seconds 110   # el proyecto tarda ~1,5 min en cargar
```

Recuperado así el 2027-01-01: tras matar el servicio, `conectar` volvio
a responder con normalidad.

## Trampa: matar un cliente Openness deja el TIA huérfano

En esta máquina, **matar un proceso que esté haciendo `Attach` a un TIA
vivo deja el TIA con la sesión de Openness huérfana**: el TIA sigue
respondiendo a la UI (`Responding=True`, CPU plana) pero `conectar` se
queda bloqueado para siempre y hay que **reiniciar TIA**.

Comprobado tres veces: matar una sonda V21 a mitad de `Attach` → el
`TiaWorker` siguiente se cuelga en `conectar` (>120 s sin respuesta) →
reproducido también matando el propio worker a mitad de operación.

Consecuencias prácticas:

- **No lances sondas Openness en procesos separados** contra el TIA de
  trabajo; usa el propio worker (que abre y cierra el portal con cuidado
  al cerrar stdin). El worker es el cliente Openness: es seguro.
- Si necesitas un exe de prueba, compílalo y **déjalo terminar**; nunca lo
  mates a mitad.
- Si el TIA se cuelga, reinícialo (ver más abajo). Los cambios NO
  guardados en el proyecto se pierden (p. ej. los dispositivos insertados
  desde una copia maestra).

Reiniciar TIA es la vía de recuperación, pero **no es gratis**: borra el
trabajo no guardado de la sesión.

## Reinicio de TIA (para recuperar de un cuelgue)

```powershell
Stop-Process -Name "Siemens.Automation.Portal" -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 8
Start-Process -FilePath "C:\ZC_Proyectos\Proyectos\zc-automation-suite-copia\zc-automation-suite-copia.ap21"
Start-Sleep -Seconds 60
Get-Process -Name "Siemens.Automation.Portal" |
  Where-Object { $_.MainWindowTitle -like "*zc-automation-suite-copia*" } |
  Select-Object Id, MainWindowTitle
```

El proceso con `MainWindowTitle` no vacío es el que tiene el proyecto
abierto; los otros son auxiliares de TIA.

## Plantilla de sonda
Para volver a medir, copiar el patrón de la sonda usada en esta sesión:
un exe propio compilado con
`worker/tools\roslyn_net472\csc.exe` contra
`C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48`, con
**tres** detalles no obvios:

1. Las DLLs de Openness **NO** pueden estar junto al exe ("Copy Local must
   be false"), así que hay que cargarlas con un `AssemblyResolve` propio
   (como `worker/Resolucion.cs`).
2. El `AssemblyResolve` debe registrarse **antes** de tocar ningún tipo de
   Openness, y el código que los usa va en otro método con
   `[MethodImpl(MethodImplOptions.NoInlining)]` (como
   `Program.EjecutarBucle`). Si no, el JIT resuelve antes de tiempo y
   revienta con `FileNotFoundException`.
3. Para encontrar el PLC hay que usar el patrón del worker:
   `Device.DeviceItems` -> `item.GetService<SoftwareContainer>()?.Software
   is PlcSoftware` (NO `OfType<PlcDevice>()`, ese tipo no existe), y
   recorrer `BlockGroup.Blocks` + `BlockGroup.Groups` recursivo (solo
   `BlockGroup.Blocks` da 3 bloques de 173).

**Aviso**: la sonda es un cliente Openness más. Si la matas a mitad,
deja el TIA huérfano (ver "Trampa: matar un cliente Openness deja el TIA
huérfano"). **Déjala terminar siempre**; si necesitas abortar, cierra
stdin con cuidado para que el portal se libere.

## Enlaces

- `docs/NO_VERIFICADO.md` — la lista honesta de lo verificado y lo que no.
- `docs/RESULTADOS.md` — las cifras de esta sesión contra TIA real.
- `docs/PROTOCOLO.md` — el contrato de las operaciones de escaneo.
