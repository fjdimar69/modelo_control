# SPEC-009 — Generadores de trayectorias de acierto

| Campo | Valor |
|---|---|
| Proyecto | modelo_control |
| Versión | 0.1 |
| Fecha | 2026-12-22 |
| Ubicación | specs/009-trayectorias_acierto/spec-success_trajectories.md |
| Referencia | spec-failure_trajectories.md y las clases de trayectoria de fallo existentes |
| Entregables | Tres clases, un fichero de tests unitarios y docs/success_trajectories.md |

## 1. Objetivo y alcance

DifferencesSolver admite trayectorias de acierto y de fallo. Cada estrategia decide si utiliza una de ellas, ambas o ninguna. Las trayectorias pueden ser None cuando el llamador no especifica un límite.

Crear una jerarquía de clases para generar trayectorias de acierto, paralela a la de fallo ya definida. Una trayectoria de acierto Ta contiene los límites inferiores de EQ de acierto en cada instante futuro. Para una estrategia que use dicho suelo, su significado es EQ_acierto[k] >= Ta[k]. Confirmar esta convención en la documentación y código de las estrategias existentes; si hubiera discrepancias, informar y solicitar decisión sin modificar estrategias.

Los generadores son independientes del solver. Crean entradas para el modelo, no resultados del modelo ni garantías de factibilidad. No crear estrategias nuevas ni integrar generadores en los modelos, scripts experimentales o backtest en esta spec.

## 2. Arquitectura y ubicación

Crear las clases en inglés:

- SuccessTrajectory: base abstracta, paralela a FailureTrajectory.
- FlatSuccessTrajectory: derivada, genera valores constantes.
- SteppedSuccessTrajectory: derivada, genera valores crecientes con escalón configurable.

Inspeccionar la implementación real de FailureTrajectory, FlatFailureTrajectory y SteppedFailureTrajectory y seguir su estilo, firmas, tipos, unidades y organización. Ubicar las tres clases en el mismo paquete que las de fallo, preferiblemente en un nuevo módulo success_trajectory.py. Si la distribución real es src/trajectories, la ubicación propuesta es src/trajectories/success_trajectory.py. Añadir solo las exportaciones necesarias. No crear un paquete duplicado ni refactorizar las clases de fallo; conservar su comportamiento.

Crear exactamente un fichero nuevo de tests unitarios:
    
    tests/trayectorias/test_success_trajectories.py

Crear documentación técnica:

    docs/success_trajectories.md

No introducir dependencias del solver, del mercado, ForexDrawing ni del backtest.

## 3. Contrato de SuccessTrajectory

Clase abstracta usando abc.ABC y @abstractmethod (o mecanismo equivalente ya usado en FailureTrajectory).

Firma conceptual común:

    create(horizon, lot, spread, R)

La firma efectiva, nombres, anotaciones y tipos deben coincidir con la jerarquía de fallo existente. Si el contrato real difiere de la spec de fallo, presentar las diferencias antes de implementar. No cambiar el contrato de fallo para adaptarlo al de acierto.

| Parámetro | Significado |
|---|---|
| horizon | Horizonte N, número de instantes futuros |
| lot | Volumen de referencia en lotes, no necesariamente el volumen optimizado |
| spread | Diferencia ask-bid en unidades de precio |
| R | Magnitud no negativa del movimiento favorable en un paso, en las mismas unidades de precio |

Devuelve una nueva trayectoria numérica de longitud N, compatible con la entrada de trayectoria de acierto del solver y con la representación ya utilizada para fallo. Los elementos corresponden a k=1,...,N: índice Python 0 corresponde a k=1. No añadir el instante k=0 ni rellenar con None. El llamador, no el generador, puede decidir enviar None al modelo cuando no se especifica trayectoria. Los ceros explícitos no se transformarán en None.

Los generadores deben ser deterministas y no mutar los argumentos, el estado del modelo ni trayectorias devueltas por llamadas anteriores.

