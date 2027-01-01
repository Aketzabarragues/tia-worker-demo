// Operaciones de proyecto: abrir_proyecto. Replica
// zc_suite/tia_ops/proyecto.py:22 abrir_proyecto. La app NO porta
// save_project/close_project: no se implementan.
using System;
using System.Collections.Generic;
using System.IO;
using Siemens.Engineering;

namespace TiaWorker.Operaciones
{
    public sealed class ProyectoOperaciones : OperacionBase
    {
        public ProyectoOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        // Replica zc_suite/tia_ops/proyecto.py:22 abrir_proyecto: valida
        // que el fichero existe en disco ANTES de abrir.
        public object AbrirProyecto(Peticion peticion)
        {
            ExigirResolvedor();
            string ruta = peticion.TextoRequerido("ruta");
            if (string.IsNullOrWhiteSpace(ruta))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere la ruta del proyecto.");
            }
            if (!File.Exists(ruta))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "El archivo de proyecto no existe: '" + ruta + "'.");
            }
            TiaPortal portal = PortalRequerido();
            try
            {
                Contexto.Proyecto = portal.Projects.Open(new FileInfo(ruta)); // Core.cs:223,233
            }
            catch (Exception exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "No se pudo abrir el proyecto '" + ruta + "': " + exc.Message);
            }
            Contexto.RutaProyecto = ruta;
            return new Dictionary<string, object> { ["abierto"] = true, ["ruta"] = ruta };
        }
    }
}
