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

        // Project.Devices (DeviceComposition : IEnumerable<Device>, Core.cs:197 y
        // Hardware.cs:55-58) → Device.DeviceItems (HardwareObject.DeviceItems,
        // Hardware.cs:116) → DeviceItem.GetService<SoftwareContainer>()?.Software
        // as PlcSoftware. Uso real idéntico: probes/plc-graph-create/Program.cs:
        // 251-257 y probes/plc-native-write-behavior/Program.cs:412-419.
        // SoftwareContainer es IEngineeringService (Hardware.cs:294) y su
        // .Software es HW.Software (Hardware.cs:296); PlcSoftware hereda de
        // HW.Software (Software.cs:45) y expone Name (Software.cs:52).
        // LIMITACIÓN: solo se recorren los Devices del proyecto. Los probes
        // también recorren DeviceGroups y UngroupedDevicesGroup; UNGROUPED no
        // existe en los stubs y los PLCs bajo grupos pueden no aparecer:
        // docs/NO_VERIFICADO.md.
        protected List<PlcSoftware> PlcsDelProyecto()
        {
            var softwares = new List<PlcSoftware>();
            foreach (Device dispositivo in ProyectoRequerido().Devices) // Core.cs:197
            {
                AgregarPlcs(dispositivo.DeviceItems, softwares); // Hardware.cs:116
            }
            return softwares;
        }

        private static void AgregarPlcs(DeviceItemComposition items, List<PlcSoftware> destino)
        {
            // DeviceItemComposition : IEnumerable<DeviceItem> (Hardware.cs:92)
            foreach (DeviceItem item in items)
            {
                // GetService<T> de HardwareObject (Hardware.cs:119); patrón del
                // probe plc-graph-create/Program.cs:253
                if (item.GetService<SoftwareContainer>()?.Software is PlcSoftware software)
                {
                    destino.Add(software);
                }
                // Recursión en items anidados, igual que el probe (línea 255)
                AgregarPlcs(item.DeviceItems, destino);
            }
        }

        protected PlcSoftware PlcRequerido(string nombre)
        {
            foreach (PlcSoftware software in PlcsDelProyecto())
            {
                if (string.Equals(software.Name, nombre, StringComparison.Ordinal)) // Software.cs:52
                {
                    return software;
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
}