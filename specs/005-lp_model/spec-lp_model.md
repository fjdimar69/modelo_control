# SPEC-005 — Documentación general de lp_model

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-18 |
| Alcance | src/lp_model |
| Entregable | docs/lp_model.md |
| Estado | Pendiente de ejecución y revisión |
| Instrucciones | [AGENTS.md](../../AGENTS.md) |
| Referencia inicial | Commit 5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18 |
| Especificaciones particulares | [SPEC-005A](spec-differences_solver.md), [SPEC-005B](spec-trips_solver.md) |

## 1. Objetivo

Documentar la arquitectura del paquete lp_model, las clases y contratos de datos, las dependencias y los puntos de extensión que permiten escoger estrategias de optimización. DifferencesSolver y TripsSolver resuelven problemas diferentes: describir sus responsabilidades individualmente, sin compararlos, clasificarlos por superioridad, unificar sus formulaciones ni plantear que uno sustituya al otro.

Los documentos particulares desarrollarán las ecuaciones, estrategias y pruebas matemáticas de cada modelo; este documento general será el mapa técnico de entrada. No duplicar las formulaciones de los documentos particulares.

## 2. Punto de partida verificable

La lectura de GitHub del commit indicado encontró:

- __init__.py: exporta Price, Posicion, Compra, Venta, CerrarCompra, CerrarVenta, DifferencesSolver, MultiDifferencesSolver, EstrategiaCustom, EstrategiaMaximizarAcierto y EstrategiaMaximinFallo. Contrastar la lista efectiva; comprobar importación de TripsSolver desde su módulo.
- posiciones.py: Posicion, Compra, Venta, CompraPasada, VentaPasada, CerrarCompra, CerrarVenta.
- resultado.py: ProblemaSolver, MagnitudesEscenario, CierreResultado, PosicionResultado, ResultadoSolver.
- differences_solver.py: DifferencesSolver y ModelContext; full_differences_solver.py y multi_differences_solver.py contienen especializaciones. Documentar su existencia, dependencias y usos reales, sin ampliar automáticamente la validación matemática a todos los derivados.
- solver_estrategia.py y estrategia_*.py: interfaz y estrategias de la familia DifferencesSolver.
- trips_solver.py: TripsSolver, ContextoTrips, OperacionTrip, ResultadoNodoTrip y ResultadoTrips.
- solver_trips_estrategias.py: interfaz TripsSolverEstrategia, identificadores de caminos y estrategias concretas.
- src/mcpa/controlador_robusto.py: MaximizarEQdRobustoL1 implementa TripsSolverEstrategia fuera de lp_model; identificar otros puntos de extensión externos.
- El propietario informa que los tests están organizados en tests/differences_solver y tests/trips_solver. Estas rutas locales tienen prioridad; el commit remoto inspeccionado todavía contiene tests con ubicaciones antiguas, por ejemplo tests/solver_test.py y tests/test_trips_solver.py. Verificar el estado local sin mover ni duplicar archivos.

No asumir que la lista es exhaustiva. Identificar fuentes activas, copias históricas, código auxiliar, exports y dependencias locales; no borrar archivos.

## 3. Tareas y aceptación

| ID | Tarea | Criterio de aceptación |
|---|---|---|
| LP-D01 | Inventario | Módulos, clases, funciones públicas, exports, estado activo y dependencia; identificar herencia, composición y código auxiliar. |
| LP-D02 | Arquitectura | Diagrama de clases/dependencias y flujo de datos por cada modelo, separado y sin comparación. Distinguir construcción del problema, aplicación de estrategia, resolución, extracción del resultado y ejecución por otros componentes. |
| LP-D03 | Abstracciones de posiciones | Documentar Compra/Venta, CompraPasada/VentaPasada, cierres, tickets, lotes, precio de apertura, PL y discretización. No confundir objetos de optimización con market.Position ni su ejecución. |
| LP-D04 | Resultados | Describir estructuras de entrada/salida de cada familia, atributos, tipos, unidades y accesos. Identificar quién interpreta operaciones, caminos y magnitudes. No equiparar EQ con EQd. |
| LP-D05 | Estrategias | Catalogar todas las implementaciones y las interfaces SolverEstrategia y TripsSolverEstrategia; firmas, contexto entregado, estrategia por defecto si existe, ubicación de objetivo/restricciones, consumidores y referencias a los documentos particulares. Buscar subclases fuera de lp_model. |
| LP-D06 | Invocación | Para cada modelo explicar las dos modalidades, sin y con operaciones anteriores: cómo reciben posiciones, saldo realizado, precio, límites y horizonte; distinguir mercado vacío, ausencia de market y market sin posiciones pero con BN acumulado. Rastrear adaptadores y efectos sobre el estado sin desarrollar todavía las ecuaciones. |
| LP-D07 | Dependencias | Relaciones con common, market, tree, mcpa, back_test, drawing, experimentos y OR-Tools; backend, versiones, rutas de importación, parámetros y estados del solver. Identificar fronteras Decimal/float. |
| LP-D08 | Tests | Inventariar las suites existentes en las carpetas indicadas y cualquier otra verificada; asociar modelos, estrategias y modalidades de invocación. Identificar pruebas activas, omitidas, helpers y comandos. No repetir pruebas matemáticas de las specs particulares. |
| LP-D09 | Trazabilidad | Referencias a archivo/línea, commit y estado local; lista de discrepancias y dudas de contrato. Verificar que no se modifica código ni tests. |

