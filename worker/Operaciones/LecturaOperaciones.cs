// Operaciones de lectura (habilitadas por defecto).
//
// Literales de Openness citados del informe 01_patrones_openness.md:
//   TiaPortal.GetProcesses(): Core.cs:239; TiaPortalProcess.Id/.Mode/
//   .ProjectPath/.Attach(): Core.cs:254-258; Projects.Open(FileInfo):
//   Core.cs:223,233 y TiaPortalSession.cs:770; PlcBlock.Name/.Number/
//   .ProgrammingLanguage: Blocks.cs:64-73; Export(FileInfo,
//   ExportOptions.None): Blocks.cs:76 y BlockExporter.cs:113.
// Las rutas de PLCs/bloques/bibliotecas están verificadas contra los stubs
// de referencia (cada llamada cita su fuente); lo que sigue sin verificar
// está anotado en docs/NO_VERIFICADO.md.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using Siemens.Engineering;
using Siemens.Engineering.Library;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class LecturaOperaciones : OperacionBase
    {
        public LecturaOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        public object Ping()
        {
            bool tiaDetectada = Directory.Exists(Resolucion.RutaInstalacion) &&
                File.Exists(Path.Combine(Resolucion.RutaInstalacion, "Siemens.Engineering.Base.dll"));
            string resolvedor = Resolucion.Modo;
            if (Resolucion.ErrorDeConfiguracion != null)
            {
                resolvedor += " (error: " + Resolucion.ErrorDeConfiguracion + ")";
            }
            return new Dictionary<string, object>
            {
                ["version"] = Protocolo.VersionWorker,
                ["entorno"] = ".NET " + Environment.Version,
                ["resolvedor"] = resolvedor,
                ["pid"] = Process.GetCurrentProcess().Id,
                ["ruta_instalacion_tia"] = Resolucion.RutaInstalacion,
                ["tia_detectada"] = tiaDetectada,
            };
        }

        public object Portales()
        {
            ExigirResolvedor();
            // TiaPortal.GetProcesses(): Core.cs:239
            var procesos = TiaPortal.GetProcesses();
            var lista = new List<object>();
            foreach (TiaPortalProcess proceso in procesos)
            {
                lista.Add(new Dictionary<string, object>
                {
                    ["pid"] = proceso.Id, // Core.cs:254
                    ["modo"] = proceso.Mode.ToString(), // Core.cs:255
                    ["proyecto"] = proceso.ProjectPath != null
                        ? proceso.ProjectPath.FullName // Core.cs:256
                        : null,
                });
            }
            return new Dictionary<string, object> { ["procesos"] = lista };
        }

        public object Conectar(Peticion peticion)
        {
            ExigirResolvedor();
            int pid = peticion.EnteroRequerido("pid");
            // Filtrar por Id exacto y Attach: RecoveryProgram.cs:311-313
            TiaPortalProcess proceso = TiaPortal.GetProcesses()
                .Where(p => p.Id == pid).FirstOrDefault();
            if (proceso == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.PidNoEncontrado,
                    "no hay proceso TIA con pid " + pid);
            }
            // Liberar la sesión anterior antes de adjuntarse a otro portal:
            // TiaPortal es IDisposable (Core.cs:229) y cada Attach sin Dispose
            // filtra una sesión Openness. LiberarTodo revierte cualquier
            // transacción viva del portal viejo.
            Contexto.LiberarTodo("conectar");
            Contexto.LiberarPortal();
            Contexto.Portal = proceso.Attach(); // Core.cs:258
            Contexto.RutaProyecto = proceso.ProjectPath != null
                ? proceso.ProjectPath.FullName
                : null;
            // El proyecto abierto se recupera abriéndolo por ruta (patrón
            // TiaPortalSession.cs:770). Si TIA ya lo tiene abierto, Open puede
            // devolver el proyecto existente o fallar: comportamiento a anotar
            // en docs/PRUEBAS_WINDOWS.md.
            if (Contexto.RutaProyecto != null)
            {
                try
                {
                    Contexto.Proyecto = Contexto.Portal.Projects.Open(
                        new FileInfo(Contexto.RutaProyecto)); // Core.cs:223,233
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: no se pudo obtener el proyecto abierto (" +
                        exc.Message + ")");
                    Contexto.Proyecto = null;
                }
            }
            return new Dictionary<string, object>
            {
                ["pid"] = pid,
                ["proyecto"] = Contexto.RutaProyecto,
                ["modo"] = proceso.Mode.ToString(),
            };
        }

        public object ProyectoInfo()
        {
            ExigirResolvedor();
            PortalRequerido();
            string nombre = null;
            if (Contexto.Proyecto != null)
            {
                nombre = Contexto.Proyecto.Name; // Project.Name: Core.cs:209
            }
            else if (Contexto.RutaProyecto != null)
            {
                nombre = Path.GetFileNameWithoutExtension(Contexto.RutaProyecto);
            }
            return new Dictionary<string, object>
            {
                ["nombre"] = nombre,
                ["ruta"] = Contexto.RutaProyecto,
            };
        }

        public object ListarPlcs()
        {
            ExigirResolvedor();
            var plcs = new List<object>();
            // Ruta verificada: OperacionBase.PlcsDelProyecto recorre Devices
            // (Core.cs:197) Y DeviceGroups recursivo (Core.cs:196; Hardware.cs:
            // 69, 99-109): los PLC bajo grupos de dispositivos ya no se pierden.
            foreach (PlcEncontrado plc in PlcsDelProyecto())
            {
                plcs.Add(new Dictionary<string, object>
                {
                    ["nombre"] = plc.Software.Name, // PlcSoftware.Name: Software.cs:52
                    ["grupo"] = plc.Grupo,
                    ["ruta"] = plc.Ruta,
                });
            }
            return new Dictionary<string, object> { ["plcs"] = plcs };
        }

        public object ListarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            var lista = new List<object>();
            foreach (PlcBlock bloque in BloquesDelPlc(software))
            {
                // Miembros citables: Blocks.cs:64-73
                lista.Add(new Dictionary<string, object>
                {
                    ["nombre"] = bloque.Name,
                    ["numero"] = bloque.Number,
                    ["lenguaje"] = bloque.ProgrammingLanguage.ToString(),
                });
            }
            return new Dictionary<string, object> { ["bloques"] = lista };
        }

        public object ListarAtributos(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            // GetAttributeInfos(): IEngineeringObject (Core.cs:91) →
            // IList<EngineeringAttributeInfo>; Name (Core.cs:31) y AccessMode
            // (Core.cs:32). PlcBlock implementa IEngineeringObject en el stub
            // (Blocks.cs:62), pero se comprueba por si el ensamblado real cambia.
            if (!(objetivo is IEngineeringObject ingenieria))
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el bloque " + plc + "/" + bloque + " no expone IEngineeringObject; " +
                    "no se pueden enumerar atributos");
            }
            var atributos = new List<object>();
            foreach (EngineeringAttributeInfo info in ingenieria.GetAttributeInfos()) // Core.cs:91
            {
                atributos.Add(new Dictionary<string, object>
                {
                    ["nombre"] = info.Name, // Core.cs:31
                    ["acceso"] = DescribirAcceso(info.AccessMode), // Core.cs:32
                });
            }
            return new Dictionary<string, object> { ["atributos"] = atributos };
        }

        // Mapeo PROPIO del demo (no es API Openness) del enum del stub
        // EngineeringAttributeAccessMode (Core.cs:22-27: None=0, Read=1,
        // Write=2, ReadWrite=3) a strings del protocolo. Un valor fuera de
        // esos cuatro se informa como número.
        private static object DescribirAcceso(EngineeringAttributeAccessMode modo)
        {
            switch (modo)
            {
                case EngineeringAttributeAccessMode.None: return "ninguno";
                case EngineeringAttributeAccessMode.Read: return "solo_lectura";
                case EngineeringAttributeAccessMode.Write: return "solo_escritura";
                case EngineeringAttributeAccessMode.ReadWrite: return "lectura_y_escritura";
                default: return (int)modo;
            }
        }

        public object ListarBibliotecas()
        {
            ExigirResolvedor();
            TiaPortal portal = PortalRequerido();
            Project proyecto = ProyectoRequerido();
            var bibliotecas = new List<object>();
            // Globales: TiaPortal.GlobalLibraries (Core.cs:231;
            // GlobalLibraryComposition : IEnumerable<GlobalLibrary>, Library.cs:93;
            // GlobalLibrary.Name, Library.cs:59).
            foreach (GlobalLibrary biblioteca in portal.GlobalLibraries)
            {
                bibliotecas.Add(new Dictionary<string, object>
                {
                    ["nombre"] = biblioteca.Name,
                    ["tipo"] = "global",
                });
            }
            // Biblioteca del proyecto: Project.ProjectLibrary (Core.cs:180;
            // Library.cs:66). ProjectLibrary NO declara Name en el stub: vía
            // IEngineeringObject.GetAttribute (Core.cs:89).
            string nombreProyecto = null;
            try
            {
                nombreProyecto = ((IEngineeringObject)proyecto.ProjectLibrary)
                    .GetAttribute("Name") as string;
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetAttribute('Name') de " +
                    "ProjectLibrary falló (" + exc.Message + ")");
            }
            bibliotecas.Add(new Dictionary<string, object>
            {
                ["nombre"] = nombreProyecto,
                ["tipo"] = "proyecto",
            });
            return new Dictionary<string, object> { ["bibliotecas"] = bibliotecas };
        }

        public object ExportarBloque(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string carpeta = peticion.TextoRequerido("carpeta");
            if (carpeta.Trim().Length == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'carpeta' debe ser una ruta no vacía");
            }
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            string xmlPath = Path.Combine(carpeta, plc + "_" + bloque + ".xml");
            // No sobrescribir en silencio un fichero existente.
            if (File.Exists(xmlPath))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el destino ya existe: " + xmlPath + " (exportar_bloque no " +
                    "sobrescribe; usa otra carpeta o borra el fichero)");
            }
            Directory.CreateDirectory(carpeta);
            // Export(FileInfo, ExportOptions.None): Blocks.cs:76; uso BlockExporter.cs:113
            objetivo.Export(new FileInfo(xmlPath), ExportOptions.None);
            // El contrato (PROTOCOLO.md, caso C8) exige el tamaño del fichero.
            long bytes = new FileInfo(xmlPath).Length;
            return new Dictionary<string, object> { ["ruta"] = xmlPath, ["bytes"] = bytes };
        }

        public object Dormir(Peticion peticion)
        {
            double segundos = peticion.NumeroRequerido("segundos");
            // Tope: (int)(segundos * 1000) desborda int pasados ~2147483 s y
            // caía en error_interno; 3600 s (1 h) sobra para una demo.
            if (segundos < 0 || segundos > 3600)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'segundos' debe ser un número entre 0 y 3600");
            }
            Thread.Sleep((int)(segundos * 1000));
            return new Dictionary<string, object> { ["durmio"] = segundos };
        }
    }
}