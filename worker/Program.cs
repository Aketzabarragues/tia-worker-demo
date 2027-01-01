// Bucle del worker: una línea JSON por mensaje en stdin/stdout, UTF-8.
//
// ORDEN DEL RESOLVEDOR (contrato SKILL.md:44-49: "register the event before
// any Openness type is referenced. This includes method parameters, return
// types, and class properties — not just method bodies"):
//   1. Main registra el AssemblyResolve como PRIMERA instrucción, leyendo el
//      modo de sus args (Resolucion.Registrar).
//   2. Todo lo que transporta tipos Openness (ContextoTia con sus campos
//      TiaPortal/Project/ExclusiveAccess/Transaction y las clases de
//      operaciones) se instancia dentro de EjecutarBucle, marcado
//      NoInlining: el JIT de Main NO resuelve esos tipos; EjecutarBucle se
//      compila sólo al ser llamado, con el resolvedor ya activo.
// DESVÍA del patrón citado (SKILL.md:48-50 recomienda constructor estático
// de Program): el ctor estático no acota qué IL se compila antes de la
// primera instrucción de Main; si Main referenciara ContextoTia o las
// operaciones directamente, su propia compilación las resolvería con los
// tipos Openness de sus campos. Main-first + NoInlining hace el orden
// explícito y verificable.
//
// Patrón de bucle citado del informe 01_patrones_openness.md sección 6
// (OpennessWorker/Program.cs):
//   - Console.InputEncoding/OutputEncoding = UTF8 (Program.cs:48-49)
//   - while ((line = Console.In.ReadLine()) is not null) (Program.cs:58)
//   - Console.Out.WriteLine(JsonSerializer.Serialize(...)) + Flush
//     (Program.cs:61-62); stdout SOLO respuestas, stderr SOLO logs
//     (Program.cs:51).
//
// LIMITACIÓN net48 (ver docs/NO_VERIFICADO.md): no existe
// PosixSignalRegistration, así que la muerte del proceso padre se cubre con
// ProcessExit + Console.CancelKeyPress + fin de stdin. Un kill duro
// (TerminateProcess) no puede interceptarse: TIA Portal deshace lo no
// confirmado por su cuenta al perder la sesión de Openness.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using System.Threading;
using TiaWorker.Operaciones;

namespace TiaWorker
{
    public static class Program
    {
        public static int Main(string[] args)
        {
            // PRIMERA instrucción: el resolvedor queda activo antes de que
            // ningún JIT resuelva tipos Openness (SKILL.md:44-49). Main no
            // referencia NINGÚN tipo Openness ni tipo que los transporte.
            Resolucion.Registrar(Resolucion.ObtenerModoDesdeArgs(args));
            try
            {
                return EjecutarBucle(args);
            }
            catch (Exception exc)
            {
                // Un fallo fatal NO debe morir en silencio ni romper el
                // protocolo: el motivo va a stderr (stdout queda reservado a
                // las respuestas JSON) y el código de salida es ≠ 0. Antes,
                // una excepción aquí (p. ej. la comprobación de versión del
                // resolvedor) mataba el proceso sin responder a ping y el
                // cliente veía worker_muerto sin explicación.
                Console.Error.WriteLine("TIA worker: fallo fatal al arrancar el bucle: " + exc);
                return 2;
            }
        }

