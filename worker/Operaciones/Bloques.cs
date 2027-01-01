// Operaciones de bloques: leer_bloques y aplicar_cambios.
// Replica zc_suite/tia_ops/bloques.py. Reutiliza BloquesConRutaDelPlc,
// DtoBloque y EscrituraOperaciones.CambiarPropiedad: sin duplicar logica.
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class BloquesOperaciones : OperacionBase
    {
        private readonly EscrituraOperaciones _escrituras;

        public BloquesOperaciones(ContextoTia contexto, EscrituraOperaciones escrituras)
            : base(contexto)
        {
            _escrituras = escrituras;
        }

        // Replica zc_suite/tia_ops/bloques.py:133 leer_bloques: subset por
        // nombres, EN EL ORDEN PEDIDO, los inexistentes se saltan en silencio.
        // Mismo DTO que escanear_bloques.
        public object LeerBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            JToken nombresToken = peticion.ElementoRequerido("nombres");
            if (nombresToken.Type != JTokenType.Array)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento 'nombres' debe ser una lista");
            }
            PlcSoftware software = PlcRequerido(plc);
            var porNombre = new Dictionary<string, BloqueConRuta>(StringComparer.Ordinal);
            foreach (BloqueConRuta entrada in BloquesConRutaDelPlc(software))
            {
                // net48: Dictionary no tiene TryAdd (.NET Core 3+).
                if (!porNombre.ContainsKey(entrada.Bloque.Name))
                {
                    porNombre.Add(entrada.Bloque.Name, entrada);
                }
            }
            var bloques = new JArray();
            var fallos = new LecturaOperaciones.FallosDeAtributos();
            var nombres = (JArray)nombresToken; // JToken no tiene Count en net48
            int total = nombres.Count;
            int actual = 0;
            foreach (JToken elemento in nombres)
            {
                ComprobarCancelacion();
                actual++;
                if (elemento.Type != JTokenType.String)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "cada nombre de bloque debe ser una cadena");
                }
                BloqueConRuta entrada;
                if (porNombre.TryGetValue(elemento.Value<string>(), out entrada))
                {
                    bloques.Add(LecturaOperaciones.DtoBloque(entrada.Bloque, entrada.Ruta, fallos));
                }
                EmitirProgreso(peticion, actual, total, "leer_bloques: " + elemento.Value<string>());
            }
            fallos.InformarAlFinal("leer_bloques");
            var respuesta = new JObject();
            respuesta["bloques"] = bloques;
            return respuesta;
        }

        // Replica zc_suite/tia_ops/bloques.py:317 aplicar_cambios: lote sobre
        // un bloque, orden ORDEN_CAMBIO=("Number","Name") (bloques.py:62);
        // claves desconocidas -> error; devuelve el nombre ORIGINAL.
        public object AplicarCambios(Peticion peticion)
        {
            EscrituraRequerida();
            TransaccionRequerida();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            JToken cambiosToken = peticion.ElementoRequerido("cambios");
            if (cambiosToken.Type != JTokenType.Object)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el argumento 'cambios' debe ser un objeto");
            }
            var cambios = cambiosToken as JObject;
            List<string> noEditables = new List<string>();
            foreach (JProperty propiedad in cambios.Properties())
            {
                if (propiedad.Name != "Name" && propiedad.Name != "Number")
                {
                    noEditables.Add(propiedad.Name);
                }
            }
            if (noEditables.Count > 0)
            {
                noEditables.Sort(StringComparer.Ordinal);
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Propiedades de bloque no editables: [" +
                    string.Join(", ", noEditables.ToArray()) +
                    "]. Editables: ['Name', 'Number']."); // bloques.py:350-355
            }
            var aplicados = new JArray();
            string nombreActual = bloque;
            foreach (string propiedad in new[] { "Number", "Name" })
            {
                ComprobarCancelacion();
                JToken valor;
                if (!cambios.TryGetValue(propiedad, out valor))
                {
                    continue;
                }
                var sub = new Peticion
                {
                    Id = peticion.Id,
                    Op = Protocolo.CambiarPropiedad,
                    Args = new Dictionary<string, JToken>
                    {
                        ["plc"] = new JValue(plc),
                        ["bloque"] = new JValue(nombreActual),
                        ["propiedad"] = new JValue(propiedad),
                        ["valor"] = valor,
                    },
                };
                // CambiarPropiedad devuelve el valor NORMALIZADO
                // (validar_numero/validar_nombre, bloques.py:201-234/237-255,
                // como hace la app en aplicar_cambios :364: resultado["valor"]).
                var resultado = _escrituras.CambiarPropiedad(sub) as
                    System.Collections.Generic.Dictionary<string, object>;
                var entrada = new JObject();
                entrada["propiedad"] = propiedad;
                entrada["valor"] = resultado != null
                    ? JToken.FromObject(resultado["valor"]) : valor;
                aplicados.Add(entrada);
                if (propiedad == "Name")
                {
                    nombreActual = Convert.ToString(resultado != null ?
                        resultado["valor"] : valor.Value<string>());
                }
                // Total REAL: numero de propiedades pedidas (cambios.Count),
                // no el literal 2.
                EmitirProgreso(peticion, aplicados.Count, cambios.Count,
                    "aplicar_cambios: " + propiedad);
            }
            var respuesta = new JObject();
            respuesta["bloque"] = bloque;
            respuesta["cambios"] = aplicados;
            return respuesta;
        }
    }
}
