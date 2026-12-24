# SESSION

## 1) Objetivo actual

Demo desechable (`tia-worker-demo`): app Python con TUI que delega todo lo
de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21) por
stdin/stdout con una línea JSON por mensaje. Experimento para medir
viabilidad; NO producto. Esta máquina es Linux: sin TIA Portal, sin Windows.
El worker COMPILA en Linux contra los stubs de referencia (SDK .NET 10 +
stubs V21); se EJECUTA sólo en Windows.

Estado: repo PUBLICADO en GitHub (https://github.com/Aketzabarragues/tia-worker-demo.git,
rama `main`, publicación inicial `ee695aa`); CHANGELOG con la versión 0.1.0.
Cerebro Operator inicializado: `.operator-shared/` (publicado: instrucciones,
catálogo, índice) y `.operator/` (privado, gitignoreado): índice completo +
6 specs (protocolo, escritura protegida, compilar vs funcionar, frontera
stub↔API real, resolvedor Siemens, paquetes NuGet).

## 2) Cambios realizados

- Commits `1ebc06c`..`42cec2d`: estructura inicial, protocolo/cliente/worker
  falso Python, worker C#, docs, scripts y TUI (ver git log).
- Ronda de fixes de la primera auditoría (`12af33c`..`802199f`, 2026-12-24):
  namespaces y rutas reales de PLCs/bloques/bibliotecas verificadas contra
  stubs, SetAttribute/GetAttribute + rollback, ciclo de vida de portal,
  validaciones y contrato de tipos de error atado a `worker/Protocolo.cs`.
- Ronda de los 8 puntos (`be38709`..`4d3d247`, 2026-12-24): csproj estilo
  SDK + stubs binarios V21 en `worker/ref/` (compila en Linux),
  Newtonsoft.Json 13.0.3, `AssemblyResolve` como primera instrucción de
  `Main` + `EjecutarBucle` [NoInlining], `listar_plcs` recursivo con
  `grupo`/`ruta`, operación 15 `listar_atributos`, `cambiar_propiedad` sólo
  Name/Number con validación previa.
- Ronda de la segunda auditoría (2026-12-24):
  - `0052ef9` build(worker): `TiaPortalV21Dir` CON valor por defecto (V21 +
    fallback V21.1, esquema de `Directory.Build.props:3-7` de tia-portal-
    mcp) + target `ValidateTiaOpennessReferences` (falla claro si faltan las
    DLLs). Antes: sin `-p:` el HintPath quedaba roto y en Windows se
    empaquetaba contra stubs SIN AVISAR. `build_windows.ps1` detecta TIA por
    registro `INSTALLPATH`/rutas por defecto, compila contra la API REAL y
    FALLA si TIA no está (nunca stubs en silencio).
  - `d48404a` fix(resolvedor): `Main` envuelve el bucle en try/catch (stderr
    + salida ≠ 0, SIN JSON en stdout); la comprobación de versión DEGRADA
    (stderr + `resolvedor_no_disponible`) en vez del `throw` de
    SKILL.md:81-82 que mataba el proceso antes de responder.
  - `6bd9360` fix(protocolo): fake alineado con el real — propiedad fuera de
    whitelist → `parametros_invalidos` (antes `fallo_silencioso`); nueva
    bandera `--simular-fallo-silencioso` para seguir demostrando la detección
    por releer; `listar_atributos` del fake con nombres estilo Openness;
    comentario de `Protocolo.cs` corregido (las claves de diccionario SÍ se
    renombran con camelCase; verificadas todas: minúsculas).
  - `dde7232` docs: eliminadas las afirmaciones FALSAS sobre binding
    redirects (`TiaWorker.exe.config` solo `<startup>`; Newtonsoft 13.0.3
    net45 sin dependencias) y sobre `TiaPortalV21Dir` opcional.
  - `b815f65` fix(operaciones): `Number` >= 0 (regla zc `validar_numero`,
    `bloques.py:201-234`) en real y fake; comparación del releer tolerante
    normalizada a string (precedente zc `bloques.py:308`); `crear_proyecto`
    con `carpeta` vacía → `parametros_invalidos`; citas Core.cs corregidas
    (Name :31, AccessMode :32).
  - Cierre: README, SESSION y CHANGELOG.
