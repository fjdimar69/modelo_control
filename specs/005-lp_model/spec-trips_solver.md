# SPEC-005B — Documentación y validación matemática de TripsSolver

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-18 |
| Alcance | TripsSolver y sus estrategias, incluidas las externas aplicables |
| Entregable | docs/trips_solver.md |
| Tests existentes | tests/trips_solver |
| Estado | Pendiente de ejecución, ampliación de tests si se autoriza y revisión |
| Instrucciones | [AGENTS.md](../../AGENTS.md), [SPEC-005](spec-lp_model.md), especialmente su §4 |
| Referencia inicial | Commit 5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18 |

## 1. Objetivo

Documentar el problema de optimización de TripsSolver sobre árboles de escenarios, su formulación matemática MILP, estrategias, invocación con y sin operaciones anteriores y validación mediante casos pequeños resueltos independientemente. Verificar los contratos con tree y market, sin comparar con DifferencesSolver ni asumir equivalencia de objetivos o formulaciones.

El documento describirá el modelo real y sus estrategias nominales y robustas, cuando existan. No cambiar el modelo, estrategias, formulación de EQd, calibración del radio ni ningún controlador durante esta tarea.

## 2. Alcance y punto de partida

Inspeccionar la versión local. En GitHub se han verificado las siguientes referencias:

- src/lp_model/trips_solver.py: TripsSolver, ContextoTrips, OperacionTrip, ResultadoNodoTrip, ResultadoTrips.
- src/lp_model/solver_trips_estrategias.py: TripsSolverEstrategia; IdentificadorCaminoTrips e IdentificadorCaminoPorIndice (auxiliares de identidad, no estrategias); MaximizarEQTerminal, MaximizarEQdCaminoC0, MaximizarEQdEsperadoConProbabilidades, MaximizarConEQdMinimo, MaximizarBeneficioRiesgoPonderado, CustomEstrategia, MaximizarEQdP22 y MaximizarEQdCaminoC3.
- src/mcpa/controlador_robusto.py: MaximizarEQdRobustoL1, subclase externa de TripsSolverEstrategia. Documentar su formulación, parámetros probabilidades_por_hoja, radio y piso_eqd, variables, dualización y contratos utilizados. No ampliar la tarea a la dinámica de calibración del radio del controlador.
- src/tree y docs/tree.md: contrato del árbol, identificadores, padres, nodos, hojas, caminos e historias. Consultar la documentación existente y contrastarla con código. No reescribirla.
- src/market y docs/market.md: posiciones abiertas, precio de apertura, lotes restantes, ticket y BN acumulado. Rastrear controladores, backtests, dibujadores y experimentos consumidores.
- Identificar estrategias adicionales dentro o fuera del paquete y estrategias de prueba definidas en tests (separarlas de las de producción).

Contrato observado a contrastar: TripsSolver(arbol, market=None, estrategia=None, lots_max=0.1, lote_paso=0.01, pip_size=Decimal('0.00001'), solver_name='SCIP', usar_nombres_variables=True), solve(verbose=False). La estrategia por defecto es MaximizarEQTerminal. Market aporta positions_open y bn_acumulado; _unidades convierte cantidades a unidades enteras mediante lote_paso y comprueba su representabilidad. Los nodos aportan id, padre, instante y cotización bid/ask. Confirmar API efectiva, precisión y validaciones.

Los tests indicados por el propietario están en tests/trips_solver. El commit remoto contiene aún tests/test_trips_solver.py: comprobar la reorganización local; mantener ubicación real y no duplicar archivos. La revisión previa de docs/market.md registró dos pruebas de TripsSolver superadas y una fallida con estado 2, además del IndentationError de test_controlador_robusto.py. Son antecedentes, no resultados vigentes: reproducir y clasificar. No corregir aserciones o activar métodos deshabilitados sin autorización.

## 3. Formulación matemática a reconstruir

Presentar notación, índices, conjuntos y parámetros de forma explícita; vincular ecuaciones a código. No inventar objetivos o restricciones no implementados.

