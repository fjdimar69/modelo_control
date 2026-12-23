# SPEC-006E — Estrategia 01: restricción de equity de acierto respecto al de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-21 |
| Ubicación | specs/006-differences-strategies/spec-estrategia-01-restriccion-equity-acierto-fallo.md |
| Dependencias | AGENTS.md; SPEC-006A, SPEC-006B; documentación vigente de la estrategia y los modelos |
| Alcance | Modificar la estrategia existente, verificar y documentar su contrato matemático |
| Estado | Pendiente de auditoría, plan y aprobación de implementación |

## 1. Objetivo

Modificar la clase existente de maximización de equity de acierto con trayectoria de fallo (EstrategiaMaximizarEquityConTrayectoriaFallo; confirmar nombre y ubicación reales). El propietario requiere que el equity de acierto no sea inferior al equity de fallo desde el instante k=2 hasta el final del horizonte. En k=1 se permite EQ de acierto negativo y no se impone relación entre el equity de acierto y el equity de fallo.

Esta spec modifica expresamente la decisión anterior de SPEC-006B que excluía una relación EQa>=EQf. El resto de su contrato permanece vigente. No crear una estrategia nueva, ni incorporar un modo adicional, ni cambiar el comportamiento de otras estrategias.

## 2. Contrato matemático

Notación: EQa(k) es el equity de acierto (denominado EQ en la petición del propietario); EQf(k) es el equity de fallo; Tf(k) es el valor de trayectoria_fallo; N es el horizonte.

Conservar la restricción existente:

    EQf(k) >= Tf(k)     para k=1,...,N

Añadir exclusivamente:

    EQa(k) >= EQf(k)    para k=2,...,N

La nueva relación es entre dos magnitudes de la solución correspondientes al mismo instante, no entre EQa y Tf, no entre instantes consecutivos, ni entre EQa y una trayectoria de acierto.

En k=1 NO añadir ni EQa(1)>=EQf(1) ni EQa(1)>=0 ni ninguna otra restricción de signo u orden entre ambos equities. Se mantiene la restricción de fallo EQf(1)>=Tf(1). El signo de EQa(1) y su relación numérica con EQf(1) derivan de las restricciones restantes y la optimización; no se exige que necesariamente resulte negativo o inferior a EQf(1).

Para N=5, las nuevas restricciones son exactamente:

    EQa(2) >= EQf(2)
    EQa(3) >= EQf(3)
    EQa(4) >= EQf(4)
    EQa(5) >= EQf(5)

No añadir restricción en la raíz k=0. Si N<2 no se añade ninguna (rango vacío); no codificar N=5 dentro de la implementación de la estrategia. Las nuevas pruebas específicas de esta spec usarán N=5.

No añadir restricciones de monotonicidad de EQa ni EQf, positividad estricta, incremento mínimo o cierre forzoso. Si Tf(k)>=0, las desigualdades conjuntas implican EQa(k)>=EQf(k)>=Tf(k)>=0 para k>=2; la igualdad a cero sigue permitida. No afirmar que esto proporciona positividad estricta cuando Tf es cero.

## 3. Invariantes y compatibilidad

- Preservar el enum y las tres funciones objetivo existentes (FINAL, SUMA, SUMA_PONDERADA), sus pesos, escala y firmas. Las nuevas restricciones se aplican a los tres modos; los experimentos posteriores usarán SUMA_PONDERADA exclusivamente.
- Conservar el contrato actual de trayectoria_fallo (incluida la restricción en k=1), trayectoria_acierto sin uso, validación de None y de longitud/datos. No convertir None a cero ni confundir una trayectoria no utilizada con una inexistente. No modificar validaciones globales ni el comportamiento ante ausencia de Tf sin nueva aprobación.
- Aplicar igual formulación específica con o sin posiciones anteriores. No modificar contabilidad, lotes, límites, precios, BN, PL, cierres o restricciones base.
- Utilizar variables/expresiones reales de EQa y EQf del contexto de la estrategia, verificando el mapping de la posición de lista/índice al instante matemático. La relación debe contener las dos variables correspondientes a la misma k y el operador correcto.
- No modificar DifferencesSolver, FullDifferencesSolver, MultiDifferencesSolver ni otras estrategias para introducir la restricción; la clase existente debe continuar siendo compatible con sus consumidores ya soportados. Si falta una variable necesaria o un contrato impide el cambio, detenerse y presentar el problema antes de editar el modelo.

## 4. Auditoría y ejecución SDD

Leer AGENTS.md, SPEC-006B, docs vigentes, implementación de la estrategia, las interfaces reales de SolverEstrategia y los tests existentes. Verificar raíz y estado Git. Identificar con referencias a archivos y líneas dónde se crean restricciones y objetivos y cómo se indexan los equities.

