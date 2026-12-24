# SESSION

## 1) Objetivo actual

Demo desechable (`tia-worker-demo`): app Python con TUI que delega todo lo de
TIA Portal en un worker C# (.NET Framework 4.8, Openness V21) por stdin/stdout
con una línea JSON por mensaje. Experimento para medir viabilidad; NO producto.
Esta máquina es Linux: sin TIA Portal, sin `Siemens.Engineering`, sin Windows.

## 2) Cambios realizados

- Commit `1ebc06c`: estructura inicial, `.gitignore`, README (aviso de que las
  escrituras son solo para un proyecto de prueba copiado).
- Commit `5c0cfcf`: `python/demo_app/` protocolo (validación tipada, 14 ops),
  cliente (lock, timeout por op, mata-y-relanza, cierre limpio) y worker falso
  (mismo protocolo; journal de reversiones en EOF/SIGTERM; fallo silencioso;
  flags `--morir-despues`, `--linea-invalida`, `--permitir-escritura`,
  `--permitir-crear`).
- Commit `e9d90da`: 66 tests pytest (protocolo, cliente, worker falso, contrato
  C1..C14).
- Commit `42bff53`: worker C# (`worker/`): csproj clásico net48 con Copy Local
  false y PackageReference Siemens sin copiar DLLs; protocolo JSON; resolución
  `propio` (AssemblyResolve) / `siemens` (defensiva por reflexión); operaciones
  de lectura y escritura; transacción viva entre mensajes con rollback en fin
  de stdin / ProcessExit / CancelKeyPress.
- Commit `2732b30`: docs (PROTOCOLO con 14 ejemplos y casos C1..C14,
  PRUEBAS_WINDOWS con 10 puntos, RESULTADOS en blanco, NO_VERIFICADO).
- Commit `8812f73`: scripts (`build_windows.ps1`, `coexistencia.py`).
- Commit `42cec2d`: TUI numerada (`--fake` / `--worker`, tiempos y resultados
  literales por acción).

## 3) Decisiones técnicas

- Fuente única de API Openness: `/root/proyectos/_informes/01_patrones_openness.md`.
  Todo literal C# citable desde ahí; lo no citable (Project→PlcSoftwares→bloques,
  bibliotecas, escribibilidad de propiedades de PlcBlock, API del paquete
  Openness.Resolver) va por reflexión y queda en `docs/NO_VERIFICADO.md`.
- Cliente: reader thread por arranche con cola propia (evita que el EOF del
  worker muerto contamine la cola del relanzado); timeout/muerte devuelven
  `Respuesta` de error tipada y relanzan el worker.
- Escritura segura de coexistencia/demo: `transaccion_iniciar` +
  `transaccion_revertir` (rollback, sin cambio persistente).
- La TUI lanza ambas variantes del worker con `--permitir-escritura
  --permitir-crear` para demostrar el flujo completo, con confirmación previa.

## 4) Pendientes / siguiente paso inmediato

- En Windows con TIA V21: compilar el worker (nunca compilado aquí; `dotnet:
  command not found`), ejecutar `docs/PRUEBAS_WINDOWS.md` y rellenar
  `docs/RESULTADOS.md`.
- Validar versiones flotantes de los PackageReference (System.Text.Json 8.*,
  Siemens 21.*, 2.*) y el restore NuGet.
- Ajustar el modo `--resolver=siemens` cuando se conozca la API real del
  paquete Openness.Resolver.
- Verificar en el primer msbuild los namespaces inferidos (PlcBlockGroup /
  PlcSoftware) y el comportamiento de `Projects.Open` sobre proyecto ya abierto.
- Inicializar el cerebro del proyecto: no existe `.operator/` (ejecutar
  `/operator:project-init`).