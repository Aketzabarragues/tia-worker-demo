# Lo NO verificado

Solo lo pendiente, una línea por punto (motivo + cómo verificarlo).
Verificado el 2027-01-01 contra TIA V21 real sobre la COPIA (pid 17384):
`leer_bloques`, `leer_constantes`, `cambiar_valor`, `renombrar_constante`,
`aplicar_cambios`, `cancelar_en_lote`, `ocupado`, `matar_python`,
`abrir_proyecto`, `compilar_plc`, `compilar_bloques`, `exportar_bloques`,
`exportar_tablas`, `importar_bloques`, `importar_tablas` (detalle y
tiempos en `docs/RESULTADOS.md`). Verificado antes (2026-12-30/31):
ambos resolvedores, `ping`/`portales`/`conectar`, lecturas y escaneos,
transacciones, VCI y bibliotecas globales.

- `tia_cerrado` — no ejecutado: requiere cerrar TIA manualmente antes de lanzar el escenario; verificar con `python scripts/pruebas_fase3.py tia_cerrado <plc>` (sin `--pid`) y comprobar el aviso "TIA Portal se ha cerrado o no responde".
- Comparación A/B con el wrapper `siemens_tia_scripting` — descartada por decisión del usuario; no se ejecutará.
- Workspace VCI de producción (RootPath UNC `\\192.168.0.131\...`) — no probado: montar la red o ejecutar el worker donde reside.
- Workspace VCI creado desde cero con `WorkspaceComposition.Create` — no implementado ni probado.
- `insertar_copia_maestra` en destinos distintos de `dispositivo` — no probado (salvo el error tipado con `destino: "bloque"`).
- Proyecto de otra versión de TIA — no probado: no hay ninguno disponible en la máquina.
- `scripts/build_windows.ps1` — no ejecutado en Windows: msbuild ausente y `dotnet build` sin SDK compatible; verificar en una máquina con SDK de .NET.
- Arranque sin Python instalado — no probado: Python está instalado en la máquina.
- Escrituras sobre el proyecto real — nunca; solo COPIA.
- `escanear_tipos_usuario` sobre un proyecto con UDT visibles — la copia no tenía UDT visibles en la sesión inicial; el escaneo se verificó con 103 tipos.
- `compilar_bloques` con un bloque inconsistente — no probado: en la Fase 3 solo se midieron consistentes (`sin_cambios`) e inexistentes.
- Estructura de grupos de bloques en el round-trip export/import — no preservada (`ExportAsDocuments` escribe un `.s7dcl` por bloque en directorio plano); ver `docs/PARIDAD.md`.
- Identidad de ensamblado fuerte de las DLLs de `worker/ref/` frente a las reales de Siemens (vía c del README) — sin verificar: compilar contra la API real.
- Matar el worker con `Stop-Process` (sin cierre limpio) puede dejar TIA en estado zombi; los escenarios deben cerrar el worker cerrando stdin, no matarlo a la fuerza.
- Integración completa del RAG/MCP con OpenCode — el stdio (`initialize`, `tools/list`, `tools/call`) y las fuentes reales sí se verificaron; la CLI `opencode` no está en PATH, así que falta comprobar la conexión y llamada desde `/mcps` en la aplicación.