Presentar plan acotado: ecuaciones antes/después, archivos, compatibilidad, pruebas y tolerancias. Esperar aprobación explícita antes de editar. Después de aprobar: modificar de forma mínima la estrategia existente, actualizar sus docstrings y documentación técnica, añadir las pruebas necesarias, ejecutarlas y revisar diff. Si los tests anteriores asumían explícitamente la ausencia de EQa>=EQf en k>=2, actualizar únicamente esas expectativas con trazabilidad a esta spec, sin silenciar otros fallos.

## 5. Pruebas de corrección y regresión

Las pruebas específicas nuevas son de horizonte cinco. No son el experimento de selección de trayectorias ni generan informes gráficos.

- Comprobar la formulación: cuatro restricciones nuevas (k=2,3,4,5), con variables y sentidos correctos; ninguna de este tipo en k=0 o k=1. Comprobar las cinco restricciones de Tf preexistentes.
- Usar instancia determinista u oráculo de formulación que demuestre que una solución con EQa(1)<EQf(1) y/o EQa(1)<0 no es rechazada por la nueva regla. No forzar que todas las soluciones reales tengan tal propiedad. Si no se encuentra instancia real factible, verificar la ausencia de dicha restricción estructuralmente y documentar la limitación.
- Demostrar que una asignación que viola EQa(k)>=EQf(k) en cualquiera de k=2..5 queda excluida, incluidos los extremos 2 y 5. Verificar igualdad permitida. No exigir desigualdad estricta.
- Resolver casos pequeños N=5 con y sin operaciones anteriores; validar todas las relaciones reales de equity y los suelos con tolerancias acordadas. Comprobar estados de resolución y reportar casos infactibles o indeterminados en lugar de simular soluciones.
- Verificar los tres modos del enum y recalcular la función objetivo, preservando sus coeficientes. Utilizar el contrato de equivalencia de los dos modelos si las pruebas existentes lo exigen; no convertir esto en una nueva batería de experimentación FullDifferencesSolver.
- Revisar y ejecutar los tests de regresión aplicables de la estrategia y de los modelos consumidores, conservando el alcance de las pruebas preexistentes. Si una expectativa cambia por la nueva región factible, explicar y verificar la causa.
- Verificar que cambiar o no proporcionar trayectoria_acierto no modifica la formulación de esta estrategia. Conservar el comportamiento ante Tf None.

## 6. Datos de referencia para experimentos posteriores (fuera de alcance de ejecución)

El propietario ha confirmado que todas las nuevas pruebas experimentales tendrán N=5 y utilizarán estas cuatro trayectorias, escritas con punto decimal y cinco valores exactos:

| ID de referencia | Tf(1) | Tf(2) | Tf(3) | Tf(4) | Tf(5) |
|---|---:|---:|---:|---:|---:|
| T01 | -2.0 | 0.0 | 1.0 | 2.0 | 3.0 |
| T02 | -2.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| T03 | -1.64 | 0.0 | 0.0 | 0.0 | 0.0 |
| T04 | -1.64 | 0.0 | 1.0 | 2.0 | 3.0 |

Son datos de referencia para el siguiente trabajo; se pueden reutilizar en pruebas de corrección aisladas con N=5 si son pertinentes. No añadirlos al catálogo anterior, no asumir que sean todos factibles, no lanzar la batería de experimentación ni generar Word en esta spec. La simplificación de los informes y la ejecución experimental se tratarán por separado.

## 7. Aceptación

| ID | Requisito verificable |
|---|---|
| E1R-01 | La estrategia existente incorpora EQa(k)>=EQf(k) exactamente para k=2..N. |
| E1R-02 | No se añade comparación ni restricción de signo a EQa(1); se conserva EQf(1)>=Tf(1). |
| E1R-03 | Se conserva el resto de la formulación, modos, objetivos, validaciones y contrato de trayectorias. |
| E1R-04 | Las pruebas nuevas de N=5 verifican los cuatro nodos, ambos estados iniciales, igualdad, casos de violación y ausencia de la restricción en k=1. |
| E1R-05 | Compatibilidad y regresiones verificadas; no se alteran otras estrategias ni los modelos base. |
| E1R-06 | Documentación de la estrategia actualizada con fórmulas, índices, ejemplo de N=5, cambio de contrato respecto a SPEC-006B y resultados reales de tests ejecutados. |

No modificar ForexDrawing, scripts de experimentos, informes anteriores, parámetros de control, predictor o BackTest. No ejecutar el backtest ni iniciar su diseño. No instalar nuevas dependencias, hacer commit ni push. La tarea concluye con el cambio de estrategia comprobado y documentado, o con bloqueo explícito; no se selecciona una trayectoria ni se afirma rentabilidad.
