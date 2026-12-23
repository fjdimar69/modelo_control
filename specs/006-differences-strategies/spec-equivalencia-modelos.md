# SPEC-006A — Equivalencia de DifferencesSolver y FullDifferencesSolver

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-19 |
| Alcance | Compatibilidad y equivalencia matemática de DifferencesSolver y FullDifferencesSolver |
| Dependencias | AGENTS.md; specs/005-lp_model/spec-differences_solver_models.md (v0.2); docs/differences_solver_models.md |
| Entregable documental | docs/equivalencia_differences_solver.md |
| Tests | tests/differences_solver/ (preservar organización local existente) |
| Estado | Pendiente de auditoría y aprobación de implementación |

## 1. Objetivo

Habilitar ambos modelos para ejecutar las mismas estrategias de SolverEstrategia con dos trayectorias de entrada (acierto y fallo) en el árbol de aciertos/fallos. FullDifferencesSolver deberá conservar su magnitud adicional EQC/eq_close (EquityOnClose) sin alterar el problema de optimización común: misma región factible proyectada sobre variables comunes, misma función objetivo para la misma estrategia, mismos valores óptimos cuando existan, y semántica contable, de posiciones y de escenarios equivalente.

No confundir igualdad de objetivo con igualdad de cualquier solución: pueden existir óptimos alternativos. No incluir TripsSolver ni MultiDifferencesSolver en la implementación de esta tarea. No cambiar las estrategias existentes para lograr la equivalencia.

## 2. Estado inicial y auditoría (solo lectura)

1. Verificar raíz Git, HEAD, cambios locales y entorno. Leer docs/lp_model.md, docs/differences_solver.md, docs/differences_solver_models.md, docs/market.md, AGENTS.md. La última referencia remota conocida (5f3c8fe…) puede diferir de la versión local.
2. Contrastar las firmas de solve, _build_model, SolverEstrategia.aplicar, ProblemaSolver y ResultadoSolver. En la referencia previa Full todavía recibía una sola trayectoria y reconstruía el modelo, mientras DifferencesSolver recibía trayectoria_acierto y trayectoria_fallo. Identificar con evidencia qué discrepancias persisten.
3. Inventariar variables y restricciones de ambas formulaciones, incluidos BN inicial, cierres en raíz, posiciones pasadas, dominios/cotas, discretización, precios bid/ask, balances, terminales, extracción y redondeos. Formalizar la proyección de Full sobre el modelo común; documentar diferencias de semántica, no solo nombres.
4. Reconstruir EQC tal como está implementado: nodos aplicables, posiciones y magnitudes incluidas/excluidas, relación con EQ y DTO. No reinterpretar EQC como liquidación real ni cambiar su definición sin aprobación.
5. Revisar pruebas existentes en tests/differences_solver y otras ubicaciones reales, con/sin posiciones y distintos objetivos. Ejecutar solo pruebas seguras y previamente autorizadas por el prompt, evitando gráficos interactivos y efectos persistentes. Identificar errores anteriores.
6. Proponer plan mínimo: compatibilidad de las firmas, reutilización de construcción/extracción común si lo permite la semántica y cálculo adicional EQC. Explicar opciones y sus riesgos. Si EQC restringe el modelo común o requiere cambiar su significado, detenerse y consultar.
7. Definir pruebas de regresión, tolerancias y oráculos independientes antes de cambiar código.

**Punto de parada:** presentar resultados de auditoría, contrato y plan. Esperar aprobación explícita para la fase de implementación. La corrección no se autoriza por crear esta spec.

## 3. Requisitos de la implementación (tras aprobación)

| ID | Requisito | Criterio |
|---|---|---|
| EQV-01 | API compatible | Los dos modelos reciben las dos trayectorias, la misma estrategia, estado inicial y parámetros. El resultado compartido conserva sus contratos. |
| EQV-02 | Modelo común | Se conservan variables, dominios y restricciones comunes; toda diferencia se justifica y aprueba. Preferir una fuente de verdad para evitar divergencias futuras si no altera comportamiento. |
| EQV-03 | EQC adicional | Su definición y disponibilidad por escenario se conservan según contrato aprobado, y no cambian factibilidad ni objetivo común. Demostrarlo algebraicamente o mediante una justificación de extensión/proyección y casos de prueba. |
| EQV-04 | Operaciones anteriores | Mismas posiciones BUY/SELL iniciales, lotes restantes, BN histórico, cierres y balances, sin acumulaciones ni doble contabilización. |
| EQV-05 | Estrategias | Mismo contrato SolverEstrategia para ambos, incluyendo las estrategias existentes; no adaptar mediante duplicación de estrategias ni alterar sus objetivos. |
| EQV-06 | Resultados | Status equivalente para problemas comparables; solución factible, valor objetivo, PL/BN/EQ y operaciones consistentes con su propia solución. EQC se verifica por separado. |
| EQV-07 | Regresión | Tests existentes relevantes y nuevos casos aprobados, incluyendo un caso pequeño con óptimo independiente, sin/con operaciones previas, infactible y óptimos alternativos. |
| EQV-08 | Documentación | Informe con cambios, formulación común/diferencial, evidencia y límites. No declarar equivalencia universal únicamente por pasar una batería finita. |

### Criterio de equivalencia de casos

- Ejecutar con instancias independientes, cotizaciones y trayectorias idénticas, mismas versiones/backend, precisión, lotes, BN y posiciones previas; no compartir estado mutable. Crear una instancia fresca de la misma estrategia por modelo.
- Comparar estados reales del solver. Para OPTIMAL, contrastar valores objetivos dentro de tolerancias acordadas y verificar factibilidad y contabilidad por cada solución. FEASIBLE sin certificado de optimalidad no pasa como equivalencia óptima. Dos fallos de importación no equivalen a un resultado infactible.
- Comparar decisiones, PL, BN, EQ y balances por nodo/posición. Si difieren, clasificar como discrepancia o como óptimos alternativos respaldados por evidencia suficiente, no por igualdad de objetivo sola. No imponer igualdad exacta del vector cuando no hay unicidad demostrada. Si no puede justificarse, dejar el caso pendiente. No imponer desempate artificial sin aprobación.
- Usar valores sin redondeo o datos de precisión suficiente para aserciones; el redondeo del DTO y los gráficos no sustituyen la comprobación matemática. Justificar tolerancias según escala y solver. En casos pequeños, calcular el óptimo y restricciones independientemente del constructor OR-Tools.
- Comparar EQC con su fórmula aprobada a partir de resultados de Full; no exigir esa salida a DifferencesSolver.

## 4. Entrega y límites

Tras aprobación, crear pruebas nuevas solo en la ubicación acordada dentro de tests/differences_solver (por ejemplo test_equivalencia_modelos.py), conservando nombres y aserciones existentes. Aplicar cambios mínimos en los archivos aprobados. No modificar estrategias actuales, TripsSolver, MultiDifferencesSolver, Market, predictores, cálculo de trayectorias ni backtest salvo autorización independiente. No instalar dependencias, no operar cuentas reales ni hacer commits/push.

Actualizar docs/equivalencia_differences_solver.md con ecuaciones, diferencias, comandos, resultados esperados/obtenidos, estado de cada requisito y pendientes. El cierre exige resolver las incompatibilidades relevantes, demostrar la equivalencia común bajo los contratos aprobados y registrar toda excepción. No iniciar la implementación de la estrategia nueva hasta que exista una referencia funcional aprobada; si el propietario autoriza trabajo paralelo, no declarar validación de la estrategia hasta superar esta fase.
