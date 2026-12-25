# Pruebas en Windows con TIA Portal V21

Checklist para ejecutar en una máquina Windows CON TIA Portal V21 instalado.
Nada de esto se ejecutó en el entorno Linux de desarrollo: ver
`docs/NO_VERIFICADO.md`. Anota cada medida en `docs/RESULTADOS.md`.

Preparación común:

```powershell
cd C:\ruta\a\tia-worker-demo
# Preparar los ejecutables SIN instalar el SDK de .NET (ver punto 0):
.\scripts\preparar_windows.ps1
# (requiere python + PyInstaller: python -m pip install pyinstaller)
# Alternativa con SDK de .NET (msbuild/dotnet): .\scripts\build_windows.ps1
#   (ver sección 0-alt).
# Proyecto de PRUEBA COPIADO (nunca producción):
# copia un proyecto .ap21 a C:\Proyectos\PruebaCopiado y ábrelo con TIA.
```

Aviso: todas las escrituras son solo para un PROYECTO DE PRUEBA COPIADO.

## 0. Preparar los ejecutables (sin SDK de .NET)

Comando único para una máquina Windows donde SOLO se puede instalar Python
(NO msbuild, NO dotnet, NO Visual Studio):

```powershell
.\scripts\preparar_windows.ps1
```

