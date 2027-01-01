# Resultados de las pruebas en Windows

Medido el 2027-01-01 contra TIA Portal V21 real (API en
`C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48`) sobre
la COPIA `zc-automation-suite-copia.ap21` (pid 13264; tras la recuperación
de TIA, pid 17384). El proyecto real no se usó para escribir. Fuente:
`07_fase3_resultados.jsonl` e informes 09/11/13 de la sesión. La
comparación A/B con el wrapper `siemens_tia_scripting` está **descartada**
por decisión del usuario: la comparación real es worker vs especificación
de la app (`docs/PARIDAD.md`). Lo no medido se marca "no probado".

## Worker vs especificación de la app (Fase 3)

| Escenario | Resultado | Tiempo |
|---|---|---|
| `leer_bloques` | `FC1_MAIN`, `DB1_SYS` devueltos; `NO_EXISTE` omitido en silencio, como la app | 1032,2 ms |
| `leer_constantes` | 74 constantes en `50100_[CPR]`; la API de constantes por reflexión funciona en V21 | 0,0 ms |
| `cambiar_valor` | `TOT_000`: `0` -> `7`, luego restaurado a `0` | 1329,2 ms |
| `renombrar_constante` | `TOT_000` -> `TOT_000_PRUEBA`, luego restaurado | 835,8 ms |
| `aplicar_cambios` | orden `Number`->`Name`, devuelve el nombre original, valores normalizados | 2974,9 ms |
| `compilar_plc` | `{"tiene_errores": false, "errores": [], "resumen": "Compiling finished (errors: 0; warnings: 1)"}` (primer intento falló: no existe `PlcSoftware.Compile`; corregido con `GetService<ICompilable>()`) | 0,0 ms |
| `compilar_bloques` | consistentes en `sin_cambios` (`FC1_MAIN`, `DB1_SYS`), inexistente en `no_encontrados`; contadores coinciden con la app | 1162,2 ms |
| `exportar_bloques` | 173 bloques -> 173 `.s7dcl` + 155 `.s7res` (328 ficheros SimaticSD), en orden de recorrido | 52187,8 ms |
| `exportar_tablas` | 25 ficheros `.xml` SimaticML (uno por tabla) | 3266,5 ms |
| `importar_bloques` | 328 ficheros; re-escaneo idéntico (173 bloques, 25 tablas) | 40437,6 ms |
| `importar_tablas` | 25 ficheros, `fallos: []` (estrategia por grupo: `Import(FileInfo, Override)` sobre la composición donde vive la tabla; el intento en la raíz falló con `ID="0"`); re-escaneo idéntico | 16618,2 ms |
| `abrir_proyecto` | ruta inexistente: validación en el cliente (0,1 ms); ya abierto: `43,3 ms`, literal de Siemens embebido en el mensaje de la app | 0,1 / 43,3 ms |

## Pruebas de seguridad

| Prueba | Resultado |
|---|---|
| Rollback automático ante error | `cambiar_valor` con constante inexistente: `758,3 ms`, log `transaccion iniciada -> liberada sin confirmar (revertida) = rollback` |
| `matar_python` | El worker se cierra al cerrar stdin, hace rollback y `DB1_SYS` sigue con `numero=1` al releer |
| `cancelar_en_lote` | El lote se detiene entre elementos con error tipado `cancelado` (`CanceladoError`) | 817,2 ms |
| `ocupado` | Segunda petición concurrente: `OcupadoError: Hay un trabajo en curso: Espera a que termine.` | 814,8 ms |
| Timeout / muerte dura del worker | Medido el 2026-12-30 (prior): dormir 5 s con límite 2 s -> `timeout` y relanzamiento; `TerminateProcess` -> TIA deshizo el cambio no confirmado y el proyecto no quedó bloqueado |
| `tia_cerrado` | no probado |

Incidencia medida el 2027-01-01: tras `matar_python`, el worker quedó
huérfano y se mató con `Stop-Process`; la sesión Openness quedó zombi
(`conectar` colgado 300 s). Recuperación: reinicio de TIA (pid 13264 ->
17384) y reapertura de la copia; `listar_plcs` respondió en 3268 ms con
`ZC_PLC_STD` y `PLC_SP`.

## VCI y bibliotecas (medido antes de la Fase 3)

- 2026-12-30, pid 3944: `vci_listar_workspaces` (3 workspaces: 315/2/1
  mapeos), `vci_listar_mapeos`, `vci_formatos` (`FC1_MAIN` ->
  `["SimaticML", "SimaticSD"]`), `listar_copias_maestras` y
  `insertar_copia_maestra` con `destino: "dispositivo"` (`SCADA_PROF_1`).
- 2027-01-01: workspace `ZC_ESTANDAR_ALIMENTACION` con RootPath local:
  316 mapeos, todos `Equal` tras sincronizar; `vci_asignar` /
  `vci_sincronizar` / `vci_desasignar` verificados en vivo.
- 2026-12-31, pid 12996: `abrir_biblioteca` con la global ya abierta
  (`.al21`) y archivada (`.zal21`): mismo JSON de copias maestras
  (`SCADA_PROF`, 1 copia). El UNC de producción sigue sin probarse.

## Diálogos de acceso (solo confirmados por el usuario)

- Escenarios de escritura: **sí** apareció diálogo de Openness en
  `cambiar_valor` (y restauración), `renombrar_constante` (y restauración)
  y `aplicar_cambios`.
- Escenarios de solo lectura: sin diálogos.
- `importar_bloques` / `importar_tablas`: **sin confirmar por el usuario**.

## Empaquetado y tamaños

- `scripts/preparar_windows.ps1` (2026-12-30): `dist\demo` 16,2 MB con
  `demo.exe`, `fake_worker.exe`, `TiaWorker.exe` + DLLs de runtime;
  0 DLLs `Siemens.Engineering.*` y 6 `Siemens.Collaboration.*` (medido antes
  de la limpieza; esas 6 ya NO se versionan: se restauran desde el paquete
  NuGet, ver `NOTICE.md`).
- `scripts/build_windows.ps1`: no se pudo ejecutar (msbuild ausente;
  `dotnet build` sin SDK compatible).
- `artefactos/linux-64/`: solo se versiona `NOTAS.md`; los binarios quedan
  en disco y se regeneran (ver `NOTICE.md`).
- `scripts/compilar_sin_sdk.ps1`: compilación OK contra la API real de
  TIA V21 (Roslyn net472 versionado, sin SDK de .NET).