## 4. Cálculo común del suelo inicial

Decisión matemática propuesta para aprobación del propietario: el valor inicial Ta[1] representa el PL de referencia de una posición aislada de lot lotes ante un movimiento favorable de amplitud R, descontando el spread una sola vez. No incluye BN, operaciones anteriores, comisiones no especificadas ni otras posiciones. No expresa el EQ de una cartera real.

    Ta[1] = conversion_precio_a_puntos(R - spread) * lot

Para la escala q=0.00001 empleada en los ejemplos anteriores:

    Ta[1] = (R - spread) / q * lot

La fórmula corresponde a abrir al ask y valorar/cerrar al bid tras una subida favorable del bid (o el caso simétrico de venta bajo spread constante). El movimiento bruto es R y el spread reduce el resultado. No usar R + spread ni cambiar el signo de Tf: Ta no equivale en general a -Tf.

Reutilizar exactamente la conversión y unidades reales de la jerarquía de fallo o utilidades comunes que esta use. Confirmar si R y spread llegan en precio o ya convertidos a puntos; no convertir dos veces. No introducir una escala global nueva ni modificar common. Los ejemplos siguientes presuponen q=0.00001 y entradas en precio. En la nomenclatura EUR/USD habitual, q=0.00001 es un punto de cotización, no un pip convencional.

Centralizar el cálculo en un método común protegido de SuccessTrajectory, siguiendo el patrón de FailureTrajectory, por ejemplo _initial_floor(lot, spread, R). Ambas derivadas deben usar ese método. Reutilizar utilidades existentes sin acoplar la clase de acierto a una derivada de fallo.

Ejemplos:

- lot=0.01, R=0.00100, spread=0.00012: Ta[1]=0.88.
- lot=0.10, mismos R y spread: Ta[1]=8.80.
- R=spread: Ta[1]=0 para cualquier lote.
- R<spread: Ta[1] es negativo; conservar su signo, ya que el movimiento favorable no cubre el coste del spread. No aplicar abs(), max(0, Ta[1]) ni redondeo arbitrario.
- lot=0: Ta[1]=0.

Los casos R<=spread son decisiones de semántica propuestas para aprobación con el plan, no restricciones nuevas del solver.

## 5. FlatSuccessTrajectory

Deriva de SuccessTrajectory. Sin parámetros adicionales de constructor, salvo los comunes exigidos por el contrato de la jerarquía existente.

    Ta[k] = Ta[1], k=1,...,N

Ejemplo: N=5, lot=0.01, spread=0.00012, R=0.00100:

    [0.88, 0.88, 0.88, 0.88, 0.88]

Con Ta[1] igual a cero o negativo, la trayectoria también es constante y conserva ese valor.

## 6. SteppedSuccessTrajectory

Deriva de SuccessTrajectory. Constructor con escalón obligatorio, en las mismas unidades numéricas que Ta:

    SteppedSuccessTrajectory(step)

El método create mantiene la misma firma que las otras clases y no recibe step como argumento adicional.

    Ta[k] = Ta[1] + (k-1)*step, k=1,...,N

El primer valor coincide con FlatSuccessTrajectory; el primer incremento se aplica al pasar de k=1 a k=2. step debe ser finito y no negativo; cero es válido y reproduce la clase plana. No aplicar saturación, multiplicación por k, escalones extra al llegar a cero, adaptación automática ni ajuste por factibilidad.

Ejemplos con Ta[1]=0.88 y N=5:

| step | k=1 | k=2 | k=3 | k=4 | k=5 |
|---:|---:|---:|---:|---:|---:|
| 0.00 | 0.88 | 0.88 | 0.88 | 0.88 | 0.88 |
| 0.25 | 0.88 | 1.13 | 1.38 | 1.63 | 1.88 |
| 0.50 | 0.88 | 1.38 | 1.88 | 2.38 | 2.88 |
| 1.00 | 0.88 | 1.88 | 2.88 | 3.88 | 4.88 |

