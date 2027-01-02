---
description: Mapa publicable del repo tia-worker-demo (todos los paths commiteados), sin detalles privados de la máquina de desarrollo.
read_if: Antes de explorar el repo o buscar un fichero.
---

# Shared Project Index

## Architecture

- Demo desechable: TUI Python delega TIA Portal en un worker C# (Openness
  V21, net48) por stdin/stdout, una línea JSON por mensaje. Fuente única del
  protocolo: `docs/PROTOCOLO.md`.
- El worker compila en Linux contra las referencias de `worker/ref/` (MIT,
  NOTICE.md) SIN necesidad de TIA Portal instalado (paquete NuGet de
  Siemens con `SiemensEngineeringDirectory` al directorio de referencias) y
  sólo se ejecuta en Windows. Lo no verificado: `docs/NO_VERIFICADO.md`.
- El cerebro del proyecto publicado vive en `.operator-shared/` (esta
  partición: instrucciones, catálogo e índice).

## Project Index

- `README.md` — Uso del demo (fake/real), RAG/MCP local, pruebas, límites, remoto y cerebro.
- `opencode.jsonc` — Servidor MCP local `siemens-v21` para OpenCode V2.
- `NOTICE.md` — Atribución MIT de totally-integrated-claude y tia-portal-mcp
  y de los paquetes NuGet de Siemens AG (licencia Royalty-free).
- `SESSION.md` — Estado de sesión: objetivo, cambios, decisiones, pendientes.
- `CHANGELOG.md` — Keep a Changelog: 0.1.0 publicada y sin publicar.
- `.gitignore` — Python, build, `worker/bin|obj`, cerebro privado.
- `global.json` — SDK .NET fijado para compilar el worker en Linux.
- `artefactos/linux-64/` — Binarios generados en Linux y publicados (NO
  ejecutados en Windows): `TiaWorker.exe` net48 + DLLs de runtime, `demo` y
  `fake_worker` (PyInstaller Linux) y `NOTAS.md` con qué es cada uno y sus
  límites. Excepción `!artefactos/**` en `.gitignore`.

### `python/` — Cliente, protocolo, worker falso y TUI (sólo biblioteca estándar)

- `pyproject.toml` — Paquete `demo-app` 0.1.0; pytest y ruff como dev.
- `demo_app/__init__.py` — Metadatos del paquete.
- `demo_app/protocolo.py` — `VERSION`, operaciones y tipos de error (espejo
  de `worker/Protocolo.cs`).
- `demo_app/cliente.py` — Cliente serializado (lock), timeout por operación,
  mata-y-relanza, cierre limpio de stdin.
- `demo_app/fake_worker.py` — Worker falso con el mismo protocolo y contrato
  de errores; `--simular-fallo-silencioso` para demostrar la detección.
- `demo_app/tui.py` — TUI numerada; lanza el worker real o el falso con
  `--permitir-escritura --permitir-crear`.
- `demo_app/rag.py` — Índice lexical en memoria de XML, XSD, PDF y cloud V21.
- `demo_app/mcp_servidor.py` — Servidor MCP stdio con búsqueda y lectura de citas.
- `tests/` — Suite pytest.
  - `test_protocolo.py` — Serialización y tipos de error.
  - `test_cliente.py` — Timeout, muerte del worker, cierre.
  - `test_fake_worker.py` — Comportamiento del fake y su contrato de errores.
  - `test_contrato.py` — Casos C1..C28 contra el fake; ata los tipos de error
    a `worker/Protocolo.cs`.
  - `test_rag_mcp.py` — Índice local, filtros V21 y transporte MCP sin red.

### `worker/` — Worker C# Openness V21 (net48, estilo SDK)

- `TiaWorker.csproj` — Referencias por directorio (`UseTiaPortalReferenceStubs`,
  `TiaPortalV21Dir` con default V21/V21.1) + paquetes de Siemens fijados
  (`Packages.Openness` 21.0.1765349347 como ÚNICA vía de referencias, con
  `SiemensEngineeringDirectory` al directorio de referencias;
  `Openness.Resolver` 2.0.1765367256), Newtonsoft.Json 13.0.3,
  ReferenceAssemblies 1.0.3, target `ValidateTiaOpennessReferences`.
