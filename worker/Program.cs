// Bucle del worker: una línea JSON por mensaje en stdin/stdout, UTF-8.
//
// Patrón citado del informe 01_patrones_openness.md sección 6
// (OpennessWorker/Program.cs):
//   - Console.InputEncoding/OutputEncoding = UTF8 (Program.cs:48-49)
//   - while ((line = Console.In.ReadLine()) is not null) (Program.cs:58)
//   - Console.Out.WriteLine(JsonSerializer.Serialize(...)) + Flush
//     (Program.cs:61-62); stdout SOLO respuestas, stderr SOLO logs
//     (Program.cs:51).
// El AssemblyResolve se registra en el constructor ESTATICO de Program antes
// de referenciar tipos de Openness (SKILL.md:44-49; OpennessWorker/Program.cs:
// 41-44). Todo el código Openness vive en clases aparte (Operaciones/).
//
// LIMITACIÓN net48 (ver docs/NO_VERIFICADO.md): no existe
// PosixSignalRegistration, así que la muerte del proceso padre se cubre con
// ProcessExit + Console.CancelKeyPress + fin de stdin. Un kill duro
// (TerminateProcess) no puede interceptarse: TIA Portal deshace lo no
// confirmado por su cuenta al perder la sesión de Openness.
using System;
using System.IO;
using System.Text;
using TiaWorker.Operaciones;

namespace TiaWorker
{
    public static class Program
    {
        static Program()
        {
            // El modo se lee de la línea de comandos directamente: el
            // constructor estático corre antes de que Main reciba args.
            Resolucion.Registrar(Resolucion.ObtenerModoDesdeArgs());
        }

        public static int Main(string[] args)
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

            Console.CancelKeyPress += (sender, evento) =>
            {
                contexto.LiberarTodo("cancel_key_press");
                contexto.LiberarPortal(); // TiaPortal : IDisposable, Core.cs:229
                Environment.Exit(1);
            };
            AppDomain.CurrentDomain.ProcessExit += (sender, evento) =>
            {
                contexto.LiberarTodo("process_exit");
                contexto.LiberarPortal();
            };

            string linea;
            try
            {
                while ((linea = Console.In.ReadLine()) != null) // Program.cs:58
                {
                    Respuesta respuesta = Procesar(linea, lecturas, escrituras);
                    Console.Out.WriteLine(Protocolo.SerializarRespuesta(respuesta)); // Program.cs:61
                    Console.Out.Flush(); // Program.cs:62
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
            string linea, LecturaOperaciones lecturas, EscrituraOperaciones escrituras)
        {
            Peticion peticion;
            try
            {
                peticion = Protocolo.DeserializarPeticion(linea);
            }
            catch (ErrorWorkerExcepcion exc)
            {
                return Respuesta.Fracaso(null, exc.Tipo, exc.Mensaje);
            }
            catch (Exception exc)
            {
                return Respuesta.Fracaso(null, TiposError.MensajeInvalido,
                    "no se pudo descodificar la petición: " + exc.Message);
            }

            try
            {
                object data = Despatch(peticion, lecturas, escrituras);
                return Respuesta.Exito(peticion.Id, data);
            }
            catch (ErrorWorkerExcepcion exc)
            {
                return Respuesta.Fracaso(peticion.Id, exc.Tipo, exc.Mensaje);
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error interno en '" + peticion.Op +
                    "': " + exc);
                return Respuesta.Fracaso(peticion.Id, TiposError.ErrorInterno, exc.Message);
            }
        }

        private static object Despatch(
            Peticion peticion, LecturaOperaciones lecturas, EscrituraOperaciones escrituras)
        {
            switch (peticion.Op)
            {
                case Protocolo.Ping: return lecturas.Ping();
                case Protocolo.Portales: return lecturas.Portales();
                case Protocolo.Conectar: return lecturas.Conectar(peticion);
                case Protocolo.ProyectoInfo: return lecturas.ProyectoInfo();
                case Protocolo.ListarPlcs: return lecturas.ListarPlcs();
                case Protocolo.ListarBloques: return lecturas.ListarBloques(peticion);
                case Protocolo.ListarBibliotecas: return lecturas.ListarBibliotecas();
                case Protocolo.ExportarBloque: return lecturas.ExportarBloque(peticion);
                case Protocolo.Dormir: return lecturas.Dormir(peticion);
                case Protocolo.TransaccionIniciar: return escrituras.TransaccionIniciar(peticion);
                case Protocolo.TransaccionConfirmar: return escrituras.TransaccionConfirmar();
                case Protocolo.TransaccionRevertir: return escrituras.TransaccionRevertir();
                case Protocolo.CambiarPropiedad: return escrituras.CambiarPropiedad(peticion);
                case Protocolo.CrearProyecto: return escrituras.CrearProyecto(peticion);
                default:
                    throw new ErrorWorkerExcepcion(TiposError.OperacionDesconocida,
                        "operación desconocida: " + peticion.Op);
            }
        }
    }
}