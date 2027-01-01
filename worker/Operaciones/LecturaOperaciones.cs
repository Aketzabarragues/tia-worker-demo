// Operaciones de lectura (habilitadas por defecto).
//
// Literales de Openness citados del informe 01_patrones_openness.md:
//   TiaPortal.GetProcesses(): Core.cs:239; TiaPortalProcess.Id/.Mode/
//   .ProjectPath/.Attach(): Core.cs:254-258; Projects.Open(FileInfo):
//   Core.cs:223,233 y TiaPortalSession.cs:770; PlcBlock.Name/.Number/
//   .ProgrammingLanguage: Blocks.cs:64-73; Export(FileInfo,
//   ExportOptions.None): Blocks.cs:76 y BlockExporter.cs:113.
// Las rutas de PLCs/bloques/bibliotecas están verificadas contra los stubs
// de referencia (cada llamada cita su fuente); lo que sigue sin verificar
// está anotado en docs/NO_VERIFICADO.md.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using Newtonsoft.Json.Linq;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.Library;
using Siemens.Engineering.Library.MasterCopies;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.Types;
using Siemens.Engineering.VersionControl;

namespace TiaWorker.Operaciones
{
    public sealed class LecturaOperaciones : OperacionBase
    {
        public LecturaOperaciones(ContextoTia contexto) : base(contexto)
        {
        }

        public object Ping()
        {
            bool tiaDetectada = Directory.Exists(Resolucion.RutaInstalacion) &&
                File.Exists(Path.Combine(Resolucion.RutaInstalacion, "Siemens.Engineering.Base.dll"));
            string resolvedor = Resolucion.Modo;
            if (Resolucion.ErrorDeConfiguracion != null)
            {
                resolvedor += " (error: " + Resolucion.ErrorDeConfiguracion + ")";
            }
            return new Dictionary<string, object>
            {
                ["version"] = Protocolo.VersionWorker,
                ["entorno"] = ".NET " + Environment.Version,
                ["resolvedor"] = resolvedor,
                ["pid"] = Process.GetCurrentProcess().Id,
                ["ruta_instalacion_tia"] = Resolucion.RutaInstalacion,
                ["tia_detectada"] = tiaDetectada,
            };
        }

        public object Portales()
        {
            ExigirResolvedor();
            // TiaPortal.GetProcesses(): Core.cs:239
            var procesos = TiaPortal.GetProcesses();
            var lista = new List<object>();
            foreach (TiaPortalProcess proceso in procesos)
            {
                lista.Add(new Dictionary<string, object>
                {
                    ["pid"] = proceso.Id, // Core.cs:254
                    ["modo"] = proceso.Mode.ToString(), // Core.cs:255
                    ["proyecto"] = proceso.ProjectPath != null
                        ? proceso.ProjectPath.FullName // Core.cs:256
                        : null,
                });
            }
            return new Dictionary<string, object> { ["procesos"] = lista };
        }

        public object Conectar(Peticion peticion)
        {
            ExigirResolvedor();
            int pid = peticion.EnteroRequerido("pid");
            // Filtrar por Id exacto y Attach: RecoveryProgram.cs:311-313
            TiaPortalProcess proceso = TiaPortal.GetProcesses()
                .Where(p => p.Id == pid).FirstOrDefault();
            if (proceso == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.PidNoEncontrado,
                    "no hay proceso TIA con pid " + pid);
            }
            // Liberar la sesión anterior antes de adjuntarse a otro portal:
            // TiaPortal es IDisposable (Core.cs:229) y cada Attach sin Dispose
            // filtra una sesión Openness. LiberarTodo revierte cualquier
            // transacción viva del portal viejo.
            Contexto.LiberarTodo("conectar");
            Contexto.LiberarPortal();
            Contexto.Portal = proceso.Attach(); // Core.cs:258
            Contexto.RutaProyecto = proceso.ProjectPath != null
                ? proceso.ProjectPath.FullName
                : null;
            // Tras Attach(), el proyecto ya abierto en la UI está en
            // Portal.Projects (ProjectComposition enumerable; Project.Path):
            // Projects.Open() sobre la misma ruta falla con "Another project
            // is already open" (verificado en Windows, TIA V21). Se busca
            // primero por Path; Open() queda como reserva si no está abierto.
            if (Contexto.RutaProyecto != null)
            {
                try
                {
                    foreach (Project abierto in Contexto.Portal.Projects)
                    {
                        if (abierto.Path != null && string.Equals(
                                abierto.Path.FullName, Contexto.RutaProyecto,
                                StringComparison.OrdinalIgnoreCase))
                        {
                            Contexto.Proyecto = abierto;
                            break;
                        }
                    }
                    if (Contexto.Proyecto == null)
                    {
                        Contexto.Proyecto = Contexto.Portal.Projects.Open(
                            new FileInfo(Contexto.RutaProyecto)); // Core.cs:223,233
                    }
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: no se pudo obtener el proyecto abierto (" +
                        exc.Message + ")");
                    Contexto.Proyecto = null;
                }
            }
            return new Dictionary<string, object>
            {
                ["pid"] = pid,
                ["proyecto"] = Contexto.RutaProyecto,
                ["modo"] = proceso.Mode.ToString(),
            };
        }