- `Program.cs` — Ciclo de vida: AssemblyResolve como primera instrucción de
  `Main`, bucle en `EjecutarBucle` `[NoInlining]`, rollback en stdin
  cerrado / `ProcessExit` / `CancelKeyPress`; fallo fatal → stderr ≠ JSON.
- `Protocolo.cs` — Serialización Newtonsoft (camelCase, ignorar nulos) y
  tipos de error (espejo de `demo_app/protocolo.py`).
- `Resolucion.cs` — Resolvedores `propio` (AssemblyResolve manual, registro
  `INSTALLPATH` + fallback de ruta) y `siemens` (API real del paquete NuGet:
  `Api.Global.Openness().Initialize()`; degrada con
  `resolvedor_no_disponible` si lanza).
- `Operaciones/OperacionBase.cs` — Despacho de operaciones, contexto y
  transacciones.
- `Operaciones/ContextoTia.cs` — Portal, conexión, `LiberarPortal` /
  `LiberarTodo`.
- `Operaciones/LecturaOperaciones.cs` — ping, portales, conectar,
  proyecto_info, listados, exportar_bloque, dormir, `escanear_bloques`,
  `escanear_tablas_tags`, `escanear_tipos_usuario`, lecturas VCI
  (`vci_listar_workspaces`, `vci_listar_mapeos`, `vci_formatos`,
  `listar_copias_maestras`, `abrir_biblioteca`).
- `Operaciones/EscrituraOperaciones.cs` — Transacciones, cambiar_propiedad
  (Name/Number, SetAttribute + rollback), crear_proyecto (portal headless),
  escrituras VCI (`vci_asignar`, `vci_sincronizar`, `vci_desasignar`,
  `insertar_copia_maestra`).
- `ref/Siemens.Engineering.Base.dll`, `ref/Siemens.Engineering.Step7.dll` —
  DLLs de compilación V21 (21.0.0.0) del proyecto MIT tia-portal-mcp;
  versionadas: son la base de la compilación en Linux.
- `ref/nuget/` — Fuentes citables de los paquetes de Siemens
  (`.targets`, READMEs, XML doc del resolver, `LICENSE_NuGet.org.md`,
  procedencia en `README.md`). Versionadas.
- `tools/` — Herramientas de compilación versionadas para Windows SIN
  SDK de .NET (~18 MB): `roslyn_net472/` (`csc.exe` + dependencias,
  Microsoft.Net.Compilers.Toolset 5.13.0 MIT) y `ref_net48/` (mscorlib,
  System, System.Core). Procedencia y subconjunto en `tools/README.md`;
  licencias en NOTICE.md. Excepción `!worker/tools/**` en `.gitignore`.

### `docs/` — Contratos y verificación

- `PROTOCOLO.md` — Fuente única del protocolo: mensajes, 28 operaciones,
  esquema de errores, casos de contrato C1..C28.
- `PRUEBAS_WINDOWS.md` — Checklist de pruebas en Windows con TIA V21.
- `RESULTADOS.md` — Plantilla EN BLANCO para anotar resultados.
- `NO_VERIFICADO.md` — Lista honesta de lo no verificado en Linux.

### `scripts/` — Windows

- `build_windows.ps1` — Por defecto compila contra las referencias de
  `worker/ref/` (SIN TIA, con aviso explícito); con `-ContraTiaReal` detecta
  TIA (registro `INSTALLPATH` + rutas por defecto) y compila contra la API
  real (falla si no está). UTF-8 con BOM. Empaquetado PyInstaller.
- `compilar_sin_sdk.ps1` — Compila el worker con `csc` SIN SDK de .NET
  (Roslyn net472 versionado): API real de TIA por defecto (registro +
  rutas V21/V21.1), `-ContraReferencias` para `worker/ref/`; copia las DLLs
  de runtime junto al exe. NO ejecutado en Windows.
- `compilar_tui_windows.ps1` — PyInstaller: `demo.exe` + `fake_worker.exe`
  en la misma carpeta (`-Destino`). NO ejecutado en Windows.
- `preparar_windows.ps1` — Script único: TUI + worker SIN SDK, todo junto
  en `dist\demo\` + resumen con la ruta exacta de `TiaWorker.exe`. NO
  ejecutado en Windows.
- `coexistencia.py` — Prueba opcional de coexistencia con
  `siemens_tia_scripting` (sólo Windows; degrada con mensaje claro).