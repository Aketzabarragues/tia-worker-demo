// Estado del worker ENTRE mensajes y helpers compartidos por las operaciones.
//
// La transacción vive aquí (ExclusiveAccess + Transaction) hasta confirmar,
// revertir, o el rollback de fin de stdin / muerte del proceso padre.
// Rollback canónico: Dispose SIN CommitOnDispose (informe sección 3,
// SKILL.md:230-234); CommitOnDispose es obligatorio para persistir
// (SKILL.md:228-230). `.Commit()` directo NO EXISTE en las referencias.
using System;
using System.Collections.Generic;
using Siemens.Engineering;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;

namespace TiaWorker.Operaciones
{
    public sealed class ContextoTia
    {
        public bool PermitirEscritura { get; set; }
        public bool PermitirCrear { get; set; }
        public TiaPortal Portal { get; set; }
        public Project Proyecto { get; set; }
        public string RutaProyecto { get; set; }
        public ExclusiveAccess Acceso { get; set; }
        public Transaction Transaccion { get; set; }
        public string TextoTransaccion { get; set; }

        // Libera transacción y acceso SIN confirmar (= rollback). Idempotente:
        // lo llaman revertir, el fin de stdin y ProcessExit.
        public void LiberarTodo(string motivo)
        {
            Transaction transaccion = Transaccion;
            ExclusiveAccess acceso = Acceso;
            Transaccion = null;
            Acceso = null;
            TextoTransaccion = null;
            try
            {
                if (transaccion != null)
                {
                    transaccion.Dispose(); // Transaction.Dispose: Core.cs:273
                    Console.Error.WriteLine("TIA worker: transacción liberada sin confirmar (" +
                        motivo + ") = rollback");
                }
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error al liberar la transacción (" +
                    exc.Message + ")");
            }
            finally
            {
                try
                {
                    acceso?.Dispose(); // ExclusiveAccess.Dispose: Core.cs:57
                }
                catch (Exception exc)
                {
                    Console.Error.WriteLine("TIA worker: error al liberar el acceso exclusivo (" +
                        exc.Message + ")");
                }
            }
        }

        // Libera el portal Openness: TiaPortal es IDisposable (Core.cs:229;
        // Dispose en Core.cs:241). LO LLAMAN fin de stdin, ProcessExit,
        // CancelKeyPress y conectar; NO lo llaman confirmar/revertir (la
        // sesión sigue viva tras confirmar).
        public void LiberarPortal()
        {
            TiaPortal portal = Portal;
            Portal = null;
            Proyecto = null;
            RutaProyecto = null;
            if (portal == null)
            {
                return;
            }
            try
            {
                portal.Dispose(); // Core.cs:241
                Console.Error.WriteLine("TIA worker: portal liberado");
            }
            catch (Exception exc)
            {
                Console.Error.WriteLine("TIA worker: error al liberar el portal (" +
                    exc.Message + ")");
            }
        }
    }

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