        public object ProyectoInfo()
        {
            ExigirResolvedor();
            PortalRequerido();
            string nombre = null;
            if (Contexto.Proyecto != null)
            {
                nombre = Contexto.Proyecto.Name; // Project.Name: Core.cs:209
            }
            else if (Contexto.RutaProyecto != null)
            {
                nombre = Path.GetFileNameWithoutExtension(Contexto.RutaProyecto);
            }
            return new Dictionary<string, object>
            {
                ["nombre"] = nombre,
                ["ruta"] = Contexto.RutaProyecto,
            };
        }

        public object ListarPlcs()
        {
            ExigirResolvedor();
            var plcs = new List<object>();
            // Ruta verificada: OperacionBase.PlcsDelProyecto recorre Devices
            // (Core.cs:197) Y DeviceGroups recursivo (Core.cs:196; Hardware.cs:
            // 69, 99-109): los PLC bajo grupos de dispositivos ya no se pierden.
            foreach (PlcEncontrado plc in PlcsDelProyecto())
            {
                plcs.Add(new Dictionary<string, object>
                {
                    ["nombre"] = plc.Software.Name, // PlcSoftware.Name: Software.cs:52
                    // zc proyecto.py:102-110 _designacion (ShortDesignation,
                    // "" si no hay): lectura tolerante, sin tumbar el listado.
                    ["designacion"] = DesignacionDe(plc.Software),
                    ["grupo"] = plc.Grupo,
                    ["ruta"] = plc.Ruta,
                });
            }
            return new Dictionary<string, object> { ["plcs"] = plcs };
        }

        private static string DesignacionDe(PlcSoftware software)
        {
            try
            {
                object valor = ((IEngineeringObject)software).GetAttribute("ShortDesignation");
                string texto = Convert.ToString(valor);
                return string.Equals(texto, "no value", StringComparison.OrdinalIgnoreCase)
                    ? string.Empty : (texto ?? string.Empty).Trim();
            }
            catch (Exception)
            {
                return string.Empty;
            }
        }

        public object ListarDispositivos()
        {
            ExigirResolvedor();
            Project proyecto = ProyectoRequerido();
            var dispositivos = new List<object>();
            // Solo Project.Devices (Core.cs:197): los dispositivos de
            // DeviceGroups no se recorren aqui (pendiente de verificar en
            // vivo si Devices ya los incluye). Nombre por la propiedad CLR
            // Device.Name, sin GetAttribute("Name"): preguntar un atributo
            // no declarado cuesta ~0,56 s por excepcion en V21.
            foreach (Device dispositivo in proyecto.Devices) // Core.cs:197
            {
                int numeroItems = 0;
                foreach (DeviceItem item in dispositivo.DeviceItems) // Hardware.cs:116
                {
                    numeroItems++;
                }
                Type tipo = dispositivo.GetType();
                dispositivos.Add(new Dictionary<string, object>
                {
                    ["nombre"] = dispositivo.Name,
                    ["tipo"] = tipo.FullName ?? tipo.Name,
                    ["numero_items"] = numeroItems,
                });
            }
            return new Dictionary<string, object> { ["dispositivos"] = dispositivos };
        }

