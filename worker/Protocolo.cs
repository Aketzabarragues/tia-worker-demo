// Wire protocol del worker: una línea JSON por mensaje, UTF-8.
//
// Opciones JSON citadas del informe 01_patrones_openness.md sección 6:
// WorkerJson.cs:19-38 (PropertyNamingPolicy = CamelCase,
// PropertyNameCaseInsensitive = true, DefaultIgnoreCondition = WhenWritingNull).
// Bucle y serialización: OpennessWorker/Program.cs:48-62,137.
using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace TiaWorker
{
    public static class Protocolo
    {
        public const string Version = "1.0";
        public const string VersionWorker = "tia-worker-0.1.0";

        // Nombres de operación: deben coincidir con demo_app/protocolo.py.
        public const string Ping = "ping";
        public const string Portales = "portales";
        public const string Conectar = "conectar";
        public const string ProyectoInfo = "proyecto_info";
        public const string ListarPlcs = "listar_plcs";
        public const string ListarBloques = "listar_bloques";
        public const string ListarBibliotecas = "listar_bibliotecas";
        public const string ExportarBloque = "exportar_bloque";
        public const string Dormir = "dormir";
        public const string TransaccionIniciar = "transaccion_iniciar";
        public const string TransaccionConfirmar = "transaccion_confirmar";
        public const string TransaccionRevertir = "transaccion_revertir";
        public const string CambiarPropiedad = "cambiar_propiedad";
        public const string CrearProyecto = "crear_proyecto";

        public static readonly JsonSerializerOptions Opciones = new JsonSerializerOptions
        {
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            PropertyNameCaseInsensitive = true,
            DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        };

        public static Peticion DeserializarPeticion(string linea)
        {
            Peticion peticion;
            try
            {
                peticion = JsonSerializer.Deserialize<Peticion>(linea, Opciones);
            }
            catch (JsonException exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.MensajeInvalido,
                    "JSON mal formado: " + exc.Message);
            }
            if (peticion == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.MensajeInvalido,
                    "la petición debe ser un objeto JSON");
            }
            if (string.IsNullOrEmpty(peticion.Op))
            {
                throw new ErrorWorkerExcepcion(TiposError.MensajeInvalido,
                    "falta el campo 'op'");
            }
            if (peticion.Args == null)
            {
                peticion.Args = new Dictionary<string, JsonElement>();
            }
            return peticion;
        }

        public static string SerializarRespuesta(Respuesta respuesta)
        {
            return JsonSerializer.Serialize(respuesta, Opciones);
        }
    }

    public sealed class Peticion
    {
        public int Id { get; set; }
        public string Op { get; set; } = string.Empty;
        public Dictionary<string, JsonElement> Args { get; set; }

        public string TextoRequerido(string nombre)
        {
            JsonElement elemento = Obtener(nombre);
            if (elemento.ValueKind != JsonValueKind.String)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser una cadena");
            }
            return elemento.GetString();
        }

        public int EnteroRequerido(string nombre)
        {
            JsonElement elemento = Obtener(nombre);
            if (elemento.ValueKind != JsonValueKind.Number || !elemento.TryGetInt32(out int valor))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser un entero");
            }
            return valor;
        }

        public double NumeroRequerido(string nombre)
        {
            JsonElement elemento = Obtener(nombre);
            if (elemento.ValueKind != JsonValueKind.Number || !elemento.TryGetDouble(out double valor))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser un número");
            }
            return valor;
        }

        public JsonElement ElementoRequerido(string nombre)
        {
            return Obtener(nombre);
        }

        private JsonElement Obtener(string nombre)
        {
            if (Args != null && Args.TryGetValue(nombre, out JsonElement elemento))
            {
                return elemento;
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "falta el argumento requerido '" + nombre + "'");
        }
    }

    public sealed class ErrorWorker
    {
        public string Tipo { get; set; }
        public string Mensaje { get; set; }
    }

    public sealed class Respuesta
    {
        public int? Id { get; set; }
        public bool Ok { get; set; }
        public object Data { get; set; }
        public ErrorWorker Error { get; set; }

        public static Respuesta Exito(int id, object data)
        {
            return new Respuesta { Id = id, Ok = true, Data = data };
        }

        public static Respuesta Fracaso(int? id, string tipo, string mensaje)
        {
            return new Respuesta
            {
                Id = id,
                Ok = false,
                Error = new ErrorWorker { Tipo = tipo, Mensaje = mensaje },
            };
        }
    }

    // Fallo esperado: se traduce a respuesta JSON de error; el worker NO muere.
    public sealed class ErrorWorkerExcepcion : Exception
    {
        public string Tipo { get; }

        public ErrorWorkerExcepcion(string tipo, string mensaje) : base(mensaje)
        {
            Tipo = tipo;
        }
    }

    public static class TiposError
    {
        public const string EscrituraNoPermitida = "escritura_no_permitida";
        public const string CrearProyectoNoPermitido = "crear_proyecto_no_permitido";
        public const string TransaccionNoActiva = "transaccion_no_activa";
        public const string TransaccionYaActiva = "transaccion_ya_activa";
        public const string TransaccionNoConfirmable = "transaccion_no_confirmable";
        public const string FalloSilencioso = "fallo_silencioso";
        public const string NoConectado = "no_conectado";
        public const string ProyectoNoDisponible = "proyecto_no_disponible";
        public const string PidNoEncontrado = "pid_no_encontrado";
        public const string PlcNoEncontrado = "plc_no_encontrado";
        public const string BloqueNoEncontrado = "bloque_no_encontrado";
        public const string ParametrosInvalidos = "parametros_invalidos";
        public const string ResolvedorNoDisponible = "resolvedor_no_disponible";
        public const string ApiNoVerificada = "api_no_verificada";
        public const string MensajeInvalido = "mensaje_invalido";
        public const string OperacionDesconocida = "operacion_desconocida";
        public const string ErrorInterno = "error_interno";
    }
}