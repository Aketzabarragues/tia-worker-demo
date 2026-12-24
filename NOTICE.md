# Aviso legal y atribución

Este proyecto (demo desechable) adapta PATRONES de trabajo de dos proyectos
de referencia con Licencia MIT:

- **totally-integrated-claude** — Licencia MIT, Copyright (c) 2026 Łukasz
  Czarnacki (`_referencias/totally-integrated-claude/LICENSE`). De ahí
  provienen los patrones citados en los comentarios del worker como
  `SKILL.md:...` (resolvedor AssemblyResolve, ciclo de vida de transacciones
  Openness, rollback, rutas de instalación de la API), en concreto
  `skills/tia-csharp-common/SKILL.md`.
- **tia-portal-mcp** — Licencia MIT, Copyright (c) 2026 Łukasz Czarnacki
  (`_referencias/tia-portal-mcp/LICENSE`). De ahí provienen los stubs de
  referencia (`reference-stubs/`, espejo compile-only de la API Openness V21)
  y los probes citados como `probes/.../Program.cs:...` (rutas
  Devices→DeviceItems→SoftwareContainer→PlcSoftware, BlockGroup→Blocks/Groups,
  `PlcBlock.Export`). Además, de ahí se COPIARON binariamente a `worker/ref/`
  dos DLLs de compilación generadas de esos stubs
  (`Siemens.Engineering.Base.dll` y `Siemens.Engineering.Step7.dll`, versión
  21.0.0.0, firmadas con `Siemens.Engineering.PublicKey.snk` del propio
  proyecto de referencia), para poder compilar el worker en Linux. Son
  artefactos compile-only (Copy Local=False): no se distribuyen ni ejecutan.

NO se ha copiado ningún bloque de código fuente de ninguno de los dos
proyectos: el worker es código propio que, por convención, cita en sus
comentarios la ruta de la referencia (`reference-stubs/<fichero>:<línea>` o
`probes/<probe>/Program.cs:<línea>`) en cada literal de API que usa. Las
licencias completas de cada proyecto de referencia están en las rutas
indicadas arriba.