# Resultados de las pruebas en Windows

Plantilla EN BLANCO. Rellenar ejecutando `docs/PRUEBAS_WINDOWS.md` en una
máquina Windows con TIA Portal V21 y un proyecto de prueba copiado.
Fecha de ejecución: ________ · Máquina/TIA: ______________________________

## Compilación y resolvedores

| Variante | Compila | `ping` ok | `portales` lista procesos | Siemens.Engineering.Base carga | Notas |
|---|---|---|---|---|---|
| `--resolver=propio` | | | | | |
| `--resolver=siemens` | | | | | |

## Diálogos de acceso

| Momento | ¿Apareció diálogo Openness? (sí/no) | Texto literal |
|---|---|---|
| Arranque del worker | | |
| `conectar` | | |
| Lecturas (listar/exportar) | | |
| Transacción (confirmar) | | |
| **Total diálogos en la sesión** | | |

## Tiempos

| Medición | Tiempo | Notas |
|---|---|---|
| Arranque del worker (primer `ping`, TIA cerrado) | | |
| Arranque del worker (primer `ping`, TIA abierto) | | |
| `conectar` | | |
| `listar_plcs` | | |
| `listar_bloques` | | |
| `exportar_bloque` | | |

## Timeout

| Prueba | Resultado (tipo de error) | Worker relanzado (pid nuevo) |
|---|---|---|
| Dormir más que el límite | | |

## Transacciones

| Escenario | ¿El cambio persistió en TIA? | Mensaje literal | Notas |
|---|---|---|---|
| Confirmar | | | |
| Revertir | | | |
| Matar Python a mitad | | | |

## cambiar_propiedad

| Propiedad probada | Valor | Resultado (ok / fallo_silencioso / otro) | Mensaje literal |
|---|---|---|---|
| (escribible, p. ej. comentario) | | | |
| (solo lectura, p. ej. numero) | | | |

Propiedades escribibles detectadas: ______________________________

## Coexistencia

| Prueba (scripts/coexistencia.py) | Resultado | Diálogos | Notas |
|---|---|---|---|
| Lecturas simultáneas | | | |
| Escritura simultánea | | | |

## Empaquetado

| Paso | Resultado | Notas |
|---|---|---|
| build_windows.ps1 | | |
| demo.exe arranca (fake) | | |
| demo.exe arranca (worker real) | | |
| Funciona sin Python instalado | | |

## Tamaños

| Carpeta | Tamaño | DLLs Siemens dentro (debe ser 0) |
|---|---|---|
| `dist\demo` | | |
| `worker\bin\Release` | | |

## Errores

| Escenario | Error devuelto (tipo + mensaje literal) | ¿Cliente se colgó? |
|---|---|---|
| TIA cerrado (`conectar`) | | |
| Proyecto de otra versión | | |
| Escritura sin `--permitir-escritura` | | |

## Contrato (C1..C15 contra el worker real)

| Caso | Ok | Desviación respecto a PROTOCOLO.md |
|---|---|---|
| C1 | | |
| C2 | | |
| C3 | | |
| C4 | | |
| C5 | | |
| C6 | | |
| C7 | | |
| C8 | | |
| C9 | | |
| C10 | | |
| C11 | | |
| C12 | | |
| C13 | | |
| C14 | | |
| C15 | | |