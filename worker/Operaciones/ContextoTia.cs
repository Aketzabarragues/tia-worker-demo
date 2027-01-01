// Estado del worker ENTRE mensajes: portal, proyecto, transacción viva.
//
// FICHERO PROPIO A PROPÓSITO (límite de carga de Openness): esta clase es
// la que transporta los tipos Openness (TiaPortal, Project, ExclusiveAccess,
// Transaction) en sus campos. Sólo debe cargarse desde Program.EjecutarBucle
// (marcado NoInlining), cuyo cuerpo se compila DESPUÉS de que
// Resolucion.Registrar haya registrado el AssemblyResolve como primera
// instrucción de Main (contrato SKILL.md:44-49: registrar el evento antes
// de referenciar CUALQUIER tipo Openness, incluidos parámetros, tipos de
// retorno y propiedades de clase). Tenerla en su propio fichero hace el
// límite auditable de un vistazo: quien toque estos campos debe pasar por
// EjecutarBucle.
//
// La transacción vive aquí (ExclusiveAccess + Transaction) hasta confirmar,
// revertir, o el rollback de fin de stdin / muerte del proceso padre.
// Rollback canónico: Dispose SIN CommitOnDispose (informe sección 3,
// SKILL.md:230-234); CommitOnDispose es obligatorio para persistir
// (SKILL.md:228-230). `.Commit()` directo NO EXISTE en las referencias.
using System;
using Siemens.Engineering;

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
        // Fase 2 (cancelar): bandera que los lotes consultan ENTRE elementos.
        // volatile: la pone el hilo lector de stdin y la lee el hilo principal.
        public volatile bool Cancelado;
        // Serializa escrituras a stdout (respuestas del hilo principal,
        // eventos de progreso y respuesta de 'cancelar' del hilo lector).
        public readonly object BloqueoSalida = new object();
        // Serializa LiberarTodo/LiberarPortal: ProcessExit y CancelKeyPress
        // pueden dispararse mientras el hilo principal libera (fin de stdin),
        // y un Dispose doble de la misma transaccion/portal no es seguro.
        private readonly object _bloqueoLiberacion = new object();

        // Libera transacción y acceso SIN confirmar (= rollback). Idempotente:
        // lo llaman revertir, el fin de stdin y ProcessExit.
        public void LiberarTodo(string motivo)
        {
            lock (_bloqueoLiberacion)
            {
            Transaction transaccion = Transaccion;
            ExclusiveAccess acceso = Acceso;
            string texto = TextoTransaccion;
            Transaccion = null;
            Acceso = null;
            TextoTransaccion = null;
            try
            {
                if (transaccion != null)
                {
                    transaccion.Dispose(); // Transaction.Dispose: Core.cs:273
                    // Solo el texto cambia: confirmar ya hizo
                    // CommitOnDispose antes; el resto es rollback.
                    if (motivo == "confirmada")
                    {
                        Console.Error.WriteLine("TIA worker: transacción confirmada: " + texto);
                    }
                    else if (motivo == "revertida")
                    {
                        Console.Error.WriteLine("TIA worker: transacción revertida (rollback): " + texto);
                    }
                    else if (motivo == "stdin_cerrado")
                    {
                        Console.Error.WriteLine("TIA worker: transacción liberada sin confirmar (stdin cerrado) = rollback: " + texto);
                    }
                    else
                    {
                        Console.Error.WriteLine("TIA worker: transacción liberada sin confirmar (" +
                            motivo + ") = rollback: " + texto);
                    }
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
                    acceso?.Dispose(); // ExclusiveAccess.Dispose: Core.cs:57
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: error al liberar el acceso exclusivo (" +
                        exc.Message + ")");
                }
            }
            }
        }

        // Libera el portal Openness: TiaPortal es IDisposable (Core.cs:229;
        // Dispose en Core.cs:241). LO LLAMAN fin de stdin, ProcessExit,
        // CancelKeyPress y conectar; NO lo llaman confirmar/revertir (la
        // sesión sigue viva tras confirmar).
        public void LiberarPortal()
        {
            lock (_bloqueoLiberacion)
            {
            TiaPortal portal = Portal;
            Portal = null;
            Proyecto = null;
            RutaProyecto = null;
            if (portal == null)
            {
                return;
            }
            try
            {
                portal.Dispose(); // Core.cs:241
                Console.Error.WriteLine("TIA worker: portal liberado");
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error al liberar el portal (" +
                    exc.Message + ")");
            }
            }
        }
    }
}