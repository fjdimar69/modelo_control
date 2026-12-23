# SPEC-005A — Documentación y validación matemática de DifferencesSolver

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-18 |
| Alcance | DifferencesSolver y sus estrategias |
| Entregable | docs/differences_solver.md |
| Tests existentes | tests/differences_solver |
| Estado | Pendiente de ejecución, ampliación de tests si se autoriza y revisión |
| Instrucciones | [AGENTS.md](../../AGENTS.md), [SPEC-005](spec-lp_model.md), especialmente su §4 |
| Referencia inicial | Commit 5f3c8fe8a929762ff4a47b17fdef1c89f44f6b18 |

## 1. Objetivo

Documentar con rigor el problema de optimización de DifferencesSolver, su formulación matemática completa, estrategias, invocación con y sin operaciones anteriores, y validación mediante casos numéricos independientes y pruebas reproducibles. No comparar con TripsSolver ni asumir equivalencia de objetivos, variables o restricciones.

La documentación describirá lo que implementa el código, contrastando si la formulación satisface los contratos documentados. No cambiar el modelo ni sus estrategias durante esta tarea.

## 2. Alcance y punto de partida

Inspeccionar código local y documentación, tomando como referencias verificadas en GitHub:

- src/lp_model/differences_solver.py: DifferencesSolver, ModelContext, _build_model, solve y _construir_resultado.
- src/lp_model/posiciones.py y resultado.py: clases y contratos utilizados.
- src/lp_model/solver_estrategia.py: SolverEstrategia, escenario_trayectoria y aplicar.
- estrategia_custom.py, estrategia_maximizar_acierto.py y estrategia_maximin_fallo.py: EstrategiaCustom, EstrategiaMaximizarAcierto y EstrategiaMaximinFallo. Inventariar otras estrategias concretas y las definidas fuera del paquete.
- multi_differences_solver.py y full_differences_solver.py: determinar reutilización, diferencias de alcance interno y estrategias compatibles. Identificar diferencias funcionales respecto de la clase base cuando afecten a su API, sin convertir la tarea en auditoría exhaustiva de otros modelos; proponer una spec propia si es necesaria.
- src/mcpa/adaptador_lp.py, consumidores de DifferencesSolver y sus salidas, especialmente controladores/backtest; seguir el flujo real sin documentar su lógica interna completa.

Contrato observado a contrastar: constructor con spread Decimal, estrategia SolverEstrategia, solver_name='SCIP', lots_max y pip_size; set_precio_inicial(Price), set_precios(precios_acierto, precios_fallo), add_posiciones_pasadas(posiciones), solve(trayectoria_acierto, trayectoria_fallo, bn_acumulado=0.0, verbose=False). La construcción base genera el modelo y luego llama a estrategia.aplicar con el parámetro has_posiciones_pasadas. Las posiciones previas son CompraPasada/VentaPasada. solve devuelve problema y resultado o None según estado actual. No presupone validaciones no implementadas ni optimalidad por devolver un resultado.

Los tests indicados por el propietario se encuentran en tests/differences_solver. Contrastar ubicación local; el Git remoto de referencia contiene tests/solver_test.py y puede conservar pruebas históricas en otras rutas. No moverlos ni duplicarlos.

## 3. Formulación matemática a reconstruir

Emplear notación coherente con el código, tabla de índices y símbolos y enlaces a líneas. Presentar primero el problema base, luego la formulación aportada por cada estrategia. No imponer una formulación idealizada.

- Definir horizonte N, instantes, escenarios acierto/fallo, rutas, hojas, transición, información disponible y decisiones que se comparten por historia; contrastar path_to y leaf_paths. No identificar automáticamente estas estructuras con un árbol de TripsSolver.
- Definir precios iniciales, precios de acierto y fallo, spread, pip_size, lotes, BN inicial, trayectorias de entrada y sus unidades. Precisar si son restricciones, referencias, mínimos/máximos u otra magnitud en cada estrategia.
- Inventariar todas las variables (C0/V0, C/V, cC/cV, inventario/auxiliares, PL, BN, EQ y objetivos); tipo continuo/entero, dominio, cotas y discretización real. Verificar coeficientes, escala, redondeo y conversiones Decimal/float.
- Formular restricciones de apertura, cierre, balance de lotes, posición previa, disponibilidad, caminos, no anticipatividad cuando proceda, límites, liquidación/terminal y contabilidad por escenario. Identificar explícitamente restricciones no implementadas en lugar de inventarlas.
- Derivar PL, BN y EQ por instante y escenario, lado bid/ask de cada operación, contribuciones de las posiciones anteriores, cierres parciales, beneficio acumulado y prevención de doble contabilización. Contrastar con Market y documentar diferencias de unidad/escala sin asumir igualdad.
- Describir cómo se construye ProblemaSolver y ResultadoSolver, operaciones, magnitudes, riesgo, eq_on_close y extracción de valores. Documentar qué se ejecuta realmente fuera del solver.
- Documentar estado del solver, elección de backend, tolerancias, tratamiento de FEASIBLE frente a OPTIMAL, infactibilidad, None y excepciones. No inventar reglas de desempate.