        // NoInlining: impide que el JIT de Main copie este cuerpo (con sus
        // referencias a ContextoTia/LecturaOperaciones/EscrituraOperaciones,
        // que arrastran los tipos Openness de sus campos) a la compilación
        // de Main. Las suscripciones a CancelKeyPress/ProcessExit viven AQUÍ
        // y no en Main porque sus closures referencian 'contexto': suscribir
        // desde Main resolvería tipos Openness antes de tiempo.
        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int EjecutarBucle(string[] args)
        {
            try
            {
                Console.InputEncoding = new UTF8Encoding(false); // OpennessWorker/Program.cs:48-49
                Console.OutputEncoding = new UTF8Encoding(false);
            }
            catch (Exception exc)
            {
                // En .NET Framework estos setters pueden lanzar IOException con
                // stdin en pipe: morir aquí mataría el worker sin responder
                // JSON. Degradar con aviso a stderr y continuar.
                Console.Error.WriteLine("TIA worker: no se pudo fijar la codificación " +
                    "UTF-8 de la consola (" + exc.Message + "); se continúa con la " +
                    "codificación del sistema");
            }

            bool permitirEscritura = ArgsTiene(args, "--permitir-escritura");
            bool permitirCrear = ArgsTiene(args, "--permitir-crear");
            var contexto = new ContextoTia
            {
                PermitirEscritura = permitirEscritura,
                PermitirCrear = permitirCrear,
            };
            var lecturas = new LecturaOperaciones(contexto);
            var escrituras = new EscrituraOperaciones(contexto);
            var bloques = new BloquesOperaciones(contexto, escrituras);
            var constantes = new ConstantesOperaciones(contexto);
            var compilaciones = new CompilarOperaciones(contexto);
            var exportarImportar = new ExportarImportarOperaciones(contexto);
            var proyectos = new ProyectoOperaciones(contexto);

            Console.CancelKeyPress += (sender, evento) =>
            {
                // CTRL_C / CTRL_BREAK: liberar la sesion Openness antes de
                // salir; Cancel=true toma el control (no se termina por
                // defecto) y Exit dispara ProcessExit, cuya liberacion es
                // idempotente gracias al lock de ContextoTia.
                evento.Cancel = true;
                contexto.LiberarTodo("cancel_key_press");
                contexto.LiberarPortal(); // TiaPortal : IDisposable, Core.cs:229
                Environment.Exit(1);
            };
            AppDomain.CurrentDomain.ProcessExit += (sender, evento) =>
            {
                contexto.LiberarTodo("process_exit");
                contexto.LiberarPortal();
            };

            // HILO LECTOR DE STDIN (solo transporte, NUNCA toca Openness):
            // lee stdin en paralelo y, si la peticion es 'cancelar', pone el
            // flag y responde al instante; cualquier otra linea se encola y
            // el hilo principal la procesa en orden. Asi 'cancelar' se atiende
            // durante una operacion larga y ComprobarCancelacion() lo ve
            // entre elementos. Solo el hilo principal habla con Openness.
            var colaEntrada = new BlockingCollection<string>();
            var lector = new Thread(() => LeerEntradas(colaEntrada, contexto));
            lector.IsBackground = true;
            lector.Start();
            try
            {
                foreach (string linea in colaEntrada.GetConsumingEnumerable())
                {
                    Respuesta respuesta = Procesar(linea, lecturas, escrituras,
                        bloques, constantes, compilaciones, exportarImportar,
                        proyectos, contexto);
                    lock (contexto.BloqueoSalida)
                    {
                        Console.Out.WriteLine(Protocolo.SerializarRespuesta(respuesta)); // Program.cs:61
                        Console.Out.Flush(); // Program.cs:62
                    }
                }
            }
            catch (IOException exc)
            {
                // El proceso padre murió y el pipe de stdin se rompió.
                Console.Error.WriteLine("TIA worker: stdin roto (" + exc.Message + ")");
            }
            contexto.LiberarTodo("stdin_cerrado");
            contexto.LiberarPortal(); // también al salir del bucle por fin de stdin
            return 0;
        }

        // Lee stdin hasta EOF. 'cancelar' se atiende aqui (flag + respuesta
        // inmediata, con el id de la peticion); el resto se encola intacto
        // para el hilo principal. Una linea que no se descodifica se encola
        // tal cual: Procesar responde mensaje_invalido, como antes.
        private static void LeerEntradas(BlockingCollection<string> cola, ContextoTia contexto)
        {
            try
            {
                string linea;
                while ((linea = Console.In.ReadLine()) != null) // Program.cs:58
                {
                    linea = QuitarBomInicial(linea);
                    if (string.IsNullOrWhiteSpace(linea))
                    {
                        continue;
                    }
                    Peticion peticion = null;
                    try
                    {
                        peticion = Protocolo.DeserializarPeticion(linea);
                    }
                    catch (Exception exc)
                    {
                        Console.Error.WriteLine("TIA worker: linea no descodificable, " +
                            "se encola para respuesta mensaje_invalido (" + exc.Message + ")");
                    }
                    if (peticion != null && peticion.Op == Protocolo.Cancelar)
                    {
                        contexto.Cancelado = true;
                        lock (contexto.BloqueoSalida)
                        {
                            Console.Out.WriteLine(Protocolo.SerializarRespuesta(
                                Respuesta.Exito(peticion.Id,
                                    new Dictionary<string, object> { ["cancelado"] = true })));
                            Console.Out.Flush();
                        }
                    }
                    else
                    {
                        cola.Add(linea);
                    }
                }
            }
            catch (IOException exc)
            {
                Console.Error.WriteLine("TIA worker: stdin roto (" + exc.Message + ")");
            }
            finally
            {
                cola.CompleteAdding();
            }
        }

        // Quita todos los U+FEFF iniciales de la línea (BOM UTF-8 que
        // Console.In dejó dentro de la línea); el resto de la línea queda
        // intacto.
        private static string QuitarBomInicial(string linea)
        {
            while (linea.Length > 0 && linea[0] == '\uFEFF')
            {
                linea = linea.Substring(1);
            }
            return linea;
        }

        private static bool ArgsTiene(string[] args, string flag)
        {
            foreach (string arg in args)
            {
                if (string.Equals(arg, flag, StringComparison.OrdinalIgnoreCase))
                {
                    return true;
                }
            }
            return false;
        }

