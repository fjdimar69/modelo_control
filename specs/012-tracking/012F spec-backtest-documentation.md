# SPEC-012F — Documentación de BackTestTracking y ControladorMPCTracking

Proyecto: modelo_control | Versión 1.0 | Ubicación: specs/012-tracking/spec-backtest-documentation.md | Prerrequisito: 012A–012E implementadas y resultados revisados

## 1. Objetivo

Crear docs/backtest_tracking.md, en español, como referencia del NUEVO backtest nominal y su controlador. Documentar el comportamiento real del código y las interfaces implementadas. Conservar docs y código del BackTest y ControladorMPC originales; no sustituir ni reescribir docs/backtest.md. La documentación de la jerarquía de policies pertenece a 012G (referenciarla, no duplicarla).

Esta spec es documental, sin cambios de código ni nuevos tests/campañas. Consultar resultados de los tests y experimentos ya realizados, no inventar su éxito ni volver a ejecutar campañas. Si falta evidencia, declararlo. No generar otro informe gráfico ni copiar PNG/Word de campañas al repositorio.

## 2. Auditoría de fuentes

Leer AGENTS.md, 011A/B y 012A–E, código, tests, configuración y documentos reales de la versión local. Revisar git status/commit. Identificar nombres, rutas y firmas actuales. Distinguir contrato aprobado, implementado y pendiente; no presentar nombres de propuesta como existentes. Si existe discrepancia con las specs, registrar archivo/línea y pedir decisión para corregirla separadamente. Presentar plan documental y esperar aprobación conforme a AGENTS.md.

## 3. Contenido obligatorio

1. Finalidad de BackTestTracking y ControladorMPCTracking; razones y ventajas de arquitectura paralela, comparación funcional con el legado MPC clásico y límites.
2. Diagrama de clases y dependencias con nombres reales. Mostrar composición e inyección de TrackingPolicy, responsabilidades de backtest, controlador, ejecutor/adaptador, states, predictor, generadores, solver, estrategia, Market y dibujo. No atribuir optimización/execution a policy.
3. API: constructores, métodos públicos, entradas, valores de retorno, unidades/tipos, configuración de horizonte e histórico, indicadores de depuración sin GUI, cómo se instancia cada modo. Ejemplos reales de imports y llamadas mínimas, verificados por lectura del código; indicar si no se ejecutaron.
4. Diagrama/secuencia: valoración previa, consulta de policy, creación de plan o seguimiento, adaptación de posiciones, ejecución por nodo, valoración posterior, registro. Casos de reoptimización y liquidación/reinicio dentro del mismo i. Explicar i/k, ID ciclo/plan, identidad de tickets, continuidad y manejo de posiciones previas, cierres parciales/totales, registro de BN/PL/EQ y reconciliaciones por fase.
5. Ciclo de vida y separación de plan/beneficio; distinguir referencia EQ(0) de la trayectoria de acierto/fallo. Enlazar docs/tracking.md para algoritmos específicos. Explicar que reiniciar ciclo no implica resetear Market ni liquidación al terminar el backtest.
6. Causalidad y clasificación de nodos, tolerancias/unidades, estados excepcionales. Precio fuera del árbol e infactible son errores a detectar/documentar; no mostrar fallback inexistente. Diferenciar óptimos alternativos, limitaciones del backend y evidencia disponible.
7. Trazabilidad: registros/eventos, datos antes/después, referencias originales a problema/resultado, conteo de planes/ciclos, capturas. Motor de experimentación, comando real, configuración de referencia, informe único Word, gráficos existentes y gráfico de umbral, apertura y limpieza. No duplicar informe ni inventar ejemplos numéricos como evidencia.
8. Inventario de tests y experimentos existentes, con ruta, escenarios/criterio y resultados efectivamente registrados (fecha/config/commit si disponibles). Reutilizar resultados 011, tests 012A–E y referencia comparativa 012B. Diferenciar pruebas unitarias, dobles, integración real y observaciones pendientes; no afirmar cobertura de cierre/umbral si no ocurrió. Si falta evidencia, anotarlo.
9. Limitaciones, extensiones futuras, referencias a docs actuales de Market, solver, trayectorias, dibujo y modes. La futura skill queda fuera.

Usar mermaid o diagramas textuales legibles si encajan en el repo. No inventar métodos. Los ejemplos deben ser compatibles con el código que se inspecciona; no ejecutar nuevas pruebas por esta spec.

## 4. Aceptación y entrega

Un único documento docs/backtest_tracking.md, actualizado al código y trazable a archivos/tests reales. Enlaces relativos válidos cuando existan. Si docs/tracking.md aún no existe, indicar que se crea con SPEC-012G y dejar enlace previsto. Revisar diff y entregar archivos leídos, evidencias consultadas, inconsistencias y pendientes. No modificar ningún archivo de producción, pruebas, documentos originales o informes previos; no hacer commit/push.