## 4. Estrategias — requisito prioritario

Para cada implementación de SolverEstrategia, incluidas las externas descubiertas y las custom reales:

1. Finalidad y escenario_trayectoria; constructor, parámetros, inputs, valores por defecto, supuestos y validaciones.
2. Explicar aplicar paso a paso: qué variables recibe o crea, restricciones adicionales, ecuaciones completas del objetivo, sentido de optimización, variables auxiliares y significado económico/matemático de cada término.
3. Separar restricciones base y restricciones/objetivo aportados por la estrategia. Rastrear el contrato de devolución de objetivo_var y su extracción.
4. Explicar con detalle las ramas que dependen de has_posiciones_pasadas: qué restricciones se añaden/omiten, por qué según evidencia, y efecto comprobado sobre factibilidad u objetivo. Identificar casos donde el flag no se use. No confundir BN acumulado con existencia de posiciones.
5. Ejemplo numérico independiente por estrategia y modalidad, cuando sea aplicable. Comprobar objetivo, factibilidad, restricciones activas y magnitudes. Si falla, conservar la evidencia.
6. Indicar test existente, cobertura y huecos. Para una estrategia custom, verificar el comportamiento de las configuraciones reales de ejemplo, no presuponer que cubre todas las posibles funciones.

## 5. Operaciones anteriores — requisito prioritario

Documentar dos recorridos completos de invocación de la API con ejemplos de código correctos.

### A. Sin operaciones anteriores

Caso base de un solver nuevo, sin add_posiciones_pasadas o con lista vacía. Distinguir BN inicial cero y no cero cuando sea admitido; explicar el estado inicial de lotes, magnitudes y variables de apertura/cierre. No asumir que no tener posiciones significa no tener beneficio realizado.

### B. Con operaciones anteriores

Explicar cómo se transforman Buy/Sell a CompraPasada/VentaPasada mediante el adaptador real: ticket, apertura escalar bid/ask, lotes originalmente abiertos frente a lotes pendientes, cierres pasados y BN acumulado. Documentar restricciones de disponibilidad y cierres parciales/totales; preservar identidad y cantidades. Verificar si el solver conserva posiciones entre invocaciones (add_posiciones_pasadas extiende una lista), si una llamada repetida duplica entradas, quién reinicializa el solver y cómo se evitan dobles contabilizaciones. No modificar comportamiento en caso de discrepancia.

Rastrear toda operación desde entrada hasta resultado y posterior ejecución por el consumidor. Distinguir decisiones en raíz, futuras y escenarios alternativos; no ejecutar operaciones reales.

## 6. Requisitos y aceptación

| ID | Requisito | Criterio de aceptación |
|---|---|---|
| DIFF-01 | API y alcance | Firmas, contexto y dependencias verificadas; ejemplo de llamada con y sin posiciones previas. |
| DIFF-02 | Formulación base | Inventario matemático y ecuación de cada restricción, variable y magnitud, con referencia al código. |
| DIFF-03 | Estrategias | Inventario exhaustivo de estrategias aplicables, ecuaciones, parámetros, ramas de has_posiciones_pasadas y ejemplos. |
| DIFF-04 | Posiciones previas | Balance por ticket, lotes pendientes, precio de apertura, BN inicial, cierres y ausencia de doble contabilización comprobados o discrepancias registradas. |
| DIFF-05 | Salidas y solver | Estructuras de salida, objetivo, status, dominios, precisión y errores; separar solución factible de óptima. |
| DIFF-06 | Tests existentes | Inventario y ejecución segura de pruebas activas de tests/differences_solver; registrar fallos y casos no descubiertos/no ejecutados. |
| DIFF-07 | Validación independiente | Casos numéricos de §7, matriz estrategia × modalidad, factibilidad, contabilidad y objetivo contrastados independientemente. |
| DIFF-08 | Cobertura y pruebas adicionales | Propuesta de tests para huecos, cálculos y aserciones; crear/ejecutar solo tras aprobación en la carpeta indicada. |
| DIFF-09 | Trazabilidad | Evidencia y resultados en el doc, referencias, limitaciones, divergencias y estado Git; código y tests existentes intactos en la auditoría inicial. |

