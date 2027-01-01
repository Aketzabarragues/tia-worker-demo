// Operaciones de exportar/importar: exportar_bloques, exportar_tablas,
// importar_bloques, importar_tablas. Replica zc_suite/tia_ops/exportar.py
// e importar.py. API REAL V21 (verificada en Siemens.Engineering.Step7.xml
// / Base.xml):
//   PlcBlock.ExportAsDocuments(DirectoryInfo, string) [Step7.xml:4696]
//   PlcTagTable.Export(FileInfo, ExportOptions) [Step7.xml:13741]
//   PlcBlockComposition.Import(FileInfo, ImportOptions) [Step7.xml:4927]
//   PlcBlockComposition.ImportFromDocuments(DirectoryInfo, string,
//     ImportDocumentOptions) [Step7.xml:4946]
//   PlcTagTableComposition.Import(FileInfo, ImportOptions) [Step7.xml:13872]
// NO existen en Openness export_format/keep_folder_structure/
// target_folder_path: son extensiones del wrapper siemens_tia_scripting.
// mantener_estructura se acepta y se ignora (documentado en PARIDAD.md).
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Newtonsoft.Json.Linq;
using Siemens.Engineering;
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
        // ExportAsDocuments(DirectoryInfo, nombre) es lo mas parejo a la
        // app: destino es un directorio y el nombre del documento lo da
        // el llamador (Step7.xml:4696); produce .s7dcl/.s7res que se
        // reimportan con ImportFromDocuments. nombres null = todos;
        // lista vacia -> error con el literal de la app.
        public object ExportarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string destino = peticion.TextoRequerido("destino");
            // mantener_estructura: aceptado por compatibilidad de protocolo;
            // Openness no tiene keep_folder_structure: se ignora.
            peticion.ElementoRequerido("mantener_estructura");
            PlcSoftware software = PlcRequerido(plc);
            PrepararDestino(destino);
            var filtro = FiltroDe(peticion);
            var nombres = new JArray();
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
                try
                {
                    entrada.Bloque.ExportAsDocuments(
                        new DirectoryInfo(destino), entrada.Bloque.Name);
                }
                catch (Exception exc)
                {
                    // exportar.py:57-81: "No se pudo exportar el bloque ...".
                    throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                        "No se pudo exportar el bloque '" + entrada.Bloque.Name +
                        "'. " + exc.GetType().Name + ": " + exc.Message);
                }
                nombres.Add(entrada.Bloque.Name);
                EmitirProgreso(peticion, actual, total,
                    "exportar_bloques: " + entrada.Bloque.Name);
            }
            var respuesta = new JObject();
            respuesta["exportado_a"] = destino;
            respuesta["cantidad"] = nombres.Count;
            respuesta["nombres"] = nombres;
            respuesta["omitidos"] = Omitidos(filtro, nombres);
            return respuesta;
        }

        // Replica zc_suite/tia_ops/exportar.py:150 exportar_tablas.
        // PlcTagTable.Export va a FICHERO (Step7.xml:13741): cada tabla a
        // un <nombre>.xml dentro del directorio destino, SIN export_format
        // (las tablas no lo aceptan). mantener_estructura OBLIGATORIO en
        // el protocolo; Openness no lo usa: se acepta e ignora.
        public object ExportarTablas(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string destino = peticion.TextoRequerido("destino");
            peticion.ElementoRequerido("mantener_estructura");
            PlcSoftware software = PlcRequerido(plc);
            PrepararDestino(destino);
            var filtro = FiltroDe(peticion);
            var nombres = new JArray();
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
                try
                {
                    entrada.Tabla.Export(
                        new FileInfo(Path.Combine(destino,
                            entrada.Tabla.Name + ".xml")),
                        ExportOptions.WithDefaults);
                }
                catch (Exception exc)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                        "No se pudo exportar la tabla '" + entrada.Tabla.Name +
                        "'. " + exc.GetType().Name + ": " + exc.Message);
                }
                nombres.Add(entrada.Tabla.Name);
                EmitirProgreso(peticion, actual, total,
                    "exportar_tablas: " + entrada.Tabla.Name);
            }
            var respuesta = new JObject();
            respuesta["exportado_a"] = destino;
            respuesta["cantidad"] = nombres.Count;
            respuesta["nombres"] = nombres;
            respuesta["omitidos"] = Omitidos(filtro, nombres);
            return respuesta;
        }

        // Replica zc_suite/tia_ops/importar.py:31 importar_bloques.
        // REGLA CRITICA de la app: sin target_folder_path si la carpeta
        // destino esta vacia. Openness no tiene overload con carpeta
        // destino: se importa fichero a fichero (XML con Import,
        // documentos .s7dcl con ImportFromDocuments) y carpeta_destino
        // se acepta y se devuelve, sin pasarla a TIA (PARIDAD.md).
        public object ImportarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string origen = peticion.TextoRequerido("origen");
            string carpetaDestino = peticion.TextoOpcional("carpeta_destino", string.Empty);
            PlcSoftware software = PlcRequerido(plc);
            PrepararOrigen(origen);
            try
            {
                foreach (string fichero in FicherosOrdenados(origen))
                {
                    ComprobarCancelacion();
                    if (string.Equals(Path.GetExtension(fichero), ".xml",
                            StringComparison.OrdinalIgnoreCase))
                    {
                        software.BlockGroup.Blocks.Import(
                            new FileInfo(fichero), ImportOptions.Override);
                    }
                    else if (string.Equals(Path.GetExtension(fichero), ".s7dcl",
                            StringComparison.OrdinalIgnoreCase))
                    {
                        software.BlockGroup.Blocks.ImportFromDocuments(
                            new DirectoryInfo(Path.GetDirectoryName(fichero)),
                            Path.GetFileNameWithoutExtension(fichero),
                            ImportDocumentOptions.Override);
                    }
                }
            }
            catch (ErrorWorkerExcepcion)
            {
                throw;
            }
            catch (Exception exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "No se pudieron importar los bloques desde '" + origen +
                    "': " + exc.GetType().Name + ": " + exc.Message);
            }
            return ResultadoImportacion(origen, carpetaDestino);
        }

        // Replica zc_suite/tia_ops/importar.py:90 importar_tablas.
        // El XML exportado lleva ID="0" (el ID interno no se preserva en
        // SimaticML) y no trae el grupo de la tabla: solo <Name>. Como
        // Override solo hace match si el objeto existente esta en la
        // MISMA composicion, se localiza por nombre la composicion
        // (TagTables del grupo) donde vive la tabla y se importa AHI
        // con Override [Step7.xml:13872]; una tabla nueva va a la raiz
        // con None. Un fallo por fichero se registra en "fallos" y se
        // CONTINUA con el resto; si TODOS los .xml fallan, error
        // tipado con el literal de la app.
        public object ImportarTablas(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string origen = peticion.TextoRequerido("origen");
            string carpetaDestino = peticion.TextoOpcional("carpeta_destino", string.Empty);
            PlcSoftware software = PlcRequerido(plc);
            PrepararOrigen(origen);
            var indice = new Dictionary<string, PlcTagTableComposition>(StringComparer.Ordinal);
            IndexarGruposDeTablas(software.TagTableGroup, indice);
            var fallos = new JArray();
            int xmlIntentados = 0;
            foreach (string fichero in FicherosOrdenados(origen))
            {
                ComprobarCancelacion();
                if (!string.Equals(Path.GetExtension(fichero), ".xml",
                        StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                xmlIntentados++;
                string nombre = NombreDeTablaEnXml(fichero);
                if (string.IsNullOrWhiteSpace(nombre))
                {
                    fallos.Add(new JObject
                    {
                        ["fichero"] = RelativaDe(origen, fichero),
                        ["error"] = "no se pudo leer el nombre de la tabla en el XML",
                    });
                    continue;
                }
                PlcTagTableComposition composicion;
                ImportOptions opciones;
                if (indice.TryGetValue(nombre, out composicion))
                {
                    opciones = ImportOptions.Override;
                }
                else
                {
                    composicion = software.TagTableGroup.TagTables;
                    opciones = ImportOptions.None;
                }
                try
                {
                    IList<PlcTagTable> importadas = composicion.Import(
                        new FileInfo(fichero), opciones);
                    if (importadas == null || importadas.Count == 0)
                    {
                        fallos.Add(new JObject
                        {
                            ["fichero"] = RelativaDe(origen, fichero),
                            ["error"] = "Import devolvió 0 tablas",
                        });
                    }
                }
                catch (Exception exc)
                {
                    fallos.Add(new JObject
                    {
                        ["fichero"] = RelativaDe(origen, fichero),
                        ["error"] = exc.GetType().Name + ": " + exc.Message,
                    });
                }
            }
            if (xmlIntentados > 0 && fallos.Count == xmlIntentados)
            {
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "No se pudieron importar las tablas desde '" + origen +
                    "': " + fallos[0]["error"].Value<string>());
            }
            Dictionary<string, object> respuesta = ResultadoImportacion(origen, carpetaDestino);
            respuesta["fallos"] = fallos;
            return respuesta;
        }

        // Recorre el arbol de grupos (grupo sistema -> Groups recursivo,
        // Step7.xml:14032/14044) y deja nombre -> composicion TagTables
        // del grupo donde vive cada tabla. Primera aparicion gana si un
        // nombre se repite en grupos distintos.
        private static void IndexarGruposDeTablas(
            PlcTagTableGroup grupo,
            Dictionary<string, PlcTagTableComposition> indice)
        {
            foreach (PlcTagTable tabla in grupo.TagTables)
            {
                if (!indice.ContainsKey(tabla.Name))
                {
                    indice.Add(tabla.Name, grupo.TagTables);
                }
            }
            foreach (PlcTagTableUserGroup subgrupo in grupo.Groups)
            {
                IndexarGruposDeTablas(subgrupo, indice);
            }
        }

        // <SW.Tags.PlcTagTable ...><AttributeList><Name>NOMBRE</Name>:
        // null si el fichero no es legible o no trae ese Name. Se lee con
        // busqueda de texto (sin System.Xml.dll: el build sin SDK solo
        // referencia mscorlib/System/System.Core).
        private static string NombreDeTablaEnXml(string fichero)
        {
            string texto;
            try
            {
                texto = File.ReadAllText(fichero, Encoding.UTF8);
            }
            catch (Exception)
            {
                return null;
            }
            int inicioLista = texto.IndexOf("<AttributeList", StringComparison.Ordinal);
            if (inicioLista < 0)
            {
                return null;
            }
            int inicioName = texto.IndexOf("<Name>", inicioLista, StringComparison.Ordinal);
            if (inicioName < 0)
            {
                return null;
            }
            int inicioValor = inicioName + "<Name>".Length;
            int finValor = texto.IndexOf("</Name>", inicioValor, StringComparison.Ordinal);
            if (finValor < 0)
            {
                return null;
            }
            string nombre = texto.Substring(inicioValor, finValor - inicioValor).Trim();
            return string.IsNullOrWhiteSpace(nombre) ? null : nombre;
        }

        private static List<string> FicherosOrdenados(string origen)
        {
            var ficheros = new List<string>(Directory.GetFiles(origen, "*",
                SearchOption.AllDirectories));
            ficheros.Sort(StringComparer.Ordinal);
            return ficheros;
        }

        // net48: Path.GetRelativePath no existe (.NET Core 3+).
        private static string RelativaDe(string origen, string fichero)
        {
            string raiz = Path.GetFullPath(origen).TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            string completo = Path.GetFullPath(fichero);
            string relativa = completo.StartsWith(raiz,
                    StringComparison.OrdinalIgnoreCase)
                ? completo.Substring(raiz.Length)
                : completo;
            return relativa.TrimStart(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
                .Replace('\\', '/');
        }

        private static Dictionary<string, object> ResultadoImportacion(
            string origen, string carpetaDestino)
        {
            var ficheros = new List<string>();
            foreach (string fichero in Directory.GetFiles(origen, "*",
                SearchOption.AllDirectories))
            {
                ficheros.Add(RelativaDe(origen, fichero));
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

        private static JArray Omitidos(HashSet<string> filtro, JArray nombres)
        {
            var omitidos = new JArray();
            if (filtro == null)
            {
                return omitidos;
            }
            var pendientes = new List<string>();
            foreach (string nombre in filtro)
            {
                if (!Contiene(nombres, nombre))
                {
                    pendientes.Add(nombre);
                }
            }
            pendientes.Sort(StringComparer.Ordinal);
            foreach (string nombre in pendientes)
            {
                omitidos.Add(nombre);
            }
            return omitidos;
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
