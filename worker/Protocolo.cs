// Wire protocol del worker: una línea JSON por mensaje, UTF-8.
//
// Serialización con Newtonsoft.Json 13.0.3 (fijado). Opciones equivalentes a
// las citadas del informe 01_patrones_openness.md sección 6
// (WorkerJson.cs:19-38):
//   - PropertyNamingPolicy = CamelCase → CamelCasePropertyNamesContractResolver:
//     los miembros .NET se serializan en camelCase (id, ok, data, error, tipo,
//     mensaje). OJO: las CLAVES de diccionario SÍ se procesan (el resolver
//     camelCase también las claves; verificado empíricamente con Newtonsoft
//     13.0.3: una clave "Valor_Anterior" saldría como "valor_Anterior").
//     Todas las claves del protocolo están ya en minúsculas sin mayúsculas
//     internas ("valor_anterior", "ruta_instalacion_tia", ...; verificadas en
//     worker/ y en demo_app/fake_worker.py) y así deben quedar: una clave
//     nueva con mayúsculas se renombra en silencio y rompería la paridad con
//     el cliente Python.
//   - DefaultIgnoreCondition = WhenWritingNull → NullValueHandling.Ignore.
//   - PropertyNameCaseInsensitive = true → la deserialización de Newtonsoft
//     ya es case-insensitive por defecto.
// Bucle y serialización: OpennessWorker/Program.cs:48-62,137.
using System;
using System.Collections.Generic;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using Newtonsoft.Json.Serialization;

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
        public const string ListarDispositivos = "listar_dispositivos";
        public const string ListarBloques = "listar_bloques";
        public const string EscanearBloques = "escanear_bloques";
        public const string ListarAtributos = "listar_atributos";
        public const string ListarBibliotecas = "listar_bibliotecas";
        public const string ExportarBloque = "exportar_bloque";
        public const string Dormir = "dormir";
        public const string TransaccionIniciar = "transaccion_iniciar";
        public const string TransaccionConfirmar = "transaccion_confirmar";
        public const string TransaccionRevertir = "transaccion_revertir";
        public const string CambiarPropiedad = "cambiar_propiedad";
        public const string CrearProyecto = "crear_proyecto";
        public const string VciListarWorkspaces = "vci_listar_workspaces";
        public const string VciFormatos = "vci_formatos";
        public const string ListarCopiasMaestras = "listar_copias_maestras";
        public const string AbrirBiblioteca = "abrir_biblioteca";
        public const string VciAsignar = "vci_asignar";
        public const string VciListarMapeos = "vci_listar_mapeos";
        public const string VciSincronizar = "vci_sincronizar";
        public const string VciDesasignar = "vci_desasignar";
        public const string InsertarCopiaMaestra = "insertar_copia_maestra";
        public const string EscanearTablasTags = "escanear_tablas_tags";
        public const string EscanearTiposUsuario = "escanear_tipos_usuario";
        // Fase 2: replica de zc_suite/tia_ops (una operacion por funcion).
        public const string LeerBloques = "leer_bloques";
        public const string AplicarCambios = "aplicar_cambios";
        public const string CompilarPlc = "compilar_plc";
        public const string CompilarBloques = "compilar_bloques";
        public const string LeerConstantes = "leer_constantes";
        public const string CambiarValor = "cambiar_valor";
        public const string RenombrarConstante = "renombrar_constante";
        public const string ExportarBloques = "exportar_bloques";
        public const string ExportarTablas = "exportar_tablas";
        public const string ImportarBloques = "importar_bloques";
        public const string ImportarTablas = "importar_tablas";
        public const string AbrirProyecto = "abrir_proyecto";
        public const string Cancelar = "cancelar";
        // Canonico unico: escanear_tipos_usuario. El nombre de la app
        // (bloques.py:164 escanear_tipos_de_usuario) vive solo en la capa
        // Python tia_ops_worker, que llama a esta op.

        public static readonly JsonSerializerSettings Opciones = new JsonSerializerSettings
        {
            ContractResolver = new CamelCasePropertyNamesContractResolver(),
            NullValueHandling = NullValueHandling.Ignore,
        };

        public static Peticion DeserializarPeticion(string linea)
        {
            Peticion peticion;
            try
            {
                peticion = JsonConvert.DeserializeObject<Peticion>(linea, Opciones);
            }
            catch (JsonException exc)
            {
                // JsonException es la base de JsonReaderException (JSON
                // mal formado) y JsonSerializationException (mapeo erróneo).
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
                peticion.Args = new Dictionary<string, JToken>();
            }
            return peticion;
        }

        public static string SerializarRespuesta(Respuesta respuesta)
        {
            return JsonConvert.SerializeObject(respuesta, Opciones);
        }
    }

    public sealed class Peticion
    {
        public int Id { get; set; }
        public string Op { get; set; } = string.Empty;
        public Dictionary<string, JToken> Args { get; set; }

        public string TextoRequerido(string nombre)
        {
            JToken elemento = Obtener(nombre);
            if (elemento.Type != JTokenType.String)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser una cadena");
            }
            return elemento.Value<string>();
        }

        // Cadena opcional: si falta, devuelve 'porDefecto'; si esta,
        // debe ser una cadena (null -> parametros_invalidos, como Obtener).
        public string TextoOpcional(string nombre, string porDefecto)
        {
            if (Args == null || !Args.TryGetValue(nombre, out JToken elemento))
            {
                return porDefecto;
            }
            if (elemento == null || elemento.Type == JTokenType.Null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' no puede ser nulo");
            }
            if (elemento.Type != JTokenType.String)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser una cadena");
            }
            return elemento.Value<string>();
        }

        public int EnteroRequerido(string nombre)
        {
            JToken elemento = Obtener(nombre);
            if (elemento.Type != JTokenType.Integer)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser un entero");
            }
            try
            {
                return elemento.ToObject<int>();
            }
            catch (OverflowException)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' es un entero fuera de rango");
            }
        }

        public double NumeroRequerido(string nombre)
        {
            JToken elemento = Obtener(nombre);
            if (elemento.Type != JTokenType.Integer && elemento.Type != JTokenType.Float)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento '" + nombre + "' debe ser un número");
            }
            return elemento.ToObject<double>();
        }

        public JToken ElementoRequerido(string nombre)
        {
            return Obtener(nombre);
        }

        private JToken Obtener(string nombre)
        {
            if (Args != null && Args.TryGetValue(nombre, out JToken elemento))
            {
                if (elemento == null || elemento.Type == JTokenType.Null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "el argumento '" + nombre + "' no puede ser nulo");
                }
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
        public const string Ocupado = "ocupado";
        public const string Cancelado = "cancelado";
        public const string TablaNoEncontrada = "tabla_no_encontrada";
        public const string ConstanteNoEncontrada = "constante_no_encontrada";
        public const string SinProyecto = "sin_proyecto";
    }
}