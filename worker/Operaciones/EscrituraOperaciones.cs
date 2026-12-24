// Operaciones de escritura: solo con --permitir-escritura; crear_proyecto
// además exige --permitir-crear y solo actúa dentro de la carpeta indicada.
//
// Literales citados del informe 01_patrones_openness.md:
//   ExclusiveAccess(text): Core.cs:238, uso SKILL.md:188; Transaction:
//   Core.cs:52, patrón SKILL.md:213-226; CommitOnDispose: Core.cs:268 y
//   SKILL.md:228-230 (obligatorio); CanCommit: Core.cs:266 y guard
//   Program.cs:1208; rollback = Dispose sin CommitOnDispose: SKILL.md:230-234;
//   Projects.Create(DirectoryInfo, name): Core.cs:222; new TiaPortal(
//   WithoutUserInterface): SKILL.md:131,142-143.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using Siemens.Engineering;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class EscrituraOperaciones : OperacionBase
    {
        public EscrituraOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        public object TransaccionIniciar(Peticion peticion)
        {
            EscrituraRequerida();
            ExigirResolvedor();
            TiaPortal portal = PortalRequerido();
            Project proyecto = ProyectoRequerido();
            string texto = peticion.TextoRequerido("texto");
            if (Contexto.Transaccion != null)
            {
                throw new ErrorWorkerExcepcion(TiposError.TransaccionYaActiva,
                    "ya hay una transacción activa: '" + Contexto.TextoTransaccion + "'");
            }
            // ExclusiveAccess(text): Core.cs:238; solo una a la vez (SKILL.md:202-203)
            Contexto.Acceso = portal.ExclusiveAccess(texto);
            // Transaction(project, descripcion): Core.cs:52; SKILL.md:221-222
            Contexto.Transaccion = Contexto.Acceso.Transaction(proyecto, "demo_tia_worker");
            Contexto.TextoTransaccion = texto;
            Console.Error.WriteLine("TIA worker: transacción iniciada: " + texto);
            return new Dictionary<string, object> { ["texto"] = texto };
        }

        public object TransaccionConfirmar()
        {
            EscrituraRequerida();
            Transaction transaccion = TransaccionRequerida();
            string texto = Contexto.TextoTransaccion;
            if (!transaccion.CanCommit) // Core.cs:266; guard Program.cs:1208
            {
                Contexto.LiberarTodo("no_confirmable"); // Dispose sin commit = rollback
                throw new ErrorWorkerExcepcion(TiposError.TransaccionNoConfirmable,
                    "la transacción no se puede confirmar (CanCommit=false); " +
                    "liberada con rollback");
            }
            // CommitOnDispose es OBLIGATORIO para persistir (SKILL.md:228-230)
            transaccion.CommitOnDispose();
            Contexto.LiberarTodo("confirmada");
            Console.Error.WriteLine("TIA worker: transacción confirmada: " + texto);
            return new Dictionary<string, object> { ["confirmada"] = true, ["texto"] = texto };
        }

        public object TransaccionRevertir()
        {
            EscrituraRequerida();
            TransaccionRequerida();
            string texto = Contexto.TextoTransaccion;
            // Rollback = Dispose SIN CommitOnDispose (SKILL.md:230-234)
            Contexto.LiberarTodo("revertida");
            Console.Error.WriteLine("TIA worker: transacción revertida: " + texto);
            return new Dictionary<string, object> { ["revertida"] = true, ["texto"] = texto };
        }

        public object CambiarPropiedad(Peticion peticion)
        {
            EscrituraRequerida();
            TransaccionRequerida();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string propiedad = peticion.TextoRequerido("propiedad");
            JsonElement valor = peticion.ElementoRequerido("valor");
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            System.Reflection.PropertyInfo info = objetivo.GetType().GetProperty(propiedad);
            if (info == null || !info.CanWrite)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "la propiedad '" + propiedad + "' no existe o no es escribible en " +
                    plc + "/" + bloque);
            }
            object anterior = info.GetValue(objetivo, null);
            object esperado = ConverterValor(valor, info.PropertyType);
            try
            {
                info.SetValue(objetivo, esperado);
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: no se pudo fijar '" + propiedad + "' (" +
                    exc.Message + ")");
            }
            // RELEER y comparar: si el valor no cambió, fallo silencioso.
            object releido = info.GetValue(objetivo, null);
            if (!Equals(releido, esperado))
            {
                throw new ErrorWorkerExcepcion(TiposError.FalloSilencioso,
                    "la propiedad '" + propiedad + "' de " + plc + "/" + bloque +
                    " no cambió (valor anterior: " + anterior + ", releído: " + releido + ")");
            }
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["propiedad"] = propiedad,
                ["valor_anterior"] = anterior,
                ["valor"] = releido,
            };
        }

        public object CrearProyecto(Peticion peticion)
        {
            EscrituraRequerida();
            if (!Contexto.PermitirCrear)
            {
                throw new ErrorWorkerExcepcion(TiposError.CrearProyectoNoPermitido,
                    "crear_proyecto_no_permitido: relanza el worker con --permitir-crear " +
                    "y --permitir-escritura");
            }
            ExigirResolvedor();
            string carpeta = peticion.TextoRequerido("carpeta");
            string nombre = peticion.TextoRequerido("nombre");
            if (nombre.Length == 0 || Path.GetFileName(nombre) != nombre)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'nombre' debe ser un nombre simple (sin separadores de ruta)");
            }
            Directory.CreateDirectory(carpeta);
            string destino = Path.GetFullPath(Path.Combine(carpeta, nombre));
            string baseDir = Path.GetFullPath(carpeta);
            if (!destino.StartsWith(baseDir + Path.DirectorySeparatorChar,
                    StringComparison.OrdinalIgnoreCase))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'nombre' sale de la carpeta indicada");
            }
            // Si no hay portal, se crea uno nuevo headless (SKILL.md:131,142-143;
            // TiaPortal.Create NO existe: informe sección 2)
            if (Contexto.Portal == null)
            {
                Contexto.Portal = new TiaPortal(TiaPortalMode.WithoutUserInterface);
            }
            // Projects.Create(DirectoryInfo, name): Core.cs:222
            Contexto.Proyecto = Contexto.Portal.Projects.Create(new DirectoryInfo(carpeta), nombre);
            Contexto.RutaProyecto = destino;
            return new Dictionary<string, object> { ["nombre"] = nombre, ["ruta"] = destino };
        }

        // Convierte el JsonElement del valor al tipo de la propiedad destino.
        private static object ConverterValor(JsonElement elemento, Type destino)
        {
            try
            {
                if (destino == typeof(string))
                {
                    return elemento.ValueKind == JsonValueKind.String
                        ? elemento.GetString()
                        : elemento.GetRawText();
                }
                if (destino == typeof(bool))
                {
                    return elemento.GetBoolean();
                }
                if (destino == typeof(int))
                {
                    int entero;
                    if (!elemento.TryGetInt32(out entero))
                    {
                        throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                            "'valor' debe ser un entero para " + destino.Name);
                    }
                    return entero;
                }
                if (destino == typeof(long))
                {
                    long largo;
                    if (!elemento.TryGetInt64(out largo))
                    {
                        throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                            "'valor' debe ser un entero largo para " + destino.Name);
                    }
                    return largo;
                }
                if (destino == typeof(double) || destino == typeof(float))
                {
                    return elemento.GetDouble();
                }
                if (destino.IsEnum)
                {
                    return Enum.Parse(destino, elemento.GetString(), true);
                }
            }
            catch (ErrorWorkerExcepcion)
            {
                throw;
            }
            catch (Exception)
            {
                // Tipo incompatible con el JsonElement recibido.
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "'valor' no es convertible a " + destino.Name);
        }
    }
}