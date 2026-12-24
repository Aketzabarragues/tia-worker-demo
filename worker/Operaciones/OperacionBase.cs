// Estado del worker ENTRE mensajes y helpers compartidos por las operaciones.
//
// La transacción vive aquí (ExclusiveAccess + Transaction) hasta confirmar,
// revertir, o el rollback de fin de stdin / muerte del proceso padre.
// Rollback canónico: Dispose SIN CommitOnDispose (informe sección 3,
// SKILL.md:230-234); CommitOnDispose es obligatorio para persistir
// (SKILL.md:228-230). `.Commit()` directo NO EXISTE en las referencias.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Siemens.Engineering;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class ContextoTia
    {
        public bool PermitirEscritura { get; set; }
        public bool PermitirCrear { get; set; }
        public TiaPortal Portal { get; set; }
        public Project Proyecto { get; set; }
        public string RutaProyecto { get; set; }
        public ExclusiveAccess Acceso { get; set; }
        public Transaction Transaccion { get; set; }
        public string TextoTransaccion { get; set; }

        // Libera transacción y acceso SIN confirmar (= rollback). Idempotente:
        // lo llaman revertir, el fin de stdin y ProcessExit.
        public void LiberarTodo(string motivo)
        {
            Transaction transaccion = Transaccion;
            ExclusiveAccess acceso = Acceso;
            Transaccion = null;
            Acceso = null;
            TextoTransaccion = null;
            try
            {
                if (transaccion != null)
                {
                    transaccion.Dispose();
                    Console.Error.WriteLine("TIA worker: transacción liberada sin confirmar (" +
                        motivo + ") = rollback");
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error al liberar la transacción (" +
                    exc.Message + ")");
            }
            finally
            {
                try
                {
                    acceso?.Dispose();
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: error al liberar el acceso exclusivo (" +
                        exc.Message + ")");
                }
            }
        }
    }

    public abstract class OperacionBase
    {
        protected ContextoTia Contexto { get; }

        protected OperacionBase(ContextoTia contexto)
        {
            Contexto = contexto;
        }

        protected TiaPortal PortalRequerido()
        {
            if (Contexto.Portal == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.NoConectado,
                    "no hay portal conectado; usa 'conectar' primero");
            }
            return Contexto.Portal;
        }

        protected Project ProyectoRequerido()
        {
            PortalRequerido();
            if (Contexto.Proyecto == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ProyectoNoDisponible,
                    "no hay proyecto disponible en el portal conectado");
            }
            return Contexto.Proyecto;
        }

        protected void EscrituraRequerida()
        {
            if (!Contexto.PermitirEscritura)
            {
                throw new ErrorWorkerExcepcion(TiposError.EscrituraNoPermitida,
                    "escritura_no_permitida: relanza el worker con --permitir-escritura " +
                    "(solo contra un proyecto de prueba copiado)");
            }
        }

        protected Transaction TransaccionRequerida()
        {
            if (Contexto.Transaccion == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.TransaccionNoActiva,
                    "no hay transacción activa");
            }
            return Contexto.Transaccion;
        }

        // En modo siemens con el resolvedor no determinable, las operaciones
        // que tocan Openness devuelven error claro en vez de morir.
        protected void ExigirResolvedor()
        {
            if (Resolucion.ErrorDeConfiguracion != null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ResolvedorNoDisponible,
                    Resolucion.ErrorDeConfiguracion);
            }
        }

        // --- Helpers de reflexión para rutas que NO están en el informe ---
        // (Project -> PlcSoftwares -> bloques, bibliotecas, propiedades de
        // PlcBlock): ver docs/NO_VERIFICADO.md. Los miembros citables
        // (PlcBlock.Name/Number/ProgrammingLanguage/Export) se usan tipados.

        protected static object ObtenerPropiedad(object objeto, string nombre)
        {
            PropertyInfo propiedad = objeto.GetType().GetProperty(nombre);
            if (propiedad != null)
            {
                return propiedad.GetValue(objeto, null);
            }
            if (objeto is IEngineeringObject ingenieria)
            {
                // Accesor genérico citable: Core.cs:242; uso CrossReferenceReader.cs:398
                try
                {
                    return ingenieria.GetAttribute(nombre);
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: GetAttribute('" + nombre + "') falló (" +
                        exc.Message + ")");
                }
            }
            return null;
        }

        protected static List<object> Enumerar(object coleccion)
        {
            if (coleccion is IEnumerable enumerable)
            {
                var lista = new List<object>();
                foreach (object item in enumerable)
                {
                    lista.Add(item);
                }
                return lista;
            }
            throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                "la propiedad consultada no es una colección enumerable (ruta no verificada " +
                "contra el informe; ver docs/NO_VERIFICADO.md)");
        }

        protected static string NombreDe(object objeto)
        {
            object nombre = ObtenerPropiedad(objeto, "Name");
            return nombre as string ?? Convert.ToString(nombre);
        }

        protected object PlcRequerido(string nombre)
        {
            Project proyecto = ProyectoRequerido();
            // Ruta Project -> PlcSoftwares NO está en el informe: reflexión.
            object softwares = ObtenerPropiedad(proyecto, "PlcSoftwares");
            foreach (object software in Enumerar(softwares))
            {
                if (string.Equals(NombreDe(software), nombre, StringComparison.Ordinal))
                {
                    return software;
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.PlcNoEncontrado,
                "no existe el PLC '" + nombre + "'");
        }

        // Recorre PlcSoftware -> colección de bloques probando nombres por
        // reflexión; la ruta exacta NO está en el informe (NO_VERIFICADO).
        protected static List<PlcBlock> BloquesDelPlc(object plcSoftware)
        {
            foreach (string nombre in new[] { "PlcBlocks", "PlcBlockGroup", "Blocks" })
            {
                object valor = ObtenerPropiedad(plcSoftware, nombre);
                if (valor == null)
                {
                    continue;
                }
                if (valor is IEnumerable coleccion && !(valor is string))
                {
                    return FiltrarBloques(coleccion);
                }
                // PlcBlockGroup.Blocks: Blocks.cs:95-99
                object blocks = ObtenerPropiedad(valor, "Blocks");
                if (blocks is IEnumerable anidada)
                {
                    return FiltrarBloques(anidada);
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                "no se pudo localizar la colección de bloques del PLC (ruta no verificada " +
                "contra el informe; ver docs/NO_VERIFICADO.md)");
        }

        protected static PlcBlock BuscarBloque(object plcSoftware, string nombre)
        {
            foreach (PlcBlock bloque in BloquesDelPlc(plcSoftware))
            {
                if (string.Equals(bloque.Name, nombre, StringComparison.Ordinal))
                {
                    return bloque;
                }
            }
            return null;
        }

        private static List<PlcBlock> FiltrarBloques(IEnumerable coleccion)
        {
            var bloques = new List<PlcBlock>();
            foreach (object item in coleccion)
            {
                if (item is PlcBlock bloque)
                {
                    bloques.Add(bloque);
                }
            }
            return bloques;
        }
    }
}