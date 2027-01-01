# Artefactos generados en Linux (`linux-64`)

**Solo este fichero se versiona**: los binarios generados quedan en disco
local y se regeneran con los scripts de `scripts/` (`.gitignore` los
excluye). Generados el 2026-12-25 en una máquina Linux x86-64: Python 3.13.5 +
PyInstaller 6.22.3 y SDK .NET 10.0.405 (`dotnet build worker -c Release`).
NO se han ejecutado en Windows: ver `docs/NO_VERIFICADO.md`.

## `TiaWorker.exe` (+ `TiaWorker.exe.config` y sus DLLs)

El worker C# (.NET Framework 4.8, Openness V21) compilado en Linux contra
las referencias compile-only de `worker/ref/`. Es un exe PARA WINDOWS
(PE32 / ensamblado Mono-.NET): en Linux NO arranca
(`cannot execute binary file: Exec format error`; sin mono).

**AVISO: compilado contra las referencias de `worker/ref/`, este exe NO
puede operar un TIA real de forma fiable** (identidad de ensamblado fuerte
de las DLLs de referencia frente a las DLLs reales de Siemens: sin
verificar; sección (c) del README). Para operar un TIA, recompílaro en la
máquina Windows con TIA Portal V21:

```powershell
.\scripts\build_windows.ps1 -ContraTiaReal
```

El exe NO es autónomo: necesita junto a sí las DLLs de runtime:
`Newtonsoft.Json.dll` (MIT) y, solo para `--resolver=siemens`, las
`Siemens.Collaboration.Net.*` del resolvedor con sus dependencias
`System.*.dll` (Royalty-free Siemens Software; NOTICE.md). **Las DLLs
`Siemens.Collaboration.Net.*` y `System.*.dll` NO están en el repo**:
se restauran desde el paquete NuGet
`Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` (ver NOTICE.md,
"Qué necesita cada modo de resolvedor"). Con `--resolver=propio` el
runtime carga `Siemens.Engineering.*` de la instalación de TIA. Las DLLs
de la API de Openness (`Siemens.Engineering.*`) NO están (Copy Local=false):
sin TIA instalado el worker degrada con `resolvedor_no_disponible` /
`tia_detectada=false` (comportamiento NO verificado en Windows). Ejecutarlo
desde esta misma carpeta.

## `demo` (TUI) y `fake_worker` (worker falso)

Binarios LINUX x86-64 (PyInstaller `--onefile`, Python 3.13.5) de la TUI
(`demo_app/tui.py`) y del worker falso (`demo_app/fake_worker.py`). Solo
se ejecutan en Linux; en Windows los `.exe` correspondientes los genera
`scripts/build_windows.ps1` (PyInstaller NO cross-compila).

- `./demo --fake` — TUI con el worker falso; busca `fake_worker` junto a
  sí (en Linux sin extensión).
- `./fake_worker` — worker falso por stdin/stdout, una línea JSON por
  mensaje (protocolo: `docs/PROTOCOLO.md`).

## Prueba de arranque (Linux, 2026-12-25)

```text
$ printf '{"id": 1, "op": "ping"}\n' | ./fake_worker
{"id": 1, "ok": true, "data": {"version": "fake-0.1.0", "entorno": "python 3.13.5", "resolvedor": "falso (sin Openness)", "pid": 16348, "ruta_instalacion_tia": null}}

$ printf '2\n10\n' | ./demo --fake
Worker: /root/proyectos/tia-worker-demo/artefactos/linux-64/fake_worker --permitir-escritura --permitir-crear
[ping] 132.5 ms -> {"ok": true, "data": {"version": "fake-0.1.0", ...}, "error": null}
[portales] 0.2 ms -> {"ok": true, ...}
[proyecto_info] 0.2 ms -> {"ok": false, ..., "error": {"tipo": "no_conectado", ...}}
Adiós.        (exit 0)

$ ./TiaWorker.exe
/bin/bash: line 1: ./TiaWorker.exe: cannot execute binary file: Exec format error   (exit 126)
```