// Operaciones de compilacion: compilar_plc y compilar_bloques.
// Replica zc_suite/tia_ops/compilar.py. TIA NO admite compile dentro de
// transaccion: se compila FUERA (compilar.py:38-39). La API de compilacion
// (Compile/IsConsistent/ExecutionResult) no esta en los stubs: se invoca
// por reflexion y, si falta, api_no_verificada. NO cancelable.
using System;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class CompilarOperaciones : OperacionBase
    {
        public CompilarOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        // Replica zc_suite/tia_ops/compilar.py:111 compilar_plc.
        public object CompilarPlc(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            object resultado = Invocar(software, "Compile");
            var mensajes = MensajesDe(resultado);
            return new Dictionary<string, object>
            {
                ["tiene_errores"] = mensajes.Error,
                ["errores"] = mensajes.Errores,
                ["avisos"] = mensajes.Avisos,
                ["resumen"] = mensajes.Resumen,
            };
        }

        // Replica zc_suite/tia_ops/compilar.py:156 compilar_bloques.
        public object CompilarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            JToken nombresToken = peticion.ElementoRequerido("nombres");
            if (nombresToken.Type != JTokenType.Array ||
                ((JArray)nombresToken).Count == 0) // JToken no tiene Count en net48
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere la lista de bloques a compilar. Para compilar todo el PLC, usa compilar_plc().");
            }
            PlcSoftware software = PlcRequerido(plc);
            var porNombre = new Dictionary<string, PlcBlock>(StringComparer.Ordinal);
            foreach (PlcBlock bloque in BloquesDelPlc(software))
            {
                if (!porNombre.ContainsKey(bloque.Name)) // net48: sin TryAdd
                {
                    porNombre.Add(bloque.Name, bloque);
                }
            }
            var compilados = new JArray();
            var sinCambios = new JArray();
            var noEncontrados = new JArray();
            var errores = new JArray();
            var conErrores = new JArray();
            int actual = 0;
            foreach (JToken elemento in nombresToken)
            {
                actual++;
                string nombre = elemento.Value<string>();
                PlcBlock bloque;
                if (!porNombre.TryGetValue(nombre, out bloque))
                {
                    noEncontrados.Add(nombre);
                    continue;
                }
                bool consistente = EsConsistente(bloque);
                if (consistente)
                {
                    sinCambios.Add(nombre);
                    continue;
                }
                try
                {
                    object resultado = Invocar(bloque, "Compile");
                    var mensajes = MensajesDe(resultado);
                    bool tieneErrores = mensajes.Error || !EsConsistente(bloque);
                    var entrada = new JObject();
                    entrada["nombre"] = nombre;
                    entrada["tiene_errores"] = tieneErrores;
                    entrada["mensajes"] = new JArray(mensajes.Errores);
                    entrada["avisos"] = new JArray(mensajes.Avisos);
                    entrada["era_inconsistente"] = true;
                    compilados.Add(entrada);
                    if (tieneErrores)
                    {
                        conErrores.Add(nombre);
                    }
                }
                catch (ErrorWorkerExcepcion)
                {
                    throw;
                }
                catch (Exception exc)
                {
                    var entrada = new JObject();
                    entrada["nombre"] = nombre;
                    entrada["error"] = exc.GetType().Name + ": " + exc.Message;
                    errores.Add(entrada);
                }
                EmitirProgreso(peticion, actual, ((JArray)nombresToken).Count, "compilar_bloques: " + nombre);
            }
            var respuesta = new JObject();
            respuesta["compilados"] = compilados;
            respuesta["sin_cambios"] = sinCambios;
            respuesta["no_encontrados"] = noEncontrados;
            respuesta["errores"] = errores;
            respuesta["con_errores"] = conErrores;
            respuesta["n_compilados_ok"] = ContarSinErrores(compilados);
            respuesta["n_compilados_error"] = conErrores.Count;
            respuesta["n_sin_cambios"] = sinCambios.Count;
            respuesta["n_no_encontrados"] = noEncontrados.Count;
            respuesta["n_errores"] = errores.Count;
            return respuesta;
        }

        private static int ContarSinErrores(JArray compilados)
        {
            int total = 0;
            foreach (JToken entrada in compilados)
            {
                if (!entrada["tiene_errores"].Value<bool>())
                {
                    total++;
                }
            }
            return total;
        }

        private static bool EsConsistente(object objetivo)
        {
            try
            {
                PropertyInfo propiedad = objetivo.GetType().GetProperty("IsConsistent");
                return propiedad != null && propiedad.GetValue(objetivo, null) is bool valor && valor;
            }
            catch (Exception)
            {
                return false; // compilar.py:206-209: si lanza, se asume no consistente
            }
        }

        private static object Invocar(object objetivo, string nombre)
        {
            MethodInfo metodo = objetivo.GetType().GetMethod(nombre,
                BindingFlags.Public | BindingFlags.Instance);
            if (metodo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "no se encontró el método '" + nombre + "' en " +
                    objetivo.GetType().Name + " (API de compilación no verificada)");
            }
            try
            {
                return metodo.Invoke(objetivo, null);
            }
            catch (TargetInvocationException exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "no se pudo compilar: " + exc.InnerException?.Message);
            }
        }

        // Replica leer_resultado (compilar.py:57-103): errores/avisos del
        // ExecutionResult y resumen "Compiling finished" (compilar.py:54).
        private static Mensajes MensajesDe(object resultado)
        {
            var mensajes = new Mensajes();
            if (resultado == null)
            {
                mensajes.Error = false;
                return mensajes;
            }
            foreach (string nombre in new[] { "GetErrors", "GetWarnings", "GetAllMessages" })
            {
                MethodInfo metodo = resultado.GetType().GetMethod(nombre);
                if (metodo == null)
                {
                    continue;
                }
                foreach (object linea in (System.Collections.IEnumerable)metodo.Invoke(resultado, null))
                {
                    string texto = Convert.ToString(linea);
                    if (texto == null)
                    {
                        continue;
                    }
                    if (texto.StartsWith("Compiling finished", StringComparison.Ordinal))
                    {
                        mensajes.Resumen = texto;
                    }
                    else if (nombre == "GetErrors")
                    {
                        mensajes.Errores.Add(texto);
                    }
                    else if (nombre == "GetWarnings")
                    {
                        mensajes.Avisos.Add(texto);
                    }
                }
            }
            mensajes.Error = mensajes.Errores.Count > 0 || EstadoConErrores(resultado);
            return mensajes;
        }

        private static bool EstadoConErrores(object resultado)
        {
            try
            {
                PropertyInfo propiedad = resultado.GetType().GetProperty("ResultState");
                object estado = propiedad?.GetValue(resultado, null);
                return estado is int numero && numero != 0;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private sealed class Mensajes
        {
            public bool Error;
            public List<string> Errores = new List<string>();
            public List<string> Avisos = new List<string>();
            public string Resumen = string.Empty;
        }
    }
}