- Publicación inicial (2026-12-24): repo en GitHub
  (`Aketzabarragues/tia-worker-demo`, rama `main`, HEAD de publicación
  `ee695aa`); CHANGELOG promovido a la versión 0.1.0; README con el remoto
  y el cerebro del proyecto.
- Cerebro Operator inicializado (2026-12-24): `.operator-shared/` publicado
  (instrucciones, catálogo, índice) y `.operator/` privado (gitignoreado):
  índice completo y 6 specs en `specs/`; `.gitignore` ignora `.operator/`
  y NO ignora `.operator-shared/`.

## 3) Decisiones técnicas

- Fuentes de API: `/root/proyectos/_informes/01_patrones_openness.md` y los
  stubs de referencia `/root/proyectos/_referencias/tia-portal-mcp/
  reference-stubs/` (copiados a `worker/ref/`, DLLs 21.0.0.0). Cada literal
  C# cita `reference-stubs/<fichero>:<línea>`; atribución MIT en NOTICE.md.
- Compilación en Linux = stubs por HintPath + ReferenceAssemblies 1.0.3;
  los `PackageReference` de Siemens se QUITARON (CS0433 con las referencias);
  el modo `--resolver=siemens` exige re-añadirlos en Windows.
- `TiaPortalV21Dir` con default en el csproj (no en C#): la detección
  `Exists(...)` del propio MSBuild decide stubs vs API real; en Linux da
  false y el build no cambia. El empaquetado Windows NUNCA usa stubs:
  `build_windows.ps1` exige TIA detectado.
- Miembros ausentes en stubs (`TiaPortalMode.WithoutUserInterface`, ctor
  `TiaPortal(TiaPortalMode)`) → reflexión + `api_no_verificada` si faltan en
  el ensamblado real. NO_VERIFICADO.md es la lista honesta.
- Arranque tolerante: fallo fatal → stderr + código ≠ 0 sin JSON; versión
  Openness discordante → `resolvedor_no_disponible` tipado. Un worker muerto
  sin responder es imposible de distinguir de un crash para el cliente.
- `cambiar_propiedad`: whitelist Name/Number (zc), Number no negativo,
  validación previa, SetAttribute recibe el tipo NATIVO (string/int),
  comparación del releer tolerante a string (zc `bloques.py:308`). El fake
  reproduce el MISMO contrato de errores; el fallo silencioso se simula con
  `--simular-fallo-silencioso`.
- Escritura de atributos vía IEngineeringObject.SetAttribute/GetAttribute
  (Blocks.cs:77-78), no vía propiedades CLR (get-only, Blocks.cs:64-73).
- Ciclo de vida: LiberarPortal() SEPARADO de LiberarTodo(); conectar libera
  el portal anterior. Cliente: reader thread por arranche con cola propia.
- Escritura segura: `transaccion_iniciar` + `transaccion_revertir`
  (rollback, sin cambio persistente).

## 4) Pendientes / siguiente paso inmediato

- En Windows con TIA V21: PRUEBAS_WINDOWS.md punto 0 (compilar contra la API
  real; el default del csproj ya la detecta; re-añadir los PackageReference
  Siemens para probar `--resolver=siemens`) y resto del checklist; rellenar
  docs/RESULTADOS.md. `scripts/build_windows.ps1` NO se ejecutó aquí (Linux,
  sin pwsh para ni siquiera validar sintaxis).
- Verificar en Windows: rollback real tras SetAttribute fallido; `ping`/
  `portales` con ambos resolvedores; `Projects.Open` sobre proyecto ya
  abierto; comportamiento real de `SetAttribute("Name"/"Number")` y de
  `GetAttributeInfos` (C11/C15); la degradación por versión discordante.
- Validar arranque del exe en Windows (`Exec format error` en Linux: no hay
  mono; el exe es net48).