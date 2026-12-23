# SPEC-08 — Generadores de trayectorias de fallo

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-22 |
| Ubicación | specs/08-trayectorias_fallo/spec-failure_trajectories.md |
| Entregables | Clase base abstracta, dos clases derivadas, tests unitarios y documentación breve |

## 1. Contexto y objetivo

El informe de seis trayectorias de fallo contiene 48 casos: 33 óptimos y 15 infactibles. Las tres trayectorias que exigen 0 en k=2 y luego 1, 2 y 3 son infactibles en los cinco escenarios sin operaciones anteriores, pero óptimas en los tres escenarios con operaciones anteriores. Los perfiles con suelo cero desde k=2 son óptimos en los ocho escenarios estudiados.

Se desea poder generar suelos de equity de fallo a partir de los parámetros del problema, independientemente de los modelos y sus estrategias. Se busca poder experimentar posteriormente con suelos iniciales de pérdida reducida y crecientes que alcancen valores positivos pronto, sin fijar manualmente todas las componentes.

Esta spec implementa exclusivamente generadores deterministas de trayectorias y sus tests. Una trayectoria es una entrada al modelo, no una predicción de EQf ni una garantía de factibilidad. No optimizar el escalón ni elegirlo automáticamente.

## 2. Arquitectura y ubicación

Crear tres clases en inglés:

- FailureTrajectory: clase base abstracta.
- FlatFailureTrajectory: trayectoria plana.
- SteppedFailureTrajectory: trayectoria creciente con escalón configurable.

Ubicación de código propuesta: src/trajectories/failure_trajectory.py, con las exportaciones públicas necesarias en el paquete. Confirmar previamente las convenciones del repositorio y la ubicación óptima de código independiente del solver. Si ya existe un paquete apropiado de trayectorias, reutilizarlo; no duplicar conceptos. Presentar ubicación definitiva en el plan.

Tests en test/trayectorias, según petición del propietario. Si la raíz de tests real es tests/ en lugar de test/, confirmar en el plan si se debe usar tests/trayectorias para mantener el descubrimiento y no crear dos raíces sin aprobación.

No introducir dependencias de lp_model, solvers, backtest, ForexDrawing ni librerías de optimización en los generadores.

## 3. Contrato de la clase base: FailureTrajectory

Usar abc.ABC y @abstractmethod (equivalente a método virtual puro en Python).

Firma conceptual obligatoria para las tres clases:

    create(horizon, lot, spread, R)

| Parámetro | Significado |
|---|---|
| horizon | Número entero de instantes futuros N, sin incluir k=0 |
| lot | Volumen de referencia expresado en lotes, no necesariamente el volumen decidido por un solver |
| spread | Diferencia ask-bid expresada en unidades de precio |
| R | Magnitud no negativa del movimiento adverso de precio en un paso, en las mismas unidades que spread |

Devuelve una nueva trayectoria numérica de N elementos en las unidades de EQf utilizadas actualmente por el proyecto. El elemento de índice Python 0 corresponde a k=1; el elemento de índice N-1 corresponde a k=N. Reutilizar el tipo de trayectoria y el tipo numérico que ya admite el solver (lista, tupla u otro contrato establecido). No añadir k=0, None ni valores ficticios.

No modificar los parámetros recibidos; llamadas repetidas con los mismos datos dan los mismos resultados. Ninguna llamada depende del estado de una anterior.

### 3.1. Cálculo común del suelo inicial

Interpretación propuesta del «techo de la inversión»: magnitud positiva de la pérdida de referencia de una posición aislada de lot lotes ante un movimiento adverso R, incluido el spread. Su negativo es el suelo inicial Tf[1].

    loss_reference = convertir_a_unidades_equity(R + spread) * lot
    Tf[1] = -loss_reference

Con escala de cotización q = 0.00001, la fórmula de referencia es:

    loss_reference = (R + spread) / q * lot

Ejemplos de referencia de este proyecto:

- R = 0.00100, spread = 0.00012, lot = 0.10: Tf[1] = -11.20.
- R = 0.00100, spread = 0.00012, lot = 0.01: Tf[1] = -1.12.

En la nomenclatura EUR/USD, 0.00001 es un punto de cotización (una décima de pip convencional). Respetar las unidades reales del proyecto; no cambiar su escala ni nomenclatura. Verificar los métodos de conversión de precio a magnitud del common y la representación de lotes, spread y R antes de implementar. Reutilizar la conversión existente; no dispersar un factor 100000 ni introducir una escala incompatible. Si R o spread ya están expresados en puntos en el contrato real, evitar convertirlos dos veces y explicar la adaptación propuesta al propietario antes de implementar.

