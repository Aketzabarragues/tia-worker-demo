// Helpers compartidos por las operaciones (rutas de PLCs/bloques, guards de
// conexión y transacción). El estado compartido (ContextoTia) vive en
// Operaciones/ContextoTia.cs, fichero propio por el límite de carga de
// Openness (ver la cabecera de ese fichero).
using System;
using System.Collections.Generic;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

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