        // UN error por petición: respuesta de error, el worker NO muere.
        private static Respuesta Procesar(
            string linea, LecturaOperaciones lecturas, EscrituraOperaciones escrituras,
            BloquesOperaciones bloques, ConstantesOperaciones constantes,
            CompilarOperaciones compilaciones, ExportarImportarOperaciones exportarImportar,
            ProyectoOperaciones proyectos, ContextoTia contexto)
        {
            Peticion peticion;
            try
            {
                peticion = Protocolo.DeserializarPeticion(linea);
            }
            catch (ErrorWorkerExcepcion exc)
            {
                return Respuesta.Fracaso(null, exc.Tipo, exc.Message);
            }
            catch (Exception exc)
            {
                return Respuesta.Fracaso(null, TiposError.MensajeInvalido,
                    "no se pudo descodificar la petición: " + exc.Message);
            }

            try
            {
                object data = Despatch(peticion, lecturas, escrituras, bloques,
                    constantes, compilaciones, exportarImportar, proyectos, contexto);
                return Respuesta.Exito(peticion.Id, data);
            }
            catch (ErrorWorkerExcepcion exc)
            {
                return Respuesta.Fracaso(peticion.Id, exc.Tipo, exc.Message);
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error interno en '" + peticion.Op +
                    "': " + exc);
                return Respuesta.Fracaso(peticion.Id, TiposError.ErrorInterno, exc.Message);
            }
        }

        private static object Despatch(
            Peticion peticion, LecturaOperaciones lecturas, EscrituraOperaciones escrituras,
            BloquesOperaciones bloques, ConstantesOperaciones constantes,
            CompilarOperaciones compilaciones, ExportarImportarOperaciones exportarImportar,
            ProyectoOperaciones proyectos, ContextoTia contexto)
        {
            switch (peticion.Op)
            {
                case Protocolo.Ping: return lecturas.Ping();
                case Protocolo.Portales: return lecturas.Portales();
                case Protocolo.Conectar: return lecturas.Conectar(peticion);
                case Protocolo.ProyectoInfo: return lecturas.ProyectoInfo();
                case Protocolo.ListarPlcs: return lecturas.ListarPlcs();
                case Protocolo.ListarDispositivos: return lecturas.ListarDispositivos();
                case Protocolo.ListarBloques: return lecturas.ListarBloques(peticion);
                case Protocolo.EscanearBloques: return lecturas.EscanearBloques(peticion);
                case Protocolo.ListarAtributos: return lecturas.ListarAtributos(peticion);
                case Protocolo.ListarBibliotecas: return lecturas.ListarBibliotecas();
                case Protocolo.ExportarBloque: return lecturas.ExportarBloque(peticion);
                case Protocolo.Dormir: return lecturas.Dormir(peticion);
                case Protocolo.TransaccionIniciar: return escrituras.TransaccionIniciar(peticion);
                case Protocolo.TransaccionConfirmar: return escrituras.TransaccionConfirmar();
                case Protocolo.TransaccionRevertir: return escrituras.TransaccionRevertir();
                case Protocolo.CambiarPropiedad: return escrituras.CambiarPropiedad(peticion);
                case Protocolo.CrearProyecto: return escrituras.CrearProyecto(peticion);
                case Protocolo.VciListarWorkspaces: return lecturas.VciListarWorkspaces();
                case Protocolo.VciFormatos: return lecturas.VciFormatos(peticion);
                case Protocolo.ListarCopiasMaestras: return lecturas.ListarCopiasMaestras(peticion);
                case Protocolo.AbrirBiblioteca: return lecturas.AbrirBiblioteca(peticion);
                case Protocolo.VciAsignar: return escrituras.VciAsignar(peticion);
                case Protocolo.VciListarMapeos: return lecturas.VciListarMapeos(peticion);
                case Protocolo.VciSincronizar: return escrituras.VciSincronizar(peticion);
                case Protocolo.VciDesasignar: return escrituras.VciDesasignar(peticion);
                case Protocolo.InsertarCopiaMaestra: return escrituras.InsertarCopiaMaestra(peticion);
                case Protocolo.EscanearTablasTags: return lecturas.EscanearTablasTags(peticion);
                case Protocolo.EscanearTiposUsuario: return lecturas.EscanearTiposUsuario(peticion);
                case Protocolo.LeerBloques: return bloques.LeerBloques(peticion);
                case Protocolo.AplicarCambios: return bloques.AplicarCambios(peticion);
                case Protocolo.CompilarPlc: return compilaciones.CompilarPlc(peticion);
                case Protocolo.CompilarBloques: return compilaciones.CompilarBloques(peticion);
                case Protocolo.LeerConstantes: return constantes.LeerConstantes(peticion);
                case Protocolo.CambiarValor: return constantes.CambiarValor(peticion);
                case Protocolo.RenombrarConstante: return constantes.RenombrarConstante(peticion);
                case Protocolo.ExportarBloques: return exportarImportar.ExportarBloques(peticion);
                case Protocolo.ExportarTablas: return exportarImportar.ExportarTablas(peticion);
                case Protocolo.ImportarBloques: return exportarImportar.ImportarBloques(peticion);
                case Protocolo.ImportarTablas: return exportarImportar.ImportarTablas(peticion);
                case Protocolo.AbrirProyecto: return proyectos.AbrirProyecto(peticion);
                case Protocolo.Cancelar:
                    contexto.Cancelado = true;
                    return new Dictionary<string, object> { ["cancelado"] = true };
                default:
                    throw new ErrorWorkerExcepcion(TiposError.OperacionDesconocida,
                        "operación desconocida: " + peticion.Op);
            }
        }
    }
}