- Árbol/historias: raíz, nodos, padres, hijos, hojas, caminos e identidad de estados, orden de construcción, instantes, cotizaciones y nombres. No fusionar historias distintas únicamente por igualdad de precio. Explicar el papel de los identificadores de camino (C0, etc.) y relación con nodos/hojas reales, sin suponer correspondencia por etiquetas o orden si no está definida.
- Dominios: aperturas BUY/SELL en cada nodo, claves de posición nueva/previa, lotes enteros en unidades de lote_paso, cotas, cierres por posición/nodo, inventarios, variables de magnitudes y variables auxiliares. Documentar conversiones de unidades y tolerancias, límites individuales y agregados tal como se implementan.
- Balance por posición y ruta: origen de posiciones nuevas, inventario heredado, disponibilidad, cierre parcial o total, tratamiento de nodos terminales, coherencia entre ramas y no anticipatividad. Demostrar qué decisiones se comparten por nodo/historia sin anticipar la hoja.
- Coeficientes bid/ask, pip_size, BN, PL, EQ y EQd (y cualquier otra magnitud definida), antes/después de operaciones si existen; origen y contabilidad de BN previo. Reconstruir ecuaciones por nodo y camino, incluida liquidación hipotética frente a ejecución efectiva. No equiparar EQd con EQ por nombre, ni sumar P&L de ramas mutuamente excluyentes como si fueran simultáneas. Precisar unidades y conversiones Decimal/float.
- Construcción de ContextoTrips, cuándo invoca estrategia.aplicar, restricciones base y adicionales, objetivo aportado; solidificar relación entre variables de OR-Tools y operaciones/resultados. Documentar ResultadoTrips, ResultadoNodoTrip, OperacionTrip, magnitudes, caminos y estado: qué representa cada valor y quién ejecuta las operaciones de raíz.
- Backend, estados, tolerancias, reglas ante datos inválidos, infactibilidad, excepción y soluciones factibles/óptimas. Si no se expone el gap o una información, indicarlo, no inventarlo.

## 4. Estrategias — requisito prioritario

Una sección específica por implementación real de TripsSolverEstrategia (incluida la robusta externa). Para cada una:

1. Finalidad, firma, parámetros efectivos, defaults, validaciones y supuestos. Identidad de caminos, hojas y nodos objetivo; cómo responde a etiquetas ausentes, múltiples objetivos, límites o entradas inválidas.
2. Ecuaciones exactas de objetivo (sentido, pesos y unidades), restricciones añadidas, variables auxiliares y criterios de selección. Identificar dónde se llama a SetObjective/Maximize o equivalente real y cómo se extrae su valor. Separar modelo base y estrategia.
3. Explicar qué operaciones/nodos/hojas participan y cómo se propaga inventario, qué sucede en raíz y en futuros caminos. Analizar específicamente las invocaciones con y sin posiciones anteriores, aunque no haya una rama explícita de código en la estrategia.
4. Ejemplo matemático individual en ambas modalidades cuando aplique, datos reproducibles y comprobación independiente de factibilidad y objetivo. Para estrategias de probabilidad, declarar correspondencia exacta hoja↔probabilidad, normalización, pesos y validaciones reales. Para objetivos con desigualdades/pisos, probar casos activos, holgados e infactibles.
5. Para MaximizarEQdRobustoL1: reconstruir problema interno de peor distribución, conjunto de incertidumbre, norma/distancia, restricciones del simplex, radio, términos de la reformulación/dualización (signos, cotas, variables, condiciones de validez), piso EQd y su ámbito. Verificar la equivalencia usando una resolución adversaria independiente en un caso pequeño (enumeración de vértices o solución analítica; no volver a resolver la misma reformulación como oráculo). Probar radio cero y positivo factibles, distribución nominal no uniforme, cotas y una restricción de piso relevante. Distinguir el valor adversario para una política fija de la optimalidad global de la decisión robusta; para esta última enumerar políticas factibles pequeñas o aportar otra evidencia independiente. No interpretar Brier como radio L1 ni cambiar calibración.
6. Para estrategias custom: documentar el mecanismo de extensión y ejemplos concretos usados, incluido objetivo, restricciones y errores; no atribuir a todas las posibles funciones custom una cobertura inexistente.
7. Vincular cada estrategia a tests activos, modos de invocación, evidencia numérica, limitaciones y propuestas de ampliación. Identificadores de camino y estrategias de prueba no se confunden con estrategias de producción.

## 5. Operaciones anteriores — requisito prioritario

Documentar dos recorridos con ejemplos de invocación comprobados.

### A. Sin operaciones anteriores

