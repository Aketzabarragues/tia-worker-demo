// Operaciones de exportar/importar: exportar_bloques, exportar_tablas,
// importar_bloques, importar_tablas. Replica zc_suite/tia_ops/exportar.py
// e importar.py. La API de exportacion/importacion (Export con
// export_format/keep_folder_structure, ImportBlocks/ImportPlcTags) no
// esta en los stubs: se invoca por reflexion; si falta, api_no_verificada.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;

namespace TiaWorker.Operaciones
{
    public sealed class ExportarImportarOperaciones : OperacionBase
    {
        public ExportarImportarOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        // Replica zc_suite/tia_ops/exportar.py:84 exportar_bloques.
        // Formato SimaticSD; nombres null = todos; lista vacia -> error.
        public object ExportarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string destino = peticion.TextoRequerido("destino");
            bool mantener = peticion.ElementoRequerido("mantener_estructura")
                .ToObject<bool>();
            PlcSoftware software = PlcRequerido(plc);
            PrepararDestino(destino);
            var filtro = FiltroDe(peticion);
            var nombres = new JArray();
            var omitidos = new JArray();
            int total = ContarBloques(software, filtro);
            int actual = 0;
            foreach (BloqueConRuta entrada in BloquesConRutaDelPlc(software))
            {
                ComprobarCancelacion();
                if (filtro != null && !filtro.Contains(entrada.Bloque.Name))
                {
                    continue;
                }
                actual++;
                ExportarObjeto(entrada.Bloque, destino, "SimaticSD", mantener);
                nombres.Add(entrada.Bloque.Name);
                EmitirProgreso(peticion, actual, total, "exportar_bloques: " + entrada.Bloque.Name);
            }
            if (filtro != null)
            {
                foreach (string nombre in filtro)
                {
                    if (!Contiene(nombres, nombre))
                    {
                        omitidos.Add(nombre);
                    }
                }
            }
            var respuesta = new JObject();
            respuesta["exportado_a"] = destino;
            respuesta["cantidad"] = nombres.Count;
            respuesta["nombres"] = nombres;
            respuesta["omitidos"] = omitidos;
            return respuesta;
        }

        // Replica zc_suite/tia_ops/exportar.py:150 exportar_tablas.
        // SIN export_format (las tablas no lo aceptan) y mantener_estructura
        // OBLIGATORIO: con False la transaccion muere al reimportar.
        public object ExportarTablas(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string destino = peticion.TextoRequerido("destino");
            bool mantener = peticion.ElementoRequerido("mantener_estructura")
                .ToObject<bool>();
            PlcSoftware software = PlcRequerido(plc);
            PrepararDestino(destino);
            var filtro = FiltroDe(peticion);
            var nombres = new JArray();
            var omitidos = new JArray();
            int total = ContarTablas(software, filtro);
            int actual = 0;
            foreach (TablaConRuta entrada in TablasConRutaDelPlc(software))
            {
                ComprobarCancelacion();
                if (filtro != null && !filtro.Contains(entrada.Tabla.Name))
                {
                    continue;
                }
                actual++;
                ExportarObjeto(entrada.Tabla, destino, null, mantener);
                nombres.Add(entrada.Tabla.Name);
                EmitirProgreso(peticion, actual, total, "exportar_tablas: " + entrada.Tabla.Name);
            }
            if (filtro != null)
            {
                foreach (string nombre in filtro)
                {
                    if (!Contiene(nombres, nombre))
                    {
                        omitidos.Add(nombre);
                    }
                }
            }
            var respuesta = new JObject();
            respuesta["exportado_a"] = destino;
            respuesta["cantidad"] = nombres.Count;
            respuesta["nombres"] = nombres;
            respuesta["omitidos"] = omitidos;
            return respuesta;
        }

