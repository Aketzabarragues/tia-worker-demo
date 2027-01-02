# Operator Instructions (Partición Compartida)

## Propósito

`tia-worker-demo`: demo desechable (NO producto). App Python con TUI que
delega todo lo de TIA Portal en un worker C# (.NET Framework 4.8, Openness
V21) que se comunica por stdin/stdout con una línea JSON por mensaje.
Experimento para medir viabilidad.

Repo publicado: https://github.com/Aketzabarragues/tia-worker-demo.git
(rama `main`).

## Arquitectura esencial

- `python/demo_app/`: cliente serializado (lock, timeout por operación,
  mata-y-relanza), protocolo, worker falso (mismo protocolo, corre en
  Linux), TUI y RAG/MCP local de documentación V21 (`rag.py`,
  `mcp_servidor.py`; `opencode.jsonc`). Núcleo sólo biblioteca estándar;
  `pypdf` es opcional para el PDF de hardware.
- `worker/`: worker C# Openness V21 (ciclo de vida con rollback al cerrar
  stdin, resolvedores `propio`/`siemens`, operaciones de lectura y
  escritura). Compila en Linux contra las referencias de `worker/ref/` (MIT,
  NOTICE.md) SIN necesidad de TIA instalado; se ejecuta SOLO en Windows.
  `worker/tools/` versiona el compilador Roslyn net472
  (`roslyn_net472/`, Microsoft.Net.Compilers.Toolset 5.13.0 MIT — corre en
  .NET Framework 4.8 sin runtime .NET) y las 3 reference assemblies net48
  que usa el código (`ref_net48/`): permite compilar en Windows SIN SDK de
  .NET (procedencia y subconjunto en `worker/tools/README.md`).
  Fuentes citables de los paquetes NuGet de Siemens en `worker/ref/nuget/`.
- `docs/`: `PROTOCOLO.md` (fuente única del protocolo), `PRUEBAS_WINDOWS.md`
  (checklist de pruebas en Windows), `RESULTADOS.md` (plantilla en blanco),
  `NO_VERIFICADO.md` (lista honesta de lo no verificado).
- `scripts/`: `build_windows.ps1` (por defecto compila contra las
  referencias de `worker/ref/` sin TIA, con aviso explícito; con
  `-ContraTiaReal` detecta TIA y compila contra la API real),
  `benchmark_escaneo.py` (compara el escaneo del worker con
  `zc-automation-suite`; la parte de la suite se omite si no está
  `siemens_tia_scripting`) y `coexistencia.py` (prueba opcional con
  `siemens_tia_scripting`).
- Preparar Windows SIN SDK de .NET (máquina destino con solo Python
  instalable): `scripts/preparar_windows.ps1` lo hace todo junto en
  `dist\demo\` (`demo.exe` + `fake_worker.exe` vía PyInstaller +
  `TiaWorker.exe` vía `compilar_sin_sdk.ps1`, que compila con el Roslyn
  net472 versionado contra la API real de TIA o `worker/ref/` con
  `-ContraReferencias`). Los tres scripts NO se han ejecutado en Windows;
  la línea de compilación con `csc` sí se verificó en Linux
  (docs/NO_VERIFICADO.md).

## Convenciones

- Idioma: español; identificadores sin acentos y sin anglicismos.
- Todo literal Openness del worker cita su referencia
  (`reference-stubs/<fichero>:<línea>`, `probes/<probe>/Program.cs:<línea>`
  o las fuentes citables de los paquetes de Siemens en `worker/ref/nuget/`).
- Un cambio de protocolo toca a la vez C#, Python, worker falso,
  `PROTOCOLO.md` y los tests de contrato; el fake reproduce el MISMO
  contrato de errores que el real.
- "Compila ≠ funciona": un build verde contra stubs NO prueba el
  comportamiento de TIA; la lista honesta es `docs/NO_VERIFICADO.md`.
- Escrituras (`--permitir-escritura`, `--permitir-crear`) exclusivamente
  contra un proyecto de prueba COPIADO, nunca producción.
- Nunca preguntar un atributo de Openness sin comprobar antes que el objeto
  lo declara: la excepción cuesta ~0,56 s en V21. El patrón está en
  `.operator-shared/guides/rendimiento-openness-v21.md` (junto con el resto
  de costes medidos y la plantilla de sonda).

## Qué es compartido y qué es privado

- Compartido (esta partición, publicado con el repo): arquitectura,
  protocolo, convenciones y requisitos de despliegue.
- Privado (`.operator/`, gitignoreado): notas de trabajo de la máquina de
  desarrollo (clones de referencia, informes, decisiones de sesión).
  NUNCA poner en shared rutas absolutas de la máquina de desarrollo ni
  notas de sesión.

## Requisitos de despliegue (Windows)

- TIA Portal V21/V21.1 con la API pública de Openness (por defecto en
  `C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48`; el
  csproj la detecta automáticamente) SOLO para operar un TIA real: el worker
  TAMBIÉN compila SIN TIA instalado contra las referencias de `worker/ref/`
  (el paquete `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` es la
  ÚNICA vía de referencias, con `SiemensEngineeringDirectory` al directorio
  de referencias; versiones fijadas: Openness 21.0.1765349347,
  Openness.Resolver 2.0.1765367256).
- El modo `--resolver=siemens` usa la API real del paquete
  `Openness.Resolver` (`Api.Global.Openness().Initialize()`); sus DLLs
  (`Siemens.Collaboration.Net.*`) van al output como dependencias de runtime.
  No se ha ejecutado (sin Windows/TIA en el entorno de desarrollo):
  `docs/NO_VERIFICADO.md`.
- Empaquetado de la TUI: `scripts/build_windows.ps1` (PyInstaller); por
  defecto compila contra las referencias (avisa de que NO es operable contra
  un TIA real) y con `-ContraTiaReal` contra la instalación real.