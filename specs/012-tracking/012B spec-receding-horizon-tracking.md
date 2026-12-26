# SPEC-012B — RecedingHorizonTracking (MPC clásico)

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-receding-horizon-tracking.md | Prerrequisito: 012A superada

## 1. Objetivo

Implementar el primer modo de seguimiento de la nueva arquitectura (RecedingHorizonTracking), equivalente al MPC clásico ya validado en 011A/011B. BackTestTracking y ControladorMPCTracking actuarán por composición con la policy. El objetivo es probar la nueva infraestructura contra una referencia real, no cambiar matemática ni mejorar resultados.

Leer AGENTS.md, 012A, 011A/B, contratos reales y tests. Revisar estado de Git y presentar plan de implementación antes de editar; esperar aprobación. Invariante: BackTest y ControladorMPC originales y sus archivos se mantienen intactos. No modificar solver, estrategias, trayectorias, Market, predictor, backtest robusto, pruebas de referencia ni cambiar su comportamiento. Si se requiere un cambio protegido, detenerse y solicitar decisión.

## 2. Contrato funcional

R-01. En cada i válido, valorar Market, crear una nueva optimización desde el estado real con predictor, Ta/Tf y posiciones abiertas y BN acumulado; ejecutar exclusivamente decisiones k=0. El plan anterior no gobierna operaciones de k>0. Independientemente de acierto/fallo, la decisión es reoptimizar. Un ciclo y plan nuevo por instante, sin forzar cierre final.

R-02. El controlador conserva continuidad y causalidad, reproduce el histórico efectivo, precio de decisión, spread, escala, volumen, orden de llamadas y política normal del original. La estrategia decide objetivo/restricciones; los generadores deciden perfiles y None sigue siendo ausencia. No introducir variables económicas nuevas. Los errores en la arquitectura nueva siguen 012A: detección explícita, escenario invalidado, sin solución vieja. La comparación de equivalencia se aplica a ejecuciones válidas; si el original trata un error de otra forma, documentar la diferencia intencional en lugar de modificarlo.

R-03. RecedingHorizonTracking depende solo del contrato de TrackingPolicy; sin llamadas directas a solver/Market. No usar ámbito de ProfitTarget en este modo. Registrar i, C, plan, k=0, acierto/fallo previo cuando esté disponible como diagnóstico, decisiones y Market pre/post. La clasificación de la rama anterior no decide si se optimiza ni impone una política nueva de precios al referente clásico.

## 3. Comparación de regresión

R-04. Ejecutar ambos sistemas reales, de forma aislada y con idéntica configuración. Reutilizar la campaña 011B: M=3, N=5, BID inicial 1.25000, R=0.00100, spread=0.00012, histórico efectivo y mismo límite/rejilla de lotes, backend, estrategia y generadores aprobados. Ocho escenarios: caminos reales SS, SB, BS, BB con predictor fijo SUBE×5 y BAJA×5. Recuperar parámetros exactos de la configuración aprobada del primer informe (el informe mostró objetivo SUMA, no imponer SUMA_PONDERADA) y confirmar con el propietario.

No usar el informe antiguo como único oráculo: ejecutar nuevamente el BackTest y ControladorMPC originales con la versión local y guardar la evidencia en memoria. Comparar por i: precio, histórico/camino, trayectoria efectiva, posiciones previas/tickets equivalentes, BN, problema, estado y objetivo, órdenes k=0, posiciones y magnitudes antes/después. No comparar identificadores artificiales absolutos entre instancias si representan el mismo estado.

Conservar tolerancias de 011A. Si hay múltiples óptimos con decisiones distintas, reproducir y justificar mediante evidencia de factibilidad y objetivo; diferencias posteriores de Market pueden seguir de ello, pero no se declaran equivalentes automáticamente. Usar un caso controlado con decisiones determinadas o pedir decisión para desempate, sin alterar modelo original. No aceptar una divergencia como regresión superada sin explicación y aprobación.

R-05. Oráculo del primer informe cuando se reproduce su configuración y solución: compra/venta inicial 0.01 y ninguna operación adicional; equity inicial -0.12; doble acierto final +1.88, acierto/fallo o fallo/acierto -0.12, doble fallo -2.12. BN=0. Es una referencia observada, no una restricción que se deba imponer al solver.

## 4. Tests

Crear tests/tracking/test_receding_horizon_tracking.py o ubicación equivalente.

| ID | Evidencia |
|---|---|
| R-T01 | Policy solicita plan nuevo en cada i, sin ejecutar nodos anteriores |
| R-T02 | Tres instantes: tres llamadas a predictor/solver, tres aplicaciones k=0, IDs separados |
| R-T03 | Posiciones y BN reales pasan al siguiente plan; aperturas/cierres parciales y totales mediante fixtures de contrato |
| R-T04 | Comparación de los 8 escenarios reales contra la referencia, 24 ciclos por sistema |
| R-T05 | Ausencia de futuro y continuidad, caso repetido desde estado limpio |
| R-T06 | Infeasibilidad/errores inyectados: se detectan sin plan reutilizado |
| R-T07 | Regresiones originales y comprobación git diff de archivos protegidos |

## 5. Aceptación

La policy está disponible, utiliza el nuevo controlador y nuevo BackTest y no altera contratos originales; se conocen comandos, configuración, resultados y divergencias de cada escenario. No pasar a 012C si quedan desviaciones críticas sin resolver. No generar aún Word ni crear skill; 012E se encarga del informe. Entregar resultado de tests y limitaciones, sin declarar resultados no ejecutados. No commit/push.
