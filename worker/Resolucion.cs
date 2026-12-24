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
// Modo "siemens": usa el paquete NuGet Openness.Resolver. SU API NO APARECE
// EN EL INFORME (sección 7: 0 resultados en las referencias), así que NO se
// inventa: se intenta localizar por reflexión un tipo de setup por nombre y,
// si no se puede determinar, se responde "resolvedor_no_disponible" indicando
// que hay que revisar la API del paquete. Duda anotada en docs/NO_VERIFICADO.md.
using System;
using System.IO;
using System.Linq;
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

        // Nombres candidatos del tipo de setup del paquete NuGet. NO son API
        // verificada: el informe no documenta el paquete (sección 7).
        private static readonly string[] TiposSetupSiemens =
        {
            "Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.Setup",
            "Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.ResolverSetup",
            "Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.OpennessResolver",
        };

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

        private static void ConfigurarResolverSiemens()
        {
            // Reflexión mínima: localizar el tipo de setup por nombre. La API
            // del paquete NO está en el informe; si no se puede determinar,
            // error claro y las operaciones Openness responden error JSON.
            foreach (string nombreTipo in TiposSetupSiemens)
            {
                Type tipo = null;
                try
                {
                    tipo = Type.GetType(
                        nombreTipo + ", Siemens.Collaboration.Net.TiaPortal.Openness.Resolver");
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: fallo al buscar " + nombreTipo +
                        " (" + exc.Message + ")");
                }
                if (tipo == null)
                {
                    continue;
                }
                MethodInfo metodo = tipo.GetMethods(BindingFlags.Public | BindingFlags.Static)
                    .FirstOrDefault(m => m.Name == "Register" || m.Name == "Setup" ||
                        m.Name == "Install") ?? null;
                if (metodo == null)
                {
                    continue;
                }
                try
                {
                    metodo.Invoke(null, null);
                    Console.Error.WriteLine("TIA worker: resolvedor Siemens configurado vía " +
                        nombreTipo + "." + metodo.Name);
                    return;
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: " + nombreTipo + "." + metodo.Name +
                        " falló (" + exc.Message + ")");
                }
            }
            ErrorDeConfiguracion =
                "resolvedor_no_disponible: la API del paquete NuGet " +
                "Siemens.Collaboration.Net.TiaPortal.Openness.Resolver no está documentada " +
                "en las referencias disponibles (informe 01_patrones_openness.md, sección 7); " +
                "revisar la documentación oficial de Siemens o usar --resolver=propio.";
            Console.Error.WriteLine("TIA worker: " + ErrorDeConfiguracion);
        }
    }
}