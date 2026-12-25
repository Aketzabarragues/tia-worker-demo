// Las DOS formas de cargar Openness según --resolver=siemens|propio.
//
// Modo "propio" (patrón verificado en las referencias, informe sección 5):
//   AssemblyResolve registrado ANTES de referenciar tipos de Openness
//   (SKILL.md:44-49), filtro por prefijo "Siemens.Engineering."
//   (SKILL.md:75-77 / AssemblyResolver.cs:82), Assembly.LoadFrom
//   (SKILL.md:79) y comprobación de versión (SKILL.md:81-82; DESVÍA: la
//   discrepancia DEGRADA con stderr + resolvedor_no_disponible en vez de
//   lanzar FileNotFoundException y matar el proceso; ver OnAssemblyResolve).
//   Ruta de instalación desde el registro HKLM\SOFTWARE\Siemens\Automation\
//   InstalledApps\Totally Integrated Automation Portal V21, valor INSTALLPATH
//   (SKILL.md:95-97) -> Path.Combine(installPath, @"PublicAPI\V21\net48")
//   (SKILL.md:110).
//
// Modo "siemens": API REAL del paquete NuGet
// Siemens.Collaboration.Net.TiaPortal.Openness.Resolver 2.0.1765367256
// (versión fijada por encargo). Fuentes citables copiadas a
// worker/ref/nuget/: README_Openness.Resolver.md (README oficial del
// paquete) y Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.xml
// (XML doc del paquete). Ya NO es un placeholder por reflexión: se llama
// Api.Global.Openness().Initialize() (literal del README oficial) y el
// paquete engancha el AssemblyResolve y busca las DLLs de Openness en el
// registro, en los procesos en ejecución y en la variable de entorno
// TiaPortalLocation (README oficial). Si Initialize() falla se DEGRADA con
// el mismo contrato que la versión discordante del modo propio
// (resolvedor_no_disponible tipado): ver docs/NO_VERIFICADO.md para lo que
// sigue sin verificarse (no hay TIA ni Windows en esta máquina).
using System;
using System.IO;
using System.Reflection;
using Microsoft.Win32;

namespace TiaWorker
{
    public static class Resolucion
    {
        public const string ModoPropio = "propio";
        public const string ModoSiemens = "siemens";

        private const string ClaveRegistro =
            @"SOFTWARE\Siemens\Automation\InstalledApps\Totally Integrated Automation Portal V21";

        private const string RutaPorDefecto =
            @"C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48";

        public static string Modo { get; private set; } = ModoPropio;
        public static string RutaInstalacion { get; private set; } = RutaPorDefecto;

        // Error de configuración del resolvedor (modo siemens no determinable).
        // Las operaciones que necesiten Openness lo devuelven como error JSON.
        public static string ErrorDeConfiguracion { get; private set; }

        public static void Registrar(string modo)
        {
            Modo = string.Equals(modo, ModoSiemens, StringComparison.OrdinalIgnoreCase)
                ? ModoSiemens
                : ModoPropio;
            RutaInstalacion = DescubrirRutaInstalacion();
            if (Modo == ModoPropio)
            {
                // Debe registrarse antes de referenciar ningún tipo de Openness
                // (SKILL.md:44-49). Main lo llama como PRIMERA instrucción y
                // aísla el código Openness en un método NoInlining: ver la
                // cabecera de Program.cs.
                AppDomain.CurrentDomain.AssemblyResolve -= OnAssemblyResolve;
                AppDomain.CurrentDomain.AssemblyResolve += OnAssemblyResolve;
                Console.Error.WriteLine("TIA worker: resolvedor propio, ruta " + RutaInstalacion);
            }
            else
            {
                ConfigurarResolverSiemens();
            }
        }

        // El modo se lee de los args que recibe Main (antes se leía de
        // Environment.GetCommandLineArgs() porque el registro vivía en el
        // constructor estático de Program; ya no).
        public static string ObtenerModoDesdeArgs(string[] args)
        {
            foreach (string arg in args)
            {
                if (arg.StartsWith("--resolver=", StringComparison.OrdinalIgnoreCase))
                {
                    return arg.Substring("--resolver=".Length);
                }
            }
            return ModoPropio;
        }

