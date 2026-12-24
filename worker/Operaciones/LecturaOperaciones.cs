// Operaciones de lectura (habilitadas por defecto).
//
// Literales de Openness citados del informe 01_patrones_openness.md:
//   TiaPortal.GetProcesses(): Core.cs:239; TiaPortalProcess.Id/.Mode/
//   .ProjectPath/.Attach(): Core.cs:254-258; Projects.Open(FileInfo):
//   Core.cs:223,233 y TiaPortalSession.cs:770; PlcBlock.Name/.Number/
//   .ProgrammingLanguage: Blocks.cs:64-73; Export(FileInfo,
//   ExportOptions.None): Blocks.cs:76 y BlockExporter.cs:113.
// Las rutas NO citadas (Project -> PlcSoftwares -> bloques, bibliotecas)
// usan reflexión y están anotadas en docs/NO_VERIFICADO.md.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using Siemens.Engineering;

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
            PortalRequerido();
            string nombre = null;
            if (Contexto.Proyecto != null)
            {
                nombre = NombreDe(Contexto.Proyecto);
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
            Project proyecto = ProyectoRequerido();
            object softwares = ObtenerPropiedad(proyecto, "PlcSoftwares"); // ruta NO citada
            var nombres = new List<object>();
            foreach (object software in Enumerar(softwares))
            {
                nombres.Add(NombreDe(software));
            }
            return new Dictionary<string, object> { ["plcs"] = nombres };
        }

        public object ListarBloques(Peticion peticion)
        {
            string plc = peticion.TextoRequerido("plc");
            object software = PlcRequerido(plc);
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

        public object ListarBibliotecas()
        {
            Project proyecto = ProyectoRequerido();
            // Ruta a bibliotecas NO está en el informe: se busca por reflexión
            // cualquier propiedad cuyo nombre contenga "Libr" (NO_VERIFICADO).
            foreach (PropertyInfo propiedad in proyecto.GetType().GetProperties())
            {
                if (propiedad.Name.IndexOf("Libr", StringComparison.OrdinalIgnoreCase) < 0)
                {
                    continue;
                }
                object valor;
                try
                {
                    valor = propiedad.GetValue(proyecto, null);
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: propiedad " + propiedad.Name +
                        " ilegible (" + exc.Message + ")");
                    continue;
                }
                if (valor is IEnumerable coleccion)
                {
                    var nombres = new List<object>();
                    foreach (object item in coleccion)
                    {
                        nombres.Add(NombreDe(item));
                    }
                    return new Dictionary<string, object> { ["bibliotecas"] = nombres };
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                "no se pudo localizar la colección de bibliotecas (ruta no verificada " +
                "contra el informe; ver docs/NO_VERIFICADO.md)");
        }

        public object ExportarBloque(Peticion peticion)
        {
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string carpeta = peticion.TextoRequerido("carpeta");
            object software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            Directory.CreateDirectory(carpeta);
            string xmlPath = Path.Combine(carpeta, plc + "_" + bloque + ".xml");
            // Export(FileInfo, ExportOptions.None): Blocks.cs:76; uso BlockExporter.cs:113
            objetivo.Export(new FileInfo(xmlPath), ExportOptions.None);
            return new Dictionary<string, object> { ["ruta"] = xmlPath };
        }

        public object Dormir(Peticion peticion)
        {
            double segundos = peticion.NumeroRequerido("segundos");
            if (segundos < 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'segundos' debe ser un número >= 0");
            }
            Thread.Sleep((int)(segundos * 1000));
            return new Dictionary<string, object> { ["durmio"] = segundos };
        }
    }
}