"""Capa espejo de zc_suite.tia_ops sobre el worker (Fase 2).

Mismas funciones publicas, nombres y firmas que zc_suite.tia_ops, con el
cliente del worker en lugar del parametro `portal`. Migrar = cambiar un
import. Ver docs/PARIDAD.md.
"""
from demo_app.tia_ops_worker.errores import (
    CanceladoError,
    FueraDelHiloError,
    OcupadoError,
    OperacionError,
    SinPortalError,
    SinProyectoError,
    TIAError,
    TransaccionError,
    ZCError,
    texto_error,
)
from demo_app.tia_ops_worker.funciones import (
    AVISO_TIA_CERRADO,
    TRADUCCIONES_SDK,
    abrir_proyecto,
    aplicar_cambios,
    cambiar_propiedad,
    cambiar_valor,
    cancelar,
    compilar_bloques,
    compilar_plc,
    escanear_bloques,
    escanear_tablas_tags,
    escanear_tipos_de_usuario,
    exportar_bloques,
    exportar_tablas,
    importar_bloques,
    importar_tablas,
    info_proyecto,
    leer_bloques,
    leer_constantes,
    listar_plcs,
    mensaje_operador,
    renombrar,
)
from demo_app.tia_ops_worker.transaccion import transaccion
from demo_app.tia_ops_worker.validaciones import validar_nombre, validar_numero

__all__ = [
    "AVISO_TIA_CERRADO", "TRADUCCIONES_SDK",
    "ZCError", "OperacionError", "TIAError", "OcupadoError", "SinPortalError",
    "SinProyectoError", "CanceladoError", "TransaccionError", "FueraDelHiloError",
    "texto_error", "mensaje_operador",
    "abrir_proyecto", "listar_plcs", "info_proyecto",
    "escanear_tablas_tags", "escanear_bloques", "leer_bloques",
    "escanear_tipos_de_usuario", "validar_numero", "validar_nombre",
    "cambiar_propiedad", "aplicar_cambios", "cancelar",
    "leer_constantes", "cambiar_valor", "renombrar",
    "compilar_plc", "compilar_bloques",
    "exportar_bloques", "exportar_tablas",
    "importar_bloques", "importar_tablas",
    "transaccion",
]
