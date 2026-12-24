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
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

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
                ["valor"] = releido,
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