## 7. Validaciones y precisión

Seguir el contrato de validación de la jerarquía de fallo existente:

- horizon: entero positivo; rechazar cero, negativos, valores fraccionarios y booleanos.
- lot, spread y R: numéricos finitos y no negativos; admitir cero; rechazar valores negativos, NaN, infinitos y tipos incompatibles.
- step: numérico finito y no negativo; validar en el constructor.
- No transformar silenciosamente entradas inválidas, no confundir cero con None.
- Conservar la precisión y el tipo numérico soportados por el solver. Usar Decimal si es el contrato real; si float, aplicar tolerancias justificadas únicamente al comparar tests.
- Asegurar que los valores devueltos sean finitos; rechazar entradas que provocan resultados no representables en el tipo numérico utilizado.

Si la jerarquía de fallo existente tiene convenciones distintas, explicarlas en el plan y acordar la compatibilidad; no modificarla.

## 8. Tests unitarios

Implementar un único fichero tests/trayectorias/test_success_trajectories.py, siguiendo el framework y las convenciones del repositorio. Parametrizar casos cuando proceda. No necesitar instanciar un solver ni generar gráficos.

Datos de referencia A: horizon=5, lot=0.01, spread=0.00012, R=0.00100; Ta[1]=0.88.

| ID | Prueba | Resultado esperado |
|---|---|---|
| ST-01 | Instanciar SuccessTrajectory | Clase abstracta, no instanciable |
| ST-02 | Ambas derivadas y sus firmas | Herencia correcta y misma interfaz create que fallo |
| ST-03 | Plana con datos A | [0.88, 0.88, 0.88, 0.88, 0.88] |
| ST-04 | Plana, datos A con lot=0.10 | Cinco veces 8.80 |
| ST-05 | Plana N=3, lot=0.02, R=0.00050, spread=0.00010 | Tres veces 0.80 |
| ST-06 | Escalonada, datos A, step=0.25 | [0.88, 1.13, 1.38, 1.63, 1.88] |
| ST-07 | Escalonada, datos A, step=0.50 | [0.88, 1.38, 1.88, 2.38, 2.88] |
| ST-08 | Escalonada, datos A, step=1.00 | [0.88, 1.88, 2.88, 3.88, 4.88] |
| ST-09 | Escalonada step=0 | Equivalencia con plana |
| ST-10 | N=1, ambas clases | Solo suelo inicial, sin incremento |
| ST-11 | N=2,7,10 | Longitud exacta N y sin k=0 |
| ST-12 | Varios step>0 | Primer valor común, diferencias consecutivas iguales a step |
| ST-13 | spread=0, lot=0.01, R=0.00100 | Ta[1]=1.00 |
| ST-14 | R=spread=0.00012, lot=0.01 | Ta[1]=0; plana conserva cero y escalonada sube desde cero |
| ST-15 | R=0.00010, spread=0.00012, lot=0.01 | Ta[1]=-0.02; plana conserva signo, escalonada aumenta según step |
| ST-16 | R=0, spread=0.00012, lot=0.01 | Ta[1]=-0.12 |
| ST-17 | lot=0 o R=spread=0 | Ta[1]=0; ningún None |
| ST-18 | horizon inválido, ambas clases | Excepción explícita |
| ST-19 | lot, R, spread negativos, no finitos o tipos incompatibles | Excepción explícita en ambas clases |
| ST-20 | step negativo, no finito o de tipo incompatible | Excepción al construir |
| ST-21 | Repetir y alternar llamadas con distintos parámetros | Determinismo; independencia de resultados |
| ST-22 | Compatibilidad del tipo de trayectoria y magnitudes | Compatible con el contrato existente sin modificar el solver |
| ST-23 | Comparación con FlatFailureTrajectory, datos A | Ta[1]=0.88 y Tf[1]=-1.12; spread se resta en acierto y se suma a la magnitud de pérdida en fallo |