        // Replica zc_suite/tia_ops/importar.py:31 importar_bloques.
        // REGLA CRITICA: NO pasar target_folder_path si carpeta_destino
        // esta vacia (rompe el match UPDATE de V21).
        public object ImportarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string origen = peticion.TextoRequerido("origen");
            string carpetaDestino = peticion.TextoOpcional("carpeta_destino", string.Empty);
            PlcSoftware software = PlcRequerido(plc);
            PrepararOrigen(origen);
            Importar(software, "ImportBlocks", origen, carpetaDestino);
            return ResultadoImportacion(origen, carpetaDestino);
        }

        // Replica zc_suite/tia_ops/importar.py:90 importar_tablas.
        public object ImportarTablas(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string origen = peticion.TextoRequerido("origen");
            string carpetaDestino = peticion.TextoOpcional("carpeta_destino", string.Empty);
            PlcSoftware software = PlcRequerido(plc);
            PrepararOrigen(origen);
            Importar(software, "ImportPlcTags", origen, carpetaDestino);
            return ResultadoImportacion(origen, carpetaDestino);
        }

        private static Dictionary<string, object> ResultadoImportacion(
            string origen, string carpetaDestino)
        {
            var ficheros = new List<string>();
            // net48: Path.GetRelativePath no existe (.NET Core 3+).
            string raiz = Path.GetFullPath(origen).TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            foreach (string fichero in Directory.GetFiles(origen, "*",
                SearchOption.AllDirectories))
            {
                string completo = Path.GetFullPath(fichero);
                string relativa = completo.StartsWith(raiz,
                        StringComparison.OrdinalIgnoreCase)
                    ? completo.Substring(raiz.Length)
                    : completo;
                ficheros.Add(relativa.TrimStart(
                    Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
                    .Replace('\\', '/'));
            }
            ficheros.Sort(StringComparer.Ordinal);
            return new Dictionary<string, object>
            {
                ["importado_de"] = origen,
                ["carpeta_destino"] = carpetaDestino,
                ["num_ficheros"] = ficheros.Count,
                ["ficheros"] = ficheros,
            };
        }

        private static void Importar(PlcSoftware software, string metodo,
            string origen, string carpetaDestino)
        {
            MethodInfo objetivo = null;
            foreach (MethodInfo candidato in software.GetType().GetMethods())
            {
                if (candidato.Name == metodo && candidato.GetParameters().Length >= 1)
                {
                    objetivo = candidato;
                    break;
                }
            }
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "PlcSoftware no expone '" + metodo + "' en esta API");
            }
            object[] argumentos = carpetaDestino.Length > 0
                ? new object[] { new DirectoryInfo(origen), carpetaDestino }
                : new object[] { new DirectoryInfo(origen) }; // sin target_folder_path
            try
            {
                objetivo.Invoke(software, argumentos);
            }
            catch (TargetInvocationException exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "no se pudo importar desde '" + origen + "': " + exc.InnerException?.Message);
            }
        }

        private static void ExportarObjeto(object objeto, string destino,
            string formato, bool mantenerEstructura)
        {
            MethodInfo metodo = null;
            foreach (MethodInfo candidato in objeto.GetType().GetMethods())
            {
                if (candidato.Name == "Export" && candidato.GetParameters().Length >= 1)
                {
                    metodo = candidato;
                    break;
                }
            }
            if (metodo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    objeto.GetType().Name + " no expone Export en esta API");
            }
            int parametros = metodo.GetParameters().Length;
            object[] argumentos = formato == null
                ? new object[] { new DirectoryInfo(destino), mantenerEstructura }
                : new object[] { new DirectoryInfo(destino), formato, mantenerEstructura };
            if (argumentos.Length != parametros)
            {
                argumentos = new object[] { new DirectoryInfo(destino) };
            }
            try
            {
                metodo.Invoke(objeto, argumentos);
            }
            catch (TargetInvocationException exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "no se pudo exportar '" + NombreDe(objeto) + "': " +
                    exc.InnerException?.Message);
            }
        }

        private static string NombreDe(object objeto)
        {
            try
            {
                return Convert.ToString(objeto.GetType().GetProperty("Name")
                    ?.GetValue(objeto, null));
            }
            catch (Exception)
            {
                return objeto.GetType().Name;
            }
        }

        private static void PrepararDestino(string destino)
        {
            if (string.IsNullOrWhiteSpace(destino))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere el directorio destino.");
            }
            try
            {
                Directory.CreateDirectory(destino);
            }
            catch (Exception exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "No se pudo crear el destino '" + destino + "': " + exc.Message);
            }
        }

        private static void PrepararOrigen(string origen)
        {
            if (string.IsNullOrWhiteSpace(origen))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere la carpeta de origen.");
            }
            if (!Directory.Exists(origen))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "El directorio de importacion no existe o no es accesible: '" + origen + "'.");
            }
            if (Directory.GetFiles(origen, "*", SearchOption.AllDirectories).Length == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "El directorio de importacion esta vacio: '" + origen + "'.");
            }
        }

        private static HashSet<string> FiltroDe(Peticion peticion)
        {
            JToken token;
            if (peticion.Args == null || !peticion.Args.TryGetValue("nombres", out token))
            {
                return null; // nombres ausente = todos
            }
            if (token.Type == JTokenType.Null)
            {
                return null;
            }
            if (token.Type != JTokenType.Array || ((JArray)token).Count == 0) // JToken no tiene Count en net48
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere la lista de nombres a exportar: la lista esta vacia. " +
                    "Usa None para exportar todos.");
            }
            var filtro = new HashSet<string>(StringComparer.Ordinal);
            foreach (JToken elemento in token)
            {
                if (elemento.Type == JTokenType.String)
                {
                    filtro.Add(elemento.Value<string>());
                }
            }
            if (filtro.Count == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "Se requiere la lista de nombres a exportar: la lista esta vacia. " +
                    "Usa None para exportar todos.");
            }
            return filtro;
        }

        private static bool Contiene(JArray nombres, string nombre)
        {
            foreach (JToken token in nombres)
            {
                if (string.Equals(token.Value<string>(), nombre, StringComparison.Ordinal))
                {
                    return true;
                }
            }
            return false;
        }

        private static int ContarBloques(PlcSoftware software, HashSet<string> filtro)
        {
            int total = 0;
            foreach (BloqueConRuta entrada in BloquesConRutaDelPlc(software))
            {
                if (filtro == null || filtro.Contains(entrada.Bloque.Name))
                {
                    total++;
                }
            }
            return total;
        }

        private static int ContarTablas(PlcSoftware software, HashSet<string> filtro)
        {
            int total = 0;
            foreach (TablaConRuta entrada in TablasConRutaDelPlc(software))
            {
                if (filtro == null || filtro.Contains(entrada.Tabla.Name))
                {
                    total++;
                }
            }
            return total;
        }
    }
}