Distinguir market=None, Market() sin historial y mercado sin posiciones abiertas pero con BN acumulado no nulo. Verificar cómo el solver inicializa inventarios, BN y variables de raíz en cada caso. Explicar si las dos primeras formas son equivalentes bajo condiciones declaradas, no asumirlo.

### B. Con operaciones anteriores

Rastrear market.positions_open, selección BUY/SELL, pos.ticket, pos.open y pos.lots_open. Verificar como se crean claves past, inventario inicial disponible, precios escalares de apertura, discretización, identificadores pasada:ticket, límites de cierre por ruta y contribución a magnitudes. Examinar posiciones ya parcialmente cerradas, BN previo y varias posiciones; no contabilizar nuevamente cierres ejecutados. Documentar si aceptar Market modifica o no sus objetos, qué devuelve el solver y cómo el controlador aplica operaciones de raíz.

Distinguir operaciones futuras hipotéticas y efectivamente ejecutadas. Verificar que repetición de solve con Market no produce órdenes reales ni mutaciones no documentadas. Mantener la semántica temporal y la no anticipatividad.

## 6. Requisitos y aceptación

| ID | Requisito | Criterio de aceptación |
|---|---|---|
| TRIP-01 | API y árbol | Firmas, estructura, rutas, hojas, identificadores, orden e invariantes con referencias verificadas. |
| TRIP-02 | Formulación base | Dominios, unidades, ecuaciones completas del modelo MILP, balance por posición/ruta, contabilidad EQ/EQd y límites; traza código↔ecuación. |
| TRIP-03 | Estrategias | Todas las concretas aplicables, incluidas externas, con objetivos/restricciones, parámetros, nodos/caminos, ejemplos por modalidad. |
| TRIP-04 | Operaciones anteriores | Casos market=None, vacío, BN previo y posiciones BUY/SELL preexistentes; balance por ticket, lotes pendientes, cierres y BN inicial verificados. |
| TRIP-05 | Causalidad | No anticipatividad, identidad de historias, inventario por ruta y separación de operaciones raíz/futuras contrastadas. |
| TRIP-06 | Resultados | Extracción de operaciones/magnitudes/caminos/objetivo, status y tolerancias documentadas; factible no equivale a óptimo. |
| TRIP-07 | Tests existentes | Inventario y ejecución segura de tests/trips_solver; registrar estado de pruebas activas, deshabilitadas y fallos anteriores. |
| TRIP-08 | Validación independiente | Casos de §7, matriz estrategia × modalidad; resolver instancias pequeñas de forma independiente, contrastar restricciones, contabilidad y óptimo cuando sea posible. |
| TRIP-09 | Robustez L1 | Contrastar formulación y peor distribución independiente, radio cero/positivo, piso si aplica y distinción entre evaluación de política y optimización robusta. No validar calibración del radio en esta tarea. |
| TRIP-10 | Cobertura y pruebas adicionales | Propuesta de nuevos tests para huecos, cálculos, aserciones y ubicación; solo implementar y ejecutar tras aprobación. |
| TRIP-11 | Trazabilidad | Resultados en doc, limitaciones, discrepancias, referencias y estado Git; código y tests existentes intactos en auditoría inicial. |

## 7. Escenarios mínimos de validación

Aplicar el protocolo de SPEC-005 §4. Los IDs no son nombres de tests existentes. Diseñar instancias pequeñas de árbol con cotizaciones positivas bid/ask y spread estricto, y lotes limitados (por ejemplo 1–2 unidades de lote_paso, si los contratos lo permiten), de forma que sea viable resolverlas independientemente. Cruzar T-01 y T-02 con cada estrategia aplicable; no imponer la misma factibilidad o solución a todas.