En ST-23 se puede importar la clase generadora de fallo existente; no modificarla ni duplicar sus tests. Si las unidades reales del proyecto son distintas de las de los ejemplos, adaptar expresamente las entradas preservando el significado físico y pedir aprobación de cualquier diferencia de resultados. No usar la propia implementación como oráculo de los valores esperados.

Ejecutar el fichero nuevo, los tests de trayectorias de fallo y, si el entorno lo permite, la suite habitual de regresión. Informar de los comandos y sus resultados reales; no afirmar éxito sin ejecución.

## 9. Documentación: docs/success_trajectories.md

Este fichero es obligatorio y se generará a partir del código implementado y validado. Incluir:

1. Finalidad: límites inferiores de EQ de acierto; distinguir Ta de EQ de acierto calculado.
2. Relación entre SuccessTrajectory, FlatSuccessTrajectory y SteppedSuccessTrajectory, con diagrama de clases.
3. Ubicación real, firmas, parámetros, tipos, unidades y convenciones de indexación.
4. Fórmula inicial, tratamiento del spread y ejemplo de cálculo numérico.
5. Fórmulas plana y escalonada, con ejemplos de diferentes step, incluido cero.
6. Comportamiento R=spread, R<spread, lot=0 y parámetros no válidos.
7. Ejemplos de uso completos con imports reales.
8. Diferencia entre trayectoria explícita con ceros y ausencia de trayectoria (None); responsabilidad de la estrategia para decidir si usa Ta.
9. Relación de las dos jerarquías de generadores, destacando firmas comunes, signos y fórmulas, sin comparar los modelos de programación lineal.
10. Tests unitarios, comandos para ejecutarlos, cobertura funcional y resultados realmente obtenidos.
11. Limitaciones: no se garantiza la factibilidad, no se elige un step automáticamente y no se integra aún en backtest.

Ejemplos conceptuales que deberán adaptarse a los imports reales:

    flat = FlatSuccessTrajectory()
    ta = flat.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)

    stepped = SteppedSuccessTrajectory(step=0.50)
    ta = stepped.create(horizon=5, lot=0.01, spread=0.00012, R=0.00100)

## 10. Alcance excluido

No modificar generadores de fallo, modelos DifferencesSolver/FullDifferencesSolver/MultiDifferencesSolver/TripsSolver, estrategias, restricciones, funciones objetivo, ForexDrawing, experimentos o backtest. No crear una estrategia de acierto ni realizar experimentos de factibilidad en esta fase. No cambiar escalas, contratos de common ni dependencias sin autorización. No hacer commit ni push.

## 11. Flujo SDD y aceptación

Leer AGENTS.md, las especificaciones y documentación aplicables, la jerarquía de fallo y los tests reales. Consultar git status. Presentar un plan de cambios (ubicación, firma, unidades, fórmula inicial propuesta, casos límite y tests) y esperar aprobación antes de modificar el código. Si el contrato de fallo o las restricciones existentes discrepan de esta spec, solicitar decisión al propietario antes de implementar.

Tras aprobación, crear las tres clases, el fichero de tests y la documentación. Ejecutar las pruebas y revisar el diff.

Criterios de aceptación:

- La jerarquía de acierto es paralela a la de fallo y no altera su comportamiento.
- Las tres clases implementan el contrato acordado y el cálculo compartido reproduce los casos de referencia.
- Las dos trayectorias concretas tienen exactamente N valores, conservan signos y unidades, y aplican el escalón desde k=2.
- Los 23 casos de test están cubiertos; las pruebas se han ejecutado o se documentan explícitamente sus impedimentos.
- Existe docs/success_trajectories.md con las clases reales, ejemplos y evidencia de pruebas.
- No hay cambios en solvers, estrategias, experimentos o backtest.

Informar de archivos, comandos, resultados, decisiones aprobadas y limitaciones.
