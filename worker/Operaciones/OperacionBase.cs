// Helpers compartidos por las operaciones (rutas de PLCs/bloques, guards de
// conexión y transacción). El estado compartido (ContextoTia) vive en
// Operaciones/ContextoTia.cs, fichero propio por el límite de carga de
// Openness (ver la cabecera de ese fichero).
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.Library;
using Siemens.Engineering.Library.MasterCopies;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.Types;
using Siemens.Engineering.VersionControl;

namespace TiaWorker.Operaciones
{
    public abstract class OperacionBase
    {
        protected ContextoTia Contexto { get; }

        protected OperacionBase(ContextoTia contexto)
        {
            Contexto = contexto;
        }

        protected TiaPortal PortalRequerido()
        {
            if (Contexto.Portal == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.NoConectado,
                    "no hay portal conectado; usa 'conectar' primero");
            }
            return Contexto.Portal;
        }

        protected Project ProyectoRequerido()
        {
            PortalRequerido();
            if (Contexto.Proyecto == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ProyectoNoDisponible,
                    "no hay proyecto disponible en el portal conectado");
            }
            return Contexto.Proyecto;
        }

        protected void EscrituraRequerida()
        {
            if (!Contexto.PermitirEscritura)
            {
                throw new ErrorWorkerExcepcion(TiposError.EscrituraNoPermitida,
                    "escritura_no_permitida: relanza el worker con --permitir-escritura " +
                    "(solo contra un proyecto de prueba copiado)");
            }
        }

        protected Transaction TransaccionRequerida()
        {
            if (Contexto.Transaccion == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.TransaccionNoActiva,
                    "no hay transacción activa");
            }
            return Contexto.Transaccion;
        }

        // En modo siemens con el resolvedor no determinable, las operaciones
        // que tocan Openness devuelven error claro en vez de morir.
        // Fase 2 (progreso): evento SIN respuesta final, escrito en stdout
        // antes de la respuesta de la operacion. El cliente lo reconoce por
        // el campo "evento" presente y lo entrega al callback (ver
        // docs/PROTOCOLO.md). Forma: {"evento":"progreso","id":...,
        // "actual":n,"total":m,"texto":"..."}.
        protected void EmitirProgreso(Peticion peticion, int actual, int total, string texto)
        {
            string linea = "{\"evento\":\"progreso\",\"id\":" + peticion.Id +
                ",\"actual\":" + actual + ",\"total\":" + total +
                ",\"texto\":\"" + (texto ?? string.Empty).Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"}";
            lock (Contexto.BloqueoSalida)
            {
                Console.Out.WriteLine(linea);
                Console.Out.Flush();
            }
        }

        // Fase 2 (cancelacion): se consulta ENTRE elementos de un lote,
        // nunca a mitad de elemento. Compilar no es cancelable.
        protected void ComprobarCancelacion()
        {
            if (Contexto.Cancelado)
            {
                Contexto.Cancelado = false;
                throw new ErrorWorkerExcepcion(TiposError.Cancelado,
                    "El trabajo fue cancelado.");
            }
        }

        protected void ExigirResolvedor()
        {
            if (Resolucion.ErrorDeConfiguracion != null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ResolvedorNoDisponible,
                    Resolucion.ErrorDeConfiguracion);
            }
        }

        // --- Rutas de PLCs y bloques: VERIFICADAS contra los stubs de referencia ---
        // (antes eran conjeturas por reflexión; ver docs/NO_VERIFICADO.md).

        // Dispositivos CON y SIN grupo, recursivo:
        //   - Sin grupo: Project.Devices (DeviceComposition : IEnumerable<Device>,
        //     Core.cs:197; Hardware.cs:55-58).
        //   - Con grupo: Project.DeviceGroups (DeviceUserGroupComposition :
        //     IEnumerable<DeviceUserGroup>, Core.cs:196; Hardware.cs:107-109) →
        //     subgrupos por DeviceUserGroup.Groups (Hardware.cs:101) y
        //     dispositivos del grupo por DeviceGroup.Devices heredado
        //     (Hardware.cs:69).
        //   Dentro de cada Device: Device.DeviceItems (HardwareObject.DeviceItems,
        //   Hardware.cs:116) → DeviceItem.GetService<SoftwareContainer>()?.Software
        //   as PlcSoftware. Uso real idéntico: probes/plc-graph-create/Program.cs:
        //   251-257 y probes/plc-native-write-behavior/Program.cs:412-419.
        //   SoftwareContainer es IEngineeringService (Hardware.cs:294) y su
        //   .Software es HW.Software (Hardware.cs:296); PlcSoftware hereda de
        //   HW.Software (Software.cs:45) y expone Name (Software.cs:52).
        // El NOMBRE del grupo no está declarado en DeviceGroup/DeviceUserGroup
        // (Hardware.cs:67-75 y 99-106): vía IEngineeringObject.GetAttribute
        // ("Name") (Core.cs:89), mismo precedente que ProjectLibrary en
        // ListarBibliotecas (Library.cs:66).
        // UngroupedDevicesGroup NO existe en los stubs (búsqueda sin resultados):
        // los dispositivos fuera de grupo quedan cubiertos por Project.Devices.
        protected List<PlcEncontrado> PlcsDelProyecto()
        {
            var resultado = new List<PlcEncontrado>();
            Project proyecto = ProyectoRequerido();
            foreach (Device dispositivo in proyecto.Devices) // Core.cs:197
            {
                AgregarPlcs(dispositivo.DeviceItems, null, new List<string>(), resultado);
            }
            foreach (DeviceUserGroup grupo in proyecto.DeviceGroups) // Core.cs:196
            {
                RecorrerGrupoDeDispositivos(grupo, new List<string>(), resultado);
            }
            return resultado;
        }

        private static void RecorrerGrupoDeDispositivos(
            DeviceUserGroup grupo, List<string> rutaPadre, List<PlcEncontrado> destino)
        {
            string nombre = NombreDelGrupo(grupo);
            var ruta = new List<string>(rutaPadre) { nombre };
            foreach (Device dispositivo in grupo.Devices) // DeviceGroup.Devices, Hardware.cs:69
            {
                AgregarPlcs(dispositivo.DeviceItems, nombre, ruta, destino);
            }
            foreach (DeviceUserGroup subgrupo in grupo.Groups) // Hardware.cs:101
            {
                RecorrerGrupoDeDispositivos(subgrupo, ruta, destino);
            }
        }

        // DeviceUserGroup no declara Name en el stub (Hardware.cs:99-106):
        // IEngineeringObject.GetAttribute("Name") (Core.cs:89). Si lanza, el PLC
        // sigue apareciendo con grupo/ruta null y el motivo queda en stderr.
        private static string NombreDelGrupo(DeviceUserGroup grupo)
        {
            try
            {
                return ((IEngineeringObject)grupo).GetAttribute("Name") as string; // Core.cs:89
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetAttribute('Name') del grupo de " +
                    "dispositivos falló (" + exc.Message + ")");
                return null;
            }
        }

        private static void AgregarPlcs(
            DeviceItemComposition items, string grupo, List<string> ruta,
            List<PlcEncontrado> destino)
        {
            // DeviceItemComposition : IEnumerable<DeviceItem> (Hardware.cs:92)
            foreach (DeviceItem item in items)
            {
                // GetService<T> de HardwareObject (Hardware.cs:119); patrón del
                // probe plc-graph-create/Program.cs:253
                if (item.GetService<SoftwareContainer>()?.Software is PlcSoftware software)
                {
                    destino.Add(new PlcEncontrado(software, grupo, ruta));
                }
                // Recursión en items anidados, igual que el probe (línea 255)
                AgregarPlcs(item.DeviceItems, grupo, ruta, destino);
            }
        }

        protected PlcSoftware PlcRequerido(string nombre)
        {
            foreach (PlcEncontrado plc in PlcsDelProyecto())
            {
                if (string.Equals(plc.Software.Name, nombre, StringComparison.Ordinal)) // Software.cs:52
                {
                    return plc.Software;
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.PlcNoEncontrado,
                "no existe el PLC '" + nombre + "'");
        }

        // plcSoftware.BlockGroup (SINGULAR, PlcBlockSystemGroup, Software.cs:47)
        // → .Blocks (PlcBlockComposition : IEnumerable<PlcBlock>, Blocks.cs:83 y
        // 97) + recursión en .Groups (PlcBlockUserGroupComposition :
        // IEnumerable<PlcBlockUserGroup>, Blocks.cs:98 y 123; PlcBlockUserGroup
        // hereda Blocks/Groups de PlcBlockGroup, Blocks.cs:114). Mismo patrón
        // que el probe: plc-graph-create/Program.cs:261-262
        // (group.Blocks.Concat(group.Groups.SelectMany(AllBlocks))).
        // SystemBlockGroups (Blocks.cs:108) NO se recorre: el probe tampoco.
        protected static List<PlcBlock> BloquesDelPlc(PlcSoftware plcSoftware)
        {
            var bloques = new List<PlcBlock>();
            AgregarBloques(plcSoftware.BlockGroup, bloques); // Software.cs:47
            return bloques;
        }

        private static void AgregarBloques(PlcBlockGroup grupo, List<PlcBlock> destino)
        {
            foreach (PlcBlock bloque in grupo.Blocks) // Blocks.cs:97
            {
                destino.Add(bloque);
            }
            foreach (PlcBlockUserGroup subgrupo in grupo.Groups) // Blocks.cs:98
            {
                AgregarBloques(subgrupo, destino);
            }
        }

        // Mismo recorrido que BloquesDelPlc, pero conservando la jerarquia
        // de grupos (zc bloques.py:_ruta, :456-497: la ruta es la de los
        // grupos bajo el PLC, sin lo anterior al PLC; vacia en la raiz).
        // Los bloques del grupo raiz (plcSoftware.BlockGroup, el grupo de
        // sistema) llevan ruta ""; cada PlcBlockUserGroup anade su nombre.
        protected static List<BloqueConRuta> BloquesConRutaDelPlc(PlcSoftware plcSoftware)
        {
            var resultado = new List<BloqueConRuta>();
            AgregarBloquesConRuta(plcSoftware.BlockGroup, new List<string>(), resultado);
            return resultado;
        }

        private static void AgregarBloquesConRuta(
            PlcBlockGroup grupo, List<string> rutaPadre, List<BloqueConRuta> destino)
        {
            foreach (PlcBlock bloque in grupo.Blocks) // Blocks.cs:97
            {
                destino.Add(new BloqueConRuta(bloque, string.Join("/", rutaPadre)));
            }
            foreach (PlcBlockUserGroup subgrupo in grupo.Groups) // Blocks.cs:98
            {
                var ruta = new List<string>(rutaPadre);
                string nombre = NombreDelGrupoBloques(subgrupo);
                if (nombre != null)
                {
                    ruta.Add(nombre);
                }
                AgregarBloquesConRuta(subgrupo, ruta, destino);
            }
        }

        // El nombre del grupo de bloques no se cita en los stubs como
        // propiedad declarada de PlcBlockUserGroup: se lee por reflexion
        // (propiedad CLR "Name" si existe en la API real) y, si no,
        // por GetAttribute("Name") (Core.cs:89), igual que los grupos de
        // dispositivos en NombreDelGrupo. Si ambos fallan, el segmento
        // se omite (la ruta sigue siendo usable) y el motivo va a stderr.
        private static string NombreDelGrupoBloques(PlcBlockUserGroup grupo)
        {
            PropertyInfo propiedad = grupo.GetType().GetProperty("Name");
            if (propiedad != null)
            {
                try
                {
                    return propiedad.GetValue(grupo, null) as string;
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: lectura de 'Name' del grupo " +
                        "de bloques fallo (" + exc.Message + ")");
                }
            }
            try
            {
                return ((IEngineeringObject)grupo).GetAttribute("Name") as string; // Core.cs:89
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetAttribute('Name') del grupo " +
                    "de bloques fallo (" + exc.Message + ")");
                return null;
            }
        }

        // Tablas de tags: PlcSoftware.TagTableGroup (P:...TagTableGroup,
        // Siemens.Engineering.Step7.xml:8456; PlcTagTableSystemGroup hereda de
        // PlcTagTableGroup, verificado por reflexión sobre el stub) ->
        // .TagTables (PlcTagTableComposition, :13791; P:...TagTables :14044)
        // + recursión en .Groups (PlcTagTableUserGroupComposition, :14164;
        // P:...Groups :14032). PlcTagTable.Name (P:...Name :13735) y
        // PlcTagTableUserGroup.Name (:14128). Mismo criterio que
        // BloquesConRutaDelPlc: raíz -> ruta "", cada grupo de usuario añade
        // su nombre (zc tablas.py:16-36: {"nombre", "ruta"}; _resolver.py:83-90
        // nombre_tabla y :163-172 ruta_de; ruta vacía en la raíz).
        protected static List<TablaConRuta> TablasConRutaDelPlc(PlcSoftware plcSoftware)
        {
            var resultado = new List<TablaConRuta>();
            AgregarTablasConRuta(plcSoftware.TagTableGroup, new List<string>(), resultado);
            return resultado;
        }

        private static void AgregarTablasConRuta(
            PlcTagTableGroup grupo, List<string> rutaPadre, List<TablaConRuta> destino)
        {
            foreach (PlcTagTable tabla in grupo.TagTables) // Step7.xml:14044
            {
                destino.Add(new TablaConRuta(tabla, string.Join("/", rutaPadre)));
            }
            foreach (PlcTagTableUserGroup subgrupo in grupo.Groups) // Step7.xml:14032
            {
                var ruta = new List<string>(rutaPadre);
                string nombre = NombreDelGrupoTags(subgrupo);
                if (nombre != null)
                {
                    ruta.Add(nombre);
                }
                AgregarTablasConRuta(subgrupo, ruta, destino);
            }
        }

        private static string NombreDelGrupoTags(PlcTagTableUserGroup grupo)
        {
            try
            {
                return grupo.Name; // Step7.xml:14128
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: lectura de 'Name' del grupo " +
                    "de tablas de tags fallo (" + exc.Message + ")");
                return null;
            }
        }

        // Tipos de usuario: PlcSoftware.TypeGroup (P:...TypeGroup,
        // Step7.xml:8468; PlcTypeSystemGroup hereda de PlcTypeGroup,
        // verificado por reflexión sobre el stub) -> .Types
        // (PlcTypeComposition, :19023; P:...Types :19316) + recursión en
        // .Groups (PlcTypeUserGroupComposition, :19508; P:...Groups :19304).
        // PlcType.Name (P:...Name :18862) y PlcTypeUserGroup.Name (:19472).
        // NO existe PlcUserDataType en la API V21 (ausente del XML doc y del
        // stub): los UDT son PlcType en TypeGroup.Types (los tipos de
        // sistema van por SystemTypeGroups, :19430, y no se recorren).
        // Mismo criterio que BloquesConRutaDelPlc: raíz -> ruta "".
        // (zc bloques.py:164-195 escanear_tipos_de_usuario y _resolver.py:143-145
        // tipos_de_datos_del_plc; DTO _dto :373-390 con tipo "UDT" y numero null.)
        protected static List<TipoConRuta> TiposConRutaDelPlc(PlcSoftware plcSoftware)
        {
            var resultado = new List<TipoConRuta>();
            AgregarTiposConRuta(plcSoftware.TypeGroup, new List<string>(), resultado);
            return resultado;
        }

        private static void AgregarTiposConRuta(
            PlcTypeGroup grupo, List<string> rutaPadre, List<TipoConRuta> destino)
        {
            foreach (PlcType tipo in grupo.Types) // Step7.xml:19316
            {
                destino.Add(new TipoConRuta(tipo, string.Join("/", rutaPadre)));
            }
            foreach (PlcTypeUserGroup subgrupo in grupo.Groups) // Step7.xml:19304
            {
                var ruta = new List<string>(rutaPadre);
                string nombre = NombreDelGrupoTipos(subgrupo);
                if (nombre != null)
                {
                    ruta.Add(nombre);
                }
                AgregarTiposConRuta(subgrupo, ruta, destino);
            }
        }

        private static string NombreDelGrupoTipos(PlcTypeUserGroup grupo)
        {
            try
            {
                return grupo.Name; // Step7.xml:19472
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: lectura de 'Name' del grupo " +
                    "de tipos fallo (" + exc.Message + ")");
                return null;
            }
        }

        protected static PlcBlock BuscarBloque(PlcSoftware plcSoftware, string nombre)
        {
            foreach (PlcBlock bloque in BloquesDelPlc(plcSoftware))
            {
                if (string.Equals(bloque.Name, nombre, StringComparison.Ordinal)) // Blocks.cs:71
                {
                    return bloque;
                }
            }
            return null;
        }

        // --- VCI (VersionControlInterface) y copias maestras ---
        // Firmas verificadas por sonda contra TIA V21 real (XML doc
        // Siemens.Engineering.Base.xml + reflexion) y citadas en
        // docs/NO_VERIFICADO.md:
        //   - El servicio NO se obtiene del portal (devuelve NULL): se
        //     obtiene del PROYECTO via IEngineeringServiceProvider.GetService<T>
        //     (M:Siemens.Engineering.IEngineeringServiceProvider.GetService``1).
        //     Project no declara GetService en el XML; se resuelve por el
        //     cast a IEngineeringServiceProvider (implementacion explicita).
        //   - VersionControlInterface.WorkspaceGroup (P:...WorkspaceGroup)
        //     -> WorkspaceSystemGroup : WorkspaceGroup, con .Workspaces
        //     (WorkspaceComposition) y .Groups (WorkspaceUserGroupComposition,
        //     cada WorkspaceUserGroup : WorkspaceGroup con .Workspaces).
        //   - Workspace: .Name/.RootPath (DirectoryInfo)/.WorkspaceLanguage
        //     (CultureInfo)/.GlobalLibraryPath (FileInfo)/.MappedObjects,
        //     .ConnectObject/.GetSupportedFileFormats (Base.xml).
        //   - MappedObject: .EngineeringObject/.Status
        //     (IndividualObjectCompareResult, .CompareState), .Synchronize,
        //     .Delete(), .GetStatus() (Base.xml).
        //   - GlobalLibraryComposition.Open(FileInfo, OpenMode) ->
        //     UserGlobalLibrary (Base.xml:80107); Retrieve(FileInfo,
        //     DirectoryInfo, OpenMode) para .zal21 (Base.xml:80122);
        //     UserGlobalLibrary.Close() (Base.xml:81193). Para una global
        //     que TIA ya tiene abierta: GetGlobalLibraryInfos()
        //     (Base.xml:80094) + IsOpen/Path (Base.xml:80279/80303) y
        //     Open(GlobalLibraryInfo) (Base.xml:80100) -> GlobalLibrary
        //     (SIN Close: solo lectura, no se cierra).
        //   - MasterCopyFolder: .MasterCopies/.Folders; MasterCopy: .Name/.Author.
        protected VersionControlInterface ServicioVci()
        {
            Project proyecto = ProyectoRequerido();
            VersionControlInterface servicio = null;
            try
            {
                // Cast a la interfaz: Project implementa
                // IEngineeringServiceProvider de forma explicita.
                servicio = ((IEngineeringServiceProvider)proyecto)
                    .GetService<VersionControlInterface>();
            }
            catch (Exception exc)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "no se pudo obtener VersionControlInterface del proyecto (" +
                    exc.Message + ")");
            }
            if (servicio == null)
            {
                throw new ErrorWorkerExcepcion(TiposError.ApiNoVerificada,
                    "el proyecto no expone VersionControlInterface");
            }
            return servicio;
        }

        protected static List<Workspace> TodosLosWorkspaces(
            VersionControlInterface servicio)
        {
            var resultado = new List<Workspace>();
            foreach (Workspace workspace in servicio.WorkspaceGroup.Workspaces)
            {
                resultado.Add(workspace);
            }
            foreach (WorkspaceUserGroup grupo in servicio.WorkspaceGroup.Groups)
            {
                foreach (Workspace workspace in grupo.Workspaces)
                {
                    resultado.Add(workspace);
                }
            }
            return resultado;
        }

        protected Workspace BuscarWorkspace(string nombre)
        {
            foreach (Workspace workspace in TodosLosWorkspaces(ServicioVci()))
            {
                if (string.Equals(workspace.Name, nombre, StringComparison.Ordinal))
                {
                    return workspace;
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "no existe el workspace '" + nombre + "'");
        }

        // Resuelve un objeto VCI (bloque, tabla de tags o UDT) en un PLC.
        // 'tipoObjeto' es "bloque" | "tabla" | "udt"; devuelve la instancia
        // IEngineeringObject del propio PLC (la que se pasa a
        // ConnectObject/ExportObject y contra la que se desambigua el
        // mapeo). No existe PlcUserDataType en V21: los UDT son PlcType.
        protected static IEngineeringObject ObjetoVci(
            PlcSoftware software, string tipoObjeto, string nombre, string plc)
        {
            switch (tipoObjeto)
            {
                case "bloque":
                    PlcBlock bloque = BuscarBloque(software, nombre);
                    if (bloque != null)
                    {
                        return bloque;
                    }
                    throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                        "no existe el bloque '" + nombre + "' en " + plc);
                case "tabla":
                    foreach (TablaConRuta entrada in TablasConRutaDelPlc(software))
                    {
                        if (string.Equals(entrada.Tabla.Name, nombre, StringComparison.Ordinal))
                        {
                            return entrada.Tabla;
                        }
                    }
                    throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                        "no existe la tabla de tags '" + nombre + "' en " + plc);
                case "udt":
                    foreach (TipoConRuta entrada in TiposConRutaDelPlc(software))
                    {
                        if (string.Equals(entrada.Tipo.Name, nombre, StringComparison.Ordinal))
                        {
                            return entrada.Tipo;
                        }
                    }
                    throw new ErrorWorkerExcepcion(TiposError.BloqueNoEncontrado,
                        "no existe el UDT '" + nombre + "' en " + plc);
                default:
                    throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                        "'tipo_objeto' debe ser 'bloque', 'tabla' o 'udt'");
            }
        }

        // Busca el mapeo de un objeto en un workspace. Verificado contra
        // TIA V21 real: TIA devuelve instancias proxy DISTINTAS para el
        // mismo objeto (ni EngineeringObject == objetivo ni
        // PlcSoftwareDe(candidato) == software valen por referencia:
        // ambos dan False aunque la cadena Parent llegue a un
        // PlcSoftware con el mismo Name). Se acepta coincidencia por
        // nombre + tipo CLR + NOMBRE del PlcSoftware padre (cadena
        // Parent hasta PlcSoftware), de modo que un homonimo en otro
        // PLC no se confunde con el del PLC pedido. Solo se usan
        // propiedades CLR declaradas (Name, Parent); nunca GetAttribute.
        protected static MappedObject BuscarMapeo(Workspace workspace,
            IEngineeringObject objetivo, PlcSoftware software,
            string nombre, string tipoObjeto)
        {
            foreach (MappedObject mapeo in workspace.MappedObjects)
            {
                IEngineeringObject candidato = mapeo.EngineeringObject;
                if (candidato == null)
                {
                    continue;
                }
                if (candidato == objetivo)
                {
                    return mapeo;
                }
                if (string.Equals(NombreClr(candidato), nombre, StringComparison.Ordinal) &&
                    TipoCoincide(candidato, tipoObjeto) &&
                    string.Equals(NombrePlcSoftwareDe(candidato), software.Name,
                        StringComparison.Ordinal))
                {
                    return mapeo;
                }
            }
            return null;
        }

        // Nombre del PlcSoftware al final de la cadena Parent (null si
        // no hay ninguno): la identidad del PLC se compara por Name,
        // porque los proxies de PlcSoftware no son referencialmente
        // iguales entre enumeraciones (verificado en V21 real).
        private static string NombrePlcSoftwareDe(IEngineeringObject objeto)
        {
            PlcSoftware software = PlcSoftwareDe(objeto);
            if (software == null)
            {
                return null;
            }
            try
            {
                return software.Name; // Software.cs:52
            }
            catch (Exception)
            {
                return null;
            }
        }

        protected MappedObject BuscarMapeoEnTodos(IEngineeringObject objetivo,
            PlcSoftware software, string nombre, string tipoObjeto,
            out Workspace workspace)
        {
            foreach (Workspace candidato in TodosLosWorkspaces(ServicioVci()))
            {
                MappedObject mapeo = BuscarMapeo(candidato, objetivo, software,
                    nombre, tipoObjeto);
                if (mapeo != null)
                {
                    workspace = candidato;
                    return mapeo;
                }
            }
            workspace = null;
            return null;
        }

        protected static bool TipoCoincide(IEngineeringObject objeto, string tipoObjeto)
        {
            switch (tipoObjeto)
            {
                case "bloque": return objeto is PlcBlock;
                case "tabla": return objeto is PlcTagTable;
                case "udt": return objeto is PlcType;
                default: return false;
            }
        }

        // Nombre por la propiedad CLR "Name" declarada en PlcBlock,
        // PlcTagTable y PlcType; null si el tipo no la declara.
        protected static string NombreClr(IEngineeringObject objeto)
        {
            PropertyInfo propiedad = objeto.GetType().GetProperty("Name");
            if (propiedad == null)
            {
                return null;
            }
            try
            {
                return propiedad.GetValue(objeto, null) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // Sube la cadena Parent (propiedad CLR declarada en los grupos y
        // en PlcSoftware) hasta el PlcSoftware; null si no hay ninguno.
        protected static PlcSoftware PlcSoftwareDe(IEngineeringObject objeto)
        {
            IEngineeringObject actual = objeto;
            for (int nivel = 0; actual != null && nivel < 16; nivel++)
            {
                if (actual is PlcSoftware software)
                {
                    return software;
                }
                PropertyInfo propiedad = actual.GetType().GetProperty("Parent");
                if (propiedad == null)
                {
                    return null;
                }
                try
                {
                    actual = propiedad.GetValue(actual, null) as IEngineeringObject;
                }
                catch (Exception)
                {
                    return null;
                }
            }
            return null;
        }

        // TEMPORAL (diagnostico): cadena Parent completa con tipo/nombre
        // por nivel y motivo de parada.
                protected static bool EstadoEs(MappedObject mapeo, CompareState esperado)
        {
            return mapeo != null && mapeo.Status != null &&
                mapeo.Status.CompareState == esperado;
        }

        // Ruta relativa del mapeo dentro del RootPath del workspace
        // ("" si el mapeo esta en la raiz).
        protected static string RutaRelativaDeMapeo(Workspace workspace, MappedObject mapeo)
        {
            if (workspace.RootPath == null || mapeo.DirectoryPath == null)
            {
                return string.Empty;
            }
            string raiz = workspace.RootPath.FullName.TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            string directorio = mapeo.DirectoryPath.FullName.TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            if (string.Equals(directorio, raiz, StringComparison.OrdinalIgnoreCase))
            {
                return string.Empty;
            }
            if (directorio.StartsWith(raiz + Path.DirectorySeparatorChar,
                    StringComparison.OrdinalIgnoreCase))
            {
                return directorio.Substring(raiz.Length + 1);
            }
            return string.Empty;
        }

        protected static string EstadoDeMapeo(MappedObject mapeo)
        {
            if (mapeo == null || mapeo.Status == null)
            {
                return "desconocido";
            }
            return mapeo.Status.CompareState.ToString();
        }

        // "proyecto" -> ProjectLibrary.MasterCopyFolder; "global:<ruta>"
        // -> abre la global con OpenMode.ReadOnly y devuelve su
        // MasterCopyFolder (la biblioteca abierta POR NOSOTROS queda en
        // 'abierta' y la carpeta temporal de un .zal21 en
        // 'carpetaTemporal', ambas para limpiarlas con CerrarGlobal +
        // BorrarCarpetaTemporal en finally; 'abierta' es null tambien
        // cuando TIA ya tenia la global abierta: esa instancia NO se
        // cierra ni se borra nada).
        protected MasterCopyFolder CarpetaDeBiblioteca(string biblioteca,
            out UserGlobalLibrary abierta, out string carpetaTemporal)
        {
            if (string.Equals(biblioteca, "proyecto", StringComparison.OrdinalIgnoreCase))
            {
                abierta = null;
                carpetaTemporal = null;
                return ProyectoRequerido().ProjectLibrary.MasterCopyFolder;
            }
            if (biblioteca != null && biblioteca.StartsWith("global:", StringComparison.Ordinal))
            {
                string ruta = biblioteca.Substring("global:".Length);
                bool yaAbierta;
                GlobalLibrary bibliotecaAbierta = AbrirGlobalLectura(
                    ruta, out carpetaTemporal, out yaAbierta);
                // Solo se cierra lo abierto por nosotros (UserGlobalLibrary);
                // la instancia ya abierta por TIA (GlobalLibrary) no se toca.
                abierta = yaAbierta ? null : (UserGlobalLibrary)bibliotecaAbierta;
                return bibliotecaAbierta.MasterCopyFolder;
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "'biblioteca' debe ser 'proyecto' o 'global:<ruta .al21 o .zal21>'");
        }

        // .al21 extraida -> GlobalLibraries.Open(FileInfo, OpenMode)
        // (Base.xml:80107). .zal21 (archivo comprimido/archivado,
        // LibraryArchivationMode.Compressed, Base.xml:80443; ver tambien
        // UserGlobalLibrary.Archive, Base.xml:81178) -> NO se abre con
        // Open (falla con "La ruta introducida ... no es valida"): se
        // recupera con GlobalLibraryComposition.Retrieve(FileInfo,
        // DirectoryInfo, OpenMode) (Base.xml:80122), que extrae la
        // biblioteca en 'carpetaTemporal' (%TEMP%\tia-worker-demo\
        // bibliotecas\<guid>, unica por operacion). 'carpetaTemporal' es
        // null para .al21; para .zal21 el llamante la borra en finally
        // tras CerrarGlobal. La 'ruta' devuelta por abrir_biblioteca es
        // la del ARCHIVO (.zal21), no la carpeta extraida.
        // Si TIA ya tiene la .al21 abierta, Open(FileInfo, ReadOnly)
        // falla con "Cannot change the open mode of an already open
        // global library.": se consulta GetGlobalLibraryInfos()
        // (Base.xml:80094) y, si hay una entrada IsOpen (Base.xml:80279)
        // con Path (FileInfo, Base.xml:80303) igual a la pedida, se usa
        // Open(GlobalLibraryInfo) (Base.xml:80100) -> GlobalLibrary, SOLO
        // para lectura (Name/Path/MasterCopyFolder) y SIN cerrar: la
        // devolucion marca 'yaAbierta'. Solo lo abierto por nosotros
        // (UserGlobalLibrary) se cierra con Close (Base.xml:81193).
        protected GlobalLibrary AbrirGlobalLectura(string ruta,
            out string carpetaTemporal, out bool yaAbierta)
        {
            carpetaTemporal = null;
            yaAbierta = false;
            TiaPortal portal = PortalRequerido();
            if (string.IsNullOrWhiteSpace(ruta))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "'ruta' debe ser una ruta no vacia a una biblioteca .al21 o .zal21");
            }
            if (!File.Exists(ruta))
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "no existe el fichero de biblioteca global: " + ruta);
            }
            if (string.Equals(Path.GetExtension(ruta), ".zal21",
                    StringComparison.OrdinalIgnoreCase))
            {
                return RecuperarGlobalComprimida(portal, ruta, out carpetaTemporal);
            }
            if (string.Equals(Path.GetExtension(ruta), ".al21",
                    StringComparison.OrdinalIgnoreCase))
            {
                GlobalLibraryInfo infoAbierta = InfoAbierta(portal, ruta);
                if (infoAbierta != null)
                {
                    try
                    {
                        // GlobalLibraryComposition.Open(GlobalLibraryInfo): Base.xml:80100
                        GlobalLibrary viva = portal.GlobalLibraries.Open(infoAbierta);
                        yaAbierta = true;
                        return viva;
                    }
                    catch (Exception exc)
                    {
                        throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                            "no se pudo usar la biblioteca global ya abierta '" +
                            ruta + "': " + exc.Message);
                    }
                }
                try
                {
                    // GlobalLibraryComposition.Open(FileInfo, OpenMode): Base.xml:80107
                    return portal.GlobalLibraries.Open(new FileInfo(ruta), OpenMode.ReadOnly);
                }
                catch (Exception exc)
                {
                    throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                        "no se pudo abrir la biblioteca global '" + ruta + "': " + exc.Message);
                }
            }
            throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                "'ruta' debe terminar en .al21 (extraida) o .zal21 (comprimida/archivada): " + ruta);
        }

        // Entrada de GetGlobalLibraryInfos (Base.xml:80094) con IsOpen
        // (Base.xml:80279) y Path (Base.xml:80303) igual a la pedida
        // (FileInfo.FullName normalizada, insensible a mayusculas); null
        // si no hay ninguna ya abierta con esa ruta. Si la consulta
        // falla, se registra en stderr y se sigue por Open(FileInfo):
        // el error de TIA saldra tipado como antes.
        private static GlobalLibraryInfo InfoAbierta(TiaPortal portal, string ruta)
        {
            string buscada;
            try
            {
                buscada = new FileInfo(ruta).FullName;
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: no se pudo normalizar la ruta '" +
                    ruta + "' (" + exc.Message + ")");
                return null;
            }
            try
            {
                foreach (GlobalLibraryInfo info in portal.GlobalLibraries.GetGlobalLibraryInfos())
                {
                    if (info != null && info.IsOpen && info.Path != null &&
                        string.Equals(info.Path.FullName, buscada,
                            StringComparison.OrdinalIgnoreCase))
                    {
                        return info;
                    }
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: GetGlobalLibraryInfos fallo (" +
                    exc.Message + "); se intenta Open(FileInfo) como antes");
            }
            return null;
        }

        // Retrieve sobre una carpeta unica y aun inexistente. Si TIA exige
        // el destino existente/vacio, se crea vacia y se reintenta UNA vez
        // (no se reutiliza ninguna carpeta). Si ambos intentos fallan, se
        // limpia la carpeta y se devuelve error_interno con el literal de
        // TIA de ambos intentos (p. ej. biblioteca WinCC Basic, no PLC).
        private static UserGlobalLibrary RecuperarGlobalComprimida(
            TiaPortal portal, string ruta, out string carpetaTemporal)
        {
            carpetaTemporal = Path.Combine(Path.GetTempPath(), "tia-worker-demo",
                "bibliotecas", Guid.NewGuid().ToString("N"));
            try
            {
                // GlobalLibraryComposition.Retrieve(FileInfo, DirectoryInfo,
                // OpenMode): Base.xml:80122
                return portal.GlobalLibraries.Retrieve(new FileInfo(ruta),
                    new DirectoryInfo(carpetaTemporal), OpenMode.ReadOnly);
            }
            catch (Exception primera)
            {
                try
                {
                    Directory.CreateDirectory(carpetaTemporal);
                    return portal.GlobalLibraries.Retrieve(new FileInfo(ruta),
                        new DirectoryInfo(carpetaTemporal), OpenMode.ReadOnly);
                }
                catch (Exception segunda)
                {
                    BorrarCarpetaTemporal(carpetaTemporal);
                    throw new ErrorWorkerExcepcion(TiposError.ErrorInterno,
                        "no se pudo recuperar la biblioteca global comprimida '" + ruta +
                        "' con GlobalLibraryComposition.Retrieve (Base.xml:80122): " +
                        segunda.Message + " (primer intento, destino inexistente: " +
                        primera.Message + "); comprueba que el .zal21 sea una " +
                        "biblioteca global valida para TIA V21");
                }
            }
        }

        // Borra SOLO carpetas bajo %TEMP%\tia-worker-demo\bibliotecas\
        // (comprueba la ruta antes de borrar). En finally no lanza: si el
        // borrado falla, el motivo va a stderr con la ruta exacta para
        // borrarla a mano; lanzar aqui enmascararia el error original.
        protected static void BorrarCarpetaTemporal(string carpeta)
        {
            if (string.IsNullOrEmpty(carpeta))
            {
                return;
            }
            string baseEsperada = Path.GetFullPath(Path.Combine(Path.GetTempPath(),
                "tia-worker-demo", "bibliotecas")) + Path.DirectorySeparatorChar;
            string completa;
            try
            {
                completa = Path.GetFullPath(carpeta);
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: no se pudo resolver la carpeta " +
                    "temporal '" + carpeta + "' para borrarla (" + exc.Message + ")");
                return;
            }
            if (!completa.StartsWith(baseEsperada, StringComparison.OrdinalIgnoreCase))
            {
                Console.Error.WriteLine("TIA worker: no se borra '" + completa +
                    "': no esta bajo " + baseEsperada);
                return;
            }
            if (!Directory.Exists(completa))
            {
                return;
            }
            try
            {
                Directory.Delete(completa, true);
                // Sin recursivo: solo borra si ya esta vacia (otras
                // operaciones concurrentes no se ven afectadas).
                string padre = Path.GetDirectoryName(completa);
                if (padre != null)
                {
                    try { Directory.Delete(padre); } catch (Exception) { }
                    string abuelo = Path.GetDirectoryName(padre);
                    if (abuelo != null)
                    {
                        try { Directory.Delete(abuelo); } catch (Exception) { }
                    }
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: no se pudo borrar la carpeta " +
                    "temporal '" + completa + "' (" + exc.Message + "); borrala a mano");
            }
        }

        protected static void CerrarGlobal(UserGlobalLibrary biblioteca)
        {
            if (biblioteca == null)
            {
                return;
            }
            try
            {
                biblioteca.Close();
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error al cerrar la biblioteca " +
                    "global '" + biblioteca.Name + "' (" + exc.Message + ")");
            }
        }

        // Tipo real de una copia maestra, sin adivinar: MasterCopy.
        // ContentDescriptions (MasterCopyContentDescriptionComposition,
        // Base.xml) -> MasterCopyContentDescription: .ContentName (string)
        // y .ContentType (System.Type; verificado por reflexion contra
        // TIA V21 real: SCADA_PROF -> "Siemens.Engineering.HW.DeviceImpl",
        // un dispositivo, no un bloque). .GetService<IEngineeringService>()
        // devuelve null y no sirve para el tipo.
        protected static List<Dictionary<string, object>> ContenidoDeCopia(
            MasterCopy copia)
        {
            var contenido = new List<Dictionary<string, object>>();
            try
            {
                foreach (MasterCopyContentDescription descripcion in
                    copia.ContentDescriptions)
                {
                    Type tipo = descripcion.ContentType;
                    contenido.Add(new Dictionary<string, object>
                    {
                        ["nombre"] = descripcion.ContentName,
                        ["tipo"] = tipo != null
                            ? (tipo.FullName ?? tipo.Name) : null,
                    });
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: ContentDescriptions de '" +
                    copia.Name + "' fallo (" + exc.Message + ")");
            }
            return contenido;
        }

        // Mapea un ContentType.FullName al destino que lo acepta.
        // null si no se reconoce: no se infiere el tipo.
        protected static string DestinoDeTipo(string tipoCompleto)
        {
            if (string.IsNullOrEmpty(tipoCompleto))
            {
                return null;
            }
            if (tipoCompleto.Contains("DeviceUserGroup"))
            {
                return "grupo_dispositivos";
            }
            if (tipoCompleto.Contains("DeviceItem"))
            {
                return "item_dispositivo";
            }
            if (tipoCompleto.Contains("Subnet"))
            {
                return "subred";
            }
            if (tipoCompleto.Contains("PlcTagTable"))
            {
                return "tabla_tags";
            }
            if (tipoCompleto.Contains("PlcUserConstant"))
            {
                return "constante";
            }
            if (tipoCompleto.Contains("PlcTag"))
            {
                return "tag";
            }
            if (tipoCompleto.Contains("PlcDocument"))
            {
                return "documento";
            }
            if (tipoCompleto.Contains("PlcExternalSource"))
            {
                return "fuente_externa";
            }
            if (tipoCompleto.Contains("PlcType") ||
                tipoCompleto.Contains("PlcStruct") ||
                tipoCompleto.Contains(".Types."))
            {
                return "udt";
            }
            if (tipoCompleto.Contains("PlcBlock") ||
                tipoCompleto.Contains("FunctionBlock") ||
                tipoCompleto.Contains("ProgramBlock") ||
                tipoCompleto.Contains("DataBlock") ||
                tipoCompleto.Contains("CodeBlock") ||
                tipoCompleto.Contains(".Blocks."))
            {
                return "bloque";
            }
            if (tipoCompleto.Contains("Device"))
            {
                return "dispositivo";
            }
            return null;
        }

        protected static string DescripcionDestino(string destino)
        {
            switch (destino)
            {
                case "bloque":
                    return "copias de bloque (PlcBlockComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "udt":
                    return "copias de tipo/UDT (PlcTypeComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "tabla_tags":
                    return "copias de tabla de tags (PlcTagTableComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "tag":
                    return "copias de tag (PlcTagComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "constante":
                    return "copias de constante de usuario (PlcUserConstantComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "documento":
                    return "copias de documento (PlcDocumentComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "fuente_externa":
                    return "copias de fuente externa (PlcExternalSourceComposition.CreateFrom(MasterCopy, MasterCopyMode))";
                case "dispositivo":
                    return "copias de dispositivo (DeviceComposition.CreateFrom(MasterCopy))";
                case "item_dispositivo":
                    return "copias de item de dispositivo (DeviceItemComposition.CreateFrom(MasterCopy))";
                case "grupo_dispositivos":
                    return "copias de grupo de dispositivos (DeviceUserGroupComposition.CreateFrom(MasterCopy))";
                case "subred":
                    return "copias de subred (SubnetComposition.CreateFrom(MasterCopy))";
                default:
                    return "copias para el destino '" + destino + "'";
            }
        }

        // Valida ANTES de CreateFrom: si el ContentType no encaja con el
        // destino, parametros_invalidos honesto (tipo real + que acepta el
        // destino), no la excepcion cruda "The copy cannot be created in
        // the target location" de Openness.
        protected static void ValidarTipoParaDestino(
            MasterCopy fuente, string destino)
        {
            List<Dictionary<string, object>> contenido =
                ContenidoDeCopia(fuente);
            if (contenido.Count == 0)
            {
                throw new ErrorWorkerExcepcion(TiposError.ParametrosInvalidos,
                    "la copia maestra '" + fuente.Name +
                    "' no expone ContentDescriptions; no se puede validar " +
                    "su tipo contra el destino '" + destino + "' (" +
                    DescripcionDestino(destino) + ")");
            }
            foreach (Dictionary<string, object> entrada in contenido)
            {
                string tipoReal = entrada["tipo"] as string;
                if (!string.Equals(DestinoDeTipo(tipoReal), destino,
                        StringComparison.Ordinal))
                {
                    string inferido = DestinoDeTipo(tipoReal);
                    throw new ErrorWorkerExcepcion(
                        TiposError.ParametrosInvalidos,
                        "la copia maestra '" + fuente.Name + "' es de tipo '" +
                        (tipoReal ?? "(desconocido)") +
                        "' (MasterCopyContentDescription.ContentType) y el " +
                        "destino '" + destino + "' solo acepta " +
                        DescripcionDestino(destino) +
                        (inferido != null
                            ? "; usa destino '" + inferido + "' para insertarla"
                            : "; tipo de copia no reconocido"));
                }
            }
        }

        protected static void RecolectarCopias(MasterCopyFolder carpeta,
            string rutaCarpeta, List<Dictionary<string, object>> destino)
        {
            foreach (MasterCopy copia in carpeta.MasterCopies)
            {
                List<Dictionary<string, object>> contenido =
                    ContenidoDeCopia(copia);
                destino.Add(new Dictionary<string, object>
                {
                    ["nombre"] = copia.Name,
                    ["autor"] = copia.Author,
                    ["carpeta"] = rutaCarpeta,
                    ["tipo"] = contenido.Count > 0
                        ? contenido[0]["tipo"] as string : null,
                    ["contenido"] = contenido,
                });
            }
            foreach (MasterCopyUserFolder subcarpeta in carpeta.Folders)
            {
                string ruta = rutaCarpeta.Length == 0
                    ? subcarpeta.Name
                    : rutaCarpeta + "/" + subcarpeta.Name;
                RecolectarCopias(subcarpeta, ruta, destino);
            }
        }

        protected static MasterCopy BuscarCopia(MasterCopyFolder carpeta, string nombre)
        {
            foreach (MasterCopy copia in carpeta.MasterCopies)
            {
                if (string.Equals(copia.Name, nombre, StringComparison.Ordinal))
                {
                    return copia;
                }
            }
            foreach (MasterCopyUserFolder subcarpeta in carpeta.Folders)
            {
                MasterCopy encontrada = BuscarCopia(subcarpeta, nombre);
                if (encontrada != null)
                {
                    return encontrada;
                }
            }
            return null;
        }

        protected static int ContarCopias(MasterCopyFolder carpeta)
        {
            int total = 0;
            foreach (MasterCopy copia in carpeta.MasterCopies)
            {
                total++;
            }
            foreach (MasterCopyUserFolder subcarpeta in carpeta.Folders)
            {
                total += ContarCopias(subcarpeta);
            }
            return total;
        }
    }

    // Bloque con su ruta de grupos bajo el PLC ("" si esta en la raiz).
    public sealed class BloqueConRuta
    {
        public PlcBlock Bloque { get; }

        public string Ruta { get; }

        public BloqueConRuta(PlcBlock bloque, string ruta)
        {
            Bloque = bloque;
            Ruta = ruta;
        }
    }

    // Tabla de tags con su ruta de grupos bajo el PLC ("" si esta en la raiz).
    public sealed class TablaConRuta
    {
        public PlcTagTable Tabla { get; }

        public string Ruta { get; }

        public TablaConRuta(PlcTagTable tabla, string ruta)
        {
            Tabla = tabla;
            Ruta = ruta;
        }
    }

    // Tipo de usuario (UDT) con su ruta de grupos bajo el PLC ("" en la raiz).
    public sealed class TipoConRuta
    {
        public PlcType Tipo { get; }

        public string Ruta { get; }

        public TipoConRuta(PlcType tipo, string ruta)
        {
            Tipo = tipo;
            Ruta = ruta;
        }
    }

    // PLC hallado con su posición en los grupos de dispositivos de hardware
    // (ver PlcsDelProyecto en OperacionBase para las citas de los stubs).
    public sealed class PlcEncontrado
    {
        public PlcSoftware Software { get; }

        // Grupo padre directo; null si el PLC no está bajo ningún grupo.
        public string Grupo { get; }

        // Nombres de los grupos desde la raíz hasta el grupo padre directo;
        // lista vacía si no hay grupo.
        public List<string> Ruta { get; }

        public PlcEncontrado(PlcSoftware software, string grupo, List<string> ruta)
        {
            Software = software;
            Grupo = grupo;
            Ruta = ruta;
        }
    }
}