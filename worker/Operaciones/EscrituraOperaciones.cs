// Operaciones de escritura: solo con --permitir-escritura; crear_proyecto
// además exige --permitir-crear y solo actúa dentro de la carpeta indicada.
//
// Literales citados del informe 01_patrones_openness.md:
//   ExclusiveAccess(text): Core.cs:238, uso SKILL.md:188; Transaction:
//   Core.cs:52, patrón SKILL.md:213-226; CommitOnDispose: Core.cs:268 y
//   SKILL.md:228-230 (obligatorio); CanCommit: Core.cs:266 y guard
//   Program.cs:1208; rollback = Dispose sin CommitOnDispose: SKILL.md:230-234;
//   Projects.Create(DirectoryInfo, name): Core.cs:222; portal headless vía
//   reflexión (CrearPortalHeadless): SKILL.md:131,142-143; el stub no
//   declara WithoutUserInterface ni un constructor de TiaPortal (Core.cs:229,
//   248-251) → docs/NO_VERIFICADO.md.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.Library;
using Siemens.Engineering.Library.MasterCopies;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.ExternalSources;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.Types;
using Siemens.Engineering.VersionControl;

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
            try
            {
                // Transaction(project, descripcion): Core.cs:52; SKILL.md:221-222
                Contexto.Transaccion = Contexto.Acceso.Transaction(proyecto, "demo_tia_worker");
            }
            catch (Exception exc)
            {
                // Si Transaction(...) lanza, Acceso queda fijado con
                // Transaccion a null y el siguiente transaccion_iniciar pediría
                // un segundo ExclusiveAccess: liberarlo ya (Dispose, Core.cs:57).
                Console.Error.WriteLine("TIA worker: Acceso.Transaction lanzó: " + exc);
                ExclusiveAccess acceso = Contexto.Acceso;
                Contexto.Acceso = null;
                try
                {
                    acceso?.Dispose();
                }
                catch (Exception excLib)
                {
                    Console.Error.WriteLine("TIA worker: error al liberar el acceso tras el " +
                        "fallo de Transaction (" + excLib.Message + ")");
                }
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "no se pudo iniciar la transacción: " + exc.Message +
                    "; acceso exclusivo liberado");
            }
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
            JToken valor = peticion.ElementoRequerido("valor");
            // La validación va ANTES de tocar TIA (lección verificada de zc:
            // "con un numero invalido no se toca TIA en absoluto", informe
            // 13_number_validacion_fix.md, sección 1).
            Type tipoEsperado = TipoDePropiedadEscriturable(propiedad);
            object valorNuevo = ValidarValor(propiedad, valor, tipoEsperado);
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            // Las propiedades de PlcBlock son get-only en el stub V21
            // (Blocks.cs:64-73): la vía REAL de escritura es
            // IEngineeringObject.SetAttribute(name, value) (Blocks.cs:78) y la
            // de lectura GetAttribute (Blocks.cs:77; interfaz Core.cs:89-90).
            if (!(objetivo is IEngineeringObject ingenieria))
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el bloque " + plc + "/" + bloque + " no expone IEngineeringObject; " +
                    "no se pueden escribir atributos");
            }
            object anterior;
            try
            {
                anterior = ingenieria.GetAttribute(propiedad); // Blocks.cs:77
            }
            catch (Exception exc)
            {
                // Con la whitelist verificada de zc, un fallo aquí es
                // inesperado: error_interno sin haber escrito nada todavía.
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "no se pudo leer el atributo '" + propiedad + "' de " + plc + "/" +
                    bloque + " (" + exc.Message + ")");
            }
            try
            {
                ingenieria.SetAttribute(propiedad, valorNuevo); // Blocks.cs:78
            }
            catch (Exception exc)
            {
                // La escritura lanzó: la transacción NO debe quedar confirmable.
                // Rollback = Dispose sin CommitOnDispose (SKILL.md:230-234) y
                // error con el mensaje REAL de la excepción. El rollback real
                // depende de TIA Portal: docs/NO_VERIFICADO.md.
                Console.Error.WriteLine("TIA worker: SetAttribute('" + propiedad +
                    "') de " + plc + "/" + bloque + " lanzó: " + exc);
                Contexto.LiberarTodo("escritura_fallo");
                throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                    "SetAttribute('" + propiedad + "') lanzó: " + exc.Message +
                    "; transacción liberada con rollback");
            }
            // RELEER y comparar: si el valor no cambió, fallo silencioso.
            // Comparación TOLERANTE (precedente zc, bloques.py:308:
            // str(actual).strip() != str(valor).strip()): Openness podría
            // devolver el atributo en otro tipo boxed o normalizado (p. ej.
            // una cadena para Number); con Equals se daría un
            // fallo_silencioso FALSO. Se normalizan ambos lados a string.
            object releido = ingenieria.GetAttribute(propiedad); // Blocks.cs:77
            if (!string.Equals(TextoNormalizado(releido), TextoNormalizado(valorNuevo),
                    StringComparison.Ordinal))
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
                // Valor NORMALIZADO (validar_numero/validar_nombre,
                // bloques.py:201-234/237-255): int para Number, strip para
                // Name; el releido solo valida, no se devuelve crudo.
                ["valor"] = valorNuevo,
            };
        }

        // Propiedades ESCRIBIBLES de un bloque PlcBlock, alineadas con la
        // referencia zc-automation-suite: PROPIEDADES_EDITABLES =
        // frozenset({"Name", "Number"}) (backend/zc_suite/tia_ops/bloques.py:58).
        // Title/Comment/Author/Version son la ruta OFFLINE del simulador SD
        // (backend/zc_suite/simatic/sd/propiedades.py:46): fuera del alcance
        // del demo Openness, NO se aceptan (docs/NO_VERIFICADO.md).
        private static readonly Dictionary<string, Type> PROPIEDADES_ESCRITIBLES =
            new Dictionary<string, Type>
            {
                ["Name"] = typeof(string),
                ["Number"] = typeof(int),
            };

        private static Type TipoDePropiedadEscriturable(string propiedad)
        {
            if (PROPIEDADES_ESCRITIBLES.TryGetValue(propiedad, out Type tipo))
            {
                return tipo;
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "la propiedad '" + propiedad + "' no es escribible; las propiedades " +
                "escribibles de un bloque son Name (cadena) y Number (entero)");
        }

        // Validación del valor. Reglas de zc (backend/zc_suite/tia_ops/
        // bloques.py), citadas con su línea exacta:
        //   - Name: cadena no vacía tras strip; se usa la versión strippeada
        //     (validar_nombre, bloques.py:237-255).
        //   - Number: entero NO NEGATIVO (incluido 0); se rechazan bool,
        //     float, cadenas y negativos (validar_numero, bloques.py:201-234;
        //     "entero no negativo" en su docstring :204 y la regla `valor >= 0`
        //     en :221). DESVÍA menor: zc normaliza cadenas numéricas
        //     ("123"→123) en su frontera Python; el demo exige el entero JSON
        //     directamente.
        //   - Tipo pasado a SetAttribute: NATIVO (string/int), NO str(valor)
        //     como hace el SDK de zc (bloques.py:301 `value=str(valor)`): ese
        //     str() pertenece a la frontera de su SDK nativo y no es
        //     verificable aquí contra Openness. Si TIA exigiera otra forma,
        //     el fallo queda tipado: SetAttribute lanza → error_interno +
        //     rollback, o el valor no cambia → fallo_silencioso.
        private static object ValidarValor(string propiedad, JToken valor, Type tipoEsperado)
        {
            if (tipoEsperado == typeof(string))
            {
                if (valor.Type != JTokenType.String)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'valor' de Name debe ser una cadena");
                }
                string texto = valor.Value<string>().Trim();
                if (texto.Length == 0)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'valor' de Name debe ser una cadena no vacía");
                }
                return texto;
            }
            // tipoEsperado == typeof(int): Number
            if (valor.Type != JTokenType.Integer)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'valor' de Number debe ser un entero (se rechazan bool, float " +
                    "y cadenas)");
            }
            int numero;
            try
            {
                numero = valor.ToObject<int>();
            }
            catch (OverflowException)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'valor' de Number es un entero fuera de rango");
            }
            // zc rechaza los negativos: el número de un bloque es un entero
            // NO negativo (validar_numero, bloques.py:201-234; regla en :221).
            if (numero < 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'valor' de Number debe ser un entero no negativo (0, 1, 2, ...)");
            }
            return numero;
        }

        // Normalización para la comparación tolerante del releer: igual que
        // zc hace con str(x).strip() (bloques.py:308). Convert.ToString(null)
        // devuelve "" y nunca lanza.
        private static string TextoNormalizado(object valor) =>
            Convert.ToString(valor).Trim();

        public object CrearProyecto(Peticion peticion)
        {
            EscrituraRequerida();
            if (!Contexto.PermitirCrear)
            {
                throw new ErrorWorkerExcepcion(TiposError.CrearProyectoNoPermitido,
                    "crear_proyecto_no_permitido: relanza el worker con --permitir-crear " +
                    "y --permitir-escritura");
            }
            // Prohibido crear/abrir/cerrar proyectos dentro de una transacción
            // activa (SKILL.md:236-239, citado en informe 01_patrones_openness.md:138:
            // "project create/open/open-with-upgrade/save/save-as/close ... raise a
            // recoverable exception while a transaction is active").
            if (Contexto.Transaccion != null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "no se puede crear un proyecto con una transacción activa ('" +
                    Contexto.TextoTransaccion + "'); confirma o revierte primero");
            }
            ExigirResolvedor();
            string carpeta = peticion.TextoRequerido("carpeta");
            // Validar antes de Directory.CreateDirectory(""): con carpeta
            // vacía lanzaba ArgumentException y salía error_interno, mientras
            // el contrato (y el fake) quieren parametros_invalidos.
            if (carpeta.Trim().Length == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'carpeta' debe ser una ruta no vacía");
            }
            string nombre = peticion.TextoRequerido("nombre");
            if (nombre.Length == 0 || Path.GetFileName(nombre) != nombre)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'nombre' debe ser un nombre simple (sin separadores de ruta)");
            }
            Directory.CreateDirectory(carpeta);
            string destino = Path.GetFullPath(Path.Combine(carpeta, nombre));
            // GetFullPath conserva el separador final de 'carpeta' y la
            // comparación de contención fallaría espuriamente ("C:\tmp" vs
            // "C:\tmp\"): normaliza quitando los separadores finales.
            string baseDir = Path.GetFullPath(carpeta).TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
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
                Contexto.Portal = CrearPortalHeadless();
            }
            // Projects.Create(DirectoryInfo, name): Core.cs:222
            Contexto.Proyecto = Contexto.Portal.Projects.Create(new DirectoryInfo(carpeta), nombre);
            Contexto.RutaProyecto = destino;
            return new Dictionary<string, object> { ["nombre"] = nombre, ["ruta"] = destino };
        }
        // vci_asignar: elige la API segun el estado PREVIO del objeto en
        // el workspace pedido (Base.xml):
        //   no mapeado -> ExportObject (crea ficheros + mapeo)
        //   mapeado Equal -> se devuelve el mapeo sin llamar a
        //     ConnectObject (ver AsignarExistente)
        //   mapeado Unequal -> Synchronize (modo pedido o
        //     workspace_a_proyecto por defecto)
        //   mapeado WorkspaceFileMissing -> ExportObject
        // El DirectoryInfo es SIEMPRE el RootPath EXACTO del workspace
        // (ver DirectorioAbsoluto: cualquier subcarpeta da "Relative
        // Directory Path is Invalid"). 'carpeta_relativa' es informativo:
        // se devuelve en la respuesta con la subcarpeta REAL del objeto
        // dentro del workspace (la decide el workspace, no la peticion).
        // El formato se valida contra GetSupportedFileFormats ANTES de
        // tocar el workspace. El estado es MappedObject.Status.CompareState.
        public object VciAsignar(Peticion peticion)
        {
            EscrituraRequerida();
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string tipoObjeto = peticion.TextoOpcional("tipo_objeto", "bloque");
            string nombreWorkspace = peticion.TextoRequerido("workspace");
            string carpetaRelativa = peticion.TextoOpcional("carpeta_relativa", string.Empty);
            string nombreFichero = peticion.TextoRequerido("nombre_fichero");
            string formato = peticion.TextoRequerido("formato");
            ExigirCadenaNoVacia(nombreFichero, "nombre_fichero");
            ExigirCadenaNoVacia(formato, "formato");
            ValidarCarpetaRelativa(carpetaRelativa);
            PlcSoftware software = PlcRequerido(plc);
            IEngineeringObject objetivo = ObjetoVci(software, tipoObjeto, bloque, plc);
            Workspace workspace = BuscarWorkspace(nombreWorkspace);
            ExigirFormatoSoportado(workspace, objetivo, formato, plc, bloque);
            ExigirRootPath(workspace, nombreWorkspace);
            MappedObject existente = BuscarMapeo(workspace, objetivo, software,
                bloque, tipoObjeto);
            if (existente != null)
            {
                return AsignarExistente(peticion, workspace, existente, objetivo,
                    plc, bloque, tipoObjeto, nombreFichero, formato, carpetaRelativa);
            }
            Workspace otro;
            if (BuscarMapeoEnTodos(objetivo, software, bloque, tipoObjeto, out otro) != null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el objeto '" + bloque + "' de " + plc +
                    " ya esta asignado al workspace '" + otro.Name +
                    "' (error literal de TIA: 'Files are already mapped.'); " +
                    "desasigna primero con vci_desasignar");
            }
            MappedObject creado = ExportarNuevo(workspace, objetivo,
                carpetaRelativa, nombreFichero, formato);
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["tipo_objeto"] = tipoObjeto,
                ["workspace"] = workspace.Name,
                ["archivo"] = nombreFichero,
                ["carpeta_relativa"] = RutaRelativaDeMapeo(workspace, creado),
                ["api"] = "export",
                ["estado"] = EstadoDeMapeo(creado),
            };
        }

        // Objeto ya mapeado en el workspace: Equal reconecta a la misma
        // ruta, Unequal sincroniza, WorkspaceFileMissing (y Unknown)
        // exporta de nuevo con la ruta pedida.
        private object AsignarExistente(Peticion peticion, Workspace workspace,
            MappedObject existente, IEngineeringObject objetivo, string plc,
            string bloque, string tipoObjeto, string nombreFichero,
            string formato, string carpetaRelativa)
        {
            if (EstadoEs(existente, CompareState.Equal))
            {
                // Ya conectado y sincronizado: NO se llama a ConnectObject.
                // Verificado contra TIA V21 real: ConnectObject con el
                // RootPath exacto da "Missing Mandatory files." cuando los
                // ficheros del objeto estan en una subcarpeta del
                // workspace, y cualquier DirectoryInfo de subcarpeta da
                // "Relative Directory Path is Invalid". El mapeo ya existe
                // y esta Equal: se devuelve tal cual (la ruta real se lee
                // del mapeo, no de la peticion).
                return new Dictionary<string, object>
                {
                    ["plc"] = plc,
                    ["bloque"] = bloque,
                    ["tipo_objeto"] = tipoObjeto,
                    ["workspace"] = workspace.Name,
                    ["archivo"] = existente.FileNameWithoutExtension,
                    ["carpeta_relativa"] = RutaRelativaDeMapeo(workspace, existente),
                    ["api"] = "connect",
                    ["estado"] = EstadoDeMapeo(existente),
                };
            }
            if (EstadoEs(existente, CompareState.Unequal))
            {
                SynchronizationMode modo = ModoSincronizacion(
                    peticion.TextoOpcional("modo", "workspace_a_proyecto"));
                existente.Synchronize(modo);
                return new Dictionary<string, object>
                {
                    ["plc"] = plc,
                    ["bloque"] = bloque,
                    ["tipo_objeto"] = tipoObjeto,
                    ["workspace"] = workspace.Name,
                    ["archivo"] = existente.FileNameWithoutExtension,
                    ["carpeta_relativa"] = RutaRelativaDeMapeo(workspace, existente),
                    ["api"] = "synchronize",
                    ["estado"] = EstadoTrasSincronizar(existente),
                };
            }
            // El workspace decide la subcarpeta; el argumento no se pasa
            // a la API. Tras exportar, la ruta REAL se lee del mapeo.
            MappedObject exportado = ExportarNuevo(workspace, objetivo,
                carpetaRelativa, nombreFichero, formato);
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["tipo_objeto"] = tipoObjeto,
                ["workspace"] = workspace.Name,
                ["archivo"] = nombreFichero,
                ["carpeta_relativa"] = RutaRelativaDeMapeo(workspace, exportado),
                ["api"] = "export",
                ["estado"] = EstadoDeMapeo(exportado),
            };
        }

        private static MappedObject ExportarNuevo(Workspace workspace,
            IEngineeringObject objetivo, string carpetaRelativa,
            string nombreFichero, string formato)
        {
            return InvocarVci(workspace, objetivo,
                DirectorioAbsoluto(workspace, carpetaRelativa),
                nombreFichero, formato, "export");
        }

        // ConnectObject/ExportObject con traduccion de literales de TIA.
        private static MappedObject InvocarVci(Workspace workspace,
            IEngineeringObject objetivo, DirectoryInfo directorio,
            string nombreFichero, string formato, string api)
        {
            try
            {
                if (api == "export")
                {
                    return workspace.ExportObject(objetivo, directorio,
                        nombreFichero, formato);
                }
                return workspace.ConnectObject(objetivo, directorio,
                    nombreFichero, formato);
            }
            catch (Exception exc)
            {
                throw TraducirErrorVci(exc, workspace.Name,
                    workspace.RootPath != null ? workspace.RootPath.FullName : "?",
                    api);
            }
        }

        private static void ExigirFormatoSoportado(Workspace workspace,
            IEngineeringObject objetivo, string formato, string plc, string bloque)
        {
            foreach (string soportado in workspace.GetSupportedFileFormats(objetivo))
            {
                if (string.Equals(soportado, formato, StringComparison.OrdinalIgnoreCase))
                {
                    return;
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "el formato '" + formato + "' no es soportado por el objeto " +
                plc + "/" + bloque);
        }

        private static void ExigirRootPath(Workspace workspace, string nombreWorkspace)
        {
            if (workspace.RootPath == null ||
                string.IsNullOrWhiteSpace(workspace.RootPath.FullName))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el workspace '" + nombreWorkspace + "' no tiene RootPath");
            }
            bool existe;
            try
            {
                existe = Directory.Exists(workspace.RootPath.FullName);
            }
            catch (Exception)
            {
                existe = false;
            }
            if (!existe)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el RootPath del workspace '" + nombreWorkspace + "' (" +
                    workspace.RootPath.FullName +
                    ") no existe en disco desde esta maquina: el workspace " +
                    "no es accesible (p. ej. apunta a un UNC no montado); " +
                    "monta la ruta o ejecuta en la red donde reside");
            }
        }

        // Ruta relativa REAL dentro del workspace: debe ser relativa y
        // no escapar del RootPath con "..".
        private static void ValidarCarpetaRelativa(string carpetaRelativa)
        {
            if (string.IsNullOrWhiteSpace(carpetaRelativa))
            {
                return;
            }
            if (Path.IsPathRooted(carpetaRelativa))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'carpeta_relativa' debe ser una ruta relativa dentro " +
                    "del workspace, no absoluta: " + carpetaRelativa);
            }
            foreach (string segmento in carpetaRelativa.Replace('\\', '/').Split('/'))
            {
                if (segmento == "..")
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'carpeta_relativa' no puede contener '..': " + carpetaRelativa);
                }
            }
        }

        // DirectorioInfo ABSOLUTO dentro del workspace (RootPath +
        // carpeta relativa); nunca un DirectoryInfo relativo.
        // V21 EXIGE el RootPath EXACTO del workspace (objeto DirectoryInfo
        // tal cual, con su barra final). Verificado contra TIA V21 real
        // con las 7 variantes de ruta (2027-01-01):
        //   RootPath exacto               -> OK en export; en connect
        //     da "Missing Mandatory files." si los ficheros estan en
        //     una subcarpeta (por eso Equal no llama a ConnectObject)
        //   RootPath sin barra final       -> "Relative Directory Path is Invalid"
        //   RootPath + subcarpeta         -> "Relative Directory Path is Invalid"
        //   ruta RELATIVA                  -> "cannot be a relative path"
        // La doc XML llama al parametro "relativeWorkspaceDirectoryPath"
        // ("relative to the workspace RootPath"), pero la subcarpeta de
        // cada objeto la decide el propio workspace (carpeta por tipo:
        // "Bloques de programa", "Tipos de datos PLC", "Variables PLC"...),
        // NO el argumento. Por eso 'carpetaRelativa' no se pasa a la API:
        // solo se devuelve en la respuesta como dato informativo.
        private static DirectoryInfo DirectorioAbsoluto(Workspace workspace,
            string carpetaRelativa)
        {
            return workspace.RootPath;
        }

        // Traduce los literales de TIA de ConnectObject/ExportObject
        // (extraidos de Siemens.Automation.Vci.Openness.resources.dll)
        // recorriendo la cadena de InnerException. 'Missing Mandatory
        // files.' distingue: en export, el workspace esta mal preparado;
        // en connect, el objeto no estaba mapeado (sus ficheros no
        // existen todavia: hay que exportar, no conectar).
        private static ErrorWorkerExcepcion TraducirErrorVci(
            Exception exc, string nombreWorkspace, string rootPath, string api)
        {
            for (Exception actual = exc; actual != null;
                actual = actual.InnerException)
            {
                string mensaje = actual.Message ?? string.Empty;
                if (mensaje.IndexOf("Missing Mandatory files.",
                        StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    if (api == "export")
                    {
                        return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                            "el workspace '" + nombreWorkspace + "' (" + rootPath +
                            ") no tiene los ficheros obligatorios del workspace " +
                            "(falta .vci/workspace.vci.config y/o los ficheros " +
                            "exportados; error literal de TIA: 'Missing Mandatory " +
                            "files.'); prepara el workspace copiando la carpeta " +
                            ".vci de un workspace valido");
                    }
                    return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "el objeto no esta mapeado en el workspace '" +
                        nombreWorkspace + "' (" + rootPath + "): sus ficheros " +
                        "no existen todavia, asi que no se puede conectar " +
                        "(error literal de TIA: 'Missing Mandatory files.'); " +
                        "se debe exportar (ExportObject), no conectar");
                }
                if (mensaje.IndexOf("Relative Directory Path is Invalid",
                        StringComparison.OrdinalIgnoreCase) >= 0 ||
                    mensaje.IndexOf("cannot be a relative path",
                        StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "la ruta del workspace '" + nombreWorkspace +
                        "' no es valida (error literal de TIA: '" + mensaje +
                        "'); 'carpeta_relativa' debe ser relativa y estar " +
                        "dentro del RootPath del workspace");
                }
                if (mensaje.IndexOf("Files are already mapped.",
                        StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "el objeto ya esta asignado a un workspace (error " +
                        "literal de TIA: 'Files are already mapped.'); " +
                        "desasigna primero con vci_desasignar");
                }
                if (mensaje.IndexOf("Export cannot be called on a object that has a compare status of equal.",
                        StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "el objeto ya esta mapeado y en estado Equal (error " +
                        "literal de TIA: 'Export cannot be called on a object " +
                        "that has a compare status of equal.'); usa " +
                        "vci_sincronizar o reconecta con vci_asignar");
                }
                if (mensaje.IndexOf("does not support SimaticSD Format",
                        StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    return new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "el formato SimaticSD no es soportado para conectar o " +
                        "exportar un objeto nuevo (error literal de TIA: '" +
                        mensaje + "'); usa el formato de GetSupportedFileFormats");
                }
            }
            return new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                api + " de '" + nombreWorkspace + "' fallo: " + exc.Message);
        }

        // vci_sincronizar: MappedObject.Synchronize(SynchronizationMode)
        // (Base.xml; ProjectToWorkspace / WorkspaceToProject). Acepta
        // bloque, tabla de tags y UDT ('tipo_objeto', por defecto
        // "bloque"). El mapeo se busca en todos los workspaces por
        // nombre + tipo + PlcSoftware padre (ver BuscarMapeo).
        public object VciSincronizar(Peticion peticion)
        {
            EscrituraRequerida();
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string tipoObjeto = peticion.TextoOpcional("tipo_objeto", "bloque");
            string modoTexto = peticion.TextoRequerido("modo");
            SynchronizationMode modo = ModoSincronizacion(modoTexto);
            PlcSoftware software = PlcRequerido(plc);
            IEngineeringObject objetivo = ObjetoVci(software, tipoObjeto, bloque, plc);
            Workspace workspace;
            MappedObject mapeo = BuscarMapeoEnTodos(objetivo, software, bloque,
                tipoObjeto, out workspace);
            if (mapeo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    EtiquetaObjeto(tipoObjeto) + " '" + bloque + "' de " + plc +
                    " no esta asignado a ningun workspace; ejecuta antes " +
                    "vci_asignar para asignarlo");
            }
            // En Equal, Synchronize falla en TIA ("cannot be called on a
            // workspace mapping that has a compare status of equal."):
            // ya esta sincronizado, se devuelve el estado sin llamar.
            if (!EstadoEs(mapeo, CompareState.Equal))
            {
                mapeo.Synchronize(modo);
            }
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["tipo_objeto"] = tipoObjeto,
                ["modo"] = modoTexto,
                ["estado"] = EstadoTrasSincronizar(mapeo),
            };
        }

        // vci_desasignar: MappedObject.Delete() (Base.xml). Acepta
        // bloque, tabla de tags y UDT ('tipo_objeto', por defecto
        // "bloque").
        public object VciDesasignar(Peticion peticion)
        {
            EscrituraRequerida();
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string tipoObjeto = peticion.TextoOpcional("tipo_objeto", "bloque");
            PlcSoftware software = PlcRequerido(plc);
            IEngineeringObject objetivo = ObjetoVci(software, tipoObjeto, bloque, plc);
            Workspace workspace;
            MappedObject mapeo = BuscarMapeoEnTodos(objetivo, software, bloque,
                tipoObjeto, out workspace);
            if (mapeo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    EtiquetaObjeto(tipoObjeto) + " '" + bloque + "' de " + plc +
                    " no esta asignado a ningun workspace; ejecuta antes " +
                    "vci_asignar para asignarlo");
            }
            mapeo.Delete();
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["tipo_objeto"] = tipoObjeto,
                ["workspace"] = workspace.Name,
                ["desasignado"] = true,
            };
        }

        private static string EtiquetaObjeto(string tipoObjeto)
        {
            switch (tipoObjeto)
            {
                case "tabla": return "la tabla de tags";
                case "udt": return "el UDT";
                default: return "el bloque";
            }
        }

        // insertar_copia_maestra: despacho por 'destino' (ausente =
        // "bloque", compatibilidad C24). Firmas citadas de los XML doc
        // V21 (Base.xml / Step7.xml):
        //   bloque:           M:...SW.Blocks.PlcBlockComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   udt:              M:...SW.Types.PlcTypeComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   tabla_tags:       M:...SW.Tags.PlcTagTableComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   tag:              M:...SW.Tags.PlcTagComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   constante:        M:...SW.Tags.PlcUserConstantComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   documento:        M:...SW.PlcDocumentComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   fuente_externa:   M:...SW.ExternalSources.PlcExternalSourceComposition.CreateFrom(MasterCopy, MasterCopyMode)
        //   dispositivo:      M:...HW.DeviceComposition.CreateFrom(MasterCopy)   (proyecto.Devices)
        //   item_dispositivo: M:...HW.DeviceItemComposition.CreateFrom(MasterCopy)
        //   grupo_dispositivos:M:...HW.DeviceUserGroupComposition.CreateFrom(MasterCopy) (proyecto.DeviceGroups)
        //   subred:           M:...HW.SubnetComposition.CreateFrom(MasterCopy)    (proyecto.Subnets)
        // Las de HW NO tienen sobrecarga con MasterCopyMode: solo
        // 'throw_if_exists' o 'rename' (este ultimo equivale a insertar y
        // renombrar tras insertar; 'replace' se rechaza, ver
        // ValidarDestinoYCopia). Antes de CreateFrom se valida el
        // ContentType de la copia contra el destino (ValidarTipoParaDestino,
        // OperacionBase): SCADA_PROF es Siemens.Engineering.HW.DeviceImpl
        // (dispositivo), y PlcBlockComposition.CreateFrom fallaba con
        // "Copying from the library failed. The copy cannot be created in
        // the target location." Si el texto de la copia no encaja en el
        // destino, la excepcion de Openness se propaga como error_interno
        // honesto (no se simula exito).
        // 'plc' y 'grupo' son opcionales: 'plc' solo se exige para
        // destinos de PLC; 'grupo' es "" (raiz) salvo tag/constante
        // (tabla de tags) e item_dispositivo (dispositivo destino).
        // 'nombre' es opcional: si viene, tras el CreateFrom se renombra
        // el objeto creado con SetAttribute("Name", nombre) sobre su
        // IEngineeringObject (Base.xml:78594), porque ninguna sobrecarga
        // de CreateFrom admite un nombre (Base.xml:33374, Step7.xml:4911).
        // La copia se localiza recursivo en MasterCopyFolder; si la
        // biblioteca es global se abre y se cierra al terminar.
        public object InsertarCopiaMaestra(Peticion peticion)
        {
            EscrituraRequerida();
            ExigirResolvedor();
            string biblioteca = peticion.TextoRequerido("biblioteca");
            string copia = peticion.TextoRequerido("copia");
            string destino = peticion.TextoOpcional("destino", "bloque");
            string plc = peticion.TextoOpcional("plc", null);
            string grupo = peticion.TextoOpcional("grupo", string.Empty);
            string nombre = peticion.TextoOpcional("nombre", null);
            if (nombre != null && nombre.Trim().Length == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'nombre' debe ser una cadena no vacía");
            }
            MasterCopyMode modo = ModoCopiaMaestra(peticion.TextoRequerido("modo"));
            bool esHardware = EsDestinoDeHardware(destino);
            ValidarDestinoYCopia(destino, modo, esHardware, plc);
            PlcSoftware software = esHardware ? null : PlcRequerido(plc);
            Project proyecto = esHardware ? ProyectoRequerido() : null;
            UserGlobalLibrary abierta = null;
            string carpetaTemporal = null;
            try
            {
                MasterCopyFolder carpeta = CarpetaDeBiblioteca(biblioteca,
                    out abierta, out carpetaTemporal);
                MasterCopy fuente = BuscarCopia(carpeta, copia);
                if (fuente == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "no existe la copia maestra '" + copia + "' en " + biblioteca);
                }
                ValidarTipoParaDestino(fuente, destino);
                return InsertarEnDestino(destino, software, proyecto, fuente, modo,
                    plc, grupo, nombre);
            }
            finally
            {
                CerrarGlobal(abierta);
                BorrarCarpetaTemporal(carpetaTemporal);
            }
        }

        // Destinos de hardware: su CreateFrom NO admite MasterCopyMode
        // (Base.xml:33374, :33896, :34095, :67041), solo throw_if_exists.
        private static bool EsDestinoDeHardware(string destino)
        {
            return destino == "dispositivo" ||
                destino == "item_dispositivo" ||
                destino == "grupo_dispositivos" || destino == "subred";
        }

        // Valida el destino conocido, el modo segun el destino y la
        // obligatoriedad de 'plc' para los destinos de PLC.
        private static void ValidarDestinoYCopia(string destino, MasterCopyMode modo,
            bool esHardware, string plc)
        {
            switch (destino)
            {
                case "bloque": case "udt": case "tabla_tags": case "tag":
                case "constante": case "documento": case "fuente_externa":
                case "dispositivo": case "item_dispositivo":
                case "grupo_dispositivos": case "subred":
                    break;
                default:
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'destino' debe ser 'bloque', 'udt', 'tabla_tags', " +
                        "'tag', 'constante', 'documento', 'fuente_externa', " +
                        "'dispositivo', 'item_dispositivo', " +
                        "'grupo_dispositivos' o 'subred'");
            }
            if (esHardware && modo == MasterCopyMode.Replace)
            {
                // Sin sobrecarga con MasterCopyMode (Base.xml:33374) no hay
                // equivalente seguro a Replace: se rechaza. 'rename' SI se
                // acepta: equivale a CreateFrom(MasterCopy) sin modo y, si
                // viene 'nombre', a renombrar tras insertar (ver
                // RenombrarCreado); sin 'nombre', se acepta el nombre
                // automatico de TIA ante un conflicto (observado
                // SCADA_PROF_1 en docs/RESULTADOS.md).
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el destino '" + destino + "' usa CreateFrom(MasterCopy) " +
                    "sin sobrecarga con MasterCopyMode (Base.xml:33374); " +
                    "'replace' no aplica aqui: usa 'throw_if_exists' o " +
                    "'rename' (con 'nombre' opcional)");
            }
            if (!esHardware && string.IsNullOrWhiteSpace(plc))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'plc' es obligatorio para el destino '" + destino + "'");
            }
        }

        // Reparte al destino pedido. Los destinos de PLC delegan en los
        // metodos Insertar*; los de hardware usan CreateFrom(MasterCopy)
        // sin modo.
        private static object InsertarEnDestino(string destino, PlcSoftware software,
            Project proyecto, MasterCopy fuente, MasterCopyMode modo, string plc,
            string grupo, string nombre)
        {
            switch (destino)
            {
                case "bloque":
                    return InsertarBloque(software, fuente, modo, plc, grupo, nombre);
                case "udt":
                    return InsertarUdt(software, fuente, modo, plc, grupo, nombre);
                case "tabla_tags":
                    return InsertarTablaTags(software, fuente, modo, plc, grupo, nombre);
                case "tag":
                    return InsertarTag(software, fuente, modo, plc, grupo, nombre);
                case "constante":
                    return InsertarConstante(software, fuente, modo, plc, grupo, nombre);
                case "documento":
                    return InsertarDocumento(software, fuente, modo, plc, grupo, nombre);
                case "fuente_externa":
                    return InsertarFuenteExterna(software, fuente, modo, plc, grupo, nombre);
                case "dispositivo":
                {
                    ExigirNombreLibreHardware(proyecto, destino, grupo, nombre);
                    Device creado = proyecto.Devices.CreateFrom(fuente);
                    RenombrarCreado(creado, nombre, destino);
                    return Resultado(plc, destino, creado.Name, grupo);
                }
                case "item_dispositivo":
                {
                    Device dispositivo = BuscarDispositivo(proyecto, grupo);
                    if (dispositivo == null)
                    {
                        throw new ErrorWorkerExcepcion(
                            TiposError.ParametrosInvalidos,
                            "no existe el dispositivo '" + grupo +
                            "'; 'grupo' debe ser el nombre del dispositivo " +
                            "destino de un item_dispositivo");
                    }
                    ExigirNombreLibreHardware(proyecto, destino, grupo, nombre);
                    DeviceItem creado =
                        dispositivo.DeviceItems.CreateFrom(fuente);
                    RenombrarCreado(creado, nombre, destino);
                    return Resultado(plc, destino, creado.Name, grupo);
                }
                case "grupo_dispositivos":
                {
                    ExigirNombreLibreHardware(proyecto, destino, grupo, nombre);
                    DeviceUserGroup creado =
                        proyecto.DeviceGroups.CreateFrom(fuente);
                    RenombrarCreado(creado, nombre, destino);
                    return Resultado(plc, destino, NombreDe(creado), grupo);
                }
                default: // subred
                {
                    ExigirNombreLibreHardware(proyecto, destino, grupo, nombre);
                    Subnet creado = proyecto.Subnets.CreateFrom(fuente);
                    RenombrarCreado(creado, nombre, destino);
                    return Resultado(plc, destino, creado.Name, grupo);
                }
            }
        }

        // Renombra el objeto ya creado (CreateFrom no admite nombre).
        // SetAttribute("Name", ...) (Base.xml:78594): mismo mecanismo que
        // CambiarPropiedad. Si el nombre ya existe en el destino, TIA
        // lanza: se traduce a parametros_invalidos con el literal, no a
        // error_interno. El objeto insertado queda con su nombre inicial.
        private static void RenombrarCreado(object creado, string nombre,
            string destino)
        {
            if (string.IsNullOrWhiteSpace(nombre))
            {
                return;
            }
            if (!(creado is IEngineeringObject ingenieria))
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el objeto creado en '" + destino +
                    "' no expone IEngineeringObject; no se puede renombrar");
            }
            try
            {
                ingenieria.SetAttribute("Name", nombre);
            }
            catch (Exception exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "no se pudo renombrar el objeto insertado en '" + destino +
                    "' al nombre '" + nombre + "': ya existe un objeto con " +
                    "ese nombre en el destino o el nombre no es valido " +
                    "(error literal de TIA: '" + exc.Message +
                    "'); el objeto insertado queda con su nombre inicial");
            }
        }

        private static string NombreDe(IEngineeringObject objeto)
        {
            try
            {
                return objeto.GetAttribute("Name") as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // Pre-chequeo HW: si 'nombre' ya existe en el destino, se falla
        // ANTES del CreateFrom para no dejar una insercion huerfana con
        // nombre automatico. Insensible a mayusculas, como la unicidad
        // de nombres de TIA.
        private static void ExigirNombreLibreHardware(Project proyecto,
            string destino, string grupo, string nombre)
        {
            if (string.IsNullOrWhiteSpace(nombre) ||
                !NombreUsadoHardware(proyecto, destino, grupo, nombre))
            {
                return;
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "ya existe un objeto llamado '" + nombre + "' en el destino " +
                "'" + destino + "'; elige otro 'nombre' para la copia " +
                "maestra insertada");
        }

        private static bool NombreUsadoHardware(Project proyecto, string destino,
            string grupo, string nombre)
        {
            switch (destino)
            {
                case "dispositivo":
                    foreach (Device dispositivo in proyecto.Devices)
                    {
                        if (Igual(dispositivo.Name, nombre)) return true;
                    }
                    foreach (DeviceUserGroup subgrupo in proyecto.DeviceGroups)
                    {
                        if (BuscarNombreEnGrupo(subgrupo, nombre)) return true;
                    }
                    return false;
                case "item_dispositivo":
                    Device dispositivoDestino = BuscarDispositivo(proyecto, grupo);
                    if (dispositivoDestino == null) return false;
                    foreach (DeviceItem item in dispositivoDestino.DeviceItems)
                    {
                        if (Igual(item.Name, nombre)) return true;
                    }
                    return false;
                case "grupo_dispositivos":
                    foreach (DeviceUserGroup subgrupo in proyecto.DeviceGroups)
                    {
                        if (Igual(NombreDeGrupo(subgrupo), nombre) ||
                            BuscarNombreEnGrupo(subgrupo, nombre)) return true;
                    }
                    return false;
                default: // subred
                    foreach (Subnet subred in proyecto.Subnets)
                    {
                        if (Igual(subred.Name, nombre)) return true;
                    }
                    return false;
            }
        }

        private static bool BuscarNombreEnGrupo(DeviceUserGroup grupo, string nombre)
        {
            if (Igual(NombreDeGrupo(grupo), nombre)) return true;
            foreach (Device dispositivo in grupo.Devices)
            {
                if (Igual(dispositivo.Name, nombre)) return true;
            }
            foreach (DeviceUserGroup subgrupo in grupo.Groups)
            {
                if (BuscarNombreEnGrupo(subgrupo, nombre)) return true;
            }
            return false;
        }

        private static string NombreDeGrupo(DeviceUserGroup grupo)
        {
            try
            {
                return ((IEngineeringObject)grupo).GetAttribute("Name") as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static bool Igual(string a, string b)
        {
            return string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
        }

        private static Dictionary<string, object> Resultado(
            string plc, string destino, string nombre, string grupo)
        {
            var resultado = new Dictionary<string, object>
            {
                ["destino"] = destino,
                ["nombre"] = nombre,
                ["grupo"] = grupo,
            };
            if (!string.IsNullOrWhiteSpace(plc))
            {
                resultado["plc"] = plc;
            }
            return resultado;
        }

        private static Dictionary<string, object> InsertarBloque(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcBlock creado;
            if (grupo.Length == 0)
            {
                creado = software.BlockGroup.Blocks.CreateFrom(fuente, modo);
            }
            else
            {
                PlcBlockUserGroup subgrupo = software.BlockGroup.Groups.Find(grupo);
                if (subgrupo == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                        "no existe el grupo de bloques '" + grupo + "' en " + plc);
                }
                creado = subgrupo.Blocks.CreateFrom(fuente, modo);
            }
            RenombrarCreado(creado, nombre, "bloque");
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["destino"] = "bloque",
                ["nombre"] = creado.Name,
                ["numero"] = creado.Number,
                ["grupo"] = grupo,
            };
        }

        private static Dictionary<string, object> InsertarUdt(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcType creado;
            if (grupo.Length == 0)
            {
                creado = software.TypeGroup.Types.CreateFrom(fuente, modo);
            }
            else
            {
                PlcTypeUserGroup subgrupo = software.TypeGroup.Groups.Find(grupo);
                if (subgrupo == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "no existe el grupo de tipos '" + grupo + "' en " + plc);
                }
                creado = subgrupo.Types.CreateFrom(fuente, modo);
            }
            RenombrarCreado(creado, nombre, "udt");
            return Resultado(plc, "udt", creado.Name, grupo);
        }

        private static Dictionary<string, object> InsertarTablaTags(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcTagTable creado;
            if (grupo.Length == 0)
            {
                creado = software.TagTableGroup.TagTables.CreateFrom(fuente, modo);
            }
            else
            {
                PlcTagTableUserGroup subgrupo =
                    software.TagTableGroup.Groups.Find(grupo);
                if (subgrupo == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "no existe el grupo de tablas de tags '" + grupo +
                        "' en " + plc);
                }
                creado = subgrupo.TagTables.CreateFrom(fuente, modo);
            }
            RenombrarCreado(creado, nombre, "tabla_tags");
            return Resultado(plc, "tabla_tags", creado.Name, grupo);
        }

        private static PlcTagTable TablaDeTagsRequerida(
            PlcSoftware software, string plc, string grupo)
        {
            if (string.IsNullOrWhiteSpace(grupo))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'grupo' debe ser el nombre de la tabla de tags destino");
            }
            PlcTagTable tabla = software.TagTableGroup.TagTables.Find(grupo);
            if (tabla == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "no existe la tabla de tags '" + grupo + "' en " + plc);
            }
            return tabla;
        }

        private static Dictionary<string, object> InsertarTag(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcTag creado = TablaDeTagsRequerida(software, plc, grupo)
                .Tags.CreateFrom(fuente, modo);
            RenombrarCreado(creado, nombre, "tag");
            return Resultado(plc, "tag", creado.Name, grupo);
        }

        private static Dictionary<string, object> InsertarConstante(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcUserConstant creado = TablaDeTagsRequerida(software, plc, grupo)
                .UserConstants.CreateFrom(fuente, modo);
            RenombrarCreado(creado, nombre, "constante");
            return Resultado(plc, "constante", creado.Name, grupo);
        }

        private static Dictionary<string, object> InsertarDocumento(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcDocument creado;
            if (grupo.Length == 0)
            {
                creado = software.TypeGroup.Documents.CreateFrom(fuente, modo);
            }
            else
            {
                PlcTypeUserGroup subgrupo = software.TypeGroup.Groups.Find(grupo);
                if (subgrupo == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "no existe el grupo de tipos '" + grupo + "' en " + plc);
                }
                creado = subgrupo.Documents.CreateFrom(fuente, modo);
            }
            RenombrarCreado(creado, nombre, "documento");
            return Resultado(plc, "documento", creado.Name, grupo);
        }

        private static Dictionary<string, object> InsertarFuenteExterna(
            PlcSoftware software, MasterCopy fuente, MasterCopyMode modo,
            string plc, string grupo, string nombre)
        {
            PlcExternalSource creado;
            if (grupo.Length == 0)
            {
                creado = software.ExternalSourceGroup.ExternalSources
                    .CreateFrom(fuente, modo);
            }
            else
            {
                PlcExternalSourceUserGroup subgrupo =
                    software.ExternalSourceGroup.Groups.Find(grupo);
                if (subgrupo == null)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "no existe el grupo de fuentes externas '" + grupo +
                        "' en " + plc);
                }
                creado = subgrupo.ExternalSources.CreateFrom(fuente, modo);
            }
            RenombrarCreado(creado, nombre, "fuente_externa");
            return Resultado(plc, "fuente_externa", creado.Name, grupo);
        }

        private static Device BuscarDispositivo(Project proyecto, string nombre)
        {
            foreach (Device dispositivo in proyecto.Devices)
            {
                if (string.Equals(dispositivo.Name, nombre, StringComparison.Ordinal))
                {
                    return dispositivo;
                }
            }
            foreach (DeviceUserGroup grupo in proyecto.DeviceGroups)
            {
                Device hallado = BuscarDispositivoEnGrupo(grupo, nombre);
                if (hallado != null)
                {
                    return hallado;
                }
            }
            return null;
        }

        private static Device BuscarDispositivoEnGrupo(
            DeviceUserGroup grupo, string nombre)
        {
            foreach (Device dispositivo in grupo.Devices)
            {
                if (string.Equals(dispositivo.Name, nombre, StringComparison.Ordinal))
                {
                    return dispositivo;
                }
            }
            foreach (DeviceUserGroup subgrupo in grupo.Groups)
            {
                Device hallado = BuscarDispositivoEnGrupo(subgrupo, nombre);
                if (hallado != null)
                {
                    return hallado;
                }
            }
            return null;
        }

        private static void ExigirCadenaNoVacia(string valor, string nombre)
        {
            if (string.IsNullOrWhiteSpace(valor))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'" + nombre + "' debe ser una cadena no vacía");
            }
        }

        private static SynchronizationMode ModoSincronizacion(string modo)
        {
            switch (modo)
            {
                case "proyecto_a_workspace": return SynchronizationMode.ProjectToWorkspace;
                case "workspace_a_proyecto": return SynchronizationMode.WorkspaceToProject;
                default:
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'modo' debe ser 'proyecto_a_workspace' o 'workspace_a_proyecto'");
            }
        }

        private static MasterCopyMode ModoCopiaMaestra(string modo)
        {
            switch (modo)
            {
                case "throw_if_exists": return MasterCopyMode.ThrowIfExists;
                case "rename": return MasterCopyMode.Rename;
                case "replace": return MasterCopyMode.Replace;
                default:
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'modo' debe ser 'throw_if_exists', 'rename' o 'replace'");
            }
        }

        private static string EstadoTrasSincronizar(MappedObject mapeo)
        {
            try
            {
                return mapeo.GetStatus() != null
                    ? mapeo.GetStatus().CompareState.ToString()
                    : EstadoDeMapeo(mapeo);
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetStatus tras sincronizar " +
                    "falló (" + exc.Message + ")");
                return EstadoDeMapeo(mapeo);
            }
        }

        // Crea el portal headless. Dos miembros de la API REAL no se pueden
        // citar de los stubs (docs/NO_VERIFICADO.md):
        //   - TiaPortalMode.WithoutUserInterface: el enum del stub solo
        //     declara WithUserInterface (Core.cs:248-251); la API real lo
        //     tiene (informe 01_patrones_openness.md:96; probes y SKILL.md).
        //   - El TiaPortal del stub es abstract y sin constructor
        //     (Core.cs:229); la API real tiene TiaPortal(TiaPortalMode)
        //     concreto (informe 01_patrones_openness.md:75).
        // Por reflexión el worker COMPILA contra los stubs en Linux y funciona
        // contra la DLL real en Windows; si el miembro falta en tiempo de
        // ejecución, error api_no_verificada en vez de morir.
        private static TiaPortal CrearPortalHeadless()
        {
            Type tipoModo = typeof(TiaPortalMode);
            object modo;
            try
            {
                modo = Enum.Parse(tipoModo, "WithoutUserInterface");
            }
            catch (ArgumentException)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "TiaPortalMode.WithoutUserInterface no existe en el ensamblado " +
                    "Siemens.Engineering.Base cargado (api_no_verificada); compile contra " +
                    "la API real con -p:UseTiaPortalReferenceStubs=false y TiaPortalV21Dir");
            }
            ConstructorInfo constructor = typeof(TiaPortal).GetConstructor(new[] { tipoModo });
            if (constructor == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el constructor TiaPortal(TiaPortalMode) no existe en el ensamblado " +
                    "Siemens.Engineering.Base cargado (api_no_verificada)");
            }
            return (TiaPortal)constructor.Invoke(new[] { modo });
        }

    }
}