# SPEC-012G — Documentación de los modos de seguimiento

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-tracking-documentation.md | Prerrequisito: 012A–012F

## 1. Objetivo

Crear docs/tracking.md en español, como referencia única de las políticas de seguimiento de la nueva arquitectura nominal. Documentar patrón Strategy, contratos, estados y algoritmos reales de RecedingHorizonTracking, SuccessPathTracking y ProfitTargetTracking, cómo implementar futuras políticas y qué pruebas los validan. Enlazar docs/backtest_tracking.md en lugar de duplicar la descripción general del controlador.

Es una spec de documentación exclusivamente: no modificar BackTest, ControladorMPC originales, nuevas clases, estrategias LP, generadores, solver, Market ni tests. No ejecutar nuevas pruebas o experimentos; utilizar evidencia existente. No crear skill ni informe de resultados independiente.

## 2. Auditoría

Leer AGENTS.md, 012A–F, código y tests reales, documentación y resultados de pruebas de la versión local. Revisar git status/commit y presentar plan de documentación antes de editar. Distinguir clases propuestas vs implementadas, comportamiento realmente observado vs esperado. Si hay discrepancias de contrato, identificarlas y solicitar decisión en vez de escribir documentación falsa.

## 3. Contenido obligatorio

1. Propósito y separación: TrackingPolicy decide cuándo ejecutar/continuar/reoptimizar/liquidar mientras el controlador ejecuta; SolverEstrategia define objetivo y restricciones, predictor estima precios, generador define trayectorias, Market conserva estado real. Diagrama de clases con rutas reales, indicando base abstracta y las tres derivadas.
2. Contratos reales de TrackingPolicy, TrackingContext, CycleState, OptimizationPlanState, TrackingDecision (o equivalentes): métodos públicos, estados, tipo de datos, unidades, eventos, motivos, transiciones e invariantes. Ciclo/plan/i/k; referencia EQ(0) antes de k=0, no confundir con equity de inicio de un plan posterior; identidad de posición y responsabilidades.
3. RecedingHorizonTracking: una predicción/optimización por i, k=0 únicamente, ciclo/plan nuevo, relación con legacy, no restricción de umbral. Mostrar pseudocódigo y un caso i=0,1,2. Documentar comparación 012B, configuración y divergencias/evidencia de óptimos alternativos.
4. SuccessPathTracking: ejecución k=0 inicial y de Pka solo en aciertos intermedios; reoptimización en fallo sin ejecutar Pkf; regla terminal efectivamente ratificada (012C), mismo i, posiciones y BN reales conservados. Mostrar diagramas de camino con fallo y final de horizonte y ejemplos de i/k/plan. No confundir acciones de modelo y reales.
5. ProfitTargetTracking: U>0, unidades, EQ_ref real antes de k=0 del comienzo del ciclo; condición EQ_real_antes(i)-EQ_ref>=U exclusivamente en aciertos, incluida igualdad. Umbral prioritario en último acierto. Acierto intermedio debajo: ejecutar Pka; fallo cualquier k incluso por encima: reoptimizar con posiciones abiertas sin Pkf; último acierto debajo: no ejecutar PNa, reoptimizar; en ambos casos mantener C y referencia. Al alcanzar U en acierto: liquidar antes de ejecutar nodo, conservar BN, iniciar C/plan nuevo en mismo i y medir nueva referencia antes de nuevo k=0. No repetir umbral en k=0. Si termina backtest sin alcanzar U, ciclo inconcluso. Incluir tabla exhaustiva de transiciones, diagrama de estados y ejemplo ilustrativo con fallo, varios planes y cierre al umbral, distinguiendo datos reales de ejemplo didáctico.
6. Matriz comparativa de MODOS (no de solvers LP): quién optimiza, cuándo se ejecutan nodos, cuándo cambia el ciclo, referencia y efecto sobre posiciones/BN. No evaluar rentabilidad ni declarar que un modo es superior sin evidencia.
7. Política de error: coincidencia de precio según contratos/precisión, fuera del árbol o infactibilidad detectados/documentados y estado no validado; no relajaciones ni reoptimización de emergencia. Casos de liquidación fallida o errores parciales según comportamiento real. No prometer que no ocurrirá nunca en condiciones arbitrarias.
8. Extensibilidad: cómo construir otra policy sin cambiar el controlador; interfaz, decisiones permitidas, contextos de solo consulta, gestión de estado, acciones/validación y tests. Ejemplo mínimo conceptual o de código compatible con API real, no agregar implementaciones por esta spec. Explicar cuándo se necesita una nueva acción común y debe aprobarse una extensión. No sugerir copiar el controlador.
9. Inventario de pruebas 012A–E y legado relevante, agrupadas por policy y casos límite (incluidos U igual, U alto/bajo, fallo con umbral superado, terminal, mismo i, múltiples operaciones, errores). Identificar rutas, métodos y resultados comprobables; separar fixtures y experimentos reales. Referenciar el Word de campaña si existe sin duplicarlo ni incorporar imágenes. Si algún caso no se ejercitó, indicarlo como pendiente.
10. Uso del motor experimental y gráfico nuevo de ProfitTarget: EQ real previo, referencia, objetivo absoluto, eventos y fases al mismo i. Enlazar documentación general del backtest y demás docs pertinentes; futura skill fuera de alcance.

## 4. Aceptación y entrega

Un solo documento docs/tracking.md, coherente con la implementación, la regla terminal ratificada y la evidencia real. Diagramas claros, referencias a archivos/test existentes y enlaces relativos. No cambiar archivos de producción, tests o documentos originales. Entregar resumen, fuentes consultadas, discrepancias y limitaciones. No commit/push.

Al acabar 012G, el propietario decide si procede crear la skill evaluate-backtest de selección de modo, estrategia, generadores, predictor, parámetros y campaña. No implementarla en esta serie de specs.