Centralizar el cálculo en un método protegido de la clase base, por ejemplo _initial_floor(lot, spread, R). Ambas derivadas deben usarlo. No duplicar la fórmula.

No confundir este techo de pérdida de referencia con margen, capital invertido, pérdida máxima garantizada, límite global de una cartera ni EQf real. No añadir BN, PL anterior, comisiones no especificadas ni otras posiciones; no se reciben esos datos.

### 3.2. Validación común

- horizon entero positivo; rechazar cero, negativos, valores fraccionarios y booleanos.
- lot, spread, R numéricos finitos y no negativos; rechazar negativos, NaN, infinitos y tipos incompatibles.
- Se permiten lot=0, spread=0 o R=0: sus valores son explícitos y no equivalen a ausencia de datos.
- No corregir silenciosamente datos erróneos mediante abs(), truncado, redondeo arbitrario ni sustitución por cero.
- Usar las convenciones de excepción y precisión del repositorio; preferiblemente TypeError para tipos incorrectos y ValueError para valores fuera de dominio.
- Conservar precisión numérica según las convenciones existentes; en los tests usar comparación exacta si es Decimal o una tolerancia justificada para float.

## 4. FlatFailureTrajectory

Deriva de FailureTrajectory e implementa create(horizon, lot, spread, R).

    Tf[k] = Tf[1], para k = 1,...,N

No recibe parámetros adicionales. La trayectoria permanece constante incluso cuando el suelo inicial es negativo.

Ejemplo N=5, lot=0.01, spread=0.00012, R=0.00100:

    [-1.12, -1.12, -1.12, -1.12, -1.12]

## 5. SteppedFailureTrajectory

Deriva de FailureTrajectory. El constructor recibe step como parámetro obligatorio, en las mismas unidades que Tf (equity, no precio):

    SteppedFailureTrajectory(step)

Implementa el mismo método create(horizon, lot, spread, R) sin añadir argumentos a la firma.

    Tf[k] = Tf[1] + (k-1)*step, para k = 1,...,N

El primer instante coincide exactamente con la trayectoria plana. El primer incremento se aplica en k=2. No saltar automáticamente a cero en k=2 ni limitar el crecimiento al llegar a cero. No modificar step en función de la solución del solver.

step debe ser numérico, finito y no negativo. step=0 es válido y reproduce la trayectoria plana; step<0 es inválido. Validarlo al construir la instancia.

Ejemplos N=5 con Tf[1]=-1.12:

| step | k=1 | k=2 | k=3 | k=4 | k=5 |
|---:|---:|---:|---:|---:|---:|
| 0.00 | -1.12 | -1.12 | -1.12 | -1.12 | -1.12 |
| 0.25 | -1.12 | -0.87 | -0.62 | -0.37 | -0.12 |
| 0.50 | -1.12 | -0.62 | -0.12 | 0.38 | 0.88 |
| 0.75 | -1.12 | -0.37 | 0.38 | 1.13 | 1.88 |
| 1.00 | -1.12 | -0.12 | 0.88 | 1.88 | 2.88 |

Son resultados matemáticos esperados del generador, no pruebas de factibilidad del modelo.

## 6. Tests unitarios

Crear tests en test/trayectorias (resolver la raíz real según sección 2). Usar el framework y las convenciones existentes. Propuesta de un fichero test_failure_trajectory.py. No usar solvers, simulaciones de mercado, datos externos, gráficos ni informes Word para estas pruebas unitarias.

Casos obligatorios (parametrizar cuando sea útil):

