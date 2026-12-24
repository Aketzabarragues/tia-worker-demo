# SESSION

## 1) Objetivo actual

Demo desechable (`tia-worker-demo`): app Python con TUI que delega todo lo
de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21) por
stdin/stdout con una línea JSON por mensaje. Experimento para medir
viabilidad; NO producto. Esta máquina es Linux: sin TIA Portal, sin Windows,
sin `dotnet`.

## 2) Cambios realizados

- Commits `1ebc06c`..`42cec2d`: estructura inicial, protocolo/cliente/worker
  falso Python, 66 tests pytest, worker C#, docs, scripts y TUI (ver git log).
- Ronda de fixes de la auditoría (2026-12-24):
  - `12af33c` fix(worker): namespaces de PlcBlock/PlcSoftware (CS0246),
    rutas REALES de PLCs (Devices→DeviceItems→SoftwareContainer→PlcSoftware),
    bloques (BlockGroup→Blocks/Groups) y bibliotecas (GlobalLibraries +
    ProjectLibrary) verificadas contra stubs/probes; ExigirResolvedor en
    todas las ops Openness; borrados los helpers de reflexión.
  - `fa1aa6b` fix(worker): cambiar_propiedad escribe con SetAttribute y
    relee con GetAttribute (propiedades CLR get-only); si la escritura
    lanza, rollback de la transacción + error_interno con el mensaje real.
  - `3fcf1de` fix(worker): LiberarPortal() (fin de stdin, ProcessExit,
    CancelKeyPress y antes de reconectar); ExclusiveAccess liberado si
    Transaction lanza; crear_proyecto prohibido con transacción activa.
  - `9e9f236` fix(worker): dormir 0..3600 s; exportar_bloque con carpeta no
    vacía y sin sobrescritura; crear_proyecto normaliza separador final;
    Console.InputEncoding/OutputEncoding dentro de try/catch.
  - `802199f` fix(protocolo): exportar_bloque devuelve bytes; Python añade
    transaccion_no_confirmable/proyecto_no_disponible + TIPOS_ERROR_WORKER
    con test que LEE worker/Protocolo.cs y ata el contrato; fake_worker
    alineado; PROTOCOLO.md actualizado.
  - (este commit) docs: NO_VERIFICADO.md completado (compilación, doble
    referencing, binding redirects, orden de carga del resolvedor, nombres
    de atributo), PRUEBAS_WINDOWS.md punto 0 (primer msbuild), NOTICE.md
    (atribución MIT), SESSION.md y CHANGELOG.md.
- Verificación en Linux: pytest 69 tests pasando contra el worker falso;
  ruff limpio. El worker C# NO compilado (`dotnet: command not found`).

## 3) Decisiones técnicas

- Fuentes de API: `/root/proyectos/_informes/01_patrones_openness.md` y,
  sobre todo, los stubs de referencia
  `/root/proyectos/_referencias/tia-portal-mcp/reference-stubs/` (reflejo
  más fiable de la API V21 real). Cada literal C# cita
  `reference-stubs/<fichero>:<línea>` o `probes/<probe>/Program.cs:<línea>`;
  convención y atribución MIT en NOTICE.md (Łukasz Czarnacki, sin copiar
  bloques de código).
- Cero conjeturas de rutas: lo no verificable va a NO_VERIFICADO.md con
  motivo literal. Nombres de atributo escribibles de PlcBlock DESCONOCIDOS:
  C11 ("comentario") marcado "a confirmar en Windows".
- Escritura de atributos vía IEngineeringObject.SetAttribute/GetAttribute
  (Blocks.cs:77-78), no vía propiedades CLR (get-only, Blocks.cs:64-73).
- Ciclo de vida: LiberarPortal() SEPARADO de LiberarTodo() (confirmar/
  revertir no deben matar la sesión); conectar libera el portal anterior.
- Cliente: reader thread por arranche con cola propia (evita que el EOF del
  worker muerto contamine la cola del relanzado); timeout/muerte devuelven
  `Respuesta` de error tipada y relanzan el worker.
- Escritura segura de coexistencia/demo: `transaccion_iniciar` +
  `transaccion_revertir` (rollback, sin cambio persistente).
- La TUI lanza ambas variantes del worker con `--permitir-escritura
  --permitir-crear` para demostrar el flujo completo, con confirmación previa.

## 4) Pendientes / siguiente paso inmediato

- En Windows con TIA V21: punto 0 de PRUEBAS_WINDOWS.md (primer msbuild:
  CS0246 por using, CS0433 por doble referencing, binding redirects de
  System.Text.Json, TiaPortalMode.WithoutUserInterface) y resto del
  checklist; rellenar docs/RESULTADOS.md. El worker nunca se ha compilado.
- Validar versiones flotantes de los PackageReference (System.Text.Json 8.*,
  Siemens 21.*, 2.*) y el restore NuGet.
- Ajustar el modo `--resolver=siemens` cuando se conozca la API real del
  paquete Openness.Resolver.
- Confirmar en Windows: nombre de atributo real de cambiar_propiedad (C11),
  GetAttribute("Name") de ProjectLibrary y Projects.Open sobre proyecto ya
  abierto.
- Inicializar el cerebro del proyecto: no existe `.operator/` (ejecutar
  `/operator:project-init`).