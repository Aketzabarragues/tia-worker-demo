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
  Linux), TUI. Sólo biblioteca estándar.
- `worker/`: worker C# Openness V21 (ciclo de vida con rollback al cerrar
  stdin, resolvedores `propio`/`siemens`, operaciones de lectura y
  escritura). Compila en Linux contra los stubs de `worker/ref/` (MIT,
  NOTICE.md); se ejecuta SOLO en Windows con TIA Portal V21.
- `docs/`: `PROTOCOLO.md` (fuente única del protocolo), `PRUEBAS_WINDOWS.md`
  (checklist de pruebas en Windows), `RESULTADOS.md` (plantilla en blanco),
  `NO_VERIFICADO.md` (lista honesta de lo no verificado).
- `scripts/`: `build_windows.ps1` (detección de TIA + build contra API real
  + empaquetado; falla si TIA no está) y `coexistencia.py` (prueba opcional
  con `siemens_tia_scripting`).

## Convenciones

- Idioma: español; identificadores sin acentos y sin anglicismos.
- Todo literal Openness del worker cita su referencia
  (`reference-stubs/<fichero>:<línea>` o `probes/<probe>/Program.cs:<línea>`).
- Un cambio de protocolo toca a la vez C#, Python, worker falso,
  `PROTOCOLO.md` y los tests de contrato; el fake reproduce el MISMO
  contrato de errores que el real.
- "Compila ≠ funciona": un build verde contra stubs NO prueba el
  comportamiento de TIA; la lista honesta es `docs/NO_VERIFICADO.md`.
- Escrituras (`--permitir-escritura`, `--permitir-crear`) exclusivamente
  contra un proyecto de prueba COPIADO, nunca producción.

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
  csproj la detecta automáticamente).
- Para probar `--resolver=siemens`: re-añadir al csproj los paquetes NuGet
  `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` y
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` (no están
  referenciados por defecto: duplicarían tipos con las referencias por
  HintPath, CS0433).
- Empaquetado de la TUI: `scripts/build_windows.ps1` (PyInstaller); requiere
  TIA detectado, nunca empaqueta contra stubs en silencio.