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

## Paquetes NuGet de Siemens AG (referenciados, NO copiados al repo)

El csproj del worker referencia dos paquetes oficiales de NuGet de
**Siemens AG** (© Siemens AG, 2016 - 2025), con
`requireLicenseAcceptance=true`:

- `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347
  (build-only: ÚNICA vía de referencias a las DLLs `Siemens.Engineering.*`
  del worker; repo
  https://github.com/tia-portal-applications/tia-portal-openness-packages).
- `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256
  (resolución de ensamblados en runtime; repo
  https://github.com/tia-portal-applications/tia-portal-openness-assembly-resolver).

Su licencia es la del `.nupkg`: **Royalty-free Siemens Software** (texto
completo `LICENSE_NuGet.org.md`, copiado a `worker/ref/nuget/`): uso
royalty-free para desarrollo y test de software que funcione con productos
Siemens; el código fuente generado se rige por MIT (Copyright 2022 Siemens
AG); las porciones en código objeto llevan las "Royalty-Free Siemens
Software Conditions". Los paquetes NO se redistribuyen desde este repo: se
restauran desde NuGet en tiempo de build.

De cada paquete se han copiado al repo (`worker/ref/nuget/`, como fuentes
CITABLES de los comentarios del código, no como redistribución de binarios):
su `README_NuGet.org.md` (README oficial) y, del resolvedor, su XML doc
(`lib/net48/...Resolver.xml`); del paquete de referencias, su
`targets/ReferenceSiemensEngineeringAssemblies.targets`. Provenencia y
rutas exactas en `worker/ref/nuget/README.md`.

Las DLLs de compilación de `worker/ref/` (`Siemens.Engineering.Base.dll`,
`Siemens.Engineering.Step7.dll`, 21.0.0.0) NO son de Siemens: son artefactos
compile-only del proyecto de referencia MIT tia-portal-mcp (segunda bala de
la sección anterior). Las DLLs reales de la API de Openness sólo existen en
una instalación de TIA Portal y NUNCA se copian al output (Copy Local=false).

## Herramientas de compilación versionadas (`worker/tools/`)

Binarios copiado al repo para poder compilar el worker en Windows SIN
instalar el SDK de .NET (procedencia y subconjunto exacto en
`worker/tools/README.md`):

- **Roslyn** (`worker/tools/roslyn_net472/`, ~14 MB): extraído del paquete
  NuGet `Microsoft.Net.Compilers.Toolset` 5.13.0 (subdirectorio
  `tasks/net472/`), de Microsoft/.NET Foundation bajo **licencia MIT**
  (`license type="expression"` MIT en su nuspec; el propio `csc.rsp` del
  paquete cita "Licensed to the .NET Foundation under one or more
  agreements. The .NET Foundation licenses this file to you under the MIT
  license"). Texto MIT: https://licenses.nuget.org/MIT y el LICENSE del
  repo https://github.com/dotnet/roslyn. Es el compilador `csc.exe` que
  corre en .NET Framework 4.8 (sin runtime .NET Core).
- **Reference assemblies de .NET Framework 4.8**
  (`worker/tools/ref_net48/`, ~4.3 MB): `mscorlib.dll`, `System.dll` y
  `System.Core.dll` (las únicas 3 que usa el código del worker) extraídas
  del paquete NuGet `Microsoft.NETFramework.ReferenceAssemblies.net48`
  1.0.3 (Microsoft; licencia MIT según su `licenseUrl`
  https://github.com/Microsoft/dotnet/blob/master/LICENSE;
  `requireLicenseAcceptance=false`). Son ensamblados de REFERENCIA
  (compile-only), no el runtime.

## Binarios empaquetados (`artefactos/linux-64/`)

- `demo` y `fake_worker` (PyInstaller 6.22.3, `--onefile`): embeben el
  intérprete CPython 3.13.5 (Python Software Foundation License) y el
  código de `demo_app` (únicamente biblioteca estándar; SIN paquetes de
  terceros). El bootloader de PyInstaller es GPLv2-or-later con una
  excepción especial que permite usarlo para construir y distribuir
  programas no libres (incluidos los comerciales).
- `TiaWorker.exe` NO es autónomo: se distribuye junto a las DLLs de
  runtime que necesita — `Newtonsoft.Json.dll` 13.0.3 (MIT, © James
  Newton-King) y las DLLs del resolvedor `Siemens.Collaboration.Net.*` con
  sus dependencias `System.*.dll` (Royalty-free Siemens Software, sección
  anterior; los paquetes `System.*` de Microsoft son MIT). Las DLLs de la
  API de Openness (`Siemens.Engineering.*`) NO se distribuyen
  (Copy Local=false).