# SESSION

## 1) Objetivo actual

Demo desechable (`tia-worker-demo`): app Python con TUI que delega todo lo
de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21) por
stdin/stdout con una línea JSON por mensaje. Experimento para medir
viabilidad; NO producto. Esta máquina es Linux: sin TIA Portal, sin Windows.
Desde el commit `19dcc16` el worker COMPILA en Linux contra los stubs de
referencia (SDK .NET 10 + stubs V21); se EJECUTA sólo en Windows.

## 2) Cambios realizados

- Commits `1ebc06c`..`42cec2d`: estructura inicial, protocolo/cliente/worker
  falso Python, worker C#, docs, scripts y TUI (ver git log).
- Ronda de fixes de la auditoría (`12af33c`..`802199f`, 2026-12-24):
  namespaces y rutas reales de PLCs/bloques/bibliotecas verificadas contra
  stubs, SetAttribute/GetAttribute + rollback, ciclo de vida de portal,
  validaciones y contrato de tipos de error atado a `worker/Protocolo.cs`.
- Ronda de los 8 puntos (base `be38709`, 2026-12-24):
  - `19dcc16` build(worker): csproj estilo SDK + stubs binarios V21 en
    `worker/ref/` (HintPath; NOTICE.md con atribución MIT),
    `Microsoft.NETFramework.ReferenceAssemblies` 1.0.3, `global.json`
    (10.0.400, rollForward latestFeature), portal headless por reflexión.
    Compila en Linux: `dotnet build worker -c Release` 0 errores.
  - `e195a66` refactor(protocolo): JSON a Newtonsoft.Json 13.0.3 fijado
    (camelCase + ignorar nulos; DESVÍA del System.Text.Json de referencia).
  - `3a0d640` fix(resolvedor): `AssemblyResolve` como primera instrucción de
    `Main`; código Openness movido a `EjecutarBucle` [NoInlining].
  - `5cb7dd4` feat(operaciones): `listar_plcs` recorre `Project.DeviceGroups`
    recursivo con `grupo` y `ruta` por PLC (DeviceUserGroup.Groups /
    DeviceGroup.Devices; nombre vía GetAttribute("Name")).
  - `a4323f4` feat(operaciones): operación 15 `listar_atributos`
    (GetAttributeInfos + mapeo propio de AccessMode).
  - `9be8a6b` fix(operaciones): `cambiar_propiedad` sólo Name/Number con
    validación por atributo ANTES de tocar TIA (whitelist zc bloques.py:58;
    reglas validar_nombre/validar_numero; tipo NATIVO a SetAttribute).
  - (este commit) docs: NO_VERIFICADO.md reescrito (compila, no funciona),
    PRUEBAS_WINDOWS punto 0 → compilar contra la API real en Windows,
    rutas `bin\Release\net48\` en docs/scripts, README actualizado,
    SESSION.md y CHANGELOG.md.

## 3) Decisiones técnicas

- Fuentes de API: `/root/proyectos/_informes/01_patrones_openness.md` y los
  stubs de referencia `/root/proyectos/_referencias/tia-portal-mcp/
  reference-stubs/` (copiados a `worker/ref/`, DLLs 21.0.0.0). Cada literal
  C# cita `reference-stubs/<fichero>:<línea>`; atribución MIT en NOTICE.md.
- Compilación en Linux = stubs por HintPath + ReferenceAssemblies 1.0.3;
  los `PackageReference` de Siemens se QUITARON (CS0433 con las referencias);
  el modo `--resolver=siemens` exige re-añadirlos en Windows.
- Miembros ausentes en stubs (`TiaPortalMode.WithoutUserInterface`, ctor
  `TiaPortal(TiaPortalMode)`) → reflexión + `api_no_verificada` si faltan en
  el ensamblado real. NO_VERIFICADO.md es la lista honesta.
- `cambiar_propiedad`: whitelist Name/Number (zc), validación previa,
  SetAttribute recibe el tipo NATIVO (string/int); `Title`/`Comment`/
  `Author`/`Version` son ruta offline del simulador SD, fuera del demo.
- Escritura de atributos vía IEngineeringObject.SetAttribute/GetAttribute
  (Blocks.cs:77-78), no vía propiedades CLR (get-only, Blocks.cs:64-73).
- Ciclo de vida: LiberarPortal() SEPARADO de LiberarTodo(); conectar libera
  el portal anterior. Cliente: reader thread por arranche con cola propia.
- Escritura segura: `transaccion_iniciar` + `transaccion_revertir`
  (rollback, sin cambio persistente).

## 4) Pendientes / siguiente paso inmediato

- En Windows con TIA V21: PRUEBAS_WINDOWS.md punto 0 (compilar contra la API
  real con `-p:UseTiaPortalReferenceStubs=false -p:TiaPortalV21Dir=...`;
  re-añadir los PackageReference Siemens para probar `--resolver=siemens`) y
  resto del checklist; rellenar docs/RESULTADOS.md.
- Verificar en Windows: rollback real tras SetAttribute fallido; `ping`/
  `portales` con ambos resolvedores; `Projects.Open` sobre proyecto ya
  abierto; comportamiento real de `SetAttribute("Name"/"Number")` y de
  `GetAttributeInfos` (C11/C15).
- Validar arranque del exe en Windows (`Exec format error` en Linux: no hay
  mono; el exe es net48).
- Inicializar el cerebro del proyecto: no existe `.operator/` (ejecutar
  `/operator:project-init`).