## 7. Escenarios mínimos de validación

Aplicar el protocolo de SPEC-005 §4. Los IDs no son nombres de tests existentes. Diseñar datos pequeños con resultados comprobables; confirmar parámetros contra el código. Cruzar D-01/D-02 con cada estrategia aplicable y cubrir los demás escenarios según sus restricciones. No forzar que todas las combinaciones sean factibles.

| ID | Escenario | Comprobaciones |
|---|---|---|
| D-01 | Horizonte mínimo útil, sin posiciones anteriores | Variables, cotas, rutas, objetivo, spread, lotes y magnitudes; enumeración/solución independiente. |
| D-02 | Mismo tipo de escenario con operaciones anteriores | Efecto de has_posiciones_pasadas, BUY/SELL previas, BN y restricciones por ticket; óptimo propio de la estrategia. |
| D-03 | BUY previa parcialmente cerrada y SELL previa, lotes distintos | Solo saldo pendiente, precios de apertura originales, cierres permitidos y conciliación sin doble BN. |
| D-04 | Varias operaciones previas y nuevas, distintos precios por escenario | Balance por posición/camino, cierres parciales y totales, no exceder disponibilidad y ausencia de cruces indebidos. |
| D-05 | Sin posiciones abiertas y BN inicial no cero | Distinguir market vacío/BN realizado; separar efecto de trayectoria y contabilidad. |
| D-06 | Restricciones de estrategia activas e inactivas | Objetivo, trayectorias, factibilidad y parámetros límite; comprobar inequaciones y signos. |
| D-07 | Escenario infactible deliberado y datos inválidos relevantes | Status, devolución None o excepción real; no ocultar errores. |
| D-08 | Óptimos alternativos, cuantización/lotes y precisión | Comparar objetivo y factibilidad; comprobar dominios y tolerancias; no imponer un desempate inventado. |
| D-09 | Llamadas sucesivas, si admitidas | Acumulación de posiciones, independencia entre problemas, ausencia de mutaciones o duplicaciones indebidas según contrato. |
| D-10 | Escenario representativo de test existente | Recalcular de forma independiente PL/BN/EQ y objetivo del resultado, revisar aserciones y su cobertura. |

Para problemas discretos pequeños, enumerar todas las decisiones en sus dominios reales, descartar las que infringen restricciones, calcular objetivo y conjunto de óptimos. Para variables continuas, resolver analíticamente o mediante un método independiente justificable; no discretizarlas arbitrariamente. Registrar tablas completas o compactas suficientes para reproducir los cálculos. Si un caso es demasiado grande, usar otro reducido y etiquetar límites del análisis. No alterar formulación para hacer sencillo el ejemplo.

## 8. Estructura requerida de docs/differences_solver.md

1. Problema, finalidad y límites.
2. API y clases auxiliares.
3. Hipótesis, notación, datos, unidades.
4. Formulación del modelo base: variables, restricciones, contabilidad y resultado.
5. Estrategias, una sección por implementación, con ecuaciones y ramas de invocación.
6. Invocaciones sin/con operaciones anteriores, adaptadores y ciclo de vida.
7. Ejemplos resueltos y resultados independientes, vinculados a estrategias y modalidades.
8. Inventario de tests, matriz de cobertura, comandos y resultados (esperado/obtenido, tolerancia, status, veredicto).
9. Discrepancias, huecos, propuesta de pruebas nuevas y decisiones del propietario.
10. Trazabilidad de código/entorno, limitaciones, referencias.

## 9. Flujo, restricciones y cierre

Fase A: leer AGENTS.md, SPEC-005 y docs/lp_model.md, comprobar raíz Git y cambios locales, elaborar/actualizar solo el doc autorizado, ejecutar tests existentes seguros y cálculos independientes en memoria/scratch, informar de resultados y proponer ampliaciones. Fase B: tras aprobación expresa de pruebas adicionales, crear solo los tests nuevos autorizados dentro de tests/differences_solver y actualizar el doc; no cambiar código ni aserciones existentes salvo aprobación específica independiente.

No modificar formulación, estrategias, controladores, otros documentos, configuración, entorno ni datasets; no ejecutar órdenes reales, hacer commits ni push. No comparar modelos. No dar por validado el modelo si quedan pruebas relevantes bloqueadas o discrepancias no resueltas; solo aceptar excepciones explícitamente aprobadas. Entregar matriz DIFF-01…DIFF-09 con estado, pruebas y evidencia en el doc; resumir hallazgos y próximos pasos en la conversación.
