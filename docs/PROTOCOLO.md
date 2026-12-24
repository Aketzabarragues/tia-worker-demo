# Protocolo del worker

Transporte: proceso con stdin/stdout, **una línea JSON por mensaje, UTF-8**.
stdout del worker: SOLO respuestas JSON. stderr: SOLO logs. Sin eventos de
progreso. Una petición a la vez (el cliente serializa con un lock).

## Mensajes

Petición:

```json
{"id": 7, "op": "listar_bloques", "args": {"plc": "PLC_1"}}
```

Respuesta ok:

```json
{"id": 7, "ok": true, "data": {"bloques": [{"nombre": "OB1", "numero": 1, "lenguaje": "KOP"}]}}
```

Respuesta error:

```json
{"id": 7, "ok": false, "error": {"tipo": "no_conectado", "mensaje": "no hay portal conectado; usa 'conectar' primero"}}
```

Reglas:

- `id`: entero positivo asignado por el cliente; la respuesta lo ecoa.
- `args`: objeto JSON; los argumentos requeridos por operación se listan abajo.
- Una respuesta por petición, en el mismo orden. El cliente aplica un tiempo
  máximo por operación (global o por operación) y, si vence, mata y relanza el
  worker devolviendo error `timeout`.
- Versión de protocolo: `1.0` (`demo_app/protocolo.py:VERSION` y
  `worker/Protocolo.cs:Protocolo.Version`).

## Esquema de errores

`error.tipo` (valores posibles):

| tipo | quién lo emite | significado |
|---|---|---|
| `mensaje_invalido` | worker | la línea no es JSON válido o no tiene la forma esperada |
| `operacion_desconocida` | worker | `op` no existe en el protocolo |
| `parametros_invalidos` | worker | falta un argumento requerido o tiene tipo/rango equivocado |
| `no_conectado` | worker | la operación necesita un portal conectado (`conectar`) |
| `proyecto_no_disponible` | worker | hay portal pero no hay proyecto accesible |
| `pid_no_encontrado` | worker | `conectar`: no existe proceso TIA con ese pid |
| `plc_no_encontrado` | worker | no existe el PLC indicado |
| `bloque_no_encontrado` | worker | no existe el bloque indicado en el PLC |
| `escritura_no_permitida` | worker | falta `--permitir-escritura` |
| `crear_proyecto_no_permitido` | worker | falta `--permitir-crear` |
| `transaccion_no_activa` | worker | no hay transacción abierta |
| `transaccion_ya_activa` | worker | ya hay una transacción abierta |
| `transaccion_no_confirmable` | worker | `CanCommit=false` al confirmar (rollback automático) |
| `fallo_silencioso` | worker | `cambiar_propiedad`: el valor reído no cambió |
| `resolvedor_no_disponible` | worker | modo `siemens`: API del paquete NuGet no determinable |
| `api_no_verificada` | worker | ruta de API Openness no verificada contra las referencias |
| `error_interno` | worker | excepción no esperada (detalle en stderr), incl. fallo de Openness al escribir (`SetAttribute`) o al iniciar la transacción, con rollback/liberación |
| `timeout` | cliente | venció el tiempo máximo; worker mataado y relanzado |
| `worker_muerto` | cliente | el worker murió (EOF inesperado o pipe roto) |
| `respuesta_invalida` | cliente | línea de respuesta no parseable o id desincronizado |

## Operaciones (15) — un ejemplo cada una

Las escrituras solo funcionan con `--permitir-escritura` (y `--permitir-crear`
para `crear_proyecto`). El worker falso acepta los mismos mensajes.

### 1. `ping` — sin args

Petición: `{"id": 1, "op": "ping", "args": {}}`
Respuesta: `{"id": 1, "ok": true, "data": {"version": "fake-0.1.0", "entorno": "python 3.13.5", "resolvedor": "falso (sin Openness)", "pid": 1234, "ruta_instalacion_tia": null}}`
El worker real añade `tia_detectada` (bool) y su `version` es `tia-worker-0.1.0`.

### 2. `portales` — sin args

Petición: `{"id": 2, "op": "portales", "args": {}}`
Respuesta: `{"id": 2, "ok": true, "data": {"procesos": [{"pid": 4321, "proyecto": "C:\\Proyectos\\PruebaCopiado\\PruebaCopiado.ap21", "modo": "WithUserInterface"}]}}`

### 3. `conectar` — args: `pid` (entero)

Petición: `{"id": 3, "op": "conectar", "args": {"pid": 4321}}`
Respuesta: `{"id": 3, "ok": true, "data": {"pid": 4321, "proyecto": "C:\\...\\PruebaCopiado.ap21", "modo": "WithUserInterface"}}`
Error: `pid_no_encontrado`. El worker real libera el portal anterior antes de
adjuntarse (revierte cualquier transacción viva y dispose del `TiaPortal`):
no filtra sesiones Openness.

### 4. `proyecto_info` — sin args (requiere conexión)

Petición: `{"id": 4, "op": "proyecto_info", "args": {}}`
Respuesta: `{"id": 4, "ok": true, "data": {"nombre": "PruebaCopiado", "ruta": "C:\\...\\PruebaCopiado.ap21"}}`
Error: `no_conectado`.

### 5. `listar_plcs` — sin args (requiere conexión)

Petición: `{"id": 5, "op": "listar_plcs", "args": {}}`
Respuesta: `{"id": 5, "ok": true, "data": {"plcs": [{"nombre": "PLC_1", "grupo": null, "ruta": []}, {"nombre": "PLC_2", "grupo": "GrupoPrueba", "ruta": ["GrupoPrueba"]}]}}`
Cada PLC lleva su posición en los grupos de dispositivos de hardware:
`grupo` es el grupo padre directo (`null` si no hay) y `ruta` los nombres
de los grupos desde la raíz hasta el grupo padre (lista vacía si no hay).
Ruta real del worker: `Project.Devices` (Core.cs:197) + `Project.DeviceGroups`
recursivo (Core.cs:196; Hardware.cs:69, 99-109). El nombre del grupo se lee
vía `GetAttribute("Name")` (Core.cs:89) porque el stub no lo declara: a
confirmar en Windows (NO_VERIFICADO.md). El worker REAL exige además proyecto
accesible: sin proyecto responde `proyecto_no_disponible` (no
`no_conectado`); el fake solo exige conexión (diferencia documentada a
propósito, no igualada).

### 6. `listar_bloques` — args: `plc` (cadena)

Petición: `{"id": 6, "op": "listar_bloques", "args": {"plc": "PLC_1"}}`
Respuesta: `{"id": 6, "ok": true, "data": {"bloques": [{"nombre": "OB1", "numero": 1, "lenguaje": "KOP"}, {"nombre": "FB1", "numero": 1, "lenguaje": "SCL"}]}}`
Errores: `plc_no_encontrado`. Ruta real del worker: `PlcSoftware.BlockGroup`
→ `Blocks` + recursión en `Groups` (verificada contra los stubs de referencia).
Los PLC se buscan en `Devices` + `DeviceGroups` recursivo (ver sección 5).

### 7. `listar_bibliotecas` — sin args (requiere conexión)

Petición: `{"id": 7, "op": "listar_bibliotecas", "args": {}}`
Respuesta: `{"id": 7, "ok": true, "data": {"bibliotecas": [{"nombre": "LibreriaGlobal", "tipo": "global"}, {"nombre": "PruebaCopiado", "tipo": "proyecto"}]}}`
El worker real mezcla las globales (`TiaPortal.GlobalLibraries`, `tipo:
"global"`) y la biblioteca del proyecto (`Project.ProjectLibrary`, `tipo:
"proyecto"`; su nombre sale de `GetAttribute("Name")` porque el stub no
declara `Name`: a confirmar en Windows). El worker REAL exige proyecto
accesible (sin él, `proyecto_no_disponible`); el fake solo exige conexión
(misma diferencia documentada que en `listar_plcs`).

### 8. `exportar_bloque` — args: `plc`, `bloque`, `carpeta`

Petición: `{"id": 8, "op": "exportar_bloque", "args": {"plc": "PLC_1", "bloque": "FB1", "carpeta": "C:\\Temp\\exports"}}`
Respuesta: `{"id": 8, "ok": true, "data": {"ruta": "C:\\Temp\\exports\\PLC_1_FB1.xml", "bytes": 210}}`
El worker real crea la carpeta si falta y exporta con
`PlcBlock.Export(FileInfo, ExportOptions.None)`; `bytes` es el tamaño del
fichero exportado. Errores: `plc_no_encontrado`, `bloque_no_encontrado`,
`parametros_invalidos` (`carpeta` vacía o destino ya existente: NO
sobrescribe en silencio). Es una operación de lectura/export que no muta el
proyecto: NO exige `--permitir-escritura` (decisión tomada).

### 9. `dormir` — args: `segundos` (número entre 0 y 3600)

Petición: `{"id": 9, "op": "dormir", "args": {"segundos": 0.05}}`
Respuesta: `{"id": 9, "ok": true, "data": {"durmio": 0.05}}`
No toca TIA. Sirve para probar el tiempo máximo del cliente. Fuera del
rango 0..3600: error `parametros_invalidos` (el cast a `int` de milisegundos
desbordaría con valores mayores).

### 10. `transaccion_iniciar` — args: `texto` (cadena) (requiere escritura + conexión)

Petición: `{"id": 10, "op": "transaccion_iniciar", "args": {"texto": "cambio de prueba"}}`
Respuesta: `{"id": 10, "ok": true, "data": {"texto": "cambio de prueba"}}`
Errores: `escritura_no_permitida`, `transaccion_ya_activa`, `no_conectado`,
`error_interno` (si `ExclusiveAccess.Transaction` lanza, el acceso exclusivo
se libera para no filtrar la sesión).

### 11. `cambiar_propiedad` — args: `plc`, `bloque`, `propiedad`, `valor` (requiere escritura + transacción activa)

Petición: `{"id": 11, "op": "cambiar_propiedad", "args": {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor": "FB1_nuevo"}}`
Respuesta: `{"id": 11, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor_anterior": "FB1", "valor": "FB1_nuevo"}}`
Las propiedades escribibles están en whitelist, alineadas con la referencia
zc-automation-suite: `Name` (cadena no vacía; se usa strippeada) y `Number`
(entero NO negativo, incluido 0; `PROPIEDADES_EDITABLES = {"Name", "Number"}`,
`backend/zc_suite/tia_ops/bloques.py:58`; negativos rechazados por
`validar_numero`, `bloques.py:201-234`, regla en `:221`). Cualquier otra
propiedad (p. ej. las offline `Title`, `Comment`, `Author`, `Version`, ruta
del simulador SD en `simatic/sd/propiedades.py:46`) responde
`parametros_invalidos`. La validación del valor va ANTES de tocar TIA.
El worker real escribe con `IEngineeringObject.SetAttribute` (tipo NATIVO:
string/int) y RELEE con `GetAttribute` (las propiedades CLR de `PlcBlock`
son get-only): si el valor releído no cambió responde `fallo_silencioso`
(comparación tolerante normalizada a string, como zc:
`str(actual).strip() != str(valor).strip()`, `bloques.py:308`); si la
escritura lanza, libera la transacción con rollback y responde
`error_interno` con el mensaje real. Errores: `escritura_no_permitida`,
`transaccion_no_activa`, `parametros_invalidos`, `plc_no_encontrado`,
`bloque_no_encontrado`, `fallo_silencioso`, `error_interno`.

### 12. `transaccion_confirmar` — sin args (requiere escritura + transacción activa)

Petición: `{"id": 12, "op": "transaccion_confirmar", "args": {}}`
Respuesta: `{"id": 12, "ok": true, "data": {"confirmada": true, "texto": "cambio de prueba"}}`
El worker real llama `CommitOnDispose()` y libera `ExclusiveAccess`. Si
`CanCommit=false`: error `transaccion_no_confirmable` con rollback.

### 13. `transaccion_revertir` — sin args (requiere escritura)

Petición: `{"id": 13, "op": "transaccion_revertir", "args": {}}`
Respuesta: `{"id": 13, "ok": true, "data": {"revertida": true, "texto": "cambio de prueba"}}`
Rollback = liberar la transacción SIN `CommitOnDispose()`. Sin transacción
activa: error `transaccion_no_activa` (caso cubierto por C13).

### 14. `crear_proyecto` — args: `carpeta`, `nombre` (requiere escritura + `--permitir-crear`)

Petición: `{"id": 14, "op": "crear_proyecto", "args": {"carpeta": "C:\\Proyectos\\Pruebas", "nombre": "ProyectoContrato"}}`
Respuesta: `{"id": 14, "ok": true, "data": {"nombre": "ProyectoContrato", "ruta": "C:\\Proyectos\\Pruebas\\ProyectoContrato"}}`
Solo crea dentro de la carpeta indicada. Errores: `escritura_no_permitida`,
`crear_proyecto_no_permitido`, `parametros_invalidos` (`carpeta` vacía,
nombre con separadores, fuera de la carpeta, o transacción activa:
crear/abrir/cerrar proyectos dentro de una transacción está prohibido por
las referencias, SKILL.md:236-239).

### 15. `listar_atributos` — args: `plc`, `bloque` (requiere conexión)

Petición: `{"id": 15, "op": "listar_atributos", "args": {"plc": "PLC_1", "bloque": "FB1"}}`
Respuesta: `{"id": 15, "ok": true, "data": {"atributos": [{"nombre": "Name", "acceso": "lectura_y_escritura"}, {"nombre": "Title", "acceso": "solo_lectura"}]}}`
Errores: `plc_no_encontrado`, `bloque_no_encontrado`. Ruta real del worker:
`IEngineeringObject.GetAttributeInfos()` (Core.cs:91) →
`EngineeringAttributeInfo.Name` (Core.cs:31) + `.AccessMode` (Core.cs:32).
El string `acceso` es un mapeo PROPIO del demo del enum del stub
`EngineeringAttributeAccessMode` (None=0, Read=1, Write=2, ReadWrite=3,
Core.cs:22-27): `ninguno`, `solo_lectura`, `solo_escritura`,
`lectura_y_escritura`; un valor fuera de esos cuatro se informa como
número. El fake devuelve nombres estilo Openness (Name, Number, Title,
Comment, Author, Version) con sus modos de acceso. Los nombres de atributo
REALES se verán en Windows (NO_VERIFICADO.md); el ejemplo muestra la forma
esperada.

## Casos de contrato (C1..C15)

Los reutilizan `python/tests/test_contrato.py` (automático contra el worker
falso) y las pruebas manuales de Windows (`docs/PRUEBAS_WINDOWS.md`, punto 10
y checklist general). Preconditions: "conectado" = enviar antes `conectar`
con un pid válido; "transaccion" = además `transaccion_iniciar`.

| # | op | args | precondition | respuesta esperada |
|---|---|---|---|---|
| C1 | `ping` | `{}` | — | ok; claves `version`, `entorno`, `resolvedor`, `pid`, `ruta_instalacion_tia` |
| C2 | `portales` | `{}` | — | ok; clave `procesos` (lista con `pid`, `proyecto`, `modo`) |
| C3 | `conectar` | `{"pid": 4321}` | — | ok; claves `pid`, `proyecto`, `modo` |
| C4 | `proyecto_info` | `{}` | conectado | ok; claves `nombre`, `ruta` |
| C5 | `listar_plcs` | `{}` | conectado | ok; clave `plcs`; cada PLC con `nombre`, `grupo` y `ruta` |
| C6 | `listar_bloques` | `{"plc": "PLC_1"}` | conectado | ok; clave `bloques` |
| C7 | `listar_bibliotecas` | `{}` | conectado | ok; clave `bibliotecas` (objetos con `nombre` y `tipo` global/proyecto) |
| C8 | `exportar_bloque` | `{"plc": "PLC_1", "bloque": "FB1", "carpeta": <tmp>}` | conectado | ok; claves `ruta`, `bytes`; fichero existe |
| C9 | `dormir` | `{"segundos": 0.05}` | — | ok; clave `durmio` |
| C10 | `transaccion_iniciar` | `{"texto": "contrato"}` | conectado | ok; clave `texto` |
| C11 | `cambiar_propiedad` | `{"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor": "FB1_nuevo"}` | transaccion | ok; claves `plc`, `bloque`, `propiedad`, `valor_anterior`, `valor` (Name/Number verificadas en zc; comportamiento real **a confirmar en Windows**) |
| C12 | `transaccion_confirmar` | `{}` | transaccion | ok; claves `confirmada`, `texto` |
| C13 | `transaccion_revertir` | `{}` | sin transacción | error `transaccion_no_activa` |
| C14 | `crear_proyecto` | `{"carpeta": <tmp>, "nombre": "ProyectoContrato"}` | — | ok; claves `nombre`, `ruta`; carpeta creada |
| C15 | `listar_atributos` | `{"plc": "PLC_1", "bloque": "FB1"}` | conectado | ok; clave `atributos`; cada atributo con `nombre` y `acceso` |

Nota: en el worker real, C13 con transacción activa revertiría (caso positivo
cubierto por la suite Python y por PRUEBAS_WINDOWS punto 5).