| ID | Prueba | Resultado esperado |
|---|---|---|
| FT-01 | Instanciar FailureTrajectory | No instanciable por ser abstracta |
| FT-02 | Ambas derivadas | Son instancias de FailureTrajectory y exponen la misma firma create |
| FT-03 | Plana N=5, lot=0.10, R=0.00100, spread=0.00012 | Cinco veces -11.20 |
| FT-04 | Plana N=5, lot=0.01, mismos R y spread | Cinco veces -1.12 |
| FT-05 | Plana N=3, lot=0.02, R=0.00050, spread=0.00010 | Tres veces -1.20 |
| FT-06 | Escalonada N=5, lot=0.01, R=0.00100, spread=0.00012, step=0.25 | [-1.12,-0.87,-0.62,-0.37,-0.12] |
| FT-07 | Mismos datos con step=0.50 | [-1.12,-0.62,-0.12,0.38,0.88] |
| FT-08 | Mismos datos con step=0.75 | [-1.12,-0.37,0.38,1.13,1.88] |
| FT-09 | Mismos datos con step=1.00 | [-1.12,-0.12,0.88,1.88,2.88] |
| FT-10 | step=0 | Equivalencia exacta o dentro de tolerancia con FlatFailureTrajectory |
| FT-11 | N=1, ambas clases | Solo el suelo inicial, con independencia de step |
| FT-12 | N=2, N=7 y N=10 | Longitud exacta N, sin k=0 |
| FT-13 | Escalonada, varios N y step positivos | Primer valor igual al de plana; diferencias consecutivas iguales a step; crecimiento sin saturación |
| FT-14 | spread=0, lot=0.01, R=0.00100 | Suelo inicial -1.00 |
| FT-15 | R=0, lot=0.01, spread=0.00012 | Suelo inicial -0.12 |
| FT-16 | lot=0; o R=spread=0 | Suelo inicial cero; plana constante cero; escalonada usa step desde k=2 |
| FT-17 | horizon=0,-1,2.5,True y tipo inválido | Rechazo explícito en ambas clases |
| FT-18 | lot, spread o R negativos, NaN, infinitos o tipos inválidos | Rechazo explícito en ambas clases |
| FT-19 | step negativo, NaN, infinito o tipo inválido | Rechazo al construir la escalonada |
| FT-20 | Repetir llamadas y alternar N, lot, spread y R | Resultados deterministas e independientes, sin mutación de resultados anteriores |
| FT-21 | Resultado de create | Compatible con el contrato numérico/de trayectoria existente; sin None ni k=0 |

Los resultados numéricos de referencia presuponen los parámetros en precio y escala de 0.00001. Si el contrato real representa los argumentos en otras unidades, adaptar entradas de los tests de forma explícita para preservar esos resultados físicos; no cambiar silenciosamente sus valores esperados.

Ejecutar los tests nuevos y, si el entorno lo permite, la suite habitual de regresión sin modificar tests existentes. Registrar comandos, resultados reales y errores. Si alguna prueba no puede ejecutarse, declararlo.

## 7. Documentación

Añadir documentación técnica breve (propuesta docs/failure_trajectories.md): clases, firmas, unidades, fórmula inicial, escalón, ejemplos de uso, limitaciones y ejecución de tests. No crear un informe experimental.

Ejemplo conceptual:

    flat = FlatFailureTrajectory()
    tf = flat.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)

    stepped = SteppedFailureTrajectory(step=0.50)
    tf = stepped.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)

## 8. Alcance excluido

- No modificar DifferencesSolver, FullDifferencesSolver, MultiDifferencesSolver ni TripsSolver.
- No modificar EstrategiaMaximizarEquityConTrayectoriaFallo ni otras estrategias.
- No integrar todavía los generadores en backtest, controlador o scripts experimentales.
- No ejecutar backtest ni experimentos de factibilidad con solvers.
- No buscar ni seleccionar automáticamente el escalón.
- No cambiar contratos de common ni escalas numéricas, ni añadir dependencias innecesarias.
- No hacer commit ni push.

## 9. Flujo SDD y aceptación

Leer AGENTS.md, documentación relevante, tipos de trayectorias actuales, unidades y convenciones de tests. Consultar el estado de Git. Presentar un plan de cambios con las ubicaciones definitivas, unidades, tipos numéricos, cálculo común y tests. Esperar aprobación antes de modificar el repositorio. Si aparece una discrepancia matemática o de unidades, resolverla con el propietario en esta fase.

Tras aprobación, implementar exclusivamente los tres generadores y sus tests, documentar, ejecutar pruebas y revisar el diff.

La spec se considera satisfecha cuando:
1. Las tres clases ofrecen el contrato acordado y el cálculo compartido reproduce los ejemplos.
2. Las trayectorias planas y escalonadas son deterministas, de longitud N y con los signos correctos.
3. Los tests unitarios demuestran los casos numéricos, límites, validaciones y comportamiento independiente.
4. El código es reutilizable sin instanciar ningún solver.
5. No se han modificado los modelos, estrategias, experimentos ni backtest.
6. Se han comunicado los archivos, comandos, resultados y cualquier limitación.
