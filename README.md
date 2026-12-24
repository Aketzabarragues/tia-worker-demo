# tia-worker-demo

Demo desechable (experimento, NO producto): una app Python con TUI simple que
delega todo lo de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21)
que se comunica por stdin/stdout con una línea JSON por mensaje.

> **AVISO: las operaciones de ESCRITURA son solo para un PROYECTO DE PRUEBA
> COPIADO.** Nunca ejecutes escrituras contra un proyecto de producción.

## Estructura

- `python/` — cliente, protocolo, worker falso y TUI (solo biblioteca estándar).
- `worker/` — worker C# de Openness V21 (compila en Linux contra los stubs de
  referencia; ejecutable sólo en Windows con TIA Portal V21).
- `docs/` — protocolo, checklist de pruebas en Windows, resultados y lo no verificado.
- `scripts/` — empaquetado Windows y prueba de coexistencia con `siemens_tia_scripting`.

## Cómo se ejecuta

### Con el worker falso (Linux, sin TIA Portal)

```sh
cd python
python3 -m demo_app.tui --fake
```

El worker falso simula portales, PLCs, bloques, transacciones y escrituras con
el mismo protocolo y transporte (proceso con stdin/stdout) que el worker real.

### Con el worker real (solo Windows con TIA Portal V21)

```sh
cd python
python3 -m demo_app.tui --worker "C:\ruta\a\TiaWorker.exe" --resolver=propio
```

El worker real requiere Windows + TIA Portal V21 + `Siemens.Engineering`.
Esta máquina es Linux: nada de eso existe aquí. Ver
[`docs/NO_VERIFICADO.md`](docs/NO_VERIFICADO.md) para la lista honesta de lo
no verificado.

## Pruebas y lint

```sh
cd python
python3 -m pytest -q
ruff check .
```

## Repo y cerebro del proyecto

- Remoto: https://github.com/Aketzabarragues/tia-worker-demo.git (rama `main`).
- Cerebro del proyecto: `.operator-shared/` (publicado con el repo) y
  `.operator/` (privado, no se publica): índices y specs de contratos.

## Límites

- El worker C# COMPILA aquí contra stubs de referencia (`dotnet build worker
  -c Release`); NO se ejecuta (net48 sin mono; sin TIA Portal): ver
  `docs/NO_VERIFICADO.md`.
- `scripts/build_windows.ps1` compila contra la API REAL de Openness: REQUIERE
  TIA Portal V21/V21.1 instalado (detección por registro `INSTALLPATH` +
  rutas por defecto) y FALLA si no lo encuentra — nunca empaqueta contra los
  stubs en silencio.
- El protocolo y el cliente están verificados solo contra el worker falso.
- Las escrituras (`--permitir-escritura`, `--permitir-crear`) deben usarse
  exclusivamente con un proyecto de prueba copiado.