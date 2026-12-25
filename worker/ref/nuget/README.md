# Fuentes citables de los paquetes NuGet de Siemens

Copias de los `.nupkg` oficiales de NuGet (descargados 2026-12-25) para que
los comentarios del código citen ficheros del repo, no URLs volátiles.
Licencia de los paquetes: `LICENSE_NuGet.org.md` (condiciones Royalty-free
de Siemens AG, `requireLicenseAcceptance`; ver NOTICE.md).

- `ReferenceSiemensEngineeringAssemblies.targets` — de
  `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347
  (ruta del paquete: `targets/ReferenceSiemensEngineeringAssemblies.targets`).
  Decide el origen de las referencias Siemens.Engineering.*:
  `SiemensEngineeringDirectory` (prioridad), registro HKLM,
  `TiaPortalLocation`, `tools/` del paquete (no existe en esta versión).
- `README_Packages.Openness.md` — README oficial del mismo paquete.
- `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.xml` — XML doc de
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256
  (ruta del paquete: `lib/net48/...Resolver.xml`): firmas y summaries de
  `GlobalExtensions.Openness`, `OpennessMarkerExtensions.Initialize`, etc.
- `README_Openness.Resolver.md` — README oficial del resolvedor: literal de
  uso `Api.Global.Openness().Initialize();` y fuentes de detección en
  runtime (registro, procesos, `TiaPortalLocation`).

Repos de los paquetes (Siemens AG):
- https://github.com/tia-portal-applications/tia-portal-openness-packages
- https://github.com/tia-portal-applications/tia-portal-openness-assembly-resolver