| ID | Escenario | Comprobación |
|---|---|---|
| T-01 | Árbol mínimo funcional, market=None y Market() vacío | Inventario, aperturas/cierres, objective y magnitudes; enumerar decisiones y comprobar equivalencia solo bajo supuestos adecuados. |
| T-02 | Árbol pequeño con posiciones anteriores BUY y SELL | Lotes restantes, ticket, precio inicial, cierre máximo, contribución a BN/PL/EQ/EQd y objetivo propio de la estrategia. |
| T-03 | Posición parcialmente cerrada antes de la raíz, BN histórico no cero | No volver a contabilizar el cierre previo; reconciliar decisiones raíz y cierres parciales/totales en ramas. |
| T-04 | Mercado sin abiertas pero con BN acumulado no cero | Efecto del BN inicial sobre magnitudes, restricciones y objetivo; contrastar respecto al contrato market=None. |
| T-05 | Árbol con ramas e historias distintas que comparten precio | Decisión compartida antes de bifurcación, inventario por historia y no anticipatividad; validar nodos/caminos identificados sin fusionar. |
| T-06 | Estrategias con objetivos por camino/hoja o grupos de nodos | Identidad, selección y pesos correctos; comprobar términos incluidos/excluidos y casos sin etiqueta objetivo según contrato. |
| T-07 | Estrategias probabilísticas | Distribución no uniforme, correspondencia hoja↔p, objetivo esperado calculado independientemente y validaciones de entradas. |
| T-08 | Pisos, mínimos y restricciones adicionales activas, holgadas e infactibles | Factibilidad, signos y resultado objetivo; comprobar manejo del solver. Reproducir el caso previo con estado 2 si se encuentra. |
| T-09 | Estrategia robusta L1 | Fijar una política, calcular peor distribución/valor independiente; radio cero y positivo; después enumerar políticas pequeñas para validar óptimo global cuando viable, con y sin posiciones anteriores. |
| T-10 | Discretización y óptimos alternativos | Lotes representables/no representables, escalas, tolerancias, bounds, cierre máximo; comparar valores y factibilidad sin inventar desempate. |
| T-11 | Repetir solve o inspeccionar Market antes/después | Estado de posiciones y BN, ausencia de mutación no contractual, independencia de decisiones hipotéticas. |
| T-12 | Escenarios de integración existentes | Recalcular por nodo y camino las magnitudes de un resultado real; comprobar no anticipatividad y objetivo, revisar aserciones. |

Para instancias mínimas enumerar las decisiones enteras y balances por historia, incluidas las decisiones compartidas antes de bifurcación; no enumerar caminos por separado permitiendo políticas que anticipen la hoja. Calcular cada objetivo con sus pesos y restricciones específicos. Si hay variables continuas auxiliares, resolverlas independientemente, sin discretización inventada. Para L1 verificar tanto el problema adversario de una política como el óptimo de la política cuando sea viable. Documentar método, evidencia y límites. No exigir rentabilidad positiva.

## 8. Estructura requerida de docs/trips_solver.md

1. Problema, finalidad y límites.
2. API, árbol, datos, unidades e hipótesis.
3. Formulación matemática MILP, contabilidad, no anticipatividad y extracción de resultados.
4. Estrategias: sección independiente para cada una (incluidas las externas); formulación nominal/robusta según la implementación real.
5. Invocaciones sin/con operaciones anteriores, trazabilidad por ticket y flujo hacia consumidores.
6. Ejemplos resueltos con oráculo matemático independiente.
7. Tests existentes, matriz de cobertura estrategias × modalidad, resultados esperados/obtenidos, tolerancias, status y veredictos.
8. Limitaciones, fallos, propuestas de tests nuevos y decisiones pendientes.
9. Trazabilidad del código, entorno y comandos.

## 9. Flujo, restricciones y cierre

Fase A: leer AGENTS.md, SPEC-005 y docs/lp_model.md, docs/tree.md y docs/market.md; comprobar raíz Git y cambios locales. Crear/actualizar solo el doc autorizado; ejecutar pruebas existentes seguras y cálculos independientes en memoria/scratch, informar de resultados y proponer mejoras de cobertura. Fase B: tras aprobación expresa de pruebas adicionales, crear únicamente los tests nuevos autorizados dentro de tests/trips_solver y actualizar este doc; no cambiar código ni tests existentes salvo aprobación específica independiente.

No modificar formulación, estrategias, árbol, Market, controlador, lógica del radio, otros docs, configuración, dependencias, entorno o datos. No hacer commits ni push; no realizar operaciones reales. No comparar modelos. No declarar validación completa si quedan pruebas relevantes bloqueadas, fallos o discrepancias sin resolver; solo admitir excepciones expresamente aprobadas, preservando la evidencia. Entregar matriz TRIP-01…TRIP-11 con estado y evidencia en el doc, y resumen en la conversación con pendientes y próximos pasos.