        private static string DescubrirRutaInstalacion()
        {
            try
            {
                using (RegistryKey clave = Registry.LocalMachine.OpenSubKey(ClaveRegistro))
                {
                    string installPath = clave?.GetValue("INSTALLPATH") as string;
                    if (!string.IsNullOrEmpty(installPath))
                    {
                        // SKILL.md:110
                        return Path.Combine(installPath, @"PublicAPI\V21\net48");
                    }
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: no se pudo leer el registro (" +
                    exc.Message + "); usando la ruta por defecto");
            }
            return RutaPorDefecto;
        }

        // Handler propio: SKILL.md:67-85 (literales de las líneas citadas abajo).
        private static Assembly OnAssemblyResolve(object sender, ResolveEventArgs args)
        {
            AssemblyName solicitado = new AssemblyName(args.Name); // SKILL.md:71
            if (!solicitado.Name.StartsWith("Siemens.Engineering.", StringComparison.Ordinal))
            {
                return null; // SKILL.md:75-77
            }
            string filePath = Path.Combine(RutaInstalacion, solicitado.Name + ".dll");
            if (!File.Exists(filePath))
            {
                return null; // SKILL.md:75-77
            }
            Assembly cargado = Assembly.LoadFrom(filePath); // SKILL.md:79
            if (solicitado.FullName != cargado.GetName().FullName)
            {
                // DESVÍA del literal citado (SKILL.md:81-82 lanza
                // FileNotFoundException "TIA Portal Openness version does not
                // match"): en este demo esa excepción mataba el proceso antes
                // de poder responder y el cliente veía worker_muerto sin
                // explicación. En vez de tirar, se DEGRADA: la discrepancia se
                // registra en stderr (esperada vs encontrada), se fija
                // ErrorDeConfiguracion con resolvedor_no_disponible y el
                // ensamblado se devuelve igualmente. Las operaciones que
                // llaman a ExigirResolvedor responden el error tipado y ping
                // sigue funcionando. Ver docs/NO_VERIFICADO.md.
                Console.Error.WriteLine("TIA worker: versión de Openness que NO coincide " +
                    "(esperada: " + solicitado.FullName + "; encontrada: " +
                    cargado.GetName().FullName + " en " + filePath + "); se continúa con " +
                    "degradación: las operaciones Openness responderán " +
                    "resolvedor_no_disponible");
                ErrorDeConfiguracion =
                    "resolvedor_no_disponible: la versión de " + solicitado.Name +
                    " cargada desde " + filePath + " no coincide con la esperada (" +
                    cargado.GetName().FullName + " != " + solicitado.FullName + ")";
            }
            return cargado;
        }

        // API REAL del paquete Siemens.Collaboration.Net.TiaPortal.Openness.
        // Resolver (fuentes citables en worker/ref/nuget/):
        // - README_Openness.Resolver.md (README oficial del paquete):
        //     Api.Global.Openness().Initialize();
        //   "The assembly resolver must be registered before any access to
        //   Siemens.Engineering classes is done"; busca en "the registry for
        //   TIA Portal installations, running processes, environment variable
        //   'TiaPortalLocation'"; compilado contra V21 resuelve V21.1 en
        //   runtime.
        // - XML doc del paquete (M:GlobalExtensions.Openness(Siemens.
        //   Collaboration.Net.IGlobal): "Gets access to operating system
        //   related methods" -> IOpennessMarker; M:OpennessMarkerExtensions.
        //   Initialize(...): "Initializes openness and attaches to the
        //   assembly resolve event"). Api.Global es
        //   Siemens.Collaboration.Net.Api.Global ("Gets the access to global
        //   information", XML doc del paquete transitivo
        //   Siemens.Collaboration.Net).
        // ORDEN: Registrar lo llama Main como PRIMERA instrucción (Program.
        // cs) y Api/IGlobal NO son tipos Siemens.Engineering: el evento
        // queda enganchado antes de que ningún JIT resuelva Openness.
        private static void ConfigurarResolverSiemens()
        {
            try
            {
                Siemens.Collaboration.Net.Api.Global.Openness().Initialize();
                Console.Error.WriteLine(
                    "TIA worker: resolvedor Siemens configurado vía " +
                    "Api.Global.Openness().Initialize()");
            }
            catch (Exception exc)
            {
                // Misma degradación que la versión discordante del modo
                // propio: error tipado (resolvedor_no_disponible) que las
                // operaciones Openness responden como error JSON; el worker
                // NO muere. Initialize() sin argumentos usa el selector por
                // defecto (XML doc: "if null the matching assembly is
                // selected").
                ErrorDeConfiguracion =
                    "resolvedor_no_disponible: el resolvedor Siemens falló al " +
                    "inicializarse (" + exc.Message + "); comprueba la " +
                    "instalación de TIA Portal V21/V21.1 (registro, procesos " +
                    "en ejecución o variable de entorno TiaPortalLocation) o " +
                    "usa --resolver=propio.";
                Console.Error.WriteLine("TIA worker: " + ErrorDeConfiguracion);
            }
        }
    }
}