Qué hace y dónde deja el resultado (`dist\demo\`, todo junto):

1. `demo.exe` + `fake_worker.exe`: PyInstaller (la TUI congelada busca
   `fake_worker.exe` junto a su ejecutable; por eso van en la misma carpeta).
2. `TiaWorker.exe`: el worker C# net48 compilado con Roslyn directamente
   (`csc`), SIN el SDK de .NET. El compilador (`worker/tools/roslyn_net472/`,
   Microsoft.Net.Compilers.Toolset 5.13.0, MIT) y las reference assemblies de
   net48 (`worker/tools/ref_net48/`) van versionados en el repo: no se
   instala nada. Por defecto compila contra la API REAL de TIA (detección por
   registro `INSTALLPATH` + rutas V21/V21.1); en una máquina SIN TIA usa
   `-ContraReferencias` (compila contra `worker/ref/`: Sirve para probar la
   TUI y el protocolo, NO para operar un TIA real — vía c del README).
3. Copia `TiaWorker.exe` + sus DLLs de runtime (Newtonsoft.Json +
   `Siemens.Collaboration.Net.*` y dependencias) a `dist\demo\` y verifica que
   NO haya DLLs de la API de Openness (`Siemens.Engineering.*`) en dist.

Al final imprime la RUTA EXACTA de `TiaWorker.exe`:

```powershell
.\dist\demo\demo.exe --fake
.\dist\demo\demo.exe --worker "C:\ruta\a\tia-worker-demo\dist\demo\TiaWorker.exe" --resolver=propio
# o desde el repo, con python instalado:
cd python
python -m demo_app.tui --worker "..\dist\demo\TiaWorker.exe" --resolver=propio
```

Los scripts (`preparar_windows.ps1`, `compilar_sin_sdk.ps1`,
`compilar_tui_windows.ps1`) NO se han ejecutado en Windows (entorno de
desarrollo Linux); la línea de compilación con `csc` sí se verificó en Linux
(salida literal en NO_VERIFICADO.md).

## 0-alt. Compilar con SDK de .NET (alternativa: msbuild/dotnet)

### Compilar SIN TIA (para probar la TUI y el protocolo)

El worker compila SIN TIA Portal instalado contra las referencias de
`worker/ref/` (DLLs de compilación de la API Openness V21 21.0.0.0, MIT de
tia-portal-mcp; NOTICE.md): el csproj detecta que no hay TIA
(`UseTiaPortalReferenceStubs=true`) y el paquete NuGet
`Siemens.Collaboration.Net.TiaPortal.Packages.Openness` —ÚNICA vía de
referencias; el csproj NO añade `<Reference>` manuales— referencia el mismo
directorio vía `SiemensEngineeringDirectory` (prioridad sobre registro y
`TiaPortalLocation` en su `.targets`, copiado a `worker/ref/nuget/`).
Comando y salida literal del build en Linux: NO_VERIFICADO.md.

```powershell
dotnet build worker -c Release
# La línea del paquete confirma el origen de las referencias:
# "Resolve Siemens.Engineering assemblies for TIA Portal V21.0 from ...\worker\ref"
```

Sirve para probar la TUI y el protocolo (worker falso con `--fake`, o el
worker compilado en una máquina SIN TIA, que no podrá abrir ningún portal).
NO es operable contra un TIA real de forma fiable: la identidad de ensamblado
fuerte de las referencias no está verificada contra las DLLs reales de
Siemens (NO_VERIFICADO.md, vía c del README).

### Compilar contra TIA real (máquina con TIA Portal V21 instalado)

Compilar contra las referencias sólo prueba sintaxis, namespaces y firmas: en
Windows CON TIA Portal V21 instalado, compila contra la API REAL para
garantizar que las firmas coinciden con la DLL que se cargará:

```powershell
dotnet build worker -c Release -p:UseTiaPortalReferenceStubs=false `
  -p:TiaPortalV21Dir="C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48"
```

`TiaPortalV21Dir` tiene VALOR POR DEFECTO en el csproj (ruta V21 estándar +
fallback V21.1; mismo esquema que `Directory.Build.props:3-7` de
tia-portal-mcp): en Windows con TIA V21 instalado en la ruta por defecto, un
`dotnet build worker -c Release` SIN `-p:` ya detecta las DLLs (`Exists`) y
compila contra la API REAL. En Linux esa ruta no existe: se siguen usando las
referencias de `worker/ref/`. El comando explícito de arriba sigue siendo
válido para instalaciones no estándar. Si las DLLs no están en el directorio
declarado, el target `ValidateTiaOpennessReferences` FALLA el build con
mensaje claro (sin ese target, el comodín `*.dll` del paquete no añadiría
ninguna referencia y el error sería un CS0246 críptico). La salida es
`worker\bin\Release\net48\` (layout estilo SDK; NO
`bin\Release\` a secas).

Cosas que pueden diferir del espejo compile-only — anotarlas en
RESULTADOS.md, tabla "Compilación y resolvedores":

- **CS0246/CS0117 si la API real difiere de los stubs**: namespaces y
  firmas se citaron de `reference-stubs/`. Los miembros más frágiles NO se
  citan en compilación sino que se resuelven por reflexión en tiempo de
  ejecución (`EscrituraOperaciones.CrearPortalHeadless`:
  `TiaPortalMode.WithoutUserInterface` + constructor `TiaPortal(TiaPortalMode)`;
  el stub los omite, Core.cs:229 y 248-251): si faltan en la DLL real,
  `crear_proyecto` responde `api_no_verificada` (NO_VERIFICADO.md).
- **Paquetes de Siemens ya en el csproj** (versión fijada):
  `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347 y
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256.
  En Linux restauran y el build está verde: Packages.Openness es la ÚNICA
  vía de referencias (`SiemensEngineeringDirectory` = `worker/ref/`) y
  `dotnet build -v:diag` NO emite ningún "Encountered conflict" entre
  referencias duplicadas.
  En Windows comprobar: restore de ambos paquetes, que el build sigue verde
  en AMBOS orígenes (referencias y API real) y que el output contiene las
  DLLs del resolvedor `Siemens.Collaboration.Net.*` (esperadas: son
  dependencias de runtime de `--resolver=siemens`) y NINGUNA
  `Siemens.Engineering.*` (Copy Local=false).
- **Arranque del exe**: `TiaWorker.exe.config` lo auto-genera el SDK con SOLO
  `<startup>` (VERIFICADO en el build de Linux: no hay `<assemblyBinding>`;
  Newtonsoft.Json 13.0.3 es versión única 13.0.0.0, copia local y sin
  dependencias para net45: NO hacen falta binding redirects; si al compilar
  en Windows apareciera alguno — p. ej. por las dependencias transitivas del
  resolvedor (`Siemens.Collaboration.Net.*`, `System.DirectoryServices`,
  `System.Management`)— anótalo en RESULTADOS.md como observación).
  El arranque real se verifica en el punto 1 (`ping`/`portales`).

- Apuntar en RESULTADOS.md: tabla "Compilación y resolvedores" (columna
  Notas: errores encontrados y correcciones aplicadas).

## 1. Compilar con cada resolvedor y verificar carga de Siemens.Engineering.Base

- Qué hacer: compila el worker con `--resolver=propio` y con
  `--resolver=siemens`; ejecuta `ping` y `portales` con cada variante.
- Comando:

```powershell
# contra la API real de TIA (ver punto 0):
dotnet build worker -c Release -p:UseTiaPortalReferenceStubs=false `
  -p:TiaPortalV21Dir="C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48"
# modo propio (por defecto):
echo '{"id":1,"op":"ping","args":{}}' | worker\bin\Release\net48\TiaWorker.exe --resolver=propio
echo '{"id":2,"op":"portales","args":{}}' | worker\bin\Release\net48\TiaWorker.exe --resolver=propio
echo '{"id":1,"op":"ping","args":{}}' | worker\bin\Release\net48\TiaWorker.exe --resolver=siemens
```

- Resultado esperado: en modo `propio`, `ping` responde y `portales` lista los
  procesos TIA abiertos (demuestra que `Siemens.Engineering.Base` cargó vía
  AssemblyResolve). En modo `siemens`, el worker llama a
  `Api.Global.Openness().Initialize()` (API real del paquete NuGet, literal
  del README oficial copiado a `worker/ref/nuget/`) y por stderr debe salir
  "TIA worker: resolvedor Siemens configurado vía Api.Global.Openness()
  .Initialize()"; `ping` responde y `portales` lista los procesos TIA (la
  carga de `Siemens.Engineering.Base` la hace el resolvedor del paquete desde
  registro/procesos/`TiaPortalLocation`). Si `Initialize()` lanza, degrada con
  `resolvedor_no_disponible` (motivo en stderr): anotar el mensaje literal.
  ESTADO PREVIO: esta API nunca se ejecutó (no hay Windows ni TIA
  en el entorno de desarrollo); el punto 1 ES la primera verificación real.
- Apuntar en RESULTADOS.md: tabla "Compilación y resolvedores".

## 2. Diálogo de acceso de Openness

- Qué hacer: cuenta cuántas veces aparece el diálogo de confirmación de
  acceso de Openness ("TIA Portal Openness access") durante una sesión
  completa: arranque, conectar, listar, exportar, transacción con confirmación.
- Comando: mismo flujo que el punto 3 con TIA abierto con proyecto de prueba.
- Resultado esperado: anotar el número exacto de diálogos (0, 1 o por
  operación). Siemens puede pedir consentimiento la primera vez por
  proceso/proyecto.
- Apuntar en RESULTADOS.md: tabla "Diálogos de acceso".

## 3. Tiempos de arranque, conectar y operaciones

- Qué hacer: mide con la TUI (muestra el tiempo de cada acción) o con
  cronómetro: primera petición `ping` (arranque del worker), `conectar`,
  `listar_plcs`, `listar_bloques`, `exportar_bloque`.
- Comando:

```powershell
cd python
python -m demo_app.tui --worker ..\worker\bin\Release\net48\TiaWorker.exe
# opciones: 2 (ver estado), 1 (conectar), 3 (listar PLC), 4 (listar bloques), 5 (listar atributos), 6 (exportar)
```

- Resultado esperado: valores en ms/segundos anotados; el worker arranca en
  < 5 s sin TIA y < 30 s con TIA (orientativo; anotar lo real).
- Apuntar en RESULTADOS.md: tabla "Tiempos".

## 4. Prueba del tiempo máximo (timeout del cliente)

- Qué hacer: en la TUI, opción "prueba de tiempo máximo" (dormir más que el
  límite). El cliente debe devolver error `timeout`, matar y relanzar el
  worker, y la siguiente petición debe funcionar.
- Comando: opción 7 de la TUI (o `python -m demo_app.tui --worker ... --timeout 2`
  y opción de dormir 10 s).
- Resultado esperado: respuesta `{"ok": false, "error": {"tipo": "timeout", ...}}`
  y worker relanzado (nuevo pid en el `ping` siguiente).
- Apuntar en RESULTADOS.md: tabla "Timeout".

## 5. Transacción: confirmar, revertir y matar Python a mitad

- Qué hacer: tres ejecuciones con el worker real y `--permitir-escritura`:
  a) iniciar + cambiar_propiedad + confirmar → el cambio persiste en TIA;
  b) iniciar + cambiar_propiedad + revertir → el cambio NO persiste;
  c) iniciar + cambiar_propiedad + MATAR el proceso de Python (Cerrar la TUI
  o Task Manager) → al reconectar, el cambio no debe haberse aplicado
  (rollback por fin de stdin / pérdida de sesión Openness).
- Comando: opción 7 de la TUI (flujo de transacción) + `taskkill /IM python.exe`
  en el caso c).
- Resultado esperado: a) cambio visible en TIA tras confirmar; b) cambio
  revertido; c) sin cambio tras matar Python (anotar si TIA dejó el proyecto
  bloqueado o exigió recuperación).
- Apuntar en RESULTADOS.md: tabla "Transacciones".

## 6. cambiar_propiedad con releer y fallo silencioso

- Qué hacer: prueba las dos propiedades escribibles de la whitelist
  (`Name` y `Number`, verificadas en zc: `PROPIEDADES_EDITABLES`,
  `backend/zc_suite/tia_ops/bloques.py:58`) y una no escribible (p. ej.
  `Title`).
- Comando: opción 7 de la TUI; probar `propiedad=Name valor=FB1_nuevo`,
  `propiedad=Number valor=2` y `propiedad=Title valor=x`.
- Resultado esperado: las escribibles devuelven OK con `valor_anterior` y
  `valor`; la no escribible devuelve `parametros_invalidos` (whitelist del
  demo). En el worker real, si TIA acepta la escritura pero el valor no
  cambia, el releer detecta `fallo_silencioso`; si `SetAttribute` lanza,
  `error_interno` con rollback. Anotar qué propiedades resultaron escribibles
  de verdad y con qué tipo (`SetAttribute` recibe el tipo NATIVO string/int;
  el SDK de zc pasa `str(valor)` en su propia frontera, ver NO_VERIFICADO.md).
- Apuntar en RESULTADOS.md: tabla "cambiar_propiedad".

## 7. Coexistencia con la rueda siemens_tia_scripting

- Qué hacer: con `siemens_tia_scripting` instalado (rueda externa, NO en este
  repo), lanza la prueba de coexistencia: ambos conectados al mismo TIA a la
  vez (lecturas y una escritura).
- Comando:

```powershell
python scripts\coexistencia.py --worker worker\bin\Release\net48\TiaWorker.exe
```

- Resultado esperado: el script degrada con mensaje claro si la rueda no está
  instalada; si está, reporta qué operación ganó el acceso exclusivo, cuántos
  diálogos aparecieron y si alguna de las dos falló con excepción recuperable.
- Apuntar en RESULTADOS.md: tabla "Coexistencia".

## 8. Empaquetado PyInstaller portable

- Qué hacer: ejecuta el script de empaquetado en Windows y prueba la carpeta
  portable en una máquina sin Python instalado (opcional). El script
  compila POR DEFECTO contra las referencias de `worker/ref/` (SIN TIA
  instalado; avisa explícitamente de que NO es operable contra un TIA real).
  Con `-ContraTiaReal` REQUIERE TIA Portal V21/V21.1 (lo detecta por el
  registro `INSTALLPATH` y las rutas por defecto) y compila el worker contra
  la API REAL de Openness (`UseTiaPortalReferenceStubs=false`); falla con
  mensaje claro si TIA no está.
- Comando:

```powershell
.\scripts\build_windows.ps1
.\scripts\build_windows.ps1 -ContraTiaReal
# genera dist\demo\ con demo.exe + worker\TiaWorker.exe
```

- Resultado esperado: `dist\demo\demo.exe` arranca la TUI con `--fake` y con
  el worker real (este último sólo con `-ContraTiaReal` o TIA instalado); el
  script falla con mensaje claro si PyInstaller no está instalado o, con
  `-ContraTiaReal`, si no encuentra TIA Portal V21/V21.1. Comprueba además la
  codificación de la salida del script (acentos correctos, no "encontrÃ³"):
  el fichero es UTF-8 con BOM y fija `[Console]::OutputEncoding` a UTF-8.
- Apuntar en RESULTADOS.md: tabla "Empaquetado".

## 9. Tamaño de la carpeta y DLLs de Siemens

- Qué hacer: mide el tamaño de `dist\demo` y verifica que NO contiene DLLs de
  la API de Openness (`Siemens.Engineering.*.dll`): Copy Local=false y
  `SiemensEngineeringCopyLocal=false` deben impedirlo. Las DLLs del
  resolvedor (`Siemens.Collaboration.Net.*.dll`) SÍ se esperan: son
  dependencias de runtime de `--resolver=siemens`.
- Comando:

```powershell
Get-ChildItem dist\demo -Recurse | Measure-Object -Property Length -Sum
Get-ChildItem dist\demo -Recurse -Filter "Siemens.Engineering.*"
```

- Resultado esperado: tamaño total anotado; segunda búsqueda SIN resultados
  (si aparecen DLLs de la API de Openness, el empaquetado filtró algo:
  ancarlo). Las `Siemens.Collaboration.Net.*` presentes son lo esperado.
- Apuntar en RESULTADOS.md: tabla "Tamaños".

## 10. Errores legibles: proyecto de otra versión y TIA cerrado

- Qué hacer: a) intenta conectar con TIA Portal cerrado (no hay procesos);
  b) con un proyecto guardado con otra versión de TIA (p. ej. V17), intenta
  abrirlo/listarlo; c) lanza el worker sin `--permitir-escritura` e intenta
  una escritura.
- Comando: TUI con opciones 1/3/6, o peticiones directas por stdin.
- Resultado esperado: errores JSON legibles: `pid_no_encontrado` (TIA
  cerrado), `escritura_no_permitida` sin flag, y error claro si el proyecto
  es de otra versión de TIA (anotar el mensaje literal de Openness o la
  excepción recuperable). OJO: si la DLL de Openness cargada por el
  resolvedor propio no coincide de versión con la esperada, el worker YA NO
  muere: registra la discrepancia en stderr y las operaciones Openness
  responden `resolvedor_no_disponible` (degradación documentada en
  NO_VERIFICADO.md; antes se lanzaba el literal "TIA Portal Openness version
  does not match" de SKILL.md:81-82 y el proceso moría sin responder).
  Ningún crash del worker ni hang del cliente.
- Apuntar en RESULTADOS.md: tabla "Errores".

## Casos de contrato

Ejecuta los casos C1..C15 de `docs/PROTOCOLO.md` contra el worker real con un
proyecto de prueba copiado (los de escritura con `--permitir-escritura
--permitir-crear`). Anota desviaciones en RESULTADOS.md: tabla "Contrato".