// Operaciones de constantes de usuario: leer_constantes, cambiar_valor,
// renombrar_constante. Replica zc_suite/tia_ops/constantes.py.
// La API de PlcUserConstant (UserConstants, Value/Name) no esta en los
// stubs de referencia: se accede por reflexion y, si falta, se devuelve
// api_no_verificada (docs/NO_VERIFICADO.md). Escritura via
// IEngineeringObject.SetAttribute + releer (anti-fallo-silencioso).
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Siemens.Engineering;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Tags;

namespace TiaWorker.Operaciones
{
    public sealed class ConstantesOperaciones : OperacionBase
    {
        public ConstantesOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        // Replica zc_suite/tia_ops/constantes.py:32 leer_constantes.
        public object LeerConstantes(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string tabla = peticion.TextoRequerido("tabla");
            var lista = new List<object>();
            foreach (object constante in ConstantesDe(plc, tabla))
            {
                string nombre = NombreDe(constante);
                if (nombre == null)
                {
                    continue; // como _nombre_constante :162-172
                }
                var dto = new Dictionary<string, object>
                {
                    ["nombre"] = nombre,
                    ["valor"] = TextoDe(LeerAtributo(constante, "Value")),
                };
                lista.Add(dto);
            }
            return new Dictionary<string, object> { ["constantes"] = lista };
        }

        // Replica zc_suite/tia_ops/constantes.py:65 cambiar_valor.
        public object CambiarValor(Peticion peticion)
        {
            EscrituraRequerida();
            TransaccionRequerida();
            string plc = peticion.TextoRequerido("plc");
            string tabla = peticion.TextoRequerido("tabla");
            string nombre = peticion.TextoRequerido("nombre");
            object valor = peticion.ElementoRequerido("valor").ToObject<object>();
            object constante = BuscarConstante(plc, tabla, nombre);
            EscribirYVerificar(constante, "Value", valor, nombre, tabla);
            return new Dictionary<string, object> { ["nombre"] = nombre, ["valor"] = valor };
        }

        // Replica zc_suite/tia_ops/constantes.py:109 renombrar (en el
        // protocolo: renombrar_constante, nombre inequívoco).
        public object RenombrarConstante(Peticion peticion)
        {
            EscrituraRequerida();
            TransaccionRequerida();
            string plc = peticion.TextoRequerido("plc");
            string tabla = peticion.TextoRequerido("tabla");
            string nombre = peticion.TextoRequerido("nombre");
            string nuevoNombre = peticion.TextoRequerido("nuevo_nombre");
            object constante = BuscarConstante(plc, tabla, nombre);
            EscribirYVerificar(constante, "Name", nuevoNombre, nombre, tabla);
            return new Dictionary<string, object>
            {
                ["nombre"] = nombre,
                ["nuevo_nombre"] = nuevoNombre,
            };
        }

        private List<object> ConstantesDe(string plc, string tabla)
        {
            PlcSoftware software = PlcRequerido(plc);
            PlcTagTable objetivo = null;
            foreach (TablaConRuta entrada in TablasConRutaDelPlc(software))
            {
                if (string.Equals(entrada.Tabla.Name, tabla, StringComparison.Ordinal))
                {
                    objetivo = entrada.Tabla;
                    break;
                }
            }
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.TablaNoEncontrada,
                    "Tabla '" + tabla + "' no encontrada en el PLC."); // _resolver.py:66
            }
            PropertyInfo propiedad = objetivo.GetType().GetProperty("UserConstants");
            if (propiedad == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "PlcTagTable no expone UserConstants en esta API");
            }
            var lista = new List<object>();
            foreach (object constante in (IEnumerable)propiedad.GetValue(objetivo, null))
            {
                lista.Add(constante);
            }
            return lista;
        }

        private object BuscarConstante(string plc, string tabla, string nombre)
        {
            foreach (object constante in ConstantesDe(plc, tabla))
            {
                if (string.Equals(NombreDe(constante), nombre, StringComparison.Ordinal))
                {
                    return constante;
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ConstanteNoEncontrada,
                "Constante '" + nombre + "' no encontrada en la tabla '" + tabla + "'.");
        }

        private static string NombreDe(object constante)
        {
            try
            {
                return Convert.ToString(LeerAtributo(constante, "Name"));
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static object LeerAtributo(object objetivo, string nombre)
        {
            if (objetivo is IEngineeringObject ingenieria)
            {
                return ingenieria.GetAttribute(nombre);
            }
            PropertyInfo propiedad = objetivo.GetType().GetProperty(nombre);
            return propiedad != null ? propiedad.GetValue(objetivo, null) : null;
        }

        private static string TextoDe(object valor)
        {
            return valor == null ? string.Empty : Convert.ToString(valor); // constantes.py:187
        }

        private static void EscribirYVerificar(
            object constante, string propiedad, object valor, string nombre, string tabla)
        {
            if (!(constante is IEngineeringObject ingenieria))
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "la constante no expone IEngineeringObject");
            }
            object anterior = LeerAtributo(constante, propiedad);
            try
            {
                ingenieria.SetAttribute(propiedad, Convert.ToString(valor));
            }
            catch (Exception exc)
            {
                Contexto.LiberarTodo("escritura_constante_fallo");
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "SetAttribute('" + propiedad + "') de la constante '" + nombre +
                    "' lanzó: " + exc.Message + "; transacción liberada con rollback");
            }
            object releido = LeerAtributo(constante, propiedad);
            if (!string.Equals(Convert.ToString(releido), Convert.ToString(valor),
                    StringComparison.Ordinal))
            {
                throw new ErrorWorkerExcepcion(TiposError.FalloSilencioso,
                    "la constante '" + nombre + "' en la tabla '" + tabla +
                    "' no cambió (valor anterior: " + anterior +
                    ", releído: " + releido + ")");
            }
        }

    }
}