        public object ListarBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            var lista = new List<object>();
            foreach (PlcBlock bloque in BloquesDelPlc(software))
            {
                // Miembros citables: Blocks.cs:64-73
                lista.Add(new Dictionary<string, object>
                {
                    ["nombre"] = bloque.Name,
                    ["numero"] = bloque.Number,
                    ["lenguaje"] = bloque.ProgrammingLanguage.ToString(),
                });
            }
            return new Dictionary<string, object> { ["bloques"] = lista };
        }

        // escanear_bloques: replica la semantica de
        // zc-automation-suite backend/zc_suite/tia_ops/bloques.py:
        // escanear_bloques (:92) y el DTO de _dto (:384-390) con claves
        // nombre/numero/tipo/ruta/extended{title, author, version,
        // programming_language, memory_layout} (CLAVES_EXTENDIDAS :83-86).
        // Respuesta: {"bloques": [...], "duracion_ms": <float>} — duracion_ms
        // es el tiempo total del escaneo medido con Stopwatch (el nombre de
        // la clave queda fijado en docs/PROTOCOLO.md).
        // JObject en vez de Dictionary: NullValueHandling.Ignore omitiria
        // los valores null de diccionario, y numero (UDT) y las claves
        // extended deben conservar null, como en la suite (_texto :404-415).
        public object EscanearBloques(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            var cronometro = Stopwatch.StartNew();
            var bloques = new JArray();
            var fallos = new FallosDeAtributos();
            foreach (BloqueConRuta entrada in BloquesConRutaDelPlc(software))
            {
                bloques.Add(DtoBloque(entrada.Bloque, entrada.Ruta, fallos));
            }
            cronometro.Stop();
            fallos.InformarAlFinal("escanear_bloques");
            var respuesta = new JObject();
            respuesta["bloques"] = bloques;
            respuesta["duracion_ms"] = (double)cronometro.Elapsed.TotalMilliseconds;
            return respuesta;
        }

        // internal: Bloques.cs (leer_bloques) reutiliza el MISMO DTO que
        // escanear_bloques (zc bloques.py:133-162, _dto :373-390).
        internal static JObject DtoBloque(PlcBlock bloque, string ruta, FallosDeAtributos fallos)
        {
            string nombre = bloque.Name; // Blocks.cs:71
            string lenguaje = bloque.ProgrammingLanguage.ToString(); // Blocks.cs:73
            // El conjunto declarado se obtiene cacheado POR TIPO CONCRETO
            // (Core.cs:91): el mismo conjunto sirve para la reserva de tipo
            // y las extendidas (Number se lee de la propiedad CLR, no de
            // GetAttribute). Preguntar un atributo no declarado
            // lanza en V21 (~0,56 s por excepcion IPC; ver
            // docs/NO_VERIFICADO.md), asi que GetAttribute solo se llama si
            // el nombre esta en el conjunto.
            HashSet<string> declarados = AtributosDeclaradosSeguros(
                bloque as IEngineeringObject, fallos, nombre);
            var dto = new JObject();
            dto["nombre"] = nombre;
            AsignarEntero(dto, "numero", NumeroDeBloque(bloque, nombre));
            dto["tipo"] = TipoDeBloque(bloque, nombre, lenguaje, declarados);
            dto["ruta"] = ruta;
            dto["extended"] = ExtendidasDeBloque(bloque, lenguaje, declarados, fallos);
            return dto;
        }

        // numero (zc _numero :435-453): UDT -> null; PRIMERO la propiedad
        // CLR Number (Blocks.cs:72): verificada 173/173 identica a
        // GetAttribute("Number") contra TIA V21 real (sonda; costes en
        // docs/NO_VERIFICADO.md), sin llamada IPC extra. Un 0 leido es
        // valido y no cae al prefijo, igual que en la suite. Solo si la
        // propiedad no es utilizable (lanza), el prefijo del nombre
        // ^(DB|FB|FC|OB)(\d+); por ultimo 0, como la suite.
        private static int? NumeroDeBloque(PlcBlock bloque, string nombre)
        {
            if (bloque.GetType().FullName.IndexOf("UserDataType", StringComparison.Ordinal) >= 0)
            {
                return null;
            }
            try
            {
                return bloque.Number; // Blocks.cs:72
            }
            catch (Exception)
            {
            }
            int desdeNombre;
            if (NumeroDelNombre(nombre, out desdeNombre))
            {
                return desdeNombre;
            }
            return 0;
        }

        private static bool NumeroDelNombre(string nombre, out int numero)
        {
            numero = 0;
            if (nombre == null || nombre.Length < 3)
            {
                return false;
            }
            string prefijo = nombre.Substring(0, 2).ToUpperInvariant();
            if (prefijo != "DB" && prefijo != "FB" && prefijo != "FC" && prefijo != "OB")
            {
                return false;
            }
            string resto = nombre.Substring(2);
            foreach (char caracter in resto)
            {
                if (caracter < '0' || caracter > '9')
                {
                    return false;
                }
            }
            return int.TryParse(resto, out numero);
        }

        // tipo (zc _tipo :519-552 y _clasificar :541-552): UDT por clase;
        // DB si ProgrammingLanguage == "DB"; FB si declara
        // ISMultiInstanceCapable; OB si declara SecondaryType o el nombre
        // empieza por OB; FC si el lenguaje es uno de codigo
        // (_LENGUAJES_CODIGO :65: SCL, LAD, FBD, STL, GRAPH, CFC); si no OTHER.
        // DIFERENCIA CON LA SUITE (verificado en la API real V21 por
        // reflexion y en Siemens.Engineering.Step7.xml): PlcBlock NO
        // declara ISMultiInstanceCapable ni SecondaryType como propiedades
        // CLR (SecondaryType solo existe en el tipo concreto OB, miembro
        // P:Siemens.Engineering.SW.Blocks.OB.SecondaryType); el tipo
        // runtime del bloque ES FB/FC/OB/DataBlock (subclases de PlcBlock),
        // asi que el discriminador primario es el nombre del tipo runtime.
        // GetAttributeInfos (Core.cs:91) queda como reserva para
        // ISMultiInstanceCapable/SecondaryType; sus nombres runtime no se
        // han podido verificar sin una instancia viva (docs/NO_VERIFICADO.md).
        private static string TipoDeBloque(PlcBlock bloque, string nombre, string lenguaje,
            HashSet<string> declarados)
        {
            if (bloque.GetType().FullName.IndexOf("UserDataType", StringComparison.Ordinal) >= 0)
            {
                return "UDT";
            }
            switch (bloque.GetType().Name)
            {
                case "FB": return "FB";
                case "OB": return "OB";
                case "FC": return "FC";
                case "DataBlock":
                case "InstanceDB":
                case "GlobalDB":
                case "ArrayDB": return "DB";
            }
            if (string.Equals(lenguaje, "DB", StringComparison.OrdinalIgnoreCase))
            {
                return "DB";
            }
            if (declarados != null && declarados.Contains("ISMultiInstanceCapable"))
            {
                return "FB";
            }
            if ((declarados != null && declarados.Contains("SecondaryType")) ||
                nombre.ToUpperInvariant().StartsWith("OB", StringComparison.Ordinal))
            {
                return "OB";
            }
            if (lenguaje != null && LenguajeEsCodigo(lenguaje))
            {
                return "FC";
            }
            return "OTHER";
        }

        private static bool LenguajeEsCodigo(string lenguaje)
        {
            switch (lenguaje.ToUpperInvariant())
            {
                case "SCL":
                case "LAD":
                case "FBD":
                case "STL":
                case "GRAPH":
                case "CFC": return true;
                default: return false;
            }
        }

        // Cache de conjuntos declarados POR TIPO CONCRETO (GetType(), no la
        // interfaz): FC/OB/GlobalDB/InstanceDB/FB y PlcStruct declaran
        // conjuntos distintos y no deben agruparse. static: los tres
        // escaneos (bloques, tablas de tags y tipos de usuario) se ejecutan
        // en llamadas distintas al worker y comparten la cache. El bucle de
        // Program.EjecutarBucle lee stdin en un solo hilo de forma
        // sincrona (un Despatch por linea), asi que no hay concurrencia hoy;
        // el lock protege solo el diccionario (nunca la llamada IPC) por si
        // el despacho deja de ser secuencial. El HashSet cacheado se
        // devuelve tal cual: solo se lee con Contains, nunca se muta.
        private static readonly Dictionary<Type, HashSet<string>> _cacheDeclaradosPorTipo =
            new Dictionary<Type, HashSet<string>>();
        private static readonly object _cerrojoCacheDeclarados = new object();

        // GetAttributeInfos (Core.cs:91) UNA vez por tipo concreto, no por
        // objeto (cuesta ~3,5 ms por llamada IPC; con 173 bloques y 5 tipos
        // el cache lo deja en ~21 ms, ver docs/NO_VERIFICADO.md). Devuelve
        // null si no hay IEngineeringObject o si la enumeracion falla: en
        // ese caso NO se llama a GetAttribute (no se sabe que soporta el
        // objeto) y las claves quedan a null. El fallo NO se cachea (el
        // proximo objeto del tipo reintenta) y se cuenta en el agregado de
        // la operacion, no una linea por objeto.
        private static HashSet<string> AtributosDeclaradosSeguros(
            IEngineeringObject ingenieria, FallosDeAtributos fallos, string claveObjeto)
        {
            if (ingenieria == null)
            {
                return null;
            }
            Type tipo = ingenieria.GetType();
            lock (_cerrojoCacheDeclarados)
            {
                HashSet<string> cacheado;
                if (_cacheDeclaradosPorTipo.TryGetValue(tipo, out cacheado))
                {
                    return cacheado;
                }
            }
            var declarados = new HashSet<string>(StringComparer.Ordinal);
            try
            {
                foreach (EngineeringAttributeInfo info in ingenieria.GetAttributeInfos()) // Core.cs:91
                {
                    if (info.Name != null)
                    {
                        declarados.Add(info.Name); // Core.cs:31
                    }
                }
            }
            catch (Exception)
            {
                fallos.Registrar("GetAttributeInfos", claveObjeto);
                return null;
            }
            lock (_cerrojoCacheDeclarados)
            {
                HashSet<string> previo;
                if (_cacheDeclaradosPorTipo.TryGetValue(tipo, out previo))
                {
                    return previo;
                }
                _cacheDeclaradosPorTipo[tipo] = declarados;
            }
            return declarados;
        }

        // Lee por GetAttribute (Core.cs:89) SOLO si el nombre esta en el
        // conjunto declarado: cero excepciones por atributo no soportado.
        // Si esta declarado pero la lectura falla, se cuenta en el
        // agregado y la clave queda a null sin tumbar el escaneo.
        private static string LeerAtributoSiDeclarado(IEngineeringObject ingenieria,
            HashSet<string> declarados, string nombre, FallosDeAtributos fallos, string claveObjeto)
        {
            if (ingenieria == null || declarados == null || !declarados.Contains(nombre))
            {
                return null;
            }
            try
            {
                return TextoDeValor(ingenieria.GetAttribute(nombre)); // Core.cs:89
            }
            catch (Exception)
            {
                fallos.Registrar(nombre, claveObjeto);
                return null;
            }
        }

        // extended (zc _extendidas :500-516): HeaderName->title,
        // HeaderAuthor->author, HeaderVersion->version,
        // MemoryLayout->memory_layout (_PROPIEDADES_EXTENDIDAS :74-79) y
        // programming_language ya leido. SIEMPRE las cinco claves: las no
        // declaradas por GetAttributeInfos quedan a null sin llamar a
        // GetAttribute (antes, preguntar un atributo no soportado por un
        // bloque OB/DB repetia la excepcion por bloque).
        private static JObject ExtendidasDeBloque(PlcBlock bloque, string lenguaje,
            HashSet<string> declarados, FallosDeAtributos fallos)
        {
            var extendidas = new JObject();
            IEngineeringObject ingenieria = bloque as IEngineeringObject;
            AsignarTexto(extendidas, "title",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderName", fallos, bloque.Name));
            AsignarTexto(extendidas, "author",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderAuthor", fallos, bloque.Name));
            AsignarTexto(extendidas, "version",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderVersion", fallos, bloque.Name));
            AsignarTexto(extendidas, "memory_layout",
                LeerAtributoSiDeclarado(ingenieria, declarados, "MemoryLayout", fallos, bloque.Name));
            AsignarTexto(extendidas, "programming_language", TextoDeValor(lenguaje));
            return extendidas;
        }

        // Proteccion de stderr: los fallos de GetAttribute/GetAttributeInfos
        // se CUENTAN por atributo y por objeto y se informan UNA sola vez al
        // final de la operacion. Sin esto, 116 tipos x 4 atributos = 464
        // lineas (260 s en V21, ver docs/NO_VERIFICADO.md).
        internal sealed class FallosDeAtributos
        {
            private readonly Dictionary<string, int> _porAtributo =
                new Dictionary<string, int>(StringComparer.Ordinal);
            private readonly HashSet<string> _objetos =
                new HashSet<string>(StringComparer.Ordinal);
            private int _total;

            public void Registrar(string atributo, string objeto)
            {
                _total++;
                int cantidad;
                _porAtributo.TryGetValue(atributo, out cantidad);
                _porAtributo[atributo] = cantidad + 1;
                if (objeto != null)
                {
                    _objetos.Add(objeto);
                }
            }

            public void InformarAlFinal(string operacion)
            {
                if (_total == 0)
                {
                    return;
                }
                var detalle = new List<string>();
                foreach (KeyValuePair<string, int> par in _porAtributo)
                {
                    detalle.Add(par.Key + ": " + par.Value);
                }
                Console.Error.WriteLine("TIA worker: " + operacion + ": " + _total +
                    " fallos de GetAttribute/GetAttributeInfos en " + _objetos.Count +
                    " objetos (detalle por atributo: " + string.Join(", ", detalle) + ")");
            }
        }

        // _texto de la suite (:404-415): vacio o el literal "no value"
        // del SDK se normaliza a null (SIN_VALOR :68).
        private static string TextoDeValor(object valor)
        {
            if (valor == null)
            {
                return null;
            }
            string texto = Convert.ToString(valor);
            if (string.IsNullOrWhiteSpace(texto) ||
                string.Equals(texto.Trim(), "no value", StringComparison.OrdinalIgnoreCase))
            {
                return null;
            }
            return texto.Trim();
        }

        private static void AsignarTexto(JObject objeto, string clave, string valor)
        {
            objeto[clave] = valor == null ? (JToken)JValue.CreateNull() : (JToken)new JValue(valor);
        }

        private static void AsignarEntero(JObject objeto, string clave, int? valor)
        {
            objeto[clave] = valor.HasValue ? (JToken)new JValue(valor.Value) : (JToken)JValue.CreateNull();
        }

        // escanear_tablas_tags: replica zc-automation-suite
        // backend/zc_suite/tia_ops/tablas.py:16-36 escanear_tablas_tags
        // (DTO {"nombre", "ruta"}; nombre vía nombre_tabla :83-90 de
        // _resolver.py, ruta vía ruta_de :163-172; una tabla sin nombre
        // legible se salta). Respuesta {"tablas": [...], "duracion_ms": ...}
        // con Stopwatch SOLO alrededor del bucle de escaneo, igual que la
        // suite mide con time.perf_counter() (bloques.py:116-122).
        public object EscanearTablasTags(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            var cronometro = Stopwatch.StartNew();
            var tablas = new JArray();
            foreach (TablaConRuta entrada in TablasConRutaDelPlc(software))
            {
                string nombre = NombreDeTabla(entrada.Tabla);
                if (string.IsNullOrEmpty(nombre))
                {
                    continue;
                }
                var dto = new JObject();
                dto["nombre"] = nombre;
                dto["ruta"] = entrada.Ruta;
                tablas.Add(dto);
            }
            cronometro.Stop();
            var respuesta = new JObject();
            respuesta["tablas"] = tablas;
            respuesta["duracion_ms"] = (double)cronometro.Elapsed.TotalMilliseconds;
            return respuesta;
        }

        // PlcTagTable.Name (Step7.xml:13735), tolerando fallo de lectura
        // como nombre_tabla (_resolver.py:83-90): null -> la tabla se salta.
        private static string NombreDeTabla(PlcTagTable tabla)
        {
            try
            {
                return tabla.Name;
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: lectura de 'Name' de la " +
                    "tabla de tags fallo (" + exc.Message + ")");
                return null;
            }
        }

        // escanear_tipos_usuario: replica zc backend/zc_suite/tia_ops/
        // bloques.py:164-195 escanear_tipos_de_usuario (DTO _dto :373-390:
        // nombre/numero/tipo/ruta/extended; tipo siempre "UDT" y numero
        // null, _tipo :519-552 y _numero :423-453; recorrido
        // _resolver.py:143-145 tipos_de_datos_del_plc). Respuesta
        // {"tipos": [...], "duracion_ms": ...} con Stopwatch SOLO en el
        // bucle, como la suite con time.perf_counter() (bloques.py:181-194).
        public object EscanearTiposUsuario(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            PlcSoftware software = PlcRequerido(plc);
            var cronometro = Stopwatch.StartNew();
            var tipos = new JArray();
            var fallos = new FallosDeAtributos();
            foreach (TipoConRuta entrada in TiposConRutaDelPlc(software))
            {
                JObject dto = DtoTipo(entrada.Tipo, entrada.Ruta, fallos);
                if (dto != null)
                {
                    tipos.Add(dto);
                }
            }
            cronometro.Stop();
            fallos.InformarAlFinal("escanear_tipos_usuario");
            var respuesta = new JObject();
            respuesta["tipos"] = tipos;
            respuesta["duracion_ms"] = (double)cronometro.Elapsed.TotalMilliseconds;
            return respuesta;
        }

        // null si el nombre no se puede leer (como _dto de la suite).
        private static JObject DtoTipo(PlcType tipo, string ruta, FallosDeAtributos fallos)
        {
            string nombre = NombreDeTipo(tipo);
            if (string.IsNullOrEmpty(nombre))
            {
                return null;
            }
            var dto = new JObject();
            dto["nombre"] = nombre;
            dto["numero"] = JValue.CreateNull();
            dto["tipo"] = "UDT";
            dto["ruta"] = ruta;
            dto["extended"] = ExtendidasDeTipo(tipo, nombre, fallos);
            return dto;
        }

        // PlcType.Name (Step7.xml:18862), tolerando fallo de lectura.
        private static string NombreDeTipo(PlcType tipo)
        {
            try
            {
                return tipo.Name;
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: lectura de 'Name' del " +
                    "tipo fallo (" + exc.Message + ")");
                return null;
            }
        }

        // extended de la suite (_extendidas :500-516, CLAVES_EXTENDIDAS
        // :83-86): title/author/version/programming_language/memory_layout.
        // Los que devuelve TypeGroup.Types son PlcStruct (no PlcUserDataType,
        // inexistente en V21) y NO soportan Title/Author/Version/
        // MemoryLayout: preguntarlos lanzaba una excepcion por atributo y
        // tipo (~0,56 s cada una; 260.146 ms en 116 tipos, ver
        // docs/NO_VERIFICADO.md). Mismo criterio y mismos nombres que
        // ExtendidasDeBloque: GetAttributeInfos (Core.cs:91) cacheada por
        // tipo concreto (PlcStruct, un solo tipo) y solo
        // HeaderName/HeaderAuthor/HeaderVersion/MemoryLayout si estan
        // declarados; si no, la clave queda a null sin llamar a
        // GetAttribute (Core.cs:89). SIEMPRE las cinco claves (_texto
        // :404-415). Los UDT no tienen lenguaje: queda null.
        private static JObject ExtendidasDeTipo(PlcType tipo, string nombre, FallosDeAtributos fallos)
        {
            var extendidas = new JObject();
            IEngineeringObject ingenieria = tipo as IEngineeringObject;
            HashSet<string> declarados = AtributosDeclaradosSeguros(ingenieria, fallos, nombre);
            AsignarTexto(extendidas, "title",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderName", fallos, nombre));
            AsignarTexto(extendidas, "author",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderAuthor", fallos, nombre));
            AsignarTexto(extendidas, "version",
                LeerAtributoSiDeclarado(ingenieria, declarados, "HeaderVersion", fallos, nombre));
            AsignarTexto(extendidas, "memory_layout",
                LeerAtributoSiDeclarado(ingenieria, declarados, "MemoryLayout", fallos, nombre));
            AsignarTexto(extendidas, "programming_language", null);
            return extendidas;
        }

        public object ListarAtributos(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            // GetAttributeInfos(): IEngineeringObject (Core.cs:91) →
            // IList<EngineeringAttributeInfo>; Name (Core.cs:31) y AccessMode
            // (Core.cs:32). PlcBlock implementa IEngineeringObject en el stub
            // (Blocks.cs:62), pero se comprueba por si el ensamblado real cambia.
            if (!(objetivo is IEngineeringObject ingenieria))
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el bloque " + plc + "/" + bloque + " no expone IEngineeringObject; " +
                    "no se pueden enumerar atributos");
            }
            var atributos = new List<object>();
            foreach (EngineeringAttributeInfo info in ingenieria.GetAttributeInfos()) // Core.cs:91
            {
                atributos.Add(new Dictionary<string, object>
                {
                    ["nombre"] = info.Name, // Core.cs:31
                    ["acceso"] = DescribirAcceso(info.AccessMode), // Core.cs:32
                });
            }
            return new Dictionary<string, object> { ["atributos"] = atributos };
        }

        // Mapeo PROPIO del demo (no es API Openness) del enum del stub
        // EngineeringAttributeAccessMode (Core.cs:22-27: None=0, Read=1,
        // Write=2, ReadWrite=3) a strings del protocolo. Un valor fuera de
        // esos cuatro se informa como número.
        private static object DescribirAcceso(EngineeringAttributeAccessMode modo)
        {
            switch (modo)
            {
                case EngineeringAttributeAccessMode.None: return "ninguno";
                case EngineeringAttributeAccessMode.Read: return "solo_lectura";
                case EngineeringAttributeAccessMode.Write: return "solo_escritura";
                case EngineeringAttributeAccessMode.ReadWrite: return "lectura_y_escritura";
                default: return (int)modo;
            }
        }

        public object ListarBibliotecas()
        {
            ExigirResolvedor();
            TiaPortal portal = PortalRequerido();
            Project proyecto = ProyectoRequerido();
            var bibliotecas = new List<object>();
            // Globales: TiaPortal.GlobalLibraries (Core.cs:231;
            // GlobalLibraryComposition : IEnumerable<GlobalLibrary>, Library.cs:93;
            // GlobalLibrary.Name, Library.cs:59).
            foreach (GlobalLibrary biblioteca in portal.GlobalLibraries)
            {
                bibliotecas.Add(new Dictionary<string, object>
                {
                    ["nombre"] = biblioteca.Name,
                    ["tipo"] = "global",
                });
            }
            // Biblioteca del proyecto: Project.ProjectLibrary (Core.cs:180;
            // Library.cs:66). ProjectLibrary NO declara Name en el stub: vía
            // IEngineeringObject.GetAttribute (Core.cs:89).
            // ProjectLibrary no admite GetAttribute("Name") (verificado en
            // Windows, TIA V21: "'Name' is not supported by type
            // 'Siemens.Engineering.Library.ProjectLibrary'"): se usa el
            // nombre del proyecto como nombre de su biblioteca.
            string nombreProyecto = proyecto.Name;
            bibliotecas.Add(new Dictionary<string, object>
            {
                ["nombre"] = nombreProyecto,
                ["tipo"] = "proyecto",
            });
            return new Dictionary<string, object> { ["bibliotecas"] = bibliotecas };
        }

        public object ExportarBloque(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            string carpeta = peticion.TextoRequerido("carpeta");
            if (carpeta.Trim().Length == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'carpeta' debe ser una ruta no vacía");
            }
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            string xmlPath = Path.Combine(carpeta, plc + "_" + bloque + ".xml");
            // No sobrescribir en silencio un fichero existente.
            if (File.Exists(xmlPath))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "el destino ya existe: " + xmlPath + " (exportar_bloque no " +
                    "sobrescribe; usa otra carpeta o borra el fichero)");
            }
            Directory.CreateDirectory(carpeta);
            // Export(FileInfo, ExportOptions.None): Blocks.cs:76; uso BlockExporter.cs:113
            objetivo.Export(new FileInfo(xmlPath), ExportOptions.None);
            // El contrato (PROTOCOLO.md, caso C8) exige el tamaño del fichero.
            long bytes = new FileInfo(xmlPath).Length;
            return new Dictionary<string, object> { ["ruta"] = xmlPath, ["bytes"] = bytes };
        }

        // vci_listar_workspaces: VersionControlInterface del proyecto
        // (OperacionBase.ServicioVci); WorkspaceGroup.Workspaces + grupos
        // de usuario (Base.xml). Workspace.RootPath es DirectoryInfo,
        // .GlobalLibraryPath FileInfo, .WorkspaceLanguage CultureInfo y
        // .MappedObjects.MappedObjectComposition.Count el recuento.
        public object VciListarWorkspaces()
        {
            ExigirResolvedor();
            VersionControlInterface servicio = ServicioVci();
            var lista = new List<object>();
            foreach (Workspace workspace in TodosLosWorkspaces(servicio))
            {
                lista.Add(new Dictionary<string, object>
                {
                    ["nombre"] = workspace.Name,
                    ["root"] = workspace.RootPath != null
                        ? workspace.RootPath.FullName : null,
                    ["idioma"] = workspace.WorkspaceLanguage != null
                        ? workspace.WorkspaceLanguage.Name : null,
                    ["ruta_biblioteca_global"] = workspace.GlobalLibraryPath != null
                        ? workspace.GlobalLibraryPath.FullName : null,
                    ["objetos_mapeados"] = workspace.MappedObjects.Count,
                });
            }
            return new Dictionary<string, object> { ["workspaces"] = lista };
        }

        // vci_formatos: Workspace.GetSupportedFileFormats(IEngineeringObject)
        // (Base.xml). La firma exige una instancia de Workspace: se usa el
        // primer workspace del proyecto (sistema, luego grupos de usuario).
        public object VciFormatos(Peticion peticion)
        {
            ExigirResolvedor();
            string plc = peticion.TextoRequerido("plc");
            string bloque = peticion.TextoRequerido("bloque");
            PlcSoftware software = PlcRequerido(plc);
            PlcBlock objetivo = BuscarBloque(software, bloque);
            if (objetivo == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                    "no existe el bloque '" + bloque + "' en " + plc);
            }
            List<Workspace> workspaces = TodosLosWorkspaces(ServicioVci());
            if (workspaces.Count == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el proyecto no tiene workspaces; no se pueden consultar " +
                    "los formatos soportados");
            }
            var formatos = new List<object>();
            foreach (string formato in workspaces[0].GetSupportedFileFormats(objetivo))
            {
                formatos.Add(formato);
            }
            return new Dictionary<string, object>
            {
                ["plc"] = plc,
                ["bloque"] = bloque,
                ["formatos"] = formatos,
            };
        }

        // vci_listar_mapeos: Workspace.MappedObjects (Base.xml). Por mapeo:
        // FileNameWithoutExtension / FileFormat (string), DirectoryPath
        // (DirectoryInfo -> FullName) y Status.CompareState. El nombre del
        // objeto de ingenieria se intenta via IEngineeringObject.GetAttribute
        // ("Name") (Core.cs:89) sobre EngineeringObject; si no se puede,
        // null. Lectura pura: verifica asignaciones hechas en la UI sin
        // llamar a ConnectObject.
        public object VciListarMapeos(Peticion peticion)
        {
            ExigirResolvedor();
            string nombreWorkspace = peticion.TextoRequerido("workspace");
            Workspace workspace = BuscarWorkspace(nombreWorkspace);
            var mapeos = new List<object>();
            foreach (MappedObject mapeo in workspace.MappedObjects)
            {
                mapeos.Add(new Dictionary<string, object>
                {
                    ["nombre_fichero"] = mapeo.FileNameWithoutExtension,
                    ["formato"] = mapeo.FileFormat,
                    ["directorio"] = mapeo.DirectoryPath != null
                        ? mapeo.DirectoryPath.FullName : null,
                    ["estado"] = EstadoDeMapeo(mapeo),
                    ["objeto"] = NombreDeObjeto(mapeo),
                });
            }
            return new Dictionary<string, object>
            {
                ["workspace"] = workspace.Name,
                ["mapeos"] = mapeos,
            };
        }

        private static string NombreDeObjeto(MappedObject mapeo)
        {
            try
            {
                if (mapeo.EngineeringObject == null)
                {
                    return null;
                }
                return mapeo.EngineeringObject.GetAttribute("Name") as string; // Core.cs:89
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetAttribute('Name') del " +
                    "objeto mapeado falló (" + exc.Message + ")");
                return null;
            }
        }

        // listar_copias_maestras: "proyecto" -> ProjectLibrary.MasterCopyFolder;
        // "global:<ruta>" -> AbrirGlobalLectura (.al21 con Open, .zal21 con
        // Retrieve a carpeta temporal) y se cierra/borra al terminar solo lo
        // abierto por nosotros (OperacionBase.CarpetaDeBiblioteca): una
        // global ya abierta por TIA se lee sin reabrir ni cerrar. Recorre
        // MasterCopyFolder.MasterCopies + .Folders recursivo.
        public object ListarCopiasMaestras(Peticion peticion)
        {
            ExigirResolvedor();
            string biblioteca = peticion.TextoRequerido("biblioteca");
            UserGlobalLibrary abierta = null;
            string carpetaTemporal = null;
            try
            {
                MasterCopyFolder carpeta = CarpetaDeBiblioteca(biblioteca,
                    out abierta, out carpetaTemporal);
                var copias = new List<Dictionary<string, object>>();
                RecolectarCopias(carpeta, string.Empty, copias);
                return new Dictionary<string, object>
                {
                    ["biblioteca"] = biblioteca,
                    ["copias_maestras"] = copias,
                };
            }
            finally
            {
                CerrarGlobal(abierta);
                BorrarCarpetaTemporal(carpetaTemporal);
            }
        }

        // abrir_biblioteca: abre una global .al21 (Open) o .zal21
        // (Retrieve a carpeta temporal) en solo lectura. Si TIA ya tenia
        // la .al21 abierta se usa esa instancia (GlobalLibrary, sin
        // Close) SOLO para lectura y NO se cierra; solo lo abierto por
        // nosotros se cierra y se borra la temporal al terminar
        // (UserGlobalLibrary.Close, Base.xml:81193). Solo lectura: no
        // muta nada. 'ruta' devuelta es la del ARCHIVO recibido, no la
        // carpeta extraida.
        public object AbrirBiblioteca(Peticion peticion)
        {
            ExigirResolvedor();
            string ruta = peticion.TextoRequerido("ruta");
            string carpetaTemporal;
            bool yaAbierta;
            GlobalLibrary biblioteca = AbrirGlobalLectura(
                ruta, out carpetaTemporal, out yaAbierta);
            try
            {
                return new Dictionary<string, object>
                {
                    ["nombre"] = biblioteca.Name,
                    ["ruta"] = ruta,
                    ["copias_maestras"] = ContarCopias(biblioteca.MasterCopyFolder),
                };
            }
            finally
            {
                if (!yaAbierta)
                {
                    CerrarGlobal((UserGlobalLibrary)biblioteca);
                }
                BorrarCarpetaTemporal(carpetaTemporal);
            }
        }
        public object Dormir(Peticion peticion)
        {
            double segundos = peticion.NumeroRequerido("segundos");
            // Tope: (int)(segundos * 1000) desborda int pasados ~2147483 s y
            // caía en error_interno; 3600 s (1 h) sobra para una demo.
            if (segundos < 0 || segundos > 3600)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'segundos' debe ser un número entre 0 y 3600");
            }
            Thread.Sleep((int)(segundos * 1000));
            return new Dictionary<string, object> { ["durmio"] = segundos };
        }
    }
}