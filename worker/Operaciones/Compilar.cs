// Operaciones de compilacion: compilar_plc y compilar_bloques.
// Replica zc_suite/tia_ops/compilar.py. TIA NO admite compile dentro de
// transaccion: se compila FUERA (compilar.py:38-39). API real V21
// (verificado en Siemens.Engineering.Base.xml / Step7.xml):
//   ICompilable via GetService<ICompilable>() (Base.xml:1196-1206;
//   PlcSoftware.GetService Step7.xml:8425, PlcBlock.GetService :4516)
//   -> Compile() -> CompilerResult (Base.xml:752-906)
//   PlcBlock.IsConsistent es PROPIEDAD (Step7.xml:4607).
// NO cancelable.
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Siemens.Engineering.Compiler;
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
            CompilerResult resultado;
            try
            {
                resultado = software.GetService<ICompilable>().Compile();
            }
            catch (Exception exc)
            {
                // Literal de la app (compilar.py:131-134).
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "No se pudo compilar el software del PLC '" + plc + "': " +
                    exc.GetType().Name + ": " + exc.Message);
            }
            Mensajes mensajes = LeerResultado(resultado);
            if (!mensajes.Legible)
            {
                // Literal de la app (compilar.py:137-142).
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "Se compilo el software del PLC '" + plc +
                    "' pero TIA lanzo al leer el resultado de compilar: " +
                    "no se puede confirmar si compilo sin errores.");
            }
            return new Dictionary<string, object>
            {
                // compilar.py:143: tiene_errores = bool(errores) or bool(estado).
                ["tiene_errores"] = mensajes.Errores.Count > 0 ||
                    resultado.State == CompilerResultState.Error,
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
                if (EsConsistente(bloque))
                {
                    sinCambios.Add(nombre);
                    continue;
                }
                try
                {
                    CompilerResult resultado =
                        bloque.GetService<ICompilable>().Compile();
                    Mensajes mensajes = LeerResultado(resultado);
                    // compilar.py:228: bool(errores) or not is_consistent().
                    bool tieneErrores = mensajes.Errores.Count > 0 ||
                        !EsConsistente(bloque);
                    var entrada = new JObject();
                    entrada["nombre"] = nombre;
                    entrada["tiene_errores"] = tieneErrores;
                    entrada["mensajes"] = new JArray(mensajes.Errores);
                    entrada["avisos"] = new JArray(mensajes.Avisos);
                    entrada["era_inconsistente"] = true; // compilar.py:235
                    compilados.Add(entrada);
                    if (tieneErrores)
                    {
                        conErrores.Add(nombre);
                    }
                }
                catch (Exception exc)
                {
                    // compilar.py:213-217: se anota y se sigue.
                    var entrada = new JObject();
                    entrada["nombre"] = nombre;
                    entrada["error"] = exc.GetType().Name + ": " + exc.Message;
                    errores.Add(entrada);
                }
                EmitirProgreso(peticion, actual, ((JArray)nombresToken).Count,
                    "compilar_bloques: " + nombre);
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

        // compilar.py:205-209: si IsConsistent lanza, se asume NO
        // consistente y se compila igualmente.
        private static bool EsConsistente(PlcBlock bloque)
        {
            try
            {
                return bloque.IsConsistent;
            }
            catch (Exception)
            {
                return false;
            }
        }

        // Replica leer_resultado (compilar.py:57-103) sobre
        // CompilerResult: el arbol Messages se recorre en profundidad
        // (Base.xml:852-857, 1007-1012); State==Error -> errores,
        // State==Warning -> avisos; la ultima descripcion que empieza
        // por "Compiling finished" es el resumen (compilar.py:54, 96).
        private static Mensajes LeerResultado(CompilerResult resultado)
        {
            var mensajes = new Mensajes { Legible = true };
            try
            {
                Recorrer(resultado.Messages, mensajes);
            }
            catch (Exception)
            {
                mensajes.Legible = false; // compilar.py:81-84
            }
            return mensajes;
        }

        private static void Recorrer(
            CompilerResultMessageComposition mensajes, Mensajes destino)
        {
            for (int i = 0; i < mensajes.Count; i++)
            {
                CompilerResultMessage mensaje = mensajes[i]; // indexador this[int]
                string descripcion = mensaje.Description;
                if (!string.IsNullOrWhiteSpace(descripcion) &&
                    descripcion.StartsWith("Compiling finished", StringComparison.Ordinal))
                {
                    destino.Resumen = descripcion;
                }
                else if (!string.IsNullOrWhiteSpace(descripcion) &&
                    mensaje.State == CompilerResultState.Error)
                {
                    destino.Errores.Add(descripcion);
                }
                else if (!string.IsNullOrWhiteSpace(descripcion) &&
                    mensaje.State == CompilerResultState.Warning)
                {
                    destino.Avisos.Add(descripcion);
                }
                Recorrer(mensaje.Messages, destino);
            }
        }

        private sealed class Mensajes
        {
            public bool Legible;
            public List<string> Errores = new List<string>();
            public List<string> Avisos = new List<string>();
            public string Resumen = string.Empty;
        }
    }
}