## 4. Protocolo común para SPEC-005A y SPEC-005B

Estas reglas forman parte de ambas tareas particulares.

1. Inventariar y ejecutar primero los tests existentes según entorno local y runner real. Respetar tests/differences_solver y tests/trips_solver. No duplicar, mover, renombrar, activar tests deshabilitados ni modificar aserciones sin autorización. Identificar otros tests indirectos sin cambiar su ubicación.
2. Elaborar una matriz estrategia × modalidad (sin/con operaciones anteriores). Por cada fila indicar escenarios, tests activos, casos matemáticos, cobertura, resultado y carencias. Si un caso no aplica, justificarlo con código o contrato aprobado; no marcarlo sin evidencia.
3. Derivar la formulación explícita desde el código, identificar dominio de las variables, índices, unidades, escalas, parámetros y fronteras numéricas; citar el punto de creación de cada variable, restricción y objetivo. Diferenciar fórmulas declaradas, implementadas y pendientes.
4. Resolver instancias pequeñas de forma independiente de OR-Tools, mediante enumeración exhaustiva de decisiones discretas factibles cuando resulte viable, resolución analítica o método independiente justificado. Verificar cada restricción, contabilidad por evento/nodo/escenario y función objetivo usando los datos y las decisiones recuperadas. No usar el mismo constructor del modelo como oráculo. Las aproximaciones o enumeraciones parciales no certifican el óptimo.
5. Registrar para cada caso: ID, estrategia y parámetros efectivos, datos (incluidas las posiciones previas y BN inicial), formulación, solución/valor esperado independiente, tolerancia y justificación, resultado real, status del solver, gap/cota si disponible, diferencias, comandos, archivo/test y veredicto. Distinguir OPTIMAL, FEASIBLE, INFEASIBLE, UNBOUNDED, error y no ejecutado según los estados reales; no presentar factibilidad como optimalidad certificada.
6. Si existen óptimos alternativos, evaluar factibilidad y valor objetivo antes de exigir un vector exacto de operaciones. No cambiar políticas de desempate. Si hay discrepancias, documentarlas, no ajustar expectativas para que coincidan.
7. Si faltan pruebas, proponer tests deterministas con ubicación, entradas, cálculos, aserciones y criterio de aceptación. Durante la primera ejecución solo están autorizados la auditoría, los cálculos independientes (en memoria o scratch fuera del repo) y el documento particular. Esperar aprobación explícita para crear o modificar tests en la carpeta correspondiente, y actualizar el doc con la nueva evidencia tras ejecutarlos. Una segunda autorización para tests no autoriza cambiar código fuente.
8. Conservar resultados de prueba en docs/differences_solver.md o docs/trips_solver.md, nunca en la spec. Las especificaciones contienen requisitos estables y protocolos, no resultados observados. No escribir resultados inventados. Registrar fecha, entorno, versión del solver, semilla y datos/configuración cuando corresponda.
9. Ejecutar solo pruebas seguras y deterministas o registrar limitaciones. Revisar suites antes de ejecutarlas: evitar conexiones reales, escritura o sobrescritura de datasets, ventanas gráficas y efectos persistentes. Usar backend no interactivo cuando sea compatible; no instalar dependencias ni modificar env311. Si faltan dependencias o un test no se descubre, informar y registrar.
10. No cambiar formulación, variables, estrategias, probabilidades, restricciones, objetivo ni lógica de controllers para remediar fallos. Presentar un plan independiente y esperar aprobación. Los modelos no se comparan ni se ejecutan escenarios para evaluar cuál es mejor.

## 5. Estructura requerida de docs/lp_model.md

1. Finalidad y límites.
2. Inventario y exportaciones.
3. Arquitectura y diagrama de dependencias.
4. Clases de posiciones, contratos de datos y estructuras de resultados.
5. API e invocaciones de cada modelo con y sin operaciones anteriores.
6. Catálogo de estrategias y puntos de extensión, con enlaces a documentos específicos.
7. Consumidores, adaptadores y dependencias técnicas.
8. Localización de tests y estado de descubrimiento.
9. Discrepancias, limitaciones, cuestiones pendientes y trazabilidad.

Usar enlaces relativos desde docs/lp_model.md. Si los docs particulares todavía no existen, indicar que están pendientes de sus specs; no fingir que están elaborados.

## 6. Restricciones y cierre

Crear o actualizar exclusivamente docs/lp_model.md con autorización explícita en el prompt. Leer AGENTS.md, SPEC-001 y documentación existente. Verificar git status y raíz; preservar cambios anteriores. No modificar src, tests, otras specs, configuración, dependencias ni datasets. No hacer commits ni push. La tarea concluye al cubrir LP-D01…LP-D09 y presentar resumen, archivos consultados, evidencia, discrepancias y próximos pasos. No equivale a validar